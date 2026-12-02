"""
nex_trace_components/rcti_auditor.py - Deep RCTI v3.0, Cycle & Stub Parity Auditor.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Dict, List, Set

from .models import RepositoryScanResult


def _find_import_cycles(scan_result: RepositoryScanResult) -> List[List[str]]:
    stem_to_rels: Dict[str, List[str]] = {}
    for rel in scan_result.files:
        stem = Path(rel).stem
        stem_to_rels.setdefault(stem, []).append(rel)

    adj: Dict[str, Set[str]] = {rel: set() for rel in scan_result.files}
    for rel, meta in scan_result.files.items():
        for imp in meta.inventory.internal_imports:
            clean = imp.lstrip(".").split(".")[0]
            for tgt in stem_to_rels.get(clean, []):
                if tgt != rel:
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
                idx = path.index(nxt)
                cycles.append(path[idx:] + [nxt])
        path.pop()
        on_stack.remove(node)

    for rel in sorted(adj):
        if rel not in visited:
            dfs(rel)
    return cycles


def audit_rcti_boundaries(
    scan_result: RepositoryScanResult,
    max_orchestrator_loc: int = 150,
    max_leaf_loc: int = 180,
) -> List[str]:
    """Audits orchestrator <=150 LOC, leaf <=180 LOC, import cycles, & nex-init router/stub parity."""
    violations: List[str] = []
    checked_comp_dirs: Set[Path] = set()

    for rel, meta in sorted(scan_result.files.items()):
        p = meta.file_path
        has_comp_dir = (p.parent / f"{p.stem}_components").is_dir() or (p.parent / f"{p.stem}_Components").is_dir()
        raw_loc = len(p.read_text(encoding="utf-8", errors="replace").splitlines())

        if has_comp_dir and raw_loc > max_orchestrator_loc:
            violations.append(f"[ORCHESTRATOR] {rel}: {raw_loc} LOC > {max_orchestrator_loc} LOC ceiling.")

        if p.parent.name.endswith(("_components", "_Components")) and p.name != "__init__.py":
            checked_comp_dirs.add(p.parent)
            if not has_comp_dir and raw_loc > max_leaf_loc:
                violations.append(f"[LEAF] {rel}: {raw_loc} LOC > {max_leaf_loc} LOC ceiling (needs subdivision).")

    for cdir in sorted(checked_comp_dirs):
        init_py = cdir / "__init__.py"
        if not init_py.is_file():
            violations.append(f"[ROUTER] {cdir}: missing __init__.py dynamic router.")
        else:
            txt = init_py.read_text(encoding="utf-8", errors="replace")
            if "install_component_router" not in txt and "from ." in txt:
                violations.append(f"[STATIC_BARREL] {init_py}: hardcoded static barrel detected; use nex-init router.")
        if not (cdir / "__init__.pyi").is_file():
            violations.append(f"[STUB] {cdir}: missing __init__.pyi (run `nex-init sync .`).")

    for cyc in _find_import_cycles(scan_result):
        violations.append(f"[CYCLE] Circular internal import: {' -> '.join(cyc)}")

    nex_init_cli = shutil.which("nex-init")
    if nex_init_cli and scan_result.root_path.is_dir():
        proc = subprocess.run(
            [nex_init_cli, "sync", str(scan_result.root_path), "--check"],
            capture_output=True, text=True, timeout=10, check=False,
        )
        if proc.returncode != 0:
            msg = (proc.stderr or proc.stdout).strip().splitlines()[:2]
            violations.append(f"[NEX-INIT] {' | '.join(msg) or 'stub drift detected'}")

    return violations
