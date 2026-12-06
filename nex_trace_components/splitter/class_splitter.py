"""class_splitter.py - Optional `--split-classes` intra-class extraction into `*_ops.py` with <=150 LOC facade."""
from __future__ import annotations

import ast
import re
import textwrap
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .analyzer import analyze_module
from .emitter import _atomic_write, _render_nex_init_router
from .subdivider import (
    _build_leaf_text,
    _bump_imports,
    _collect_load_names,
    _forward_args,
    _materialize_helpers,
    _rebuild_parent_with_comp,
)

_FACADE_CEILING = 150


def _ops_bucket_name(method_name: str) -> str:
    head = (method_name.strip("_").lower().split("_")[0]) or "core"
    stem = re.sub(r"[^a-z0-9]", "", head) or "core"
    return f"{stem}_ops" if len(stem) >= 3 else "core_ops"


def _extract_class_methods(raw: str, max_leaf_loc: int) -> Optional[Tuple[ast.ClassDef, List[Tuple[str, str, str]], List[str]]]:
    lines = raw.splitlines(keepends=True)
    cls_nodes = [n for n in ast.parse(raw).body if isinstance(n, ast.ClassDef)]
    if not cls_nodes:
        return None
    cls = max(cls_nodes, key=lambda c: (c.end_lineno or c.lineno) - c.lineno)
    cls_loc = (cls.end_lineno or cls.lineno) - cls.lineno + 1
    methods = [m for m in cls.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))]
    if len(methods) < 3 or (cls_loc <= max_leaf_loc and cls_loc <= _FACADE_CEILING):
        return None

    first_m_line = min([methods[0].lineno, *(d.lineno for d in methods[0].decorator_list)])
    extracted: List[Tuple[str, str, str]] = []
    compact = len(methods) * 4 > (_FACADE_CEILING - 20)
    new_cls_lines: List[str] = ["".join(lines[cls.lineno - 1 : first_m_line - 1]).rstrip("\r\n")]

    for m in cls.body:
        if not isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if m.lineno >= first_m_line:
                new_cls_lines.append("".join(lines[m.lineno - 1 : m.end_lineno]).rstrip("\r\n"))
            continue
        m_src = textwrap.dedent("".join(lines[m.lineno - 1 : m.end_lineno]))
        has_super = "super(" in m_src or "__class__" in m_src or cls.name in _collect_load_names(m_src)
        has_async_gen = isinstance(m, ast.AsyncFunctionDef) and any(isinstance(x, (ast.Yield, ast.YieldFrom)) for x in ast.walk(m))
        if has_super or has_async_gen or m.body[0].lineno <= m.lineno:
            decs = "".join(lines[d.lineno - 1 : d.end_lineno] for d in m.decorator_list)
            new_cls_lines.append((decs + "".join(lines[m.lineno - 1 : m.end_lineno])).rstrip("\r\n"))
            continue
        fn_name = f"m_{m.name.strip('_') or 'dunder'}"
        hdr_prefix = "async def " if isinstance(m, ast.AsyncFunctionDef) else "def "
        extracted.append((_ops_bucket_name(m.name), fn_name, re.sub(rf"^(?:async\s+)?def\s+{re.escape(m.name)}\b", f"{hdr_prefix}{fn_name}", m_src, count=1)))
        decs = [f"    @{ast.unparse(d)}" for d in m.decorator_list]
        sig_hdr = "".join(lines[m.lineno - 1 : m.body[0].lineno - 1]).rstrip("\r\n")
        call_prefix = "" if m.name == "__init__" else ("return await " if isinstance(m, ast.AsyncFunctionDef) else "return ")
        call_stmt = f"{call_prefix}_comp.{fn_name}({_forward_args(m.args)})"
        if compact and "\n" not in sig_hdr and sig_hdr.rstrip().endswith(":"):
            new_cls_lines.extend([*decs, f"{sig_hdr.rstrip()} {call_stmt}"])
        else:
            new_cls_lines.extend([*decs, sig_hdr, f"        {call_stmt}", ""])
    return (cls, extracted, new_cls_lines) if len(extracted) >= 2 else None


def _pack_ops_leaves(extracted: List[Tuple[str, str, str]], max_leaf_loc: int) -> List[Tuple[str, List[str]]]:
    by_bucket: Dict[str, List[str]] = {}
    for bname, _, src in extracted:
        by_bucket.setdefault(bname, []).append(src)
    leaves: List[Tuple[str, List[str]]] = []
    used: set[str] = set()
    budget = max(25, max_leaf_loc - 40) if max_leaf_loc > 60 else max_leaf_loc
    for bname in sorted(by_bucket):
        cur: List[str] = []
        cur_loc, part = 0, 1
        stem = bname[:-4]
        for src in by_bucket[bname]:
            sl = len(src.splitlines())
            if cur and cur_loc + sl > budget:
                lname = bname if part == 1 and bname not in used else f"{stem}_{part}_ops"
                while lname in used:
                    part += 1
                    lname = f"{stem}_{part}_ops"
                used.add(lname)
                leaves.append((lname, cur))
                cur, cur_loc, part = [src], sl, part + 1
            else:
                cur.append(src)
                cur_loc += sl
        if cur:
            lname = bname if part == 1 and bname not in used else f"{stem}_{part}_ops"
            while lname in used:
                part += 1
                lname = f"{stem}_{part}_ops"
            used.add(lname)
            leaves.append((lname, cur))
    return leaves


def preview_class_splits(source_path: Path, max_leaf_loc: int) -> List[Tuple[str, str, int]]:
    res = _extract_class_methods(source_path.read_text(encoding="utf-8"), max_leaf_loc)
    if res is None:
        return []
    cls, extracted, _ = res
    return [(cls.name, f"{lname}.py", sum(len(s.splitlines()) for s in srcs)) for lname, srcs in _pack_ops_leaves(extracted, max_leaf_loc)]


def split_oversized_classes(component_dir: Path, max_leaf_loc: int = 180) -> List[str]:
    if not component_dir.is_dir():
        return []
    emitted: List[str] = []
    for py_file in sorted(component_dir.glob("*.py")):
        if py_file.name == "__init__.py" or py_file.name.startswith("_"):
            continue
        raw = py_file.read_text(encoding="utf-8")
        res = _extract_class_methods(raw, max_leaf_loc)
        if res is None:
            continue
        cls, extracted, new_cls_lines = res
        analysis = analyze_module(py_file)
        sub_dir_name = f"{py_file.stem}_components"
        sub_dir = py_file.parent / sub_dir_name
        init_p = sub_dir / "__init__.py"
        _atomic_write(init_p, _render_nex_init_router())
        emitted.append(str(init_p))
        bumped = _bump_imports(analysis.imports, extra_level=1)
        other_units = [u for u in analysis.units if cls.name not in u.writes]
        kept_sources, helper_syms, helper_paths = _materialize_helpers(other_units, [s for _, _, s in extracted], sub_dir, bumped, py_file.name)
        emitted.extend(str(p) for p in helper_paths)
        for lname, srcs in _pack_ops_leaves(extracted, max_leaf_loc):
            needed_h = sorted(set(helper_syms) & _collect_load_names("\n".join(srcs)))
            leaf_p = sub_dir / f"{lname}.py"
            _atomic_write(leaf_p, _build_leaf_text(f"{lname}.py - Extracted {cls.name} operations.", bumped, srcs, [f"from .helpers import {', '.join(needed_h)}"] if needed_h else None))
            emitted.append(str(leaf_p))
        kept_syms = [s for u in other_units for s in u.writes if s not in helper_syms]
        _atomic_write(py_file, _rebuild_parent_with_comp(raw, analysis.imports, sub_dir_name, "\n\n".join([*kept_sources, "\n".join(new_cls_lines)]), reexport_helpers=helper_syms or None, public_exports=[cls.name, *kept_syms, *helper_syms] if helper_syms else None))
    return emitted
