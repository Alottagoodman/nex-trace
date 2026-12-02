"""
nex_trace_components/ts_parsers.py - Tree-Sitter CST Parsers with Zero-Dep Regex Fallback.
Eliminates comment/string false positives when `nex-trace[fast]` is installed.
"""
from __future__ import annotations

import re
from typing import Dict, Optional, Tuple

from .models import EntityInventory

try:
    from tree_sitter_language_pack import get_parser as _ts_get_parser
    TREE_SITTER_AVAILABLE = True
except ImportError:
    _ts_get_parser = None
    TREE_SITTER_AVAILABLE = False

_PARSER_CACHE: Dict[str, object] = {}

_RE_RS_USE = re.compile(r"^\s*use\s+([^;]+);", re.MULTILINE)
_RE_RS_STRUCT = re.compile(r"^\s*pub(?:\(.*?\))?\s+struct\s+([A-Za-z0-9_]+)", re.MULTILINE)
_RE_RS_ENUM = re.compile(r"^\s*pub(?:\(.*?\))?\s+enum\s+([A-Za-z0-9_]+)", re.MULTILINE)
_RE_RS_TRAIT = re.compile(r"^\s*pub(?:\(.*?\))?\s+trait\s+([A-Za-z0-9_]+)", re.MULTILINE)
_RE_RS_FN = re.compile(r"^\s*pub(?:\(.*?\))?\s+(?:async\s+)?fn\s+([A-Za-z0-9_]+)", re.MULTILINE)

_RE_TS_IMPORT = re.compile(r"""(?:import|from)\s+['"]([^'"]+)['"]""", re.MULTILINE)
_RE_TS_CLASS = re.compile(r"^\s*(?:export\s+)?(?:default\s+)?class\s+([A-Za-z0-9_]+)", re.MULTILINE)
_RE_TS_INTERFACE = re.compile(r"^\s*(?:export\s+)?interface\s+([A-Za-z0-9_]+)", re.MULTILINE)
_RE_TS_TYPE = re.compile(r"^\s*(?:export\s+)?type\s+([A-Za-z0-9_]+)", re.MULTILINE)
_RE_TS_FN = re.compile(r"^\s*(?:export\s+)?(?:async\s+)?function\s+([A-Za-z0-9_]+)", re.MULTILINE)
_RE_TS_CONST_FN = re.compile(r"^\s*(?:export\s+)?const\s+([A-Za-z0-9_]+)\s*=\s*(?:async\s*)?\([^)]*\)\s*=>", re.MULTILINE)


def _get_cached_ts_parser(lang_key: str) -> Optional[object]:
    if not TREE_SITTER_AVAILABLE or _ts_get_parser is None:
        return None
    if lang_key not in _PARSER_CACHE:
        try:
            _PARSER_CACHE[lang_key] = _ts_get_parser(lang_key)
        except Exception:
            _PARSER_CACHE[lang_key] = None
    return _PARSER_CACHE[lang_key]


def _node_text(node: object, raw: bytes) -> str:
    return raw[node.start_byte:node.end_byte].decode("utf-8", errors="replace")  # type: ignore[attr-defined]


def _first_child_by_type(node: object, types: Tuple[str, ...]) -> Optional[object]:
    for ch in node.children:  # type: ignore[attr-defined]
        if ch.type in types:
            return ch
    return None


def parse_typescript_cst(content: str, is_tsx: bool = False, is_js: bool = False) -> Tuple[EntityInventory, str]:
    lang_key = "javascript" if is_js else ("tsx" if is_tsx else "typescript")
    parser = _get_cached_ts_parser(lang_key)
    if parser is None:
        return _parse_typescript_regex(content)

    raw = content.encode("utf-8", errors="replace")
    tree = parser.parse(raw)  # type: ignore[attr-defined]
    inv = EntityInventory()
    stack = [tree.root_node]
    while stack:
        node = stack.pop()
        ntype = node.type
        if ntype == "import_statement":
            src_node = _first_child_by_type(node, ("string",))
            if src_node is not None:
                imp = _node_text(src_node, raw).strip("'\"")
                if imp.startswith("."):
                    inv.internal_imports.add(imp)
                elif imp:
                    inv.external_imports.add(imp.split("/")[0])
        elif ntype == "class_declaration":
            ident = _first_child_by_type(node, ("type_identifier", "identifier"))
            if ident is not None:
                inv.classes_or_structs.append(_node_text(ident, raw))
        elif ntype == "interface_declaration":
            ident = _first_child_by_type(node, ("type_identifier", "identifier"))
            if ident is not None:
                inv.interfaces_or_traits.append(_node_text(ident, raw))
        elif ntype == "type_alias_declaration":
            ident = _first_child_by_type(node, ("type_identifier", "identifier"))
            if ident is not None:
                inv.type_aliases.append(_node_text(ident, raw))
        elif ntype == "function_declaration":
            ident = _first_child_by_type(node, ("identifier",))
            if ident is not None:
                inv.functions_or_methods.append(_node_text(ident, raw))
        elif ntype == "variable_declarator":
            val = node.child_by_field_name("value")
            name_n = node.child_by_field_name("name")
            if val is not None and name_n is not None and val.type in ("arrow_function", "function_expression"):
                inv.functions_or_methods.append(_node_text(name_n, raw))
        stack.extend(reversed(node.children))
    return inv, ""


def _parse_typescript_regex(content: str) -> Tuple[EntityInventory, str]:
    inv = EntityInventory()
    for imp in _RE_TS_IMPORT.findall(content):
        if imp.startswith("."):
            inv.internal_imports.add(imp)
        else:
            inv.external_imports.add(imp.split("/")[0])
    inv.classes_or_structs.extend(_RE_TS_CLASS.findall(content))
    inv.interfaces_or_traits.extend(_RE_TS_INTERFACE.findall(content))
    inv.type_aliases.extend(_RE_TS_TYPE.findall(content))
    inv.functions_or_methods.extend(_RE_TS_FN.findall(content))
    inv.functions_or_methods.extend(_RE_TS_CONST_FN.findall(content))
    return inv, ""


def parse_rust_cst(content: str) -> Tuple[EntityInventory, str]:
    parser = _get_cached_ts_parser("rust")
    if parser is None:
        return _parse_rust_regex(content)

    raw = content.encode("utf-8", errors="replace")
    tree = parser.parse(raw)  # type: ignore[attr-defined]
    inv = EntityInventory()
    stack = [tree.root_node]
    while stack:
        node = stack.pop()
        ntype = node.type
        if ntype == "use_declaration":
            txt = _node_text(node, raw).removeprefix("use").rstrip(";").strip()
            root_crate = txt.split("::")[0].strip()
            if root_crate in ("crate", "super", "self"):
                inv.internal_imports.add(root_crate)
            elif root_crate:
                inv.external_imports.add(root_crate)
        elif ntype in ("struct_item", "enum_item"):
            ident = _first_child_by_type(node, ("type_identifier",))
            if ident is not None:
                inv.classes_or_structs.append(_node_text(ident, raw))
        elif ntype == "trait_item":
            ident = _first_child_by_type(node, ("type_identifier",))
            if ident is not None:
                inv.interfaces_or_traits.append(_node_text(ident, raw))
        elif ntype == "function_item":
            ident = _first_child_by_type(node, ("identifier",))
            if ident is not None:
                inv.functions_or_methods.append(_node_text(ident, raw))
        stack.extend(reversed(node.children))
    return inv, ""


def _parse_rust_regex(content: str) -> Tuple[EntityInventory, str]:
    inv = EntityInventory()
    for u in _RE_RS_USE.findall(content):
        u_clean = u.strip()
        if u_clean.startswith(("crate::", "super::", "self::")):
            inv.internal_imports.add(u_clean.split("::")[0])
        else:
            inv.external_imports.add(u_clean.split("::")[0])
    inv.classes_or_structs.extend(_RE_RS_STRUCT.findall(content))
    inv.classes_or_structs.extend(_RE_RS_ENUM.findall(content))
    inv.interfaces_or_traits.extend(_RE_RS_TRAIT.findall(content))
    inv.functions_or_methods.extend(_RE_RS_FN.findall(content))
    return inv, ""
