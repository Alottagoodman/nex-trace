"""batch_and_wal.py - File/Dir discovery, existing-tree subdivision, SAGA WAL, class extraction, & pre-verify stub sync."""
from __future__ import annotations

import argparse
import ast
import json
import os
import shutil
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import networkx as nx
from rich.box import ROUNDED
from rich.console import Console
from rich.table import Table

from ..ignore_rules import TraceIgnorePolicy
from ..polyglot_engine import PolyglotEngine, STANDARD_IGNORES
from .analyzer import ModuleAnalysis, analyze_module
from .class_splitter import preview_class_splits, split_oversized_classes
from .emitter import _atomic_write, emit_rcti_package
from .nex_bridge import sync_with_nex_init, verify_split_in_nex_box
from .parity import ParityPlan, analyze_parity
from .partitioner import ComponentPlan, build_partition_plan, find_atomic_oversized
from .subdivider import subdivide_oversized_leaves
from .wal_and_pyproject import _WAL_DIR_NAME, _check_or_fix_pyproject, _undo_wal


def _is_orchestrator_shell(py_path: Path) -> bool:
    try:
        tree = ast.parse(py_path.read_text(encoding="utf-8", errors="replace"), filename=str(py_path))
    except Exception:
        return False
    for stmt in tree.body:
        val = None
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            val = stmt.value
        elif isinstance(stmt, ast.Expr):
            val = stmt.value
        if isinstance(val, ast.Call):
            fn = val.func
            fn_id = fn.id if isinstance(fn, ast.Name) else (fn.attr if isinstance(fn, ast.Attribute) else "")
            if fn_id == "install_parent_proxy":
                return True
    return False


def _discover_existing_component_dirs(
    targets: List[Path],
    max_leaf_loc: int,
    extra_excludes: Sequence[str] = (),
    include_nested: bool = False,
) -> List[Path]:
    if max_leaf_loc <= 0:
        return []
    found: List[Path] = []
    for t in targets:
        rt = t.resolve()
        if not rt.is_dir():
            continue
        policy = TraceIgnorePolicy(rt, extra_ignores=extra_excludes, include_nested=include_nested, base_ignores=STANDARD_IGNORES)
        for root, dirs, _ in os.walk(rt, followlinks=False):
            rp = Path(root)
            kept: List[str] = []
            for d in sorted(dirs):
                cand = rp / d
                if policy.is_excluded(cand, is_dir=True) or d == "tests":
                    continue
                if d.endswith("_components") and (rp / f"{d[:-len('_components')]}.py").is_file():
                    needs_sub = any(
                        p.name != "__init__.py"
                        and not p.name.startswith("_")
                        and len(p.read_text(encoding="utf-8", errors="replace").splitlines())
                        > (150 if (p.parent / f"{p.stem}_components").is_dir() else max_leaf_loc)
                        for p in cand.rglob("*.py")
                    )
                    if needs_sub:
                        found.append(cand)
                    continue
                kept.append(d)
            dirs[:] = kept
    return found


def _discover_targets(targets: List[Path], threshold: int, extra_excludes: Sequence[str] = (), include_nested: bool = False) -> Tuple[Path, List[Path]]:
    files: List[Path] = []
    roots: List[Path] = []
    for t in targets:
        rt = t.resolve()
        if rt.is_file() and rt.suffix == ".py":
            files.append(rt)
            roots.append(rt.parent)
        elif rt.is_dir():
            roots.append(rt)
            policy = TraceIgnorePolicy(rt, extra_ignores=extra_excludes, include_nested=include_nested, base_ignores=STANDARD_IGNORES)
            for root, dirs, fnames in os.walk(rt, followlinks=False):
                rp = Path(root)
                dirs[:] = sorted(d for d in dirs if not policy.is_excluded(rp / d, is_dir=True) and not d.endswith(("_components", "_Components")) and d != "tests")
                for fn in sorted(fnames):
                    if not fn.endswith(".py") or fn == "__init__.py" or fn.endswith("_og.py"):
                        continue
                    p = rp / fn
                    if not policy.is_excluded(p, is_dir=False):
                        if not _is_orchestrator_shell(p) and len(p.read_text(encoding="utf-8", errors="replace").splitlines()) > threshold:
                            files.append(p)
    if not files:
        return (roots[0] if roots else Path.cwd()), []
    ws_root = Path(os.path.commonpath([str(r) for r in roots])) if len(roots) > 1 else roots[0]
    ws_root = ws_root.parent if ws_root.is_file() else ws_root
    scan = PolyglotEngine(ws_root, extra_ignores=set(extra_excludes), use_cache=False, include_nested=include_nested).scan()
    dg = nx.DiGraph()
    by_stem = {f.stem: f for f in files}
    for f in files:
        dg.add_node(f)
    for meta in scan.files.values():
        src_f = meta.file_path.resolve()
        if src_f in by_stem.values():
            for imp in meta.inventory.internal_imports:
                dep_f = by_stem.get(imp.lstrip(".").split(".")[0])
                if dep_f and dep_f != src_f:
                    dg.add_edge(dep_f, src_f)
    try:
        return ws_root, list(nx.topological_sort(dg))
    except nx.NetworkXUnfeasible:
        return ws_root, sorted(set(files))


def _render_preview(
    previews: List[Tuple[Path, ModuleAnalysis, List[ComponentPlan], ParityPlan, int]], console: Console, max_leaf_loc: int, split_classes: bool,
) -> List[str]:
    table = Table(box=ROUNDED, title="🔮 NEX-SPLIT FUTURE ARCHITECTURE PREVIEW")
    for col, st, j in (("Target File", "bold cyan", "left"), ("Proposed Leaf Module", "green", "left"), ("Est. LOC", "yellow", "right"), ("Symbols", "magenta", "left"), ("Cross-Leaf / Warnings", "dim", "left")):
        table.add_column(col, style=st, justify=j)  # type: ignore[arg-type]

    warnings: List[str] = []
    for src, analysis, plans, parity, orig_loc in previews:
        uid_map = {u.uid: u for u in analysis.units}
        sym_owner = {s: p.module_name for p in plans for s in p.defined_symbols}
        atomic_hits = {m: (sym, loc) for m, sym, loc in find_atomic_oversized(plans, analysis, max_leaf_loc)}
        cls_splits = preview_class_splits(src, max_leaf_loc) if split_classes else []
        warnings.extend(parity.warnings)
        if parity.reexported_imports:
            table.add_row(f"{src.name} ({orig_loc}L)", f"{src.stem}_components/reexports.py", str(len(parity.reexported_imports) + 4), ", ".join(parity.reexported_imports[:4]), "re-export parity")
        for idx, p in enumerate(plans):
            est_loc = sum(len(uid_map[u].source.splitlines()) for u in p.unit_ids)
            flags: List[str] = []
            if p.module_name in atomic_hits:
                sym, loc = atomic_hits[p.module_name]
                tag = f"[ATOMIC SYMBOL > MAX_LEAF_LOC] ({sym}: {loc}L > {max_leaf_loc}L)"
                flags.append(tag)
                warnings.append(f"{src.name}: {tag}")
            elif max_leaf_loc > 0 and est_loc > max_leaf_loc:
                flags.append("[depth-2+]")
            syms = ", ".join(sorted(p.defined_symbols)[:5]) + (f" (+{len(p.defined_symbols) - 5})" if len(p.defined_symbols) > 5 else "")
            cross = ", ".join(sorted({sym_owner[r] for r in p.external_reads if r in sym_owner and sym_owner[r] != p.module_name})) or "—"
            src_lbl = f"{src.name} ({orig_loc}L -> <=15L)" if (idx == 0 and not parity.reexported_imports) else ""
            table.add_row(src_lbl, f"{src.stem}_components/{p.module_name}.py", str(est_loc), syms or "—", " | ".join(flags) if flags else cross)
        for cname, ops_file, ops_loc in cls_splits:
            table.add_row("", f"  └─ class {cname} -> {ops_file}", str(ops_loc), f"{cname} methods", "--split-classes (<=150L facade)")
    console.print(table)
    for w in warnings:
        console.print(f"[yellow]{w}[/yellow]")
    return warnings


def execute_split_cli(argv: List[str], emit_stdout: bool = True) -> Dict[str, Any]:
    parser = argparse.ArgumentParser(prog="nex-split", description="Autonomous RCTI v3.0 Python Monolith Splitter.")
    parser.add_argument("targets", nargs="*", type=Path, default=[Path(".")], help="Files or directories to split.")
    parser.add_argument("-o", "--out-dir", type=Path, default=None, help="Override output directory.")
    parser.add_argument("--plan", type=Path, default=None, help="Optional JSON mapping group -> [symbols].")
    parser.add_argument("--threshold", type=int, default=150, help="LOC threshold for batch splits.")
    parser.add_argument("--max-leaf-loc", type=int, default=180, help="Leaf clustering & sub-division ceiling.")
    parser.add_argument("--split-classes", action="store_true", help="Extract oversized class methods into *_ops.py leaves.")
    parser.add_argument("--dedup", choices=["last", "strict"], default="last", help="Duplicate symbol policy.")
    parser.add_argument("--future", action="store_true", help="Preview breakdown and prompt [Y/N].")
    parser.add_argument("--dry-run", action="store_true", help="Preview breakdown without writing to disk.")
    parser.add_argument("--undo", action="store_true", help="Roll back last split via .nex_trace_wal.")
    parser.add_argument("--keep-og", action="store_true", help="Write <stem>_og.py backup.")
    parser.add_argument("--fix-pyproject", action="store_true", help="Update bounded target-root pyproject.toml.")
    parser.add_argument("--pyproject", type=Path, default=None, help="Explicit pyproject.toml path.")
    parser.add_argument("--exclude", nargs="*", default=[], help="Additional patterns to exclude.")
    parser.add_argument("--include-nested", action="store_true", help="Include subdirs with own pyproject.toml/Cargo.toml.")
    parser.add_argument("--verify", action="store_true", help="Verify compile/import/ruff inside nex-box.")
    parser.add_argument("--typecheck", action="store_true", help="Include basedpyright during --verify.")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON report.")
    args = parser.parse_args(argv)
    console = Console()
    if args.undo:
        return _undo_wal(args.targets[0], console)
    ws_root, target_files = _discover_targets(args.targets, threshold=args.threshold, extra_excludes=args.exclude, include_nested=args.include_nested)
    existing_comp_dirs = [] if (args.dry_run or args.future) else _discover_existing_component_dirs(args.targets, args.max_leaf_loc, extra_excludes=args.exclude, include_nested=args.include_nested)
    if not target_files and not existing_comp_dirs:
        msg = {"status": "NO_TARGETS", "message": f"No Python files exceeding {args.threshold} LOC found."}
        if emit_stdout:
            console.print(f"[yellow]{msg['message']}[/yellow]")
        return msg
    custom_groups = json.loads(args.plan.read_text(encoding="utf-8")) if args.plan else None
    previews: List[Tuple[Path, ModuleAnalysis, List[ComponentPlan], ParityPlan, int]] = []
    for src in target_files:
        analysis = analyze_module(src, dedup_policy=args.dedup)
        previews.append((src, analysis, build_partition_plan(analysis, custom_groups=custom_groups, max_leaf_loc=args.max_leaf_loc), analyze_parity(analysis), len(src.read_text(encoding="utf-8").splitlines())))
    if args.dry_run or args.future:
        warnings = _render_preview(previews, console, args.max_leaf_loc, args.split_classes) if not args.as_json else []
        if args.dry_run:
            return {"status": "DRY_RUN", "warnings": warnings, "targets": [{"file": str(s), "orig_loc": ol, "reexported_imports": pr.reexported_imports, "monkeypatch_targets": sorted(pr.monkeypatch_targets), "atomic_oversized": [{"module": m, "symbol": sym, "loc": l} for m, sym, l in find_atomic_oversized(pl, an, args.max_leaf_loc)], "components": [p.module_name for p in pl]} for s, an, pl, pr, ol in previews]}
        if input("\nProceed with split? [y/N]: ").strip().lower() not in ("y", "yes"):
            console.print("[yellow]Aborted by user. Zero files modified.[/yellow]")
            return {"status": "ABORTED"}
    wal_run_dir = ws_root / _WAL_DIR_NAME / str(int(time.time() * 1000))
    wal_run_dir.mkdir(parents=True, exist_ok=True)
    wal_entries: List[Dict[str, str]] = []
    results: List[Dict[str, Any]] = []
    processed_comp_dirs: set[Path] = set()
    for src, analysis, plans, parity, _ in previews:
        out_dir = args.out_dir.resolve() if (args.out_dir and len(previews) == 1) else src.parent
        bak_path = wal_run_dir / f"{src.stem}_{abs(hash(str(src)))}.py.bak"
        shutil.copy2(src, bak_path)
        if args.keep_og and out_dir == src.parent and not (src.parent / f"{src.stem}_og.py").exists():
            shutil.copy2(src, src.parent / f"{src.stem}_og.py")
        if (out_dir / f"{src.stem}_components").is_dir():
            shutil.rmtree(out_dir / f"{src.stem}_components")
        analysis.path = src
        emit_res = emit_rcti_package(analysis, plans, out_dir, parity=parity)
        processed_comp_dirs.add(emit_res.component_dir.resolve())
        wal_entries.append({"original_path": str(src), "backup_path": str(bak_path), "component_dir": str(emit_res.component_dir)})
        _atomic_write(wal_run_dir / "manifest.json", json.dumps({"entries": wal_entries}, indent=2))
        cls_files = split_oversized_classes(emit_res.component_dir, max_leaf_loc=args.max_leaf_loc) if args.split_classes else []
        sub_files = subdivide_oversized_leaves(emit_res.component_dir, max_leaf_loc=args.max_leaf_loc, max_depth=10) if args.max_leaf_loc > 0 else []
        init_info = sync_with_nex_init(out_dir, emit_res.component_dir)
        gate_info = verify_split_in_nex_box(out_dir, src.stem, run_typecheck=args.typecheck) if args.verify else {"status": "SKIPPED"}
        results.append({"file": str(src), "orchestrator_loc": emit_res.orchestrator_loc, "components": [p.module_name for p in plans], "reexported_imports": parity.reexported_imports, "class_split_count": len(cls_files), "subdivided_count": len(sub_files), "nex_init": init_info, "verification": gate_info})
    for cdir in existing_comp_dirs:
        if cdir.resolve() in processed_comp_dirs:
            continue
        cls_files = split_oversized_classes(cdir, max_leaf_loc=args.max_leaf_loc) if args.split_classes else []
        sub_files = subdivide_oversized_leaves(cdir, max_leaf_loc=args.max_leaf_loc, max_depth=10) if args.max_leaf_loc > 0 else []
        init_info = sync_with_nex_init(cdir.parent, cdir)
        stem = cdir.name[:-len("_components")]
        gate_info = verify_split_in_nex_box(cdir.parent, stem, run_typecheck=args.typecheck) if args.verify else {"status": "SKIPPED"}
        results.append({"file": str(cdir.parent / f"{stem}.py"), "orchestrator_loc": len((cdir.parent / f"{stem}.py").read_text(encoding="utf-8").splitlines()), "components": [], "reexported_imports": [], "class_split_count": len(cls_files), "subdivided_count": len(sub_files), "nex_init": init_info, "verification": gate_info})
    try:
        from nex_init.core_components.stub_emitter import sync_workspace
        sync_root = ws_root.parent if ws_root.name.endswith("_components") else ws_root
        sync_workspace(sync_root, check_only=False)
    except Exception:
        pass
    pyproject_note = _check_or_fix_pyproject([s.stem for s, _, _, _, _ in previews], ws_root, args.fix_pyproject, explicit_pyproject=args.pyproject, allow_prompt=(emit_stdout and not args.as_json))
    report = {"status": "SUCCESS", "wal_run": wal_run_dir.name, "split_count": len(results), "results": results, "pyproject_note": pyproject_note}
    if emit_stdout:
        print(json.dumps(report, indent=2)) if args.as_json else console.print(f"[bold green]✓ Split {len(results)} file(s). WAL rollback ID: {wal_run_dir.name}[/bold green]")
        if not args.as_json and pyproject_note:
            console.print(f"[yellow][PACKAGING][/yellow] {pyproject_note}")
    return report


def split_cli_main(argv: Optional[List[str]] = None) -> int:
    res = execute_split_cli(os.sys.argv[1:] if argv is None else argv, emit_stdout=True)
    return 1 if res.get("status") == "SUCCESS" and any(r.get("verification", {}).get("status") == "FAILED" for r in res.get("results", [])) else 0
