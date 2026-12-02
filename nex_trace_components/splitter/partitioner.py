"""partitioner.py - Domain-agnostic AST semantic clustering + NetworkX condensation DAG."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Set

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
    candidates: List[str] = []
    for uid in sorted(uids):
        u = uid_map[uid]
        if u.kind == "DEF" and u.names:
            candidates.append(u.names[0].lstrip("_").lower())
    if not candidates:
        return "config" if all(uid_map[u].kind in ("ASSIGN", "SIDE_EFFECT") for u in uids) else f"module_{fallback_idx}"
    stem = candidates[0].split("_")[0]
    return f"{stem}_ops" if len(stem) >= 3 else f"core_cluster_{fallback_idx}"


def build_partition_plan(
    analysis: ModuleAnalysis,
    custom_groups: Optional[Dict[str, List[str]]] = None,
) -> List[ComponentPlan]:
    custom_map: Dict[str, str] = {}
    if custom_groups:
        for grp, syms in custom_groups.items():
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
        if len(writers) > 1:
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
            chosen = max(sorted(votes.keys()), key=lambda k: votes[k])
            grouped_units.setdefault(chosen, []).extend(members)
        else:
            unassigned_sccs.append(scc_id)

    if unassigned_sccs:
        ug = nx.Graph()
        for sid in unassigned_sccs:
            ug.add_node(sid)
        for u_sid, v_sid in condensed.edges():
            if u_sid in ug and v_sid in ug and u_sid != v_sid:
                w = ug[u_sid][v_sid]["weight"] + 1.0 if ug.has_edge(u_sid, v_sid) else 1.0
                ug.add_edge(u_sid, v_sid, weight=w)
        communities = sorted(nx.community.greedy_modularity_communities(ug, weight="weight"), key=lambda c: min(c))
        small_bucket: List[int] = []
        cluster_idx = 1
        for comm in communities:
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
            small_loc = sum(len(uid_map[u].source.splitlines()) for u in small_bucket)
            if small_loc < 20 and "config" in grouped_units:
                grouped_units["config"].extend(small_bucket)
            else:
                grouped_units.setdefault("core_helpers", []).extend(small_bucket)

    sym_to_group: Dict[str, str] = {}
    for g, uids in grouped_units.items():
        for uid in uids:
            for w in uid_map[uid].writes:
                sym_to_group[w] = g

    g_dag = nx.DiGraph()
    for g in sorted(grouped_units.keys()):
        g_dag.add_node(g)
    for g, uids in grouped_units.items():
        for uid in uids:
            for r in uid_map[uid].reads:
                tgt_g = sym_to_group.get(r)
                if tgt_g and tgt_g != g:
                    g_dag.add_edge(g, tgt_g)

    g_condensed = nx.condensation(g_dag)
    merged_groups: Dict[str, List[int]] = {}
    for _, data in g_condensed.nodes(data=True):
        names = sorted(data["members"])
        primary = max(names, key=lambda n: len(grouped_units[n]))
        for n in names:
            merged_groups.setdefault(primary, []).extend(grouped_units[n])

    final_owner = {w: g for g, uids in merged_groups.items() for uid in uids for w in uid_map[uid].writes}
    out_dag = nx.DiGraph()
    for g in sorted(merged_groups.keys()):
        out_dag.add_node(g)
    for g, uids in merged_groups.items():
        for uid in uids:
            for r in uid_map[uid].reads:
                owner = final_owner.get(r)
                if owner and owner != g:
                    out_dag.add_edge(owner, g)

    plans: List[ComponentPlan] = []
    for g in nx.topological_sort(out_dag):
        uids = sorted(set(merged_groups[g]))
        defined = {w for uid in uids for w in uid_map[uid].writes}
        reads_all = {r for uid in uids for r in uid_map[uid].reads}
        plans.append(ComponentPlan(module_name=g, unit_ids=uids, defined_symbols=defined, external_reads=reads_all - defined))
    return plans
