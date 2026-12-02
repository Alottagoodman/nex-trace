"""subdivider.py - Recursive depth-10 sub-divider for oversized leaves (classes, dispatchers, blocks)."""
from __future__ import annotations

import ast
import re
import textwrap
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from .analyzer import ImportBinding, SourceUnit, analyze_module
from .emitter import _atomic_write, _format_pruned_import, _render_nex_init_router
from .partitioner import build_partition_plan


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
    tree = ast.parse(src)
    return {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}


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
    lines.extend(["from __future__ import annotations", "", "import importlib", ""])
    seen: Set[str] = {"import importlib"}
    for imp in imports:
        if imp.is_future:
            continue
        line = _format_pruned_import(imp, needed)
        if line and line not in seen:
            seen.add(line)
            lines.append(line)
    if reexport_helpers:
        lines.append(f"from .{sub_dir_name}.helpers import {', '.join(sorted(reexport_helpers))}")
    lines.extend([
        "",
        f'_comp = importlib.import_module(f"{{__package__}}.{sub_dir_name}" if __package__ else "{sub_dir_name}")',
        "",
        new_body.strip("\r\n"),
    ])
    if public_exports:
        lines.extend(["", f"__all__ = {sorted(set(public_exports))!r}"])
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
    _atomic_write(
        helpers_p,
        _build_leaf_text(f"helpers.py - Extracted helpers for {leaf_name}.", bumped_imports, [u.source for u in moved_units]),
    )
    return kept_sources, sorted(set(helper_syms)), [helpers_p]


def _split_multi_unit_leaf(leaf_path: Path, max_leaf_loc: int) -> List[Path]:
    analysis = analyze_module(leaf_path)
    if len(analysis.units) < 3:
        return []
    total_loc = len(leaf_path.read_text(encoding="utf-8").splitlines())
    if max(len(u.source.splitlines()) for u in analysis.units) > 0.65 * total_loc:
        return []

    plans = build_partition_plan(analysis)
    uid_map = {u.uid: u for u in analysis.units}
    buckets: List[Tuple[str, List[int]]] = []
    cur_uids: List[int] = []
    cur_loc, idx = 0, 1
    for uid in [u for p in plans for u in p.unit_ids]:
        u_loc = len(uid_map[uid].source.splitlines())
        if cur_uids and cur_loc + u_loc > max_leaf_loc:
            first_name = (uid_map[cur_uids[0]].names[0] if uid_map[cur_uids[0]].names else f"part_{idx}").lower().lstrip("_")
            bname = re.sub(r"[^a-z0-9_]", "_", first_name)[:28] or f"part_{idx}"
            buckets.append((f"{bname}_{idx}", cur_uids))
            cur_uids, cur_loc, idx = [uid], u_loc, idx + 1
        else:
            cur_uids.append(uid)
            cur_loc += u_loc
    if cur_uids:
        first_name = (uid_map[cur_uids[0]].names[0] if uid_map[cur_uids[0]].names else f"part_{idx}").lower().lstrip("_")
        bname = re.sub(r"[^a-z0-9_]", "_", first_name)[:28] or f"part_{idx}"
        buckets.append((f"{bname}_{idx}", cur_uids))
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
    other_units = [u for u in analysis.units if cls.name not in u.writes]
    kept_sources, helper_syms, helper_paths = _materialize_helpers(other_units, [s for _, s in extracted_defs], sub_dir, bumped, leaf_path.name)
    written.extend(helper_paths)

    chunks: List[List[str]] = []
    cur: List[str] = []
    cur_loc = 0
    for _, src in extracted_defs:
        sl = len(src.splitlines())
        if cur and cur_loc + sl > max_leaf_loc:
            chunks.append(cur)
            cur, cur_loc = [src], sl
        else:
            cur.append(src)
            cur_loc += sl
    if cur:
        chunks.append(cur)

    for idx, ch in enumerate(chunks, start=1):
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


def _branch_label(test: ast.expr, idx: int) -> str:
    for node in ast.walk(test):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value:
            clean = re.sub(r"[^a-z0-9_]", "_", node.value.lower()).strip("_")
            if clean:
                return clean[:28]
    return f"branch_{idx}"


def _always_returns(stmts: List[ast.stmt]) -> bool:
    if not stmts:
        return False
    last = stmts[-1]
    if isinstance(last, (ast.Return, ast.Raise)):
        return True
    if isinstance(last, ast.If):
        return _always_returns(last.body) and _always_returns(last.orelse)
    if isinstance(last, ast.Try):
        body_ok = _always_returns(last.orelse) if last.orelse else _always_returns(last.body)
        return body_ok and bool(last.handlers) and all(_always_returns(h.body) for h in last.handlers)
    return False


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
            needs_await = any(isinstance(n, (ast.Await, ast.AsyncWith, ast.AsyncFor)) for s in body_stmts for n in ast.walk(s))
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
    other_units = [u for u in analysis.units if fn.name not in u.writes]
    kept_sources, helper_syms, helper_paths = _materialize_helpers(other_units, handlers, sub_dir, bumped, leaf_path.name)
    written.extend(helper_paths)

    chunks: List[List[str]] = []
    cur_c: List[str] = []
    cur_loc = 0
    for h_src in handlers:
        hl = len(h_src.splitlines())
        if cur_c and cur_loc + hl > max_leaf_loc:
            chunks.append(cur_c)
            cur_c, cur_loc = [h_src], hl
        else:
            cur_c.append(h_src)
            cur_loc += hl
    if cur_c:
        chunks.append(cur_c)

    for cidx, ch in enumerate(chunks, start=1):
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


def _has_outer_jump(stmt: ast.stmt) -> bool:
    return any(isinstance(c, (ast.Return, ast.Yield, ast.YieldFrom, ast.Break, ast.Continue)) for c in ast.walk(stmt))


def _outline_long_fn_blocks(leaf_path: Path, max_leaf_loc: int) -> List[Path]:
    raw = leaf_path.read_text(encoding="utf-8")
    analysis = analyze_module(leaf_path)
    lines = raw.splitlines(keepends=True)
    tree = ast.parse(raw)
    fns = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    if not fns:
        return []
    fn = max(fns, key=lambda f: (f.end_lineno or f.lineno) - f.lineno)
    if ((fn.end_lineno or fn.lineno) - fn.lineno) <= max_leaf_loc:
        return []

    target_body = fn.body[0].body if (len(fn.body) == 1 and isinstance(fn.body[0], ast.Try)) else fn.body
    pre_bound: Set[str] = {a.arg for a in (*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs)}
    steps_src: List[str] = []
    replacements: Dict[int, Tuple[int, str]] = {}
    min_blk = max(12, int(max_leaf_loc * 0.2))

    for idx, stmt in enumerate(target_body):
        s_len = (stmt.end_lineno or stmt.lineno) - stmt.lineno + 1
        if s_len >= min_blk and not _has_outer_jump(stmt):
            written_here = {n.id for n in ast.walk(stmt) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
            after_src = "".join(lines[s.lineno - 1 : s.end_lineno] for s in target_body[idx + 1 :])
            after_reads = _collect_load_names(textwrap.dedent(after_src)) if after_src.strip() else set()
            if not (written_here & after_reads):
                b_raw = textwrap.dedent("".join(lines[stmt.lineno - 1 : stmt.end_lineno])).rstrip("\r\n")
                reads_here = sorted(pre_bound & _collect_load_names(b_raw))
                needs_await = any(isinstance(n, (ast.Await, ast.AsyncWith, ast.AsyncFor)) for n in ast.walk(stmt))
                h_name = f"step_{len(steps_src) + 1}"
                sig = ", ".join(reads_here)
                steps_src.append(f"{'async def ' if needs_await else 'def '}{h_name}({sig}) -> None:\n{textwrap.indent(b_raw, '    ')}")
                await_kw = "await " if (needs_await and isinstance(fn, ast.AsyncFunctionDef)) else ""
                replacements[stmt.lineno] = (stmt.end_lineno or stmt.lineno, f"{' ' * stmt.col_offset}{await_kw}_comp.{h_name}({sig})\n")
        for sub in ast.walk(stmt):
            if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Store):
                pre_bound.add(sub.id)

    if not steps_src:
        return []

    sub_dir_name = f"{leaf_path.stem}_components"
    sub_dir = leaf_path.parent / sub_dir_name
    written: List[Path] = []
    init_p = sub_dir / "__init__.py"
    _atomic_write(init_p, _render_nex_init_router())
    written.append(init_p)

    bumped = _bump_imports(analysis.imports, extra_level=1)
    steps_p = sub_dir / "steps.py"
    _atomic_write(steps_p, _build_leaf_text(f"steps.py - Outlined blocks of {fn.name}.", bumped, steps_src))
    written.append(steps_p)

    new_fn_lines: List[str] = []
    cur_line, end_fn = fn.lineno, (fn.end_lineno or fn.lineno)
    while cur_line <= end_fn:
        if cur_line in replacements:
            r_end, repl_txt = replacements[cur_line]
            new_fn_lines.append(repl_txt)
            cur_line = r_end + 1
        else:
            new_fn_lines.append(lines[cur_line - 1])
            cur_line += 1
    other_units = [u.source for u in analysis.units if fn.name not in u.writes]
    _atomic_write(leaf_path, _rebuild_parent_with_comp(raw, analysis.imports, sub_dir_name, "\n\n".join([*other_units, "".join(new_fn_lines).rstrip("\r\n")])))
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
        if len(py_file.read_text(encoding="utf-8").splitlines()) <= max_leaf_loc:
            continue
        new_paths = (
            _split_multi_unit_leaf(py_file, max_leaf_loc)
            or _split_large_class_leaf(py_file, max_leaf_loc)
            or _split_dispatch_fn_leaf(py_file, max_leaf_loc)
            or _outline_long_fn_blocks(py_file, max_leaf_loc)
        )
        if new_paths:
            emitted.extend(str(p) for p in new_paths)
            emitted.extend(subdivide_oversized_leaves(py_file.parent / f"{py_file.stem}_components", max_leaf_loc=max_leaf_loc, max_depth=max_depth, _depth=_depth + 1))
    return emitted
