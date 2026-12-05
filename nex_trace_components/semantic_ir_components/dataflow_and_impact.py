"""
nex_trace_components/semantic_ir_components/dataflow_and_impact.py - Dataflow, Invariant & Diff Impact Queries.
"""
from __future__ import annotations

import subprocess
from collections import deque
from typing import Any, Dict, List, Optional, Set

from ..models import RepositoryScanResult
from .proxy_and_effects import CompiledSystemGraph, compile_system_graph


def trace_dataflow(
    scan: RepositoryScanResult,
    graph: Optional[CompiledSystemGraph],
    target: str,
) -> Dict[str, Any]:
    g = graph or compile_system_graph(scan)
    readers: List[Dict[str, Any]] = []
    writers: List[Dict[str, Any]] = []
    lock_holders: List[Dict[str, Any]] = []
    schema_refs: List[str] = []

    for sqid, (_, sc) in sorted(g.schemas_index.items()):
        if target == sc.name or any(target in (f.name + ":" + f.type_str) for f in sc.fields):
            schema_refs.append(sqid)

    for qid, (rel, sym) in sorted(g.symbol_index.items()):
        hit_r = any(target == r or target in r for r in sym.reads)
        hit_w = any(target == w or target in w for w in sym.writes)
        hit_c = any(target in c for c in sym.calls)
        hit_sig = target in (sym.signature + " " + sym.return_type)
        hit_lock = any(target in lk for lk in sym.locks)
        if hit_r or hit_sig or hit_c:
            readers.append({"qualname": qid, "lines": [sym.line_start, sym.line_end], "effects": g.transitive_effects.get(qid, "P")})
        if hit_w:
            writers.append({"qualname": qid, "lines": [sym.line_start, sym.line_end], "writes": sym.writes, "effects": g.transitive_effects.get(qid, "P")})
        if hit_lock or (sym.locks and (hit_r or hit_w or hit_c)):
            lock_holders.append({"qualname": qid, "locks": sym.locks, "lines": [sym.line_start, sym.line_end]})

    return {
        "target": target,
        "schemas": schema_refs,
        "writers": writers,
        "readers_and_callers": readers,
        "lock_holders": lock_holders,
    }


def find_invariants(
    scan: RepositoryScanResult,
    graph: Optional[CompiledSystemGraph],
    scope: Optional[str] = None,
) -> Dict[str, Any]:
    g = graph or compile_system_graph(scan)
    guards_out: List[Dict[str, Any]] = []
    schemas_out: List[Dict[str, Any]] = []
    locks_out: List[Dict[str, Any]] = []

    for sqid, (rel, sc) in sorted(g.schemas_index.items()):
        if scope and scope not in rel and scope not in sc.name:
            continue
        constrained = [f"{f.name}:{f.type_str}[{f.constraints}]" for f in sc.fields if f.constraints]
        if sc.extra_policy or constrained:
            schemas_out.append({"schema": sqid, "extra": sc.extra_policy, "constrained_fields": constrained})

    for qid, (rel, sym) in sorted(g.symbol_index.items()):
        if scope and scope not in rel and scope not in sym.qualname:
            continue
        if sym.guards or sym.raises:
            guards_out.append({"qualname": qid, "lines": [sym.line_start, sym.line_end], "guards": sym.guards, "raises": sym.raises})
        if len(sym.locks) >= 2 or "L" in sym.direct_effects:
            locks_out.append({"qualname": qid, "locks": sym.locks, "lines": [sym.line_start, sym.line_end]})

    return {"scope": scope or "*", "schema_constraints": schemas_out, "runtime_guards": guards_out, "lock_orders": locks_out}


def diff_impact(
    scan: RepositoryScanResult,
    graph: Optional[CompiledSystemGraph],
    changed: Optional[List[str]] = None,
    git_ref: Optional[str] = None,
) -> Dict[str, Any]:
    g = graph or compile_system_graph(scan)
    changed_files: List[str] = list(changed or [])
    if git_ref and scan.root_path.is_dir():
        proc = subprocess.run(
            ["git", "diff", "--name-only", git_ref],
            cwd=str(scan.root_path), capture_output=True, text=True, timeout=10, check=False,
        )
        if proc.returncode == 0:
            changed_files.extend([ln.strip() for ln in proc.stdout.splitlines() if ln.strip()])

    seed_qids: Set[str] = set()
    for item in changed_files:
        if item in g.symbol_index:
            seed_qids.add(item)
        else:
            for qid, (rel, _) in g.symbol_index.items():
                if rel == item or rel.endswith(item):
                    seed_qids.add(qid)

    impacted: Set[str] = set(seed_qids)
    q: deque[str] = deque(seed_qids)
    while q:
        cur = q.popleft()
        for caller in g.sym_callers.get(cur, []):
            if caller not in impacted:
                impacted.add(caller)
                q.append(caller)

    impacted_files = sorted({g.symbol_index[qid][0] for qid in impacted if qid in g.symbol_index})
    test_files = [r for r in impacted_files if scan.files[r].semantic and scan.files[r].semantic.role == "TEST"]
    test_symbols = [qid for qid in sorted(impacted) if qid.split("::", 1)[0] in test_files]

    return {
        "changed_inputs": changed_files,
        "seed_symbols": sorted(seed_qids),
        "impacted_symbols": sorted(impacted),
        "impacted_files": impacted_files,
        "minimal_test_files": test_files,
        "minimal_test_symbols": test_symbols,
    }
