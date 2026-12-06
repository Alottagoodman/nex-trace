"""common_ops.py - Shared AST leaf builders, import pruning/bumping, & parent proxy reconstruction."""
from __future__ import annotations

import ast
import re
from typing import List, Optional, Set

from ..analyzer import ImportBinding
from ..emitter import _format_pruned_import


def _bump_imports(imports: List[ImportBinding], extra_level: int = 1) -> List[ImportBinding]:
    bumped: List[ImportBinding] = []
    for imp in imports:
        if imp.is_future:
            continue
        new_lvl = imp.level + extra_level if imp.level > 0 else 0
        bumped.append(
            ImportBinding(
                kind=imp.kind, module=imp.module, level=new_lvl,
                aliases=imp.aliases, names=imp.names, raw_source=imp.raw_source, is_future=False,
            )
        )
    return bumped


def _collect_load_names(src: str) -> Set[str]:
    try:
        tree = ast.parse(src)
        return {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    except Exception:
        return set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", src))


def _build_leaf_text(
    doc: str,
    imports: List[ImportBinding],
    body_blocks: List[str],
    extra_from_lines: Optional[List[str]] = None,
) -> str:
    body_text = "\n\n".join(b.strip("\r\n") for b in body_blocks if b.strip())
    needed = _collect_load_names(body_text)
    lines: List[str] = [f'"""{doc}"""', "from __future__ import annotations", ""]
    seen: Set[str] = set()
    for imp in imports:
        line = _format_pruned_import(imp, needed)
        if line and line not in seen:
            seen.add(line)
            lines.append(line)
    if extra_from_lines:
        for el in extra_from_lines:
            if el not in seen:
                seen.add(el)
                lines.append(el)
    lines.extend(["", body_text, ""])
    out = "\n".join(lines).rstrip() + "\n"
    ast.parse(out)
    return out


def _rebuild_parent_with_comp(
    raw_src: str,
    imports: List[ImportBinding],
    sub_dir_name: str,
    new_body: str,
    reexport_helpers: Optional[List[str]] = None,
    public_exports: Optional[List[str]] = None,
) -> str:
    tree = ast.parse(raw_src)
    doc = ""
    if (
        tree.body
        and isinstance(tree.body[0], ast.Expr)
        and isinstance(tree.body[0].value, ast.Constant)
        and isinstance(tree.body[0].value.value, str)
    ):
        doc = f'"""{tree.body[0].value.value}"""\n'
    needed = _collect_load_names(new_body)
    lines: List[str] = []
    if doc:
        lines.append(doc.rstrip())
    lines.extend([
        "from __future__ import annotations",
        "",
        "import importlib",
        "",
        "from nex_init.router import install_parent_proxy",
        "",
    ])
    seen: Set[str] = {"import importlib", "from nex_init.router import install_parent_proxy"}
    for imp in imports:
        if imp.is_future or (imp.module or "").endswith("router"):
            continue
        line = _format_pruned_import(imp, needed)
        if line and line not in seen:
            seen.add(line)
            lines.append(line)
    if reexport_helpers:
        lines.append(f"from .{sub_dir_name}.helpers import {', '.join(sorted(reexport_helpers))}  # noqa: F401")
    lines.extend([
        "",
        f'_comp = importlib.import_module(f"{{__package__}}.{sub_dir_name}" if __package__ else "{sub_dir_name}")',
        "",
        new_body.strip("\r\n"),
        "",
    ])
    if public_exports:
        lines.append("__getattr__, __dir__, _proxy_all = install_parent_proxy(globals(), __file__, __name__)")
        lines.append(f"__all__ = sorted(set(_proxy_all) | set({sorted(set(public_exports))!r}))")
    else:
        lines.append("__getattr__, __dir__, __all__ = install_parent_proxy(globals(), __file__, __name__)")
    lines.append("")
    out = "\n".join(lines).rstrip() + "\n"
    ast.parse(out)
    return out


def _forward_args(fn_args: ast.arguments) -> str:
    parts: List[str] = [a.arg for a in (*fn_args.posonlyargs, *fn_args.args)]
    if fn_args.vararg:
        parts.append(f"*{fn_args.vararg.arg}")
    for a in fn_args.kwonlyargs:
        parts.append(f"{a.arg}={a.arg}")
    if fn_args.kwarg:
        parts.append(f"**{fn_args.kwarg.arg}")
    return ", ".join(parts)
