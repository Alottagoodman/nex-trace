"""unit_split_ops.py - Acyclic multi-unit leaf partitioning for subdivider."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Set, Tuple

import networkx as nx

from ..analyzer import analyze_module
from ..emitter import _atomic_write, _render_nex_init_router
from ..partitioner import _bisect_cluster_acyclic, build_partition_plan
from .common_ops import _build_leaf_text, _bump_imports


def _split_multi_unit_leaf(leaf_path: Path, max_leaf_loc: int) -> List[Path]:
    analysis = analyze_module(leaf_path)
    if len(analysis.units) < 2:
        return []
    total_loc = len(leaf_path.read_text(encoding="utf-8").splitlines())
    if total_loc <= max_leaf_loc:
        return []
    if max(len(u.source.splitlines()) for u in analysis.units) > 0.65 * total_loc:
        return []

    plans = build_partition_plan(analysis, max_leaf_loc=max_leaf_loc)
    uid_map = {u.uid: u for u in analysis.units}
    buckets: List[Tuple[str, List[int]]] = []
    if len(plans) >= 2:
        for p in plans:
            buckets.append((p.module_name, list(p.unit_ids)))
    else:
        dg = nx.DiGraph()
        for u in analysis.units:
            dg.add_node(u.uid)
        for u in analysis.units:
            for r in u.reads:
                ow = analysis.symbol_to_uid.get(r)
                if ow is not None and ow != u.uid:
                    dg.add_edge(u.uid, ow)
        taken: Set[str] = set()
        for bname, buids in _bisect_cluster_acyclic("part", [u.uid for u in analysis.units], dg, uid_map, max_leaf_loc, taken).items():
            buckets.append((bname, buids))
    if len(buckets) < 2:
        return []

    sub_dir_name = f"{leaf_path.stem}_components"
    sub_dir = leaf_path.parent / sub_dir_name
    written: List[Path] = []
    init_p = sub_dir / "__init__.py"
    _atomic_write(init_p, _render_nex_init_router())
    written.append(init_p)

    sym_owner: Dict[str, str] = {}
    private_by_bucket: Dict[str, List[str]] = {}
    for bname, uids in buckets:
        for uid in uids:
            for w in uid_map[uid].writes:
                sym_owner[w] = bname
                if w.startswith("_") and not w.startswith("__"):
                    private_by_bucket.setdefault(bname, []).append(w)

    bumped_imports = _bump_imports(analysis.imports, extra_level=1)
    for bname, uids in buckets:
        defined = {w for uid in uids for w in uid_map[uid].writes}
        reads = {r for uid in uids for r in uid_map[uid].reads} - defined
        by_sib: Dict[str, List[str]] = {}
        for r in sorted(reads):
            ow = sym_owner.get(r)
            if ow and ow != bname:
                by_sib.setdefault(ow, []).append(r)
        sib_lines = [f"from .{sib} import {', '.join(syms)}" for sib, syms in sorted(by_sib.items())]
        p = sub_dir / f"{bname}.py"
        _atomic_write(
            p,
            _build_leaf_text(f"{bname}.py - Sub-component of {leaf_path.name}.", bumped_imports, [uid_map[u].source for u in uids], sib_lines),
        )
        written.append(p)

    priv_reexports = [
        f"from .{sub_dir_name}.{bname} import {', '.join(sorted(set(syms)))}  # noqa: F401"
        for bname, syms in sorted(private_by_bucket.items())
    ]
    priv_block = ("\n".join(priv_reexports) + "\n\n") if priv_reexports else ""
    _atomic_write(
        leaf_path,
        f'"""{leaf_path.name} - Thin RCTI sub-orchestrator proxy."""\n'
        "from __future__ import annotations\n\n"
        f"{priv_block}from nex_init.router import install_parent_proxy\n\n"
        "__getattr__, __dir__, __all__ = install_parent_proxy(globals(), __file__, __name__)\n",
    )
    return written
