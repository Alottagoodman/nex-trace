"""emitter.py - Per-alias import pruning, relative level bumping, reexports/monkeypatch parity, & atomic writes."""
from __future__ import annotations

import ast
import io
import os
import tempfile
import tokenize
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Set

from .analyzer import ImportBinding, ModuleAnalysis, SourceUnit
from .parity import ParityPlan, rewrite_monkeypatch_calls
from .partitioner import ComponentPlan


@dataclass
class EmitResult:
    output_dir: Path
    orchestrator_path: Path
    component_dir: Path
    files_written: List[Path]
    orchestrator_loc: int


def _atomic_write(target: Path, content: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".nexsplit_", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, target)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def _qualify_tokens_with_comp(src: str, owned_symbols: Set[str]) -> str:
    out_tokens: List[tokenize.TokenInfo] = []
    prev_tok: tokenize.TokenInfo | None = None
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type == tokenize.NAME and tok.string in owned_symbols and (prev_tok is None or prev_tok.string != "."):
            out_tokens.append(tokenize.TokenInfo(tokenize.NAME, f"_comp.{tok.string}", tok.start, tok.end, tok.line))
        else:
            out_tokens.append(tok)
        prev_tok = tok
    return tokenize.untokenize(out_tokens)


def _format_pruned_import(imp: ImportBinding, needed_names: Set[str], extra_level: int = 0) -> str | None:
    kept = [a for a in imp.aliases if a.local_name in needed_names]
    if not kept:
        return None
    alias_strs = [f"{a.full_name} as {a.asname}" if a.asname else a.full_name for a in kept]
    if imp.kind == "import":
        return f"import {', '.join(alias_strs)}"
    lvl = imp.level + extra_level if imp.level > 0 else 0
    return f"from {'.' * lvl}{imp.module or ''} import {', '.join(alias_strs)}"


def _render_reexports_file(analysis: ModuleAnalysis, reexported: List[str]) -> str:
    needed = set(reexported)
    lines: List[str] = ['"""reexports.py - Preserved top-level import bindings for proxy & monkeypatch parity."""', "from __future__ import annotations", ""]
    seen: Set[str] = set()
    for imp in analysis.imports:
        if not imp.is_future:
            line = _format_pruned_import(imp, needed, extra_level=1)
            if line and line not in seen:
                seen.add(line)
                lines.append(line)
    lines.extend(["", f"__all__ = {sorted(needed)!r}", ""])
    rendered = "\n".join(lines)
    ast.parse(rendered, filename="reexports.py")
    return rendered


def _render_component_file(
    plan: ComponentPlan, analysis: ModuleAnalysis, uid_map: Dict[int, SourceUnit], sym_owner: Dict[str, str], parity: Optional[ParityPlan] = None,
) -> str:
    lines_out: List[str] = [f'"""{plan.module_name}.py - Auto-partitioned RCTI v3.0 leaf module."""', "from __future__ import annotations"]
    if any(uid_map[uid].kind == "CAPABILITY" for uid in plan.unit_ids):
        lines_out.append("# ruff: noqa: F401")
    lines_out.append("")
    needed_names = plan.external_reads | plan.defined_symbols
    seen_imp: Set[str] = set()
    for imp in analysis.imports:
        if not imp.is_future:
            pruned_line = _format_pruned_import(imp, needed_names, extra_level=1)
            if pruned_line and pruned_line not in seen_imp:
                seen_imp.add(pruned_line)
                lines_out.append(pruned_line)
    by_sibling: Dict[str, List[str]] = {}
    for sym in sorted(plan.external_reads):
        owner = sym_owner.get(sym)
        if owner and owner != plan.module_name:
            by_sibling.setdefault(owner, []).append(sym)
    if by_sibling:
        lines_out.extend(["", *(f"from .{sib} import {', '.join(syms)}" for sib, syms in sorted(by_sibling.items()))])
    lines_out.append("")
    for uid in plan.unit_ids:
        lines_out.extend([uid_map[uid].source.strip("\r\n"), ""])
    rendered = "\n".join(lines_out).rstrip() + "\n"
    if parity is not None and parity.monkeypatch_targets:
        rendered = rewrite_monkeypatch_calls(rendered, parity.monkeypatch_targets, parity.root_stem)
    ast.parse(rendered, filename=f"{plan.module_name}.py")
    return rendered


def _render_nex_init_router() -> str:
    return (
        "from __future__ import annotations\n\nfrom nex_init.router import install_component_router\n\n"
        "_ROUTER = install_component_router(globals(), __file__, __name__, max_depth=10)\n"
        "get_interface_hashes = _ROUTER.get_interface_hashes\n__getattr__ = _ROUTER.__getattr__\n"
        "__dir__ = _ROUTER.__dir__\n__all__ = _ROUTER.all_exports\n"
    )


def _render_orchestrator(analysis: ModuleAnalysis, comp_dir_name: str, owned_symbols: Set[str], private_by_mod: Dict[str, List[str]]) -> str:
    parts: List[str] = []
    if analysis.shebang:
        parts.append(analysis.shebang)
    if analysis.docstring:
        parts.append(analysis.docstring.rstrip())
    parts.extend([
        "from __future__ import annotations", "", "import importlib", "", "from nex_init.router import install_parent_proxy", "",
        f'_comp = importlib.import_module(f"{{__package__}}.{comp_dir_name}" if __package__ else "{comp_dir_name}")',
    ])
    for mod_name, privs in sorted(private_by_mod.items()):
        mod_expr = f'f"{{__package__}}.{comp_dir_name}.{mod_name}" if __package__ else "{comp_dir_name}.{mod_name}"'
        parts.append(f"_priv_{mod_name} = importlib.import_module({mod_expr})")
        parts.extend(f"{pv} = _priv_{mod_name}.{pv}" for pv in sorted(set(privs)))
    parts.extend(["", "__getattr__, __dir__, __all__ = install_parent_proxy(globals(), __file__, __name__)"])
    if analysis.main_guard is not None:
        parts.extend(["", _qualify_tokens_with_comp(analysis.main_guard.source.strip("\r\n"), owned_symbols)])
    rendered = "\n".join(parts).rstrip() + "\n"
    ast.parse(rendered, filename=analysis.path.name)
    return rendered


def emit_rcti_package(
    analysis: ModuleAnalysis, plans: List[ComponentPlan], out_dir: Path, parity: Optional[ParityPlan] = None,
) -> EmitResult:
    stem = analysis.path.stem
    comp_dir_name = f"{stem}_components"
    comp_dir = out_dir / comp_dir_name
    uid_map = {u.uid: u for u in analysis.units}
    sym_owner: Dict[str, str] = {}
    owned_symbols: Set[str] = set()
    private_by_mod: Dict[str, List[str]] = {}
    for p in plans:
        for s in p.defined_symbols:
            sym_owner[s] = p.module_name
            owned_symbols.add(s)
            if s.startswith("_") and not s.startswith("__"):
                private_by_mod.setdefault(p.module_name, []).append(s)

    files_written: List[Path] = []
    init_path = comp_dir / "__init__.py"
    _atomic_write(init_path, _render_nex_init_router())
    files_written.append(init_path)

    if parity is not None and parity.reexported_imports:
        reexp_path = comp_dir / "reexports.py"
        _atomic_write(reexp_path, _render_reexports_file(analysis, parity.reexported_imports))
        files_written.append(reexp_path)
        for s in parity.reexported_imports:
            owned_symbols.add(s)
            if s.startswith("_") and not s.startswith("__"):
                private_by_mod.setdefault("reexports", []).append(s)

    for plan in plans:
        leaf_path = comp_dir / f"{plan.module_name}.py"
        _atomic_write(leaf_path, _render_component_file(plan, analysis, uid_map, sym_owner, parity=parity))
        files_written.append(leaf_path)

    orch_src = _render_orchestrator(analysis, comp_dir_name, owned_symbols, private_by_mod)
    orch_path = out_dir / f"{stem}.py"
    _atomic_write(orch_path, orch_src)
    files_written.append(orch_path)
    return EmitResult(out_dir, orch_path, comp_dir, files_written, len(orch_src.splitlines()))
