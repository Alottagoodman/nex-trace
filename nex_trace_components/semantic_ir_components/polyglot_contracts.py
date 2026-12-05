"""
nex_trace_components/semantic_ir_components/polyglot_contracts.py - TS/JS & Rust Semantic Extractor.
Uses cached Tree-Sitter CST parsers when available with deterministic regex fallback.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Set

from ..models import LanguageKind, SchemaContract, SchemaFieldSpec, SemanticFileIR, SymbolContract
from ..ts_parsers import _first_child_by_type, _get_cached_ts_parser, _node_text

_RE_CALL = re.compile(r"\b([A-Za-z_][A-Za-z0-9_.:]*)\s*\(")
_RE_TS_SIG = re.compile(r"^\s*(?:export\s+)?(async\s+)?function\s+([A-Za-z0-9_]+)\s*(\([^)]*\)(?:\s*:\s*[^\{]+)?)")
_RE_TS_ARROW = re.compile(r"^\s*(?:export\s+)?const\s+([A-Za-z0-9_]+)\s*=\s*(async\s+)?(\([^)]*\)(?:\s*:\s*[^=]+)?)\s*=>")
_RE_TS_IFC = re.compile(r"(?:export\s+)?(interface|type)\s+([A-Za-z0-9_]+)\s*(?:=\s*)?\{([^}]*)\}", re.DOTALL)
_RE_RS_SIG = re.compile(r"^\s*(pub(?:\([^)]*\))?\s+)?(async\s+)?fn\s+([A-Za-z0-9_]+)\s*(\([^)]*\)(?:\s*->\s*[^\{]+)?)")
_RE_RS_STRUCT = re.compile(r"(?:pub(?:\([^)]*\))?\s+)?(struct|enum|trait)\s+([A-Za-z0-9_]+)\s*\{([^}]*)\}", re.DOTALL)


def _infer_polyglot_effects(body: str) -> str:
    eff: Set[str] = set()
    if any(k in body for k in ("Mutex", "RwLock", "Arc<Mutex", "lock(")):
        eff.add("L")
    if any(k in body for k in ("sql", "query", "duckdb", "sqlite", "IndexedDB", "ctx.storage")):
        eff.add("D")
    if any(k in body for k in ("fs.", "readFile", "writeFile", "std::fs", "File::open")):
        eff.add("F")
    if any(k in body for k in ("fetch(", "axios", "WebSocket", "reqwest", "TcpStream")):
        eff.add("N")
    if any(k in body for k in ("spawn(", "exec(", "Command::new", "unsafe {")):
        eff.add("X")
    if any(k in body for k in ("this.", "self.", ".push(", ".set(", "mut ")):
        eff.add("M")
    return "+".join(b for b in ("L", "D", "F", "N", "X", "M") if b in eff) or "P"


def _extract_ts_cst(content: str, lang_key: str) -> SemanticFileIR | None:
    parser = _get_cached_ts_parser(lang_key)
    if parser is None:
        return None
    raw = content.encode("utf-8", errors="replace")
    tree = parser.parse(raw)  # type: ignore[attr-defined]
    symbols: List[SymbolContract] = []
    schemas: List[SchemaContract] = []
    imports_map: Dict[str, List[str]] = {}
    stack = [tree.root_node]
    while stack:
        node = stack.pop()
        nt = node.type
        ls, le = node.start_point[0] + 1, node.end_point[0] + 1
        if nt == "import_statement":
            src_n = _first_child_by_type(node, ("string",))
            if src_n:
                mod = _node_text(src_n, raw).strip("'\"")
                for m in re.finditer(r"\b([A-Za-z_][A-Za-z0-9_]*)\b", _node_text(node, raw).split("from")[0]):
                    if m.group(1) not in ("import", "type", "as", "default"):
                        imports_map[m.group(1)] = [mod, m.group(1)]
        elif nt in ("interface_declaration", "type_alias_declaration"):
            ident = _first_child_by_type(node, ("type_identifier", "identifier"))
            if ident:
                name = _node_text(ident, raw)
                txt = _node_text(node, raw)
                fields = [
                    SchemaFieldSpec(name=ln.split(":")[0].strip(" ?;"), type_str=ln.split(":", 1)[1].strip(" ;"))
                    for ln in txt.splitlines() if ":" in ln and not ln.strip().startswith(("type ", "interface ", "export "))
                ]
                schemas.append(SchemaContract(name=name, base_kinds=[nt.split("_")[0]], fields=fields[:20], line_start=ls, line_end=le))
        elif nt == "function_declaration":
            ident = _first_child_by_type(node, ("identifier",))
            if ident:
                txt = _node_text(node, raw)
                hdr = txt.split("{", 1)[0].strip()
                sig = hdr[hdr.find("("):] if "(" in hdr else "()"
                calls = [c for c in _RE_CALL.findall(txt) if c != _node_text(ident, raw)][:18]
                symbols.append(SymbolContract(
                    qualname=_node_text(ident, raw), kind="async_fn" if hdr.startswith("async") else "fn",
                    signature=" ".join(sig.split())[:80], is_async=hdr.startswith("async"),
                    line_start=ls, line_end=le, calls=calls, direct_effects=_infer_polyglot_effects(txt),
                ))
        elif nt == "variable_declarator":
            val = node.child_by_field_name("value")
            nm = node.child_by_field_name("name")
            if val is not None and nm is not None and val.type in ("arrow_function", "function_expression"):
                txt = _node_text(val, raw)
                hdr = txt.split("=>", 1)[0].split("{", 1)[0].strip()
                calls = _RE_CALL.findall(txt)[:18]
                symbols.append(SymbolContract(
                    qualname=_node_text(nm, raw), kind="async_fn" if hdr.startswith("async") else "fn",
                    signature=" ".join(hdr.split())[:80], is_async=hdr.startswith("async"),
                    line_start=ls, line_end=le, calls=calls, direct_effects=_infer_polyglot_effects(txt),
                ))
        stack.extend(reversed(node.children))
    return SemanticFileIR(role="LEAF", symbols=symbols, schemas=schemas, imports_map=imports_map)


def _extract_rust_cst(content: str) -> SemanticFileIR | None:
    parser = _get_cached_ts_parser("rust")
    if parser is None:
        return None
    raw = content.encode("utf-8", errors="replace")
    tree = parser.parse(raw)  # type: ignore[attr-defined]
    symbols: List[SymbolContract] = []
    schemas: List[SchemaContract] = []
    stack = [tree.root_node]
    while stack:
        node = stack.pop()
        nt = node.type
        ls, le = node.start_point[0] + 1, node.end_point[0] + 1
        if nt in ("struct_item", "enum_item", "trait_item"):
            ident = _first_child_by_type(node, ("type_identifier",))
            if ident:
                txt = _node_text(node, raw)
                fields = [
                    SchemaFieldSpec(name=ln.split(":")[0].replace("pub ", "").strip(), type_str=ln.split(":", 1)[1].strip(" ,"))
                    for ln in txt.splitlines() if ":" in ln and not ln.strip().startswith(("//", "pub struct", "struct"))
                ]
                schemas.append(SchemaContract(name=_node_text(ident, raw), base_kinds=[nt.split("_")[0]], fields=fields[:20], line_start=ls, line_end=le))
        elif nt == "function_item":
            ident = _first_child_by_type(node, ("identifier",))
            if ident:
                txt = _node_text(node, raw)
                hdr = txt.split("{", 1)[0].strip()
                sig = hdr[hdr.find("("):] if "(" in hdr else "()"
                calls = [c for c in _RE_CALL.findall(txt) if c != _node_text(ident, raw)][:18]
                symbols.append(SymbolContract(
                    qualname=_node_text(ident, raw), kind="async_fn" if "async fn" in hdr else "fn",
                    signature=" ".join(sig.split())[:80], is_async="async fn" in hdr,
                    line_start=ls, line_end=le, calls=calls, direct_effects=_infer_polyglot_effects(txt),
                ))
        stack.extend(reversed(node.children))
    return SemanticFileIR(role="LEAF", symbols=symbols, schemas=schemas)


def extract_polyglot_semantic(content: str, lang: LanguageKind, filepath: Path) -> SemanticFileIR:
    if lang in (LanguageKind.TYPESCRIPT, LanguageKind.JAVASCRIPT):
        lk = "javascript" if lang == LanguageKind.JAVASCRIPT else ("tsx" if filepath.suffix.lower() == ".tsx" else "typescript")
        cst_res = _extract_ts_cst(content, lk)
        if cst_res is not None:
            return cst_res
        schemas = [
            SchemaContract(name=m.group(2), base_kinds=[m.group(1)], fields=[
                SchemaFieldSpec(name=ln.split(":")[0].strip(" ?;"), type_str=ln.split(":", 1)[1].strip(" ;"))
                for ln in m.group(3).splitlines() if ":" in ln
            ][:20])
            for m in _RE_TS_IFC.finditer(content)
        ]
        symbols = [
            SymbolContract(qualname=m.group(2), kind="async_fn" if m.group(1) else "fn", signature=" ".join(m.group(3).split())[:80], is_async=bool(m.group(1)), direct_effects=_infer_polyglot_effects(content))
            for m in _RE_TS_SIG.finditer(content)
        ] + [
            SymbolContract(qualname=m.group(1), kind="async_fn" if m.group(2) else "fn", signature=" ".join(m.group(3).split())[:80], is_async=bool(m.group(2)), direct_effects=_infer_polyglot_effects(content))
            for m in _RE_TS_ARROW.finditer(content)
        ]
        return SemanticFileIR(role="LEAF", symbols=symbols, schemas=schemas)

    if lang == LanguageKind.RUST:
        cst_res = _extract_rust_cst(content)
        if cst_res is not None:
            return cst_res
        schemas = [
            SchemaContract(name=m.group(2), base_kinds=[m.group(1)], fields=[
                SchemaFieldSpec(name=ln.split(":")[0].replace("pub ", "").strip(), type_str=ln.split(":", 1)[1].strip(" ,"))
                for ln in m.group(3).splitlines() if ":" in ln
            ][:20])
            for m in _RE_RS_STRUCT.finditer(content)
        ]
        symbols = [
            SymbolContract(qualname=m.group(3), kind="async_fn" if m.group(2) else "fn", signature=" ".join(m.group(4).split())[:80], is_async=bool(m.group(2)), direct_effects=_infer_polyglot_effects(content))
            for m in _RE_RS_SIG.finditer(content)
        ]
        return SemanticFileIR(role="LEAF", symbols=symbols, schemas=schemas)

    return SemanticFileIR(role="ASSET")
