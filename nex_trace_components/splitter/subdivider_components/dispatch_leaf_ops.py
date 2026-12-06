"""dispatch_leaf_ops.py - If/elif/else dispatch branch extraction for oversized dispatcher leaves."""
from __future__ import annotations

import ast
import re
import textwrap
from pathlib import Path
from typing import List, Optional, Set, Tuple

from ..analyzer import analyze_module
from ..emitter import _atomic_write, _render_nex_init_router
from .common_ops import _build_leaf_text, _bump_imports, _collect_load_names, _rebuild_parent_with_comp
from .helper_ops import _materialize_helpers, _pack_chunks
from .scope_ast_ops import _needs_await_in_scope
from .scope_rw_ops import _always_returns

_PROXY_UNIT_NAMES = {"_comp", "__getattr__", "__dir__", "__all__"}


def _branch_label(test: ast.expr, idx: int) -> str:
    for node in ast.walk(test):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value:
            clean = re.sub(r"[^a-z0-9_]", "_", node.value.lower()).strip("_")
            if clean:
                return clean[:28]
    return f"branch_{idx}"


def _split_dispatch_fn_leaf(leaf_path: Path, max_leaf_loc: int) -> List[Path]:
    raw = leaf_path.read_text(encoding="utf-8")
    analysis = analyze_module(leaf_path)
    lines = raw.splitlines(keepends=True)
    tree = ast.parse(raw)
    fns = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    if not fns:
        return []
    fn = max(fns, key=lambda f: (f.end_lineno or f.lineno) - f.lineno)
    if ((fn.end_lineno or fn.lineno) - fn.lineno) <= max_leaf_loc * 0.7:
        return []

    min_if_span = max(12, int(max_leaf_loc * 0.45))
    if_idx = next((i for i, s in enumerate(fn.body) if isinstance(s, ast.If) and ((s.end_lineno or s.lineno) - s.lineno) >= min_if_span), None)
    if if_idx is None:
        return []

    pre_bound: Set[str] = {a.arg for a in (*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs)}
    for pre_stmt in fn.body[:if_idx]:
        for sub in ast.walk(pre_stmt):
            if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Store):
                pre_bound.add(sub.id)

    chain: List[Tuple[Optional[ast.expr], List[ast.stmt], int]] = []
    cur_if: Optional[ast.stmt] = fn.body[if_idx]
    while isinstance(cur_if, ast.If):
        chain.append((cur_if.test, cur_if.body, cur_if.lineno))
        if len(cur_if.orelse) == 1 and isinstance(cur_if.orelse[0], ast.If):
            cur_if = cur_if.orelse[0]
        else:
            if cur_if.orelse:
                chain.append((None, cur_if.orelse, cur_if.orelse[0].lineno))
            break

    extractable = [(i, t, b, ln) for i, (t, b, ln) in enumerate(chain) if t is not None and _always_returns(b) and ((b[-1].end_lineno or b[-1].lineno) - b[0].lineno) >= 3]
    if len(extractable) < 4:
        return []

    handlers: List[str] = []
    used_names: Set[str] = set()
    rewritten_if: List[str] = []
    is_async_parent = isinstance(fn, ast.AsyncFunctionDef)

    for idx, (test_node, body_stmts, _) in enumerate(chain):
        b_start, b_end = body_stmts[0].lineno, body_stmts[-1].end_lineno or body_stmts[-1].lineno
        b_raw = textwrap.dedent("".join(lines[b_start - 1 : b_end])).rstrip("\r\n")
        if test_node is not None and _always_returns(body_stmts) and (b_end - b_start) >= 3:
            lbl = _branch_label(test_node, idx + 1)
            while lbl in used_names:
                lbl = f"{lbl}_{idx + 1}"
            used_names.add(lbl)
            h_name = f"handle_{lbl}"
            pass_vars = sorted(pre_bound & _collect_load_names(b_raw))
            needs_await = _needs_await_in_scope(ast.Module(body=body_stmts, type_ignores=[]))
            params_sig = ", ".join(pass_vars)
            handlers.append(f"{'async def ' if needs_await else 'def '}{h_name}({params_sig}):\n{textwrap.indent(b_raw, '    ')}")
            kw = "if" if idx == 0 else "elif"
            await_kw = "await " if (needs_await and is_async_parent) else ""
            rewritten_if.append(f"    {kw} {ast.unparse(test_node)}:\n        return {await_kw}_comp.{h_name}({params_sig})")
        else:
            hdr = "    else:" if test_node is None else f"    {'if' if idx == 0 else 'elif'} {ast.unparse(test_node)}:"
            rewritten_if.append(f"{hdr}\n{textwrap.indent(b_raw, '        ')}")

    sub_dir_name = f"{leaf_path.stem}_components"
    sub_dir = leaf_path.parent / sub_dir_name
    written: List[Path] = []
    init_p = sub_dir / "__init__.py"
    _atomic_write(init_p, _render_nex_init_router())
    written.append(init_p)

    bumped = _bump_imports(analysis.imports, extra_level=1)
    other_units = [u for u in analysis.units if fn.name not in u.writes and not (u.writes & _PROXY_UNIT_NAMES)]
    kept_sources, helper_syms, helper_paths = _materialize_helpers(other_units, handlers, sub_dir, bumped, leaf_path.name)
    written.extend(helper_paths)

    budget = max(25, max_leaf_loc - 40) if max_leaf_loc > 60 else max_leaf_loc
    for cidx, ch in enumerate(_pack_chunks(handlers, budget), start=1):
        needed_h = sorted(set(helper_syms) & _collect_load_names("\n".join(ch)))
        extra_sib = [f"from .helpers import {', '.join(needed_h)}"] if needed_h else None
        p = sub_dir / f"handlers_{cidx}.py"
        _atomic_write(p, _build_leaf_text(f"handlers_{cidx}.py - Extracted dispatch handlers.", bumped, ch, extra_sib))
        written.append(p)

    pre_src = "".join(lines[fn.lineno - 1 : fn.body[if_idx].lineno - 1]).rstrip("\r\n")
    post_stmts = fn.body[if_idx + 1 :]
    post_src = "".join(lines[post_stmts[0].lineno - 1 : post_stmts[-1].end_lineno]).rstrip("\r\n") if post_stmts else ""
    kept_syms = [s for u in other_units for s in u.writes if s not in helper_syms]
    _atomic_write(
        leaf_path,
        _rebuild_parent_with_comp(
            raw, analysis.imports, sub_dir_name,
            "\n\n".join([*kept_sources, "\n".join(s for s in [pre_src, *rewritten_if, post_src] if s)]),
            reexport_helpers=helper_syms or None,
            public_exports=[fn.name, *kept_syms, *helper_syms] if helper_syms else None,
        ),
    )
    return written
