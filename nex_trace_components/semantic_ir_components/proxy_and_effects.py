"""proxy_and_effects.py - Symbol-Level Call Graph & Transitive Fixed-Point Effect Closure."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Set, Tuple

from ..models import RepositoryScanResult, SchemaContract, SymbolContract
from .proxy_resolver import build_module_lookup, collect_proxy_exports, compute_pagerank, resolve_import_mod

_EFFECT_ORDER = ("L", "D", "F", "N", "X", "M")


@dataclass
class CompiledSystemGraph:
    file_ids: Dict[str, str]
    id_to_file: Dict[str, str]
    pagerank: Dict[str, float]
    file_adj: Dict[str, Set[str]]
    proxy_exports: Dict[str, Dict[str, str]]
    symbol_index: Dict[str, Tuple[str, SymbolContract]] = field(default_factory=dict)
    schemas_index: Dict[str, Tuple[str, SchemaContract]] = field(default_factory=dict)
    sym_callees: Dict[str, List[str]] = field(default_factory=dict)
    sym_callers: Dict[str, List[str]] = field(default_factory=dict)
    transitive_effects: Dict[str, str] = field(default_factory=dict)


def _unwrap_proxy(tgt_rel: str, name: str, proxy_exports: Dict[str, Dict[str, str]]) -> str:
    cur_rel, seen = tgt_rel, set()
    while cur_rel in proxy_exports and cur_rel not in seen:
        seen.add(cur_rel)
        nxt = proxy_exports[cur_rel].get(name)
        if not nxt or nxt == cur_rel:
            break
        cur_rel = nxt
    return cur_rel


def compile_system_graph(scan: RepositoryScanResult) -> CompiledSystemGraph:
    mod_map = build_module_lookup(scan)
    proxy_exports = collect_proxy_exports(scan)
    symbol_index: Dict[str, Tuple[str, SymbolContract]] = {}
    schemas_index: Dict[str, Tuple[str, SchemaContract]] = {}
    local_syms: Dict[str, Dict[str, str]] = {}

    for rel, fm in sorted(scan.files.items()):
        sem = fm.semantic
        if sem is None:
            continue
        ls_map: Dict[str, str] = {}
        for sc in sem.schemas:
            schemas_index[f"{rel}::{sc.name}"] = (rel, sc)
        for s in sem.symbols:
            qid = f"{rel}::{s.qualname}"
            symbol_index[qid] = (rel, s)
            ls_map[s.qualname] = qid
        local_syms[rel] = ls_map

    file_adj: Dict[str, Set[str]] = {rel: set() for rel in scan.files}
    sym_callees: Dict[str, List[str]] = {}
    sym_callers: Dict[str, List[str]] = {qid: [] for qid in symbol_index}

    for rel, fm in sorted(scan.files.items()):
        sem = fm.semantic
        if sem is None:
            continue
        for imp_mod, orig in sem.imports_map.values():
            tgt_rel = resolve_import_mod(rel, imp_mod, mod_map)
            if tgt_rel:
                resolved_rel = _unwrap_proxy(tgt_rel, orig, proxy_exports) if orig else tgt_rel
                tgt_sem = scan.files[resolved_rel].semantic if resolved_rel in scan.files else None
                is_pure_proxy = bool(tgt_sem and tgt_sem.is_proxy and not tgt_sem.symbols)
                if resolved_rel != rel and not is_pure_proxy:
                    file_adj[rel].add(resolved_rel)

        for s in sem.symbols:
            src_qid = f"{rel}::{s.qualname}"
            if s.kind in ("class", "schema"):
                init_qid = f"{rel}::{s.qualname}.__init__"
                if init_qid in symbol_index:
                    sym_callees[src_qid] = [init_qid]
                    sym_callers.setdefault(init_qid, []).append(src_qid)
                else:
                    sym_callees[src_qid] = []
                continue
            cls_prefix = s.qualname.split(".", 1)[0] if "." in s.qualname else ""
            resolved_calls: List[str] = []
            for raw_call in s.calls:
                target_qid = ""
                if raw_call.startswith(("self.", "cls.")) and cls_prefix:
                    cand = f"{rel}::{cls_prefix}.{raw_call.split('.', 1)[1]}"
                    if cand in symbol_index:
                        target_qid = cand
                elif "." not in raw_call:
                    if raw_call in local_syms.get(rel, {}):
                        target_qid = local_syms[rel][raw_call]
                    elif raw_call in sem.imports_map:
                        imp_mod, orig = sem.imports_map[raw_call]
                        t_rel = resolve_import_mod(rel, imp_mod, mod_map)
                        if t_rel:
                            leaf_rel = _unwrap_proxy(t_rel, orig or raw_call, proxy_exports)
                            cand = f"{leaf_rel}::{orig or raw_call}"
                            if cand in symbol_index:
                                target_qid = cand
                            if leaf_rel != rel:
                                file_adj[rel].add(leaf_rel)
                else:
                    head, tail = raw_call.split(".", 1)
                    if head in sem.imports_map:
                        imp_mod, _ = sem.imports_map[head]
                        t_rel = resolve_import_mod(rel, imp_mod, mod_map)
                        if t_rel:
                            sym_head = tail.split(".", 1)[0]
                            leaf_rel = _unwrap_proxy(t_rel, sym_head, proxy_exports)
                            for cand in (f"{leaf_rel}::{tail}", f"{leaf_rel}::{sym_head}"):
                                if cand in symbol_index:
                                    target_qid = cand
                                    break
                            if leaf_rel != rel:
                                file_adj[rel].add(leaf_rel)
                if target_qid and target_qid != src_qid and target_qid not in resolved_calls:
                    resolved_calls.append(target_qid)
                    sym_callers.setdefault(target_qid, []).append(src_qid)
            sym_callees[src_qid] = resolved_calls

    eff_bits: Dict[str, Set[str]] = {
        qid: {b for b in s.direct_effects.split("+") if b != "P"}
        for qid, (_, s) in symbol_index.items()
    }
    for _ in range(min(32, len(symbol_index) + 1)):
        changed = False
        for qid, callees in sym_callees.items():
            cur = eff_bits[qid]
            for cal in callees:
                nxt_bits = eff_bits.get(cal, set())
                if not nxt_bits.issubset(cur):
                    cur.update(nxt_bits)
                    changed = True
        if not changed:
            break

    transitive_effects = {
        qid: "+".join(b for b in _EFFECT_ORDER if b in bits) or "P"
        for qid, bits in eff_bits.items()
    }
    pr = compute_pagerank(sorted(scan.files), file_adj)
    ranked_files = sorted(scan.files, key=lambda r: (-pr.get(r, 0.0), r))
    file_ids = {rel: f"F{idx:02d}" for idx, rel in enumerate(ranked_files, start=1)}
    id_to_file = {fid: rel for rel, fid in file_ids.items()}
    return CompiledSystemGraph(
        file_ids=file_ids, id_to_file=id_to_file, pagerank=pr, file_adj=file_adj,
        proxy_exports=proxy_exports, symbol_index=symbol_index, schemas_index=schemas_index,
        sym_callees=sym_callees, sym_callers=sym_callers, transitive_effects=transitive_effects,
    )