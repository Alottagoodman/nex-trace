"""python_contracts.py - Typed Python Contracts, Schema Specs & AST-Verified Proxy Detection."""
from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Dict, List, Set, Tuple

from ..models import SchemaContract, SchemaFieldSpec, SemanticFileIR, SymbolContract
from .python_behavior import extract_callable_behavior, safe_unparse

_SCHEMA_BASES = {"BaseModel", "Enum", "IntEnum", "StrEnum", "TypedDict"}
_CONSTRAINT_KEYS = ("min_length", "max_length", "ge", "le", "gt", "lt", "pattern")
_RE_ENV = re.compile(r"""os\.(?:getenv|environ\.get)\(\s*['"]([A-Z0-9_]+)['"]""")
_RE_ENV_SUB = re.compile(r"""os\.environ\[\s*['"]([A-Z0-9_]+)['"]\s*\]""")


def _format_fn_sig(fn: ast.FunctionDef | ast.AsyncFunctionDef, skip_first: bool = False) -> Tuple[str, str]:
    args = fn.args
    pos_all = list(args.posonlyargs) + list(args.args)
    if skip_first and pos_all and pos_all[0].arg in ("self", "cls"):
        pos_all = pos_all[1:]
    pos_def_start = len(args.posonlyargs) + len(args.args) - len(args.defaults)
    raw_pos_all = list(args.posonlyargs) + list(args.args)
    default_by_idx = {i: safe_unparse(args.defaults[i - pos_def_start], 20) for i in range(pos_def_start, len(raw_pos_all))}
    parts: List[str] = []
    offset = 1 if (skip_first and raw_pos_all and raw_pos_all[0].arg in ("self", "cls")) else 0
    for idx, arg in enumerate(pos_all):
        real_idx = idx + offset
        ann = f":{safe_unparse(arg.annotation, 28)}" if arg.annotation else ""
        dflt = f"={default_by_idx[real_idx]}" if real_idx in default_by_idx else ""
        parts.append(f"{arg.arg}{ann}{dflt}")
    if args.vararg:
        ann = f":{safe_unparse(args.vararg.annotation, 24)}" if args.vararg.annotation else ""
        parts.append(f"*{args.vararg.arg}{ann}")
    for kw, kd in zip(args.kwonlyargs, args.kw_defaults):
        ann = f":{safe_unparse(kw.annotation, 24)}" if kw.annotation else ""
        dflt = f"={safe_unparse(kd, 20)}" if kd is not None else ""
        parts.append(f"{kw.arg}{ann}{dflt}")
    if args.kwarg:
        ann = f":{safe_unparse(args.kwarg.annotation, 24)}" if args.kwarg.annotation else ""
        parts.append(f"**{args.kwarg.arg}{ann}")
    ret = safe_unparse(fn.returns, 32) if fn.returns else ""
    return f"({', '.join(parts)})" + (f"->{ret}" if ret else ""), ret


def _extract_field_constraints(call_node: ast.AST) -> str:
    if not isinstance(call_node, ast.Call):
        return ""
    return ",".join(f"{kw.arg}={safe_unparse(kw.value, 20)}" for kw in call_node.keywords if kw.arg in _CONSTRAINT_KEYS)


def _extract_schema(cls: ast.ClassDef) -> SchemaContract | None:
    bases = [safe_unparse(b, 32) for b in cls.bases]
    decs = [safe_unparse(d, 32) for d in cls.decorator_list]
    is_dc = any("dataclass" in d for d in decs)
    if not (is_dc or any(b.split(".")[-1] in _SCHEMA_BASES or b.endswith("Enum") for b in bases)):
        return None
    extra_policy, fields, is_enum = "", [], any("Enum" in b for b in bases)
    for stmt in cls.body:
        if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            fname, ftype = stmt.target.id, safe_unparse(stmt.annotation, 36)
            if fname == "model_config" and stmt.value:
                extra_policy = safe_unparse(stmt.value, 48)
            else:
                fields.append(SchemaFieldSpec(name=fname, type_str=ftype, constraints=_extract_field_constraints(stmt.value) if stmt.value else ""))
        elif isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
            tname = stmt.targets[0].id
            if tname == "model_config":
                extra_policy = safe_unparse(stmt.value, 48)
            elif is_enum and not tname.startswith("_"):
                fields.append(SchemaFieldSpec(name=tname, type_str="enum", constraints=safe_unparse(stmt.value, 24)))
    return SchemaContract(
        name=cls.name, base_kinds=bases or (["dataclass"] if is_dc else []),
        extra_policy=extra_policy, fields=fields[:28], line_start=cls.lineno, line_end=cls.end_lineno or cls.lineno,
    )


def _infer_role(filepath: Path, content: str, is_proxy: bool, symbols: List[SymbolContract], schemas: List[SchemaContract]) -> str:
    if is_proxy:
        return "PROXY"
    if filepath.name.startswith("test_") or "tests" in filepath.parts:
        return "TEST"
    if any(s.kind == "route" for s in symbols):
        return "ROUTE"
    if "ArgumentParser" in content or "def main(" in content:
        return "CLI"
    if schemas and len(schemas) >= len(symbols):
        return "SCHEMA"
    if "__main__" in content:
        return "ENTRY"
    return "LEAF"


def extract_python_semantic(content: str, filepath: Path) -> SemanticFileIR:
    try:
        tree = ast.parse(content, filename=str(filepath))
    except SyntaxError:
        return SemanticFileIR()

    imports_map: Dict[str, List[str]] = {}
    constants: Dict[str, str] = {}
    mod_globals: Set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            for a in node.names:
                imports_map[a.asname or a.name.split(".")[0]] = [a.name, ""]
        elif isinstance(node, ast.ImportFrom):
            mod = f"{'.' * node.level}{node.module or ''}"
            for a in node.names:
                imports_map[a.asname or a.name] = [mod, a.name]
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            mod_globals.add(node.name)
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    mod_globals.add(t.id)
                    if t.id.isupper() and not t.id.startswith("_"):
                        constants[t.id] = safe_unparse(node.value, 36)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            mod_globals.add(node.target.id)
            if node.target.id.isupper() and not node.target.id.startswith("_"):
                constants[node.target.id] = safe_unparse(node.annotation, 32)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                imports_map.setdefault(a.asname or a.name.split(".")[0], [a.name, ""])
        elif isinstance(node, ast.ImportFrom):
            mod = f"{'.' * node.level}{node.module or ''}"
            for a in node.names:
                imports_map.setdefault(a.asname or a.name, [mod, a.name])

    is_proxy, proxy_target = False, ""
    if "install_component_router" in imports_map or "install_tier1_router" in imports_map:
        is_proxy, proxy_target = True, "."
    elif "install_parent_proxy" in imports_map:
        is_proxy, proxy_target = True, f"{filepath.stem}_components"

    symbols: List[SymbolContract] = []
    schemas: List[SchemaContract] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            decs = [safe_unparse(d, 36) for d in node.decorator_list]
            is_route = any(v in d for d in decs for v in ("get(", "post(", "put(", "delete(", "patch(", "route("))
            sig, ret = _format_fn_sig(node, skip_first=False)
            beh = extract_callable_behavior(node, mod_globals, imports_map)
            symbols.append(SymbolContract(
                qualname=node.name, kind="route" if is_route else ("async_fn" if isinstance(node, ast.AsyncFunctionDef) else "fn"),
                signature=sig, is_async=isinstance(node, ast.AsyncFunctionDef), decorators=decs,
                line_start=node.lineno, line_end=node.end_lineno or node.lineno, return_type=ret, **beh,  # type: ignore[arg-type]
            ))
        elif isinstance(node, ast.ClassDef):
            sc = _extract_schema(node)
            if sc is not None:
                schemas.append(sc)
            bases = ",".join(safe_unparse(b, 24) for b in node.bases)
            symbols.append(SymbolContract(
                qualname=node.name, kind="schema" if sc else "class", signature=f"({bases})" if bases else "()",
                decorators=[safe_unparse(d, 28) for d in node.decorator_list],
                line_start=node.lineno, line_end=node.end_lineno or node.lineno, direct_effects="P",
            ))
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    decs = [safe_unparse(d, 28) for d in item.decorator_list]
                    sig, ret = _format_fn_sig(item, skip_first=not any("staticmethod" in d for d in decs))
                    beh = extract_callable_behavior(item, mod_globals, imports_map)
                    symbols.append(SymbolContract(
                        qualname=f"{node.name}.{item.name}", kind="async_method" if isinstance(item, ast.AsyncFunctionDef) else "method",
                        signature=sig, is_async=isinstance(item, ast.AsyncFunctionDef), decorators=decs,
                        line_start=item.lineno, line_end=item.end_lineno or item.lineno, return_type=ret, **beh,  # type: ignore[arg-type]
                    ))

    env_keys = sorted(set(_RE_ENV.findall(content)) | set(_RE_ENV_SUB.findall(content)))
    return SemanticFileIR(
        role=_infer_role(filepath, content, is_proxy, symbols, schemas), is_proxy=is_proxy, proxy_target=proxy_target,
        symbols=symbols, schemas=schemas, imports_map=imports_map, env_keys=env_keys, constants=constants,
    )