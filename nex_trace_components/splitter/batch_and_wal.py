"""batch_and_wal.py - File/Dir discovery, topological sort, --future Y/N preview, SAGA WAL --undo, & pyproject sync."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import networkx as nx
from rich.box import ROUNDED
from rich.console import Console
from rich.table import Table

from ..polyglot_engine import PolyglotEngine, STANDARD_IGNORES
from .analyzer import analyze_module
from .emitter import _atomic_write, emit_rcti_package
from .nex_bridge import sync_with_nex_init, verify_split_in_nex_box
from .partitioner import ComponentPlan, build_partition_plan
from .subdivider import subdivide_oversized_leaves

_WAL_DIR_NAME = ".nex_trace_wal"


def _discover_targets(targets: List[Path], threshold: int) -> Tuple[Path, List[Path]]:
    files: List[Path] = []
    roots: List[Path] = []
    for t in targets:
        rt = t.resolve()
        if rt.is_file() and rt.suffix == ".py":
            files.append(rt)
            roots.append(rt.parent)
        elif rt.is_dir():
            roots.append(rt)
            for p in sorted(rt.rglob("*.py")):
                if any(part in STANDARD_IGNORES or part.startswith("result-") for part in p.parts):
                    continue
                if any(part.endswith(("_components", "_Components")) for part in p.parts[:-1]):
                    continue
                if "tests" in p.parts or p.name == "__init__.py" or p.name.endswith("_og.py"):
                    continue
                txt = p.read_text(encoding="utf-8", errors="replace")
                if "install_parent_proxy(" in txt:
                    continue
                if len(txt.splitlines()) > threshold:
                    files.append(p)
    if not files:
        return (roots[0] if roots else Path.cwd()), []

    workspace_root = Path(os.path.commonpath([str(r) for r in roots])) if len(roots) > 1 else roots[0]
    if workspace_root.is_file():
        workspace_root = workspace_root.parent

    scan = PolyglotEngine(workspace_root, use_cache=False).scan()
    dg = nx.DiGraph()
    by_stem = {f.stem: f for f in files}
    for f in files:
        dg.add_node(f)
    for rel, meta in scan.files.items():
        src_f = meta.file_path.resolve()
        if src_f not in by_stem.values():
            continue
        for imp in meta.inventory.internal_imports:
            dep_stem = imp.lstrip(".").split(".")[0]
            dep_f = by_stem.get(dep_stem)
            if dep_f and dep_f != src_f:
                dg.add_edge(dep_f, src_f)

    ordered: List[Path] = []
    for scc in nx.condensation(dg).nodes(data=True):
        pass  # condensation gives topological SCCs; fallback to reverse-postorder if cyclic
    try:
        ordered = list(nx.topological_sort(dg))
    except nx.NetworkXUnfeasible:
        ordered = sorted(set(files))
    return workspace_root, ordered


def _find_pyproject(start_dir: Path) -> Optional[Path]:
    for parent in [start_dir, *start_dir.parents]:
        cand = parent / "pyproject.toml"
        if cand.is_file():
            return cand
    return None


def _check_or_fix_pyproject(stems: List[str], start_dir: Path, auto_fix: bool) -> Optional[str]:
    pp = _find_pyproject(start_dir)
    if not pp:
        return None
    txt = pp.read_text(encoding="utf-8")
    missing = [s for s in stems if re.search(rf'["\']{re.escape(s)}["\']', txt) and f"{s}_components" not in txt]
    if not missing:
        return None
    additions = [f'"{s}_components*"' for s in missing]
    if auto_fix and "[tool.setuptools.packages.find]" in txt:
        new_txt = re.sub(
            r"(include\s*=\s*\[)([^\]]*)(\])",
            lambda m: f"{m.group(1)}{m.group(2).rstrip()}, {', '.join(additions)}{m.group(3)}",
            txt,
            count=1,
        )
        if new_txt != txt:
            _atomic_write(pp, new_txt)
            return f"Updated {pp} to include {', '.join(additions)}"
    return f"pyproject.toml packages.find should include: {', '.join(additions)}"


def _render_preview(
    plans_by_file: List[Tuple[Path, List[ComponentPlan], int]],
    console: Console,
    max_leaf_loc: int,
) -> None:
    table = Table(box=ROUNDED, title="🔮 NEX-SPLIT FUTURE ARCHITECTURE PREVIEW")
    table.add_column("Target File", style="bold cyan")
    table.add_column("Proposed Leaf Module", style="green")
    table.add_column("Est. LOC", style="yellow", justify="right")
    table.add_column("Symbols", style="magenta")
    table.add_column("Cross-Leaf Imports", style="dim")

    for src, plans, orig_loc in plans_by_file:
        analysis = analyze_module(src)
        uid_map = {u.uid: u for u in analysis.units}
        sym_owner = {s: p.module_name for p in plans for s in p.defined_symbols}
        for idx, p in enumerate(plans):
            est_loc = sum(len(uid_map[u].source.splitlines()) for u in p.unit_ids)
            sub_flag = " [depth-2+]" if max_leaf_loc > 0 and est_loc > max_leaf_loc else ""
            syms = ", ".join(sorted(p.defined_symbols)[:5])
            if len(p.defined_symbols) > 5:
                syms += f" (+{len(p.defined_symbols) - 5})"
            cross = ", ".join(sorted({sym_owner[r] for r in p.external_reads if r in sym_owner and sym_owner[r] != p.module_name})) or "—"
            src_lbl = f"{src.name} ({orig_loc}L -> <=15L)" if idx == 0 else ""
            table.add_row(src_lbl, f"{src.stem}_components/{p.module_name}.py{sub_flag}", str(est_loc), syms or "—", cross)
    console.print(table)


def _undo_wal(target: Path, console: Console) -> Dict[str, Any]:
    root = target.resolve() if target.is_dir() else target.resolve().parent
    wal_root = root / _WAL_DIR_NAME
    if not wal_root.is_dir():
        raise FileNotFoundError(f"No WAL rollback directory found at {wal_root}")
    runs = sorted([d for d in wal_root.iterdir() if d.is_dir() and (d / "manifest.json").is_file()])
    if not runs:
        raise FileNotFoundError(f"No rollback manifests found in {wal_root}")
    latest = runs[-1]
    manifest = json.loads((latest / "manifest.json").read_text(encoding="utf-8"))
    restored: List[str] = []
    for entry in reversed(manifest["entries"]):
        orig = Path(entry["original_path"])
        bak = Path(entry["backup_path"])
        comp_dir = Path(entry["component_dir"])
        pyi_file = orig.with_suffix(".pyi")
        if bak.is_file():
            _atomic_write(orig, bak.read_text(encoding="utf-8"))
            restored.append(str(orig))
        if comp_dir.is_dir():
            shutil.rmtree(comp_dir)
        if pyi_file.is_file():
            pyi_file.unlink()
    for pc in root.rglob("__pycache__"):
        shutil.rmtree(pc, ignore_errors=True)
    shutil.rmtree(latest)
    console.print(f"[bold green]✓ Rolled back {len(restored)} file(s) from {latest.name}[/bold green]")
    return {"status": "ROLLED_BACK", "restored": restored, "wal_run": latest.name}


def execute_split_cli(argv: List[str], emit_stdout: bool = True) -> Dict[str, Any]:
    parser = argparse.ArgumentParser(prog="nex-split", description="Autonomous RCTI v3.0 Python Monolith Splitter.")
    parser.add_argument("targets", nargs="*", type=Path, default=[Path(".")], help="Files or directories to split.")
    parser.add_argument("-o", "--out-dir", type=Path, default=None, help="Override output directory (single-file mode).")
    parser.add_argument("--plan", type=Path, default=None, help="Optional JSON mapping group -> [symbols].")
    parser.add_argument("--threshold", type=int, default=150, help="LOC threshold for directory batch splits (default: 150).")
    parser.add_argument("--max-leaf-loc", type=int, default=180, help="Recursive depth-10 sub-division ceiling.")
    parser.add_argument("--dedup", choices=["last", "strict"], default="last", help="Duplicate symbol policy.")
    parser.add_argument("--future", action="store_true", help="Preview breakdown and prompt [Y/N] before applying.")
    parser.add_argument("--dry-run", action="store_true", help="Preview breakdown without writing to disk.")
    parser.add_argument("--undo", action="store_true", help="Atomically roll back the last split via .nex_trace_wal.")
    parser.add_argument("--keep-og", action="store_true", help="Also write <stem>_og.py beside split file.")
    parser.add_argument("--fix-pyproject", action="store_true", help="Auto-update pyproject.toml packages.find.")
    parser.add_argument("--verify", action="store_true", help="Verify compile/import/ruff inside nex-box.")
    parser.add_argument("--typecheck", action="store_true", help="Include basedpyright check during --verify.")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit machine-readable JSON report.")
    args = parser.parse_args(argv)
    console = Console()

    if args.undo:
        return _undo_wal(args.targets[0], console)

    workspace_root, target_files = _discover_targets(args.targets, threshold=args.threshold)
    if not target_files:
        msg = {"status": "NO_TARGETS", "message": f"No Python files exceeding {args.threshold} LOC found."}
        if emit_stdout:
            console.print(f"[yellow]{msg['message']}[/yellow]")
        return msg

    custom_groups = json.loads(args.plan.read_text(encoding="utf-8")) if args.plan else None
    previews: List[Tuple[Path, List[ComponentPlan], int]] = []
    for src in target_files:
        analysis = analyze_module(src, dedup_policy=args.dedup)
        plans = build_partition_plan(analysis, custom_groups=custom_groups)
        orig_loc = len(src.read_text(encoding="utf-8").splitlines())
        previews.append((src, plans, orig_loc))

    if args.dry_run or args.future:
        if not args.as_json:
            _render_preview(previews, console, args.max_leaf_loc)
        if args.dry_run:
            return {
                "status": "DRY_RUN",
                "targets": [
                    {"file": str(s), "orig_loc": ol, "components": [p.module_name for p in pl]}
                    for s, pl, ol in previews
                ],
            }
        ans = input("\nProceed with split? [y/N]: ").strip().lower()
        if ans not in ("y", "yes"):
            console.print("[yellow]Aborted by user. Zero files modified.[/yellow]")
            return {"status": "ABORTED"}

    wal_run_dir = workspace_root / _WAL_DIR_NAME / str(int(time.time() * 1000))
    wal_run_dir.mkdir(parents=True, exist_ok=True)
    wal_entries: List[Dict[str, str]] = []
    results: List[Dict[str, Any]] = []

    for src, plans, _ in previews:
        out_dir = args.out_dir.resolve() if (args.out_dir and len(previews) == 1) else src.parent
        bak_path = wal_run_dir / f"{src.stem}_{abs(hash(str(src)))}.py.bak"
        shutil.copy2(src, bak_path)
        if args.keep_og and out_dir == src.parent:
            og_p = src.parent / f"{src.stem}_og.py"
            if not og_p.exists():
                shutil.copy2(src, og_p)

        comp_target = out_dir / f"{src.stem}_components"
        if comp_target.is_dir():
            shutil.rmtree(comp_target)

        analysis = analyze_module(src, dedup_policy=args.dedup)
        analysis.path = src
        emit_res = emit_rcti_package(analysis, plans, out_dir)
        sub_files = subdivide_oversized_leaves(emit_res.component_dir, max_leaf_loc=args.max_leaf_loc, max_depth=10) if args.max_leaf_loc > 0 else []
        wal_entries.append({"original_path": str(src), "backup_path": str(bak_path), "component_dir": str(emit_res.component_dir)})

        gate_info = verify_split_in_nex_box(out_dir, src.stem, run_typecheck=args.typecheck) if args.verify else {"status": "SKIPPED"}
        results.append({
            "file": str(src),
            "orchestrator_loc": emit_res.orchestrator_loc,
            "components": [p.module_name for p in plans],
            "subdivided_count": len(sub_files),
            "verification": gate_info,
        })

    _atomic_write(wal_run_dir / "manifest.json", json.dumps({"entries": wal_entries}, indent=2))
    init_info = sync_with_nex_init(workspace_root, Path(wal_entries[-1]["component_dir"]))
    pyproject_note = _check_or_fix_pyproject([s.stem for s, _, _ in previews], workspace_root, args.fix_pyproject)

    report = {
        "status": "SUCCESS",
        "wal_run": wal_run_dir.name,
        "split_count": len(results),
        "results": results,
        "nex_init": init_info,
        "pyproject_note": pyproject_note,
    }
    if emit_stdout:
        if args.as_json:
            print(json.dumps(report, indent=2))
        else:
            console.print(f"[bold green]✓ Split {len(results)} file(s). WAL rollback ID: {wal_run_dir.name}[/bold green]")
            if pyproject_note:
                console.print(f"[yellow][PACKAGING][/yellow] {pyproject_note}")
    return report


def split_cli_main(argv: Optional[List[str]] = None) -> int:
    res = execute_split_cli(os.sys.argv[1:] if argv is None else argv, emit_stdout=True)
    if res.get("status") == "SUCCESS":
        for r in res.get("results", []):
            if r.get("verification", {}).get("status") == "FAILED":
                return 1
    return 0
