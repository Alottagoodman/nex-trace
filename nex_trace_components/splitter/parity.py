"""parity.py - Imported-symbol re-export detection & monkeypatch-safe intra-leaf call routing."""
from __future__ import annotations

import ast
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Set, Tuple

from .analyzer import ImportBinding, ModuleAnalysis, _collect_local_bindings

_SKIP_STD_REEXPORT_MODS: Set[str] = {"__future__", "typing", "typing_extensions", "collections.abc"}
_IGNORE_SCAN_DIRS: Set[str] = {
    ".git", "__pycache__", "node_modules", ".venv", "venv", "target", "dist", "build",
    ".nexbox", ".nex_trace_wal", "cascade_outputs", ".pytest_cache", ".ruff_cache",
}


@dataclass
class ParityPlan:
    root_stem: str
    reexported_imports: List[str] = field(default_factory=list)
    monkeypatch_targets: Set[str] = field(default_factory=set)
    external_refs: Set[str] = field(default_factory=set)
    warnings: List[str] = field(default_factory=list)


def _find_workspace_root(src_path: Path) -> Path:
    cur = src_path.resolve().parent
    for depth in range(4):
        if (cur / "pyproject.toml").is_file() or (cur / ".git").exists():
            return cur
        if cur.parent == cur or depth >= 3:
            break
        cur = cur.parent
    return src_path.resolve().parent


def _extract_monolith_all(analysis: ModuleAnalysis) -> Set[str]:
    for u in analysis.units:
        if "__all__" in u.writes:
            try:
                for stmt in ast.parse(u.source).body:
                    val = getattr(stmt, "value", None)
                    if isinstance(val, (ast.List, ast.Tuple)):
                        return {e.value for e in val.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)}
            except Exception:
                pass
    return set()


def _scan_file_for_refs_and_patches(py_file: Path, stem: str) -> Tuple[Set[str], Set[str]]:
    ext_refs: Set[str] = set()
    patched: Set[str] = set()
    try:
        tree = ast.parse(py_file.read_text(encoding="utf-8", errors="replace"), filename=str(py_file))
    except Exception:
        return ext_refs, patched

    stem_aliases: Set[str] = {stem}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name == stem or a.name.endswith(f".{stem}"):
                    stem_aliases.add(a.asname or a.name.rsplit(".", 1)[-1])
        elif isinstance(node, ast.ImportFrom) and node.module:
            if node.module == stem or node.module.endswith(f".{stem}"):
                ext_refs.update(a.name for a in node.names if a.name != "*")
            else:
                for a in node.names:
                    if a.name == stem:
                        stem_aliases.add(a.asname or a.name)

    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in stem_aliases:
            ext_refs.add(node.attr)
        elif isinstance(node, ast.Call):
            fn = node.func
            fn_name = fn.attr if isinstance(fn, ast.Attribute) else (fn.id if isinstance(fn, ast.Name) else "")
            if fn_name in ("setattr", "patch", "object"):
                args = node.args
                if len(args) >= 2 and isinstance(args[0], ast.Name) and args[0].id in stem_aliases and isinstance(args[1], ast.Constant) and isinstance(args[1].value, str):
                    patched.add(args[1].value)
                elif len(args) >= 2 and isinstance(args[0], ast.Attribute) and args[0].attr == stem and isinstance(args[1], ast.Constant) and isinstance(args[1].value, str):
                    patched.add(args[1].value)
                elif len(args) >= 1 and isinstance(args[0], ast.Constant) and isinstance(args[0].value, str):
                    m = re.search(rf"(?:^|\.){re.escape(stem)}\.([A-Za-z_][A-Za-z0-9_]*)$", args[0].value)
                    if m:
                        patched.add(m.group(1))
    return ext_refs, patched


def _is_local_import(imp: ImportBinding, src_dir: Path, ws_root: Path) -> bool:
    if imp.level > 0:
        return True
    if not imp.module or imp.module in _SKIP_STD_REEXPORT_MODS or imp.module.startswith("typing"):
        return False
    top = imp.module.split(".")[0]
    return any((base / top).is_dir() or (base / f"{top}.py").is_file() for base in (src_dir, src_dir.parent, ws_root))


def analyze_parity(analysis: ModuleAnalysis) -> ParityPlan:
    src_path = analysis.path.resolve()
    stem = src_path.stem
    ws_root = _find_workspace_root(src_path)
    ext_refs: Set[str] = set()
    patched: Set[str] = set()

    for root, dirs, files in os.walk(ws_root, followlinks=False):
        dirs[:] = [d for d in dirs if d not in _IGNORE_SCAN_DIRS and not d.startswith("result-")]
        for fn in files:
            if fn.endswith(".py") and (Path(root) / fn).resolve() != src_path:
                r, p = _scan_file_for_refs_and_patches(Path(root) / fn, stem)
                ext_refs.update(r)
                patched.update(p)

    explicit_all = _extract_monolith_all(analysis)
    unit_defs = set(analysis.symbol_to_uid.keys())
    reexported: List[str] = []
    seen_reexp: Set[str] = set()

    for imp in analysis.imports:
        if imp.is_future or imp.module in _SKIP_STD_REEXPORT_MODS:
            continue
        local_flag = _is_local_import(imp, src_path.parent, ws_root)
        for al in imp.aliases:
            name = al.local_name
            if name in unit_defs or name in seen_reexp:
                continue
            if name in explicit_all or name in ext_refs or name in patched or (local_flag and not name.startswith("_")):
                seen_reexp.add(name)
                reexported.append(name)

    monkey_targets = set(patched) | set(reexported)
    warnings: List[str] = []
    if reexported:
        warnings.append(f"[PARITY] Re-exporting {len(reexported)} imported symbol(s) in {stem}_components/reexports.py: {', '.join(sorted(reexported))}")
    if patched:
        warnings.append(f"[MONKEYPATCH] Routing intra-leaf calls via parent proxy for: {', '.join(sorted(patched))}")
    return ParityPlan(root_stem=stem, reexported_imports=sorted(reexported), monkeypatch_targets=monkey_targets, external_refs=ext_refs, warnings=warnings)


def _collect_patch_load_offsets(src: str, target_syms: Set[str]) -> List[Tuple[int, int, int, int, str, str]]:
    if not target_syms:
        return []
    tree = ast.parse(src)
    hits: List[Tuple[int, int, int, int, str, str]] = []
    raw_lines = src.splitlines(keepends=True)

    def _visit(node: ast.AST, locals_stack: Set[str], in_fstr_quote: str) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            fn_locals = locals_stack | _collect_local_bindings(node)
            for stmt in node.body:
                _visit(stmt, fn_locals, in_fstr_quote)
            return
        if isinstance(node, ast.Lambda):
            l_locals = locals_stack | {a.arg for a in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs)}
            if node.args.vararg:
                l_locals.add(node.args.vararg.arg)
            if node.args.kwarg:
                l_locals.add(node.args.kwarg.arg)
            _visit(node.body, l_locals, in_fstr_quote)
            return
        if isinstance(node, ast.JoinedStr):
            q = "'"
            if node.lineno and node.col_offset is not None:
                seg = raw_lines[node.lineno - 1].encode("utf-8")[node.col_offset : node.col_offset + 4].decode("utf-8", errors="ignore")
                q = '"' if "'" in seg else "'"
            for v in node.values:
                _visit(v, locals_stack, q)
            return
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            if node.id in target_syms and node.id not in locals_stack and locals_stack:
                if node.lineno and node.end_lineno and node.col_offset is not None and node.end_col_offset is not None:
                    hits.append((node.lineno, node.col_offset, node.end_lineno, node.end_col_offset, node.id, in_fstr_quote or '"'))
            return
        for child in ast.iter_child_nodes(node):
            _visit(child, locals_stack, in_fstr_quote)

    for top in tree.body:
        if isinstance(top, (ast.FunctionDef, ast.AsyncFunctionDef)):
            _visit(top, set(), "")
        elif isinstance(top, ast.ClassDef):
            for item in top.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    _visit(item, set(), "")
    return hits


def rewrite_monkeypatch_calls(src: str, target_syms: Set[str], root_stem: str) -> str:
    hits = _collect_patch_load_offsets(src, target_syms)
    if not hits:
        return src
    line_bytes = [ln.encode("utf-8") for ln in src.splitlines(keepends=True)]
    for ln, col, end_ln, end_col, sym, q in sorted(hits, key=lambda h: (h[0], h[1]), reverse=True):
        if ln == end_ln:
            raw_ln = line_bytes[ln - 1]
            line_bytes[ln - 1] = raw_ln[:col] + f"_nex_resolve_patched({q}{sym}{q}, {sym})".encode("utf-8") + raw_ln[end_col:]
    rewritten = b"".join(line_bytes).decode("utf-8")
    helper = (
        "\nimport sys as _nex_sys\nfrom typing import Any as _NexAny\n\n"
        "def _nex_resolve_patched(sym: str, fallback: _NexAny) -> _NexAny:\n"
        "    pkg = __package__ or ''\n"
        f"    marker = '.{root_stem}_components'\n"
        "    if marker in pkg:\n"
        f"        parent_mod = pkg.split(marker, 1)[0] + '.{root_stem}'\n"
        f"    elif pkg.startswith('{root_stem}_components'):\n"
        f"        parent_mod = '{root_stem}'\n"
        "    else:\n        return fallback\n"
        "    mod = _nex_sys.modules.get(parent_mod)\n"
        "    return mod.__dict__.get(sym, fallback) if mod is not None else fallback\n"
    )
    idx = rewritten.find("\n\n")
    out = rewritten[:idx + 1] + helper + rewritten[idx + 1:] if idx != -1 else helper + rewritten
    try:
        ast.parse(out)
        return out
    except SyntaxError:
        return src
