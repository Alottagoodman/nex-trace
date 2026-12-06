"""outline_driver_ops.py - Function outlining driver & recursive depth-10 subdivision dispatcher."""
from __future__ import annotations

import ast
from pathlib import Path
from typing import Dict, List, Set, Tuple

from ..analyzer import analyze_module
from ..emitter import _atomic_write, _render_nex_init_router
from .class_leaf_ops import _split_large_class_leaf
from .common_ops import _build_leaf_text, _bump_imports, _collect_load_names, _rebuild_parent_with_comp
from .dispatch_leaf_ops import _split_dispatch_fn_leaf
from .helper_ops import _materialize_helpers, _pack_chunks
from .outline_seq_ops import _next_step_file_info, _outline_stmt_seq
from .scope_ast_ops import _stmt_span
from .scope_rw_ops import _TRY_NODES, _scope_writes_and_reads
from .unit_split_ops import _split_multi_unit_leaf

_PROXY_UNIT_NAMES = {"_comp", "__getattr__", "__dir__", "__all__"}


def _outline_long_fn_blocks(leaf_path: Path, max_leaf_loc: int, force_for_orchestrator: bool = False) -> List[Path]:
    raw = leaf_path.read_text(encoding="utf-8")
    analysis = analyze_module(leaf_path)
    lines = raw.splitlines(keepends=True)
    tree = ast.parse(raw)
    fns = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    if not fns:
        return []
    fn = max(fns, key=lambda f: (f.end_lineno or f.lineno) - f.lineno)
    if not force_for_orchestrator and len(lines) <= max_leaf_loc:
        return []

    pre_bound: Set[str] = {a.arg for a in (*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs)}
    if fn.args.vararg:
        pre_bound.add(fn.args.vararg.arg)
    if fn.args.kwarg:
        pre_bound.add(fn.args.kwarg.arg)

    extra_after: Set[str] = set()
    target_body = fn.body
    allow_tail = True
    if len(fn.body) == 1 and isinstance(fn.body[0], _TRY_NODES):
        t0 = fn.body[0]
        target_body = t0.body
        allow_tail = False
        _, _, extra_after = _scope_writes_and_reads([*(s for h in t0.handlers for s in h.body), *t0.orelse, *t0.finalbody])

    sub_dir_name = f"{leaf_path.stem}_components"
    sub_dir = leaf_path.parent / sub_dir_name
    step_offset, start_file_idx = _next_step_file_info(sub_dir)

    steps_src: List[str] = []
    replacements: Dict[int, Tuple[int, str]] = {}
    budget = max(25, max_leaf_loc - 40) if max_leaf_loc > 60 else max_leaf_loc
    min_blk = max(6, int(max_leaf_loc * 0.05))
    max_chunk = min(budget, max(45, int(max_leaf_loc * 0.5)))

    _outline_stmt_seq(
        target_body, extra_after, pre_bound, isinstance(fn, ast.AsyncFunctionDef),
        lines, min_blk, max_chunk, budget, step_offset, steps_src, replacements,
        allow_return_tail=allow_tail,
    )
    if not steps_src:
        return []

    written: List[Path] = []
    init_p = sub_dir / "__init__.py"
    if not init_p.is_file():
        _atomic_write(init_p, _render_nex_init_router())
        written.append(init_p)

    bumped = _bump_imports(analysis.imports, extra_level=1)
    other_units = [u for u in analysis.units if fn.name not in u.writes and not (u.writes & _PROXY_UNIT_NAMES)]
    kept_sources, helper_syms, helper_paths = _materialize_helpers(other_units, steps_src, sub_dir, bumped, leaf_path.name)
    written.extend(helper_paths)

    packed = _pack_chunks(steps_src, budget)
    for offset_idx, ch in enumerate(packed):
        sidx = start_file_idx + offset_idx
        needed_h = sorted(set(helper_syms) & _collect_load_names("\n".join(ch)))
        extra_sib = [f"from .helpers import {', '.join(needed_h)}"] if needed_h else None
        fname = "steps.py" if (start_file_idx == 1 and len(packed) == 1) else f"steps_{sidx}.py"
        steps_p = sub_dir / fname
        _atomic_write(steps_p, _build_leaf_text(f"{steps_p.name} - Outlined blocks of {fn.name}.", bumped, ch, extra_sib))
        written.append(steps_p)

    new_fn_lines: List[str] = []
    fn_start, fn_end = _stmt_span(fn)
    cur_line = fn_start
    while cur_line <= fn_end:
        if cur_line in replacements:
            r_end, repl_txt = replacements[cur_line]
            new_fn_lines.append(repl_txt)
            cur_line = r_end + 1
        else:
            new_fn_lines.append(lines[cur_line - 1])
            cur_line += 1

    kept_syms = [s for u in other_units for s in u.writes if s not in helper_syms]
    _atomic_write(
        leaf_path,
        _rebuild_parent_with_comp(
            raw, analysis.imports, sub_dir_name, "\n\n".join([*kept_sources, "".join(new_fn_lines).rstrip("\r\n")]),
            reexport_helpers=helper_syms or None,
            public_exports=[fn.name, *kept_syms, *helper_syms] if helper_syms else None,
        ),
    )
    return written


def subdivide_oversized_leaves(
    component_dir: Path,
    max_leaf_loc: int = 180,
    max_depth: int = 10,
    _depth: int = 1,
) -> List[str]:
    if _depth >= max_depth or not component_dir.is_dir():
        return []
    emitted: List[str] = []
    for py_file in sorted(component_dir.glob("*.py")):
        if py_file.name == "__init__.py" or py_file.name.startswith("_"):
            continue
        sub_dir = py_file.parent / f"{py_file.stem}_components"
        has_sub_comp = sub_dir.is_dir()
        ceiling = 150 if has_sub_comp else max_leaf_loc
        file_loc = len(py_file.read_text(encoding="utf-8").splitlines())
        if file_loc > ceiling:
            if has_sub_comp:
                new_paths = _outline_long_fn_blocks(py_file, max_leaf_loc, force_for_orchestrator=True)
            else:
                new_paths = (
                    _split_multi_unit_leaf(py_file, max_leaf_loc)
                    or _split_large_class_leaf(py_file, max_leaf_loc)
                    or _split_dispatch_fn_leaf(py_file, max_leaf_loc)
                    or _outline_long_fn_blocks(py_file, max_leaf_loc)
                )
            if new_paths:
                emitted.extend(str(p) for p in new_paths)
        if sub_dir.is_dir():
            emitted.extend(subdivide_oversized_leaves(sub_dir, max_leaf_loc=max_leaf_loc, max_depth=max_depth, _depth=_depth + 1))
    return emitted
