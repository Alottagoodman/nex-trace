"""class_leaf_ops.py - Intra-class method extraction for oversized class leaves."""
from __future__ import annotations

import ast
import re
import textwrap
from pathlib import Path
from typing import List, Tuple

from ..analyzer import analyze_module
from ..emitter import _atomic_write, _render_nex_init_router
from .common_ops import (
    _build_leaf_text,
    _bump_imports,
    _collect_load_names,
    _forward_args,
    _rebuild_parent_with_comp,
)
from .helper_ops import _materialize_helpers, _pack_chunks

_PROXY_UNIT_NAMES = {"_comp", "__getattr__", "__dir__", "__all__"}


def _split_large_class_leaf(leaf_path: Path, max_leaf_loc: int) -> List[Path]:
    raw = leaf_path.read_text(encoding="utf-8")
    analysis = analyze_module(leaf_path)
    lines = raw.splitlines(keepends=True)
    tree = ast.parse(raw)
    cls_nodes = [n for n in tree.body if isinstance(n, ast.ClassDef)]
    if not cls_nodes:
        return []
    cls = max(cls_nodes, key=lambda c: (c.end_lineno or c.lineno) - c.lineno)
    methods = [m for m in cls.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))]
    if len(methods) < 4 or ((cls.end_lineno or cls.lineno) - cls.lineno) <= max_leaf_loc * 0.65:
        return []

    first_m_line = min([methods[0].lineno, *(d.lineno for d in methods[0].decorator_list)])
    extracted_defs: List[Tuple[str, str]] = []
    new_cls_lines: List[str] = ["".join(lines[cls.lineno - 1 : first_m_line - 1]).rstrip("\r\n")]

    for m in cls.body:
        if not isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if m.lineno >= first_m_line:
                new_cls_lines.append("".join(lines[m.lineno - 1 : m.end_lineno]).rstrip("\r\n"))
            continue
        m_len = (m.end_lineno or m.lineno) - m.lineno + 1
        m_src = textwrap.dedent("".join(lines[m.lineno - 1 : m.end_lineno]))
        has_super = "super(" in m_src or cls.name in _collect_load_names(m_src)
        has_yield = any(isinstance(x, (ast.Yield, ast.YieldFrom)) for x in ast.walk(m))
        if has_super or has_yield or m_len < 4 or m.body[0].lineno <= m.lineno:
            decs = "".join(lines[d.lineno - 1 : d.end_lineno] for d in m.decorator_list)
            new_cls_lines.append((decs + "".join(lines[m.lineno - 1 : m.end_lineno])).rstrip("\r\n"))
            continue

        clean_m = m.name.strip("_") or "dunder"
        fn_name = f"m_{clean_m}"
        hdr_prefix = "async def " if isinstance(m, ast.AsyncFunctionDef) else "def "
        renamed_src = re.sub(rf"^(?:async\s+)?def\s+{re.escape(m.name)}\b", f"{hdr_prefix}{fn_name}", m_src, count=1)
        extracted_defs.append((fn_name, renamed_src))

        decs = [f"    @{ast.unparse(d)}" for d in m.decorator_list]
        sig_hdr = "".join(lines[m.lineno - 1 : m.body[0].lineno - 1]).rstrip("\r\n")
        call_prefix = "" if m.name == "__init__" else ("return await " if isinstance(m, ast.AsyncFunctionDef) else "return ")
        new_cls_lines.extend([*decs, sig_hdr, f"        {call_prefix}_comp.{fn_name}({_forward_args(m.args)})", ""])

    if len(extracted_defs) < 3:
        return []

    sub_dir_name = f"{leaf_path.stem}_components"
    sub_dir = leaf_path.parent / sub_dir_name
    written: List[Path] = []
    init_p = sub_dir / "__init__.py"
    _atomic_write(init_p, _render_nex_init_router())
    written.append(init_p)

    bumped = _bump_imports(analysis.imports, extra_level=1)
    other_units = [u for u in analysis.units if cls.name not in u.writes and not (u.writes & _PROXY_UNIT_NAMES)]
    kept_sources, helper_syms, helper_paths = _materialize_helpers(other_units, [s for _, s in extracted_defs], sub_dir, bumped, leaf_path.name)
    written.extend(helper_paths)

    budget = max(25, max_leaf_loc - 40) if max_leaf_loc > 60 else max_leaf_loc
    for idx, ch in enumerate(_pack_chunks([s for _, s in extracted_defs], budget), start=1):
        needed_h = sorted(set(helper_syms) & _collect_load_names("\n".join(ch)))
        extra_sib = [f"from .helpers import {', '.join(needed_h)}"] if needed_h else None
        p = sub_dir / f"methods_{idx}.py"
        _atomic_write(p, _build_leaf_text(f"methods_{idx}.py - Extracted methods of {cls.name}.", bumped, ch, extra_sib))
        written.append(p)

    kept_syms = [s for u in other_units for s in u.writes if s not in helper_syms]
    _atomic_write(
        leaf_path,
        _rebuild_parent_with_comp(
            raw, analysis.imports, sub_dir_name, "\n\n".join([*kept_sources, "\n".join(new_cls_lines)]),
            reexport_helpers=helper_syms or None,
            public_exports=[cls.name, *kept_syms, *helper_syms] if helper_syms else None,
        ),
    )
    return written
