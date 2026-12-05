"""slicer_and_queries.py - Programmatic L1/L2/L3 Inspection, Causal Cone Slicing & Proxy Resolution."""
from __future__ import annotations

from collections import deque
from typing import Any, Dict, List, Optional, Set, Tuple

from ..models import RepositoryScanResult
from .compact_ir_emitter import _format_schema_line, _format_symbol_lines, format_file_ir_block
from .proxy_and_effects import CompiledSystemGraph, compile_system_graph


def _match_symbol_qids(graph: CompiledSystemGraph, query: str) -> List[str]:
    if query in graph.symbol_index:
        return [query]
    exact = [q for q in sorted(graph.symbol_index) if q.endswith(f"::{query}") or q.endswith(f".{query}")]
    return exact or [q for q in sorted(graph.symbol_index) if query.lower() in q.lower()]


def _match_file_rel(scan: RepositoryScanResult, target: str) -> Optional[str]:
    if target in scan.files:
        return target
    cands = [r for r in sorted(scan.files) if r.endswith(target) or target in r]
    return cands[0] if cands else None


def inspect_unit(
    scan: RepositoryScanResult,
    graph: Optional[CompiledSystemGraph],
    target: str,
    tier: str = "L2",
    line_start: Optional[int] = None,
    line_end: Optional[int] = None,
    as_json: bool = False,
) -> Any:
    g = graph or compile_system_graph(scan)
    qids = _match_symbol_qids(g, target) if ("::" in target or target not in scan.files) else []
    if qids and ("::" in target or not _match_file_rel(scan, target)):
        qid = qids[0]
        rel, sym = g.symbol_index[qid]
        if tier == "L3":
            ls, le = max(1, line_start or sym.line_start or 1), line_end or sym.line_end or 1
            src = scan.files[rel].file_path.read_text(encoding="utf-8", errors="replace").splitlines()
            body = "\n".join(f"{i}: {src[i - 1]}" for i in range(ls, min(len(src), le) + 1))
            return {"qualname": qid, "lines": [ls, le], "source": body} if as_json else f"#L3 {qid} [L{ls}-{le}]\n{body}"
        if as_json:
            return {
                "qualname": qid, "signature": sym.signature, "lines": [sym.line_start, sym.line_end],
                "direct_effects": sym.direct_effects, "transitive_effects": g.transitive_effects.get(qid, sym.direct_effects),
                "calls": g.sym_callees.get(qid, []), "callers": g.sym_callers.get(qid, []),
                "guards": sym.guards, "reads": sym.reads, "writes": sym.writes, "raises": sym.raises, "flow_ops": sym.flow_ops,
            }
        lines = _format_symbol_lines(rel, sym, g, tier=("L1" if tier == "L1" else "L2"))
        callers = g.sym_callers.get(qid, [])
        if callers:
            lines.append(f"    <- callers: {', '.join(callers[:10])}")
        return f"#{g.file_ids.get(rel, 'F??')} {rel}\n" + "\n".join(lines)

    rel = _match_file_rel(scan, target)
    if rel is None:
        raise KeyError(f"Target not found in scan: {target}")
    fm = scan.files[rel]
    if tier == "L3":
        src = fm.file_path.read_text(encoding="utf-8", errors="replace").splitlines()
        ls, le = max(1, line_start or 1), min(len(src), line_end or len(src))
        body = "\n".join(f"{i}: {src[i - 1]}" for i in range(ls, le + 1))
        return {"file": rel, "lines": [ls, le], "source": body} if as_json else f"#L3 {rel} [L{ls}-{le}]\n{body}"
    return scan.to_dict(include_semantic=True)["files"][rel] if as_json else format_file_ir_block(rel, fm, g, tier=("L1" if tier == "L1" else "L2")).rstrip()


def slice_cone(
    scan: RepositoryScanResult,
    graph: Optional[CompiledSystemGraph],
    symbol: str,
    direction: str = "both",
    max_depth: int = 3,
    tier: str = "L1",
    as_json: bool = False,
) -> Any:
    g = graph or compile_system_graph(scan)
    seeds = _match_symbol_qids(g, symbol)
    if not seeds:
        raise KeyError(f"Symbol not found: {symbol}")

    visited: Dict[str, int] = {}
    q: deque[Tuple[str, int]] = deque((s, 0) for s in seeds)
    while q:
        cur, depth = q.popleft()
        if cur in visited and visited[cur] <= depth:
            continue
        visited[cur] = depth
        if depth >= max_depth:
            continue
        nbrs: List[str] = []
        if direction in ("forward", "both"):
            nbrs.extend(g.sym_callees.get(cur, []))
        if direction in ("backward", "both"):
            nbrs.extend(g.sym_callers.get(cur, []))
        for nxt in nbrs:
            if nxt in g.symbol_index and (nxt not in visited or visited[nxt] > depth + 1):
                q.append((nxt, depth + 1))

    ordered = sorted(visited, key=lambda k: (visited[k], k))
    schemas_hit: Set[str] = {
        sqid for qid in ordered for sqid, (_, sc) in g.schemas_index.items()
        if sc.name in (g.symbol_index[qid][1].signature + " " + g.symbol_index[qid][1].return_type)
    }
    if as_json:
        return {
            "seeds": seeds, "direction": direction, "max_depth": max_depth, "schemas": sorted(schemas_hit),
            "symbols": [{"qualname": qid, "depth": visited[qid], "signature": g.symbol_index[qid][1].signature,
                         "effects": g.transitive_effects.get(qid, "P"), "calls": [c for c in g.sym_callees.get(qid, []) if c in visited]}
                        for qid in ordered],
        }

    lines = [f"#SLICE_CONE seed={','.join(seeds)} dir={direction} depth={max_depth} nodes={len(ordered)}"]
    for sq in sorted(schemas_hit):
        rel_s, sc = g.schemas_index[sq]
        lines.extend([f"\n#{g.file_ids.get(rel_s, 'F??')} {rel_s}", _format_schema_line(sc)])
    for qid in ordered:
        rel, sym = g.symbol_index[qid]
        lines.append(f"\n[d={visited[qid]}] #{g.file_ids.get(rel, 'F??')} {rel}")
        lines.extend(_format_symbol_lines(rel, sym, g, tier=("L2" if tier == "L2" else "L1")))
    return "\n".join(lines)


def resolve_symbol(
    scan: RepositoryScanResult,
    graph: Optional[CompiledSystemGraph],
    query: str,
    caller_file: Optional[str] = None,
) -> Dict[str, Any]:
    g = graph or compile_system_graph(scan)
    matches: List[Dict[str, Any]] = []
    if caller_file and caller_file in scan.files:
        sem = scan.files[caller_file].semantic
        if sem and query in sem.imports_map:
            mod, orig = sem.imports_map[query]
            for px_rel, px_map in g.proxy_exports.items():
                if (orig or query) in px_map and mod.lstrip(".").split(".")[0] in px_rel:
                    qid = f"{px_map[orig or query]}::{orig or query}"
                    if qid in g.symbol_index:
                        _, sym = g.symbol_index[qid]
                        matches.append({"qualname": qid, "via_proxy": px_rel, "lines": [sym.line_start, sym.line_end],
                                        "signature": sym.signature, "effects": g.transitive_effects.get(qid, "P")})
    for qid in _match_symbol_qids(g, query):
        if any(m["qualname"] == qid for m in matches):
            continue
        _, sym = g.symbol_index[qid]
        matches.append({"qualname": qid, "via_proxy": None, "lines": [sym.line_start, sym.line_end],
                        "signature": sym.signature, "effects": g.transitive_effects.get(qid, "P")})
    return {"query": query, "count": len(matches), "matches": matches[:20]}
