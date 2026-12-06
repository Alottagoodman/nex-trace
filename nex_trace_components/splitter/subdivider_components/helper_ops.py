"""helper_ops.py - Transitive helper materialization & LOC-budgeted chunk packing."""
from __future__ import annotations

from pathlib import Path
from typing import List, Tuple

from ..analyzer import ImportBinding, SourceUnit, analyze_module
from ..emitter import _atomic_write
from .common_ops import _build_leaf_text, _collect_load_names


def _materialize_helpers(
    other_units: List[SourceUnit],
    extracted_sources: List[str],
    sub_dir: Path,
    bumped_imports: List[ImportBinding],
    leaf_name: str,
) -> Tuple[List[str], List[str], List[Path]]:
    if not other_units:
        return [], [], []
    extracted_loads = _collect_load_names("\n".join(extracted_sources))
    moved_units: List[SourceUnit] = []
    kept_sources: List[str] = []
    helper_syms: List[str] = []
    for u in other_units:
        if u.writes & extracted_loads:
            moved_units.append(u)
            helper_syms.extend(sorted(u.writes))
        else:
            kept_sources.append(u.source)
    if not moved_units:
        return kept_sources, [], []

    moved_ids = {u.uid for u in moved_units}
    changed = True
    while changed:
        changed = False
        m_loads = _collect_load_names("\n".join(u.source for u in moved_units))
        new_kept: List[str] = []
        for u in other_units:
            if u.uid in moved_ids:
                continue
            if u.writes & m_loads:
                moved_units.append(u)
                moved_ids.add(u.uid)
                helper_syms.extend(sorted(u.writes))
                changed = True
            else:
                new_kept.append(u.source)
        kept_sources = new_kept

    moved_units.sort(key=lambda u: u.start_line)
    helpers_p = sub_dir / "helpers.py"
    blocks = [u.source for u in moved_units]
    if helpers_p.is_file():
        existing_h = analyze_module(helpers_p)
        existing_names = {n for eu in existing_h.units for n in eu.writes}
        blocks = [eu.source for eu in existing_h.units] + [u.source for u in moved_units if not (u.writes & existing_names)]
    _atomic_write(
        helpers_p,
        _build_leaf_text(f"helpers.py - Extracted helpers for {leaf_name}.", bumped_imports, blocks),
    )
    return kept_sources, sorted(set(helper_syms)), [helpers_p]


def _pack_chunks(items: List[str], budget: int) -> List[List[str]]:
    chunks: List[List[str]] = []
    cur: List[str] = []
    cur_loc = 0
    for src in items:
        sl = len(src.splitlines())
        if cur and cur_loc + sl > budget:
            chunks.append(cur)
            cur, cur_loc = [src], sl
        else:
            cur.append(src)
            cur_loc += sl
    if cur:
        chunks.append(cur)
    return chunks
