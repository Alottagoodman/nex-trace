"""nex_trace_components/rcti_auditor.py - Deep RCTI v3.0, Path-Aware Cycle & Unified Stub Parity Auditor."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Dict, List, Sequence, Set

from .ignore_rules import TraceIgnorePolicy
from .models import RepositoryScanResult
from .polyglot_engine import STANDARD_IGNORES


def _resolve_internal_import(
    src_rel: str,
    imp: str,
    file_set: Set[str],
    stem_to_rels: Dict[str, List[str]],
) -> List[str]:
    src_p = Path(src_rel)
    if imp.startswith("."):
        dots = len(imp) - len(imp.lstrip("."))
        mod = imp.lstrip(".")
        base = src_p.parent
        for _ in range(dots - 1):
            base = base.parent
        parts = [p for p in mod.split(".") if p]
        target_base = base.joinpath(*parts) if parts else base
        cands = [target_base.with_suffix(".py").as_posix(), (target_base / "__init__.py").as_posix()]
        return [c for c in cands if c in file_set and c != src_rel]

    parts = [p for p in imp.split(".") if p]
    if parts:
        mod_rel = Path(*parts)
        exact = [mod_rel.with_suffix(".py").as_posix(), (mod_rel / "__init__.py").as_posix()]
        hits = [c for c in exact if c in file_set and c != src_rel]
        if hits:
            return hits
        suffix_py = "/" + mod_rel.with_suffix(".py").as_posix()
        suffix_init = "/" + (mod_rel / "__init__.py").as_posix()
        hits = [f for f in file_set if f != src_rel and (f.endswith(suffix_py) or f.endswith(suffix_init))]
        if hits:
            return hits
    if len(parts) == 1:
        cands = [t for t in stem_to_rels.get(parts[0], []) if t != src_rel]
        if len(cands) == 1:
            return cands
    return []


def _find_import_cycles(scan_result: RepositoryScanResult) -> List[List[str]]:
    file_set = set(scan_result.files.keys())
    stem_to_rels: Dict[str, List[str]] = {}
    for rel in scan_result.files:
        stem_to_rels.setdefault(Path(rel).stem, []).append(rel)
    adj: Dict[str, Set[str]] = {rel: set() for rel in scan_result.files}
    for rel, meta in scan_result.files.items():
        for imp in meta.inventory.internal_imports:
            for tgt in _resolve_internal_import(rel, imp, file_set, stem_to_rels):
                adj[rel].add(tgt)
    visited: Set[str] = set()
    on_stack: Set[str] = set()
    path: List[str] = []
    cycles: List[List[str]] = []

    def dfs(node: str) -> None:
        visited.add(node)
        on_stack.add(node)
        path.append(node)
        for nxt in sorted(adj.get(node, ())):
            if nxt not in visited:
                dfs(nxt)
            elif nxt in on_stack:
                cycles.append(path[path.index(nxt) :] + [nxt])
        path.pop()
        on_stack.remove(node)

    for rel in sorted(adj):
        if rel not in visited:
            dfs(rel)
    return cycles


def _is_component_dir(d: Path) -> bool:
    if not d.is_dir() or not d.name.endswith("_components"):
        return False
    init_py = d / "__init__.py"
    if init_py.is_file():
        txt = init_py.read_text(encoding="utf-8", errors="replace")
        if "install_tier1_router" in txt:
            return False
        if "install_component_router" in txt:
            return True
    if (d.parent / f"{d.name[:-len('_components')]}.py").is_file():
        return True
    return not any(c.is_dir() and c.name.endswith("_components") for c in d.iterdir())


def _discover_component_dirs(root_path: Path, extra_excludes: Sequence[str], include_nested: bool) -> Set[Path]:
    found: Set[Path] = set()
    if not root_path.is_dir():
        return found
    policy = TraceIgnorePolicy(root_path, extra_ignores=extra_excludes, include_nested=include_nested, base_ignores=STANDARD_IGNORES)
    if _is_component_dir(root_path):
        found.add(root_path.resolve())
    for root, dirs, _ in os.walk(root_path, followlinks=False):
        root_p = Path(root)
        kept: List[str] = []
        for d in sorted(dirs):
            cand = root_p / d
            if policy.is_excluded(cand, is_dir=True):
                continue
            kept.append(d)
            if _is_component_dir(cand):
                found.add(cand.resolve())
        dirs[:] = kept
    return found


def audit_rcti_boundaries(
    scan_result: RepositoryScanResult,
    max_orchestrator_loc: int = 150,
    max_leaf_loc: int = 180,
    extra_excludes: Sequence[str] = (),
    include_nested: bool = False,
) -> List[str]:
    violations: List[str] = []
    checked_comp_dirs = _discover_component_dirs(scan_result.root_path, extra_excludes, include_nested)

    for rel, meta in sorted(scan_result.files.items()):
        p = meta.file_path
        has_comp_dir = (p.parent / f"{p.stem}_components").is_dir() or (p.parent / f"{p.stem}_Components").is_dir()
        raw_loc = len(p.read_text(encoding="utf-8", errors="replace").splitlines())
        if has_comp_dir and raw_loc > max_orchestrator_loc:
            violations.append(f"[ORCHESTRATOR] {rel}: {raw_loc} LOC > {max_orchestrator_loc} LOC ceiling.")
        if p.parent.name.endswith(("_components", "_Components")) and p.name != "__init__.py":
            if _is_component_dir(p.parent):
                checked_comp_dirs.add(p.parent.resolve())
                if not has_comp_dir and raw_loc > max_leaf_loc:
                    violations.append(f"[LEAF] {rel}: {raw_loc} LOC > {max_leaf_loc} LOC ceiling (needs subdivision).")

    for cdir in sorted(checked_comp_dirs):
        if cdir.name.endswith("_Components"):
            continue
        init_py = cdir / "__init__.py"
        if not init_py.is_file():
            violations.append(f"[ROUTER] {cdir}: missing __init__.py dynamic router.")
        elif "install_component_router" not in init_py.read_text(encoding="utf-8", errors="replace") and "from ." in init_py.read_text(encoding="utf-8", errors="replace"):
            violations.append(f"[STATIC_BARREL] {init_py}: hardcoded static barrel detected; use nex-init router.")
        if not (cdir / "__init__.pyi").is_file():
            violations.append(f"[STUB] {cdir}: missing __init__.pyi (run `nex-init sync .`).")
        parent_stem = cdir.name[:-len("_components")]
        if (cdir.parent / f"{parent_stem}.py").is_file() and not (cdir.parent / f"{parent_stem}.pyi").is_file():
            violations.append(f"[STUB] {cdir.parent / (parent_stem + '.pyi')}: missing merged parent .pyi stub (run `nex-init sync .`).")

    for cyc in _find_import_cycles(scan_result):
        violations.append(f"[CYCLE] Circular internal import: {' -> '.join(cyc)}")

    if scan_result.root_path.is_dir():
        try:
            from nex_init.core_components.stub_emitter import sync_workspace
            drift_count, _ = sync_workspace(scan_result.root_path, check_only=True, extra_excludes=extra_excludes, include_nested=include_nested)
            if drift_count > 0:
                violations.append(f"[NEX-INIT] {drift_count} router/stub file(s) out of sync (run `nex-init sync .`).")
        except Exception:
            cli = shutil.which("nex-init")
            if cli:
                cmd = [cli, "sync", str(scan_result.root_path), "--check"]
                if include_nested:
                    cmd.append("--include-nested")
                if extra_excludes:
                    cmd.extend(["--exclude", *extra_excludes])
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=10, check=False)
                if proc.returncode != 0:
                    msg = (proc.stderr or proc.stdout).strip().splitlines()[:2]
                    violations.append(f"[NEX-INIT] {' | '.join(msg) or 'stub drift detected'}")

    return violations
