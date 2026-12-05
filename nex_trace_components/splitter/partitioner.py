"""partitioner.py - Domain-agnostic AST semantic clustering, cycle-free bisection, & topological DAG sort."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple

import networkx as nx

from .analyzer import ModuleAnalysis, SourceUnit


@dataclass
class ComponentPlan:
    module_name: str
    unit_ids: List[int]
    defined_symbols: Set[str]
    external_reads: Set[str]


def _classify_structural_pillar(unit: SourceUnit, custom_map: Dict[str, str]) -> Optional[str]:
    for n in unit.names:
        if n in custom_map:
            return custom_map[n]
    joined = " ".join(unit.names).lower()
    if unit.kind == "CAPABILITY":
        return "capabilities"
    if "EXCEPTION" in unit.traits:
        return "exceptions"
    if "SCHEMA" in unit.traits or "model_rebuild" in unit.source:
        return "schemas"
    if "ROUTE" in unit.traits:
        return "routes"
    if "CLI" in unit.traits or joined in ("main", "cli", "build_parser"):
        return "cli"
    if unit.kind == "ASSIGN" and unit.names and all(n.isupper() for n in unit.names):
        return "config"
    return None


def _name_cluster(uids: List[int], uid_map: Dict[int, SourceUnit], fallback_idx: int) -> str:
    candidates = [uid_map[u].names[0].lstrip("_").lower() for u in sorted(uids) if uid_map[u].kind == "DEF" and uid_map[u].names]
    if not candidates:
        return "config" if all(uid_map[u].kind in ("ASSIGN", "SIDE_EFFECT") for u in uids) else f"module_{fallback_idx}"
    stem = candidates[0].split("_")[0]
    return f"{stem}_ops" if len(stem) >= 3 else f"core_cluster_{fallback_idx}"


def _bisect_cluster_acyclic(
    group_name: str, uids: List[int], dg: nx.DiGraph, uid_map: Dict[int, SourceUnit], max_leaf_loc: int, taken_names: Set[str],
) -> Dict[str, List[int]]:
    if max_leaf_loc <= 0 or len(uids) < 2:
        return {group_name: uids}
    total_loc = sum(len(uid_map[u].source.splitlines()) for u in uids)
    if total_loc <= max_leaf_loc:
        return {group_name: uids}

    sub_cond = nx.condensation(dg.subgraph(uids))
    scc_order = list(reversed(list(nx.topological_sort(sub_cond))))
    if len(scc_order) < 2:
        return {group_name: uids}

    scc_lists = [sorted(sub_cond.nodes[sid]["members"]) for sid in scc_order]
    scc_locs = [sum(len(uid_map[u].source.splitlines()) for u in mems) for mems in scc_lists]
    if len([loc for loc in scc_locs if loc >= 12]) < 2 and total_loc - max(scc_locs) < 15:
        return {group_name: uids}

    budget = max(20, max_leaf_loc - 15) if max_leaf_loc > 40 else max_leaf_loc
    buckets: List[List[int]] = []
    cur: List[int] = []
    cur_loc = 0
    for mems, sloc in zip(scc_lists, scc_locs):
        if cur and cur_loc + sloc > budget:
            buckets.append(cur)
            cur, cur_loc = list(mems), sloc
        else:
            cur.extend(mems)
            cur_loc += sloc
    if cur:
        buckets.append(cur)
    if len(buckets) < 2:
        return {group_name: uids}

    primary_idx = max(range(len(buckets)), key=lambda i: sum(len(uid_map[u].source.splitlines()) for u in buckets[i]))
    out: Dict[str, List[int]] = {}
    seq = 2
    for idx, b_uids in enumerate(buckets):
        if idx == primary_idx:
            bname = group_name
        else:
            bname = f"{group_name}_{seq}"
            while bname in taken_names or bname in out:
                seq += 1
                bname = f"{group_name}_{seq}"
            seq += 1
        taken_names.add(bname)
        out[bname] = sorted(b_uids)
    return out


def find_atomic_oversized(plans: List[ComponentPlan], analysis: ModuleAnalysis, max_leaf_loc: int) -> List[Tuple[str, str, int]]:
    if max_leaf_loc <= 0:
        return []
    uid_map = {u.uid: u for u in analysis.units}
    hits: List[Tuple[str, str, int]] = []
    for p in plans:
        for uid in p.unit_ids:
            loc = len(uid_map[uid].source.splitlines())
            if loc > max_leaf_loc:
                hits.append((p.module_name, uid_map[uid].names[0] if uid_map[uid].names else f"unit_{uid}", loc))
    return hits


def build_partition_plan(
    analysis: ModuleAnalysis, custom_groups: Optional[Dict[str, List[str]]] = None, max_leaf_loc: int = 180,
) -> List[ComponentPlan]:
    custom_map: Dict[str, str] = {}
    explicit_groups: Set[str] = set()
    if custom_groups:
        for grp, syms in custom_groups.items():
            explicit_groups.add(grp)
            for sym in syms:
                custom_map[sym] = grp

    uid_map: Dict[int, SourceUnit] = {u.uid: u for u in analysis.units}
    dg = nx.DiGraph()
    for u in analysis.units:
        dg.add_node(u.uid)

    sym_writers: Dict[str, List[int]] = {}
    for u in analysis.units:
        for w in u.writes:
            sym_writers.setdefault(w, []).append(u.uid)
        for r in u.reads:
            owner = analysis.symbol_to_uid.get(r)
            if owner is not None and owner != u.uid:
                dg.add_edge(u.uid, owner)
    for writers in sym_writers.values():
        for i in range(len(writers)):
            for j in range(i + 1, len(writers)):
                dg.add_edge(writers[i], writers[j])
                dg.add_edge(writers[j], writers[i])
    for u in analysis.units:
        if u.kind == "SIDE_EFFECT":
            for r in sorted(u.reads):
                owner = analysis.symbol_to_uid.get(r)
                if owner is not None and owner != u.uid:
                    dg.add_edge(u.uid, owner)
                    dg.add_edge(owner, u.uid)
                    break

    condensed = nx.condensation(dg)
    grouped_units: Dict[str, List[int]] = {}
    unassigned_sccs: List[int] = []
    scc_members: Dict[int, List[int]] = {}
    for scc_id, data in condensed.nodes(data=True):
        members = sorted(data["members"])
        scc_members[scc_id] = members
        votes: Dict[str, int] = {}
        for uid in members:
            pillar = _classify_structural_pillar(uid_map[uid], custom_map)
            if pillar is not None:
                votes[pillar] = votes.get(pillar, 0) + (2 if uid_map[uid].kind in ("DEF", "SCHEMA") else 1)
        if votes:
            grouped_units.setdefault(max(sorted(votes), key=lambda k: votes[k]), []).extend(members)
        else:
            unassigned_sccs.append(scc_id)

    if unassigned_sccs:
        ug = nx.Graph()
        for sid in unassigned_sccs:
            ug.add_node(sid)
        for u_sid, v_sid in condensed.edges():
            if u_sid in ug and v_sid in ug and u_sid != v_sid:
                ug.add_edge(u_sid, v_sid, weight=(ug[u_sid][v_sid]["weight"] + 1.0 if ug.has_edge(u_sid, v_sid) else 1.0))
        small_bucket: List[int] = []
        cluster_idx = 1
        for comm in sorted(nx.community.greedy_modularity_communities(ug, weight="weight"), key=lambda c: min(c)):
            uids = sorted(u for sid in comm for u in scc_members[sid])
            if len(uids) == 1 and len(uid_map[uids[0]].source.splitlines()) < 15:
                small_bucket.extend(uids)
                continue
            cname = _name_cluster(uids, uid_map, cluster_idx)
            while cname in grouped_units:
                cluster_idx += 1
                cname = f"{cname}_{cluster_idx}"
            grouped_units[cname] = uids
            cluster_idx += 1
        if small_bucket:
            if sum(len(uid_map[u].source.splitlines()) for u in small_bucket) < 20 and "config" in grouped_units:
                grouped_units["config"].extend(small_bucket)
            else:
                grouped_units.setdefault("core_helpers", []).extend(small_bucket)

    sym_to_group = {w: g for g, uids in grouped_units.items() for uid in uids for w in uid_map[uid].writes}
    g_dag = nx.DiGraph()
    for g in sorted(grouped_units):
        g_dag.add_node(g)
    for g, uids in grouped_units.items():
        for uid in uids:
            for r in uid_map[uid].reads:
                tgt_g = sym_to_group.get(r)
                if tgt_g and tgt_g != g:
                    g_dag.add_edge(g, tgt_g)

    merged: Dict[str, List[int]] = {}
    for _, data in nx.condensation(g_dag).nodes(data=True):
        names = sorted(data["members"])
        primary = max(names, key=lambda n: len(grouped_units[n]))
        for n in names:
            merged.setdefault(primary, []).extend(grouped_units[n])

    taken = set(merged.keys())
    bisected: Dict[str, List[int]] = {}
    for g, uids in merged.items():
        if g in explicit_groups:
            bisected[g] = sorted(set(uids))
        else:
            bisected.update(_bisect_cluster_acyclic(g, sorted(set(uids)), dg, uid_map, max_leaf_loc, taken))

    final_owner = {w: g for g, uids in bisected.items() for uid in uids for w in uid_map[uid].writes}
    out_dag = nx.DiGraph()
    for g in sorted(bisected):
        out_dag.add_node(g)
    for g, uids in bisected.items():
        for uid in uids:
            for r in uid_map[uid].reads:
                owner = final_owner.get(r)
                if owner and owner != g:
                    out_dag.add_edge(owner, g)

    return [
        ComponentPlan(
            module_name=g,
            unit_ids=(uids := sorted(set(bisected[g]))),
            defined_symbols=(defined := {w for u in uids for w in uid_map[u].writes}),
            external_reads={r for u in uids for r in uid_map[u].reads} - defined,
        )
        for g in nx.topological_sort(out_dag)
    ]
