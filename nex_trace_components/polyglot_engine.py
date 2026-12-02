"""
nex_trace_components/polyglot_engine.py - Polyglot AST & Grammar Extractor + RCTI v3.0 Auditor.
"""
from __future__ import annotations

import ast
import os
import re
from pathlib import Path
from typing import List, Optional, Set, Tuple

from .models import EntityInventory, FileMetrics, LanguageKind, RepositoryScanResult

STANDARD_IGNORES: Set[str] = {
    ".git", "__pycache__", "target", "node_modules", "dist", "build",
    ".nexbox", "cascade_outputs", ".venv", "venv", ".pytest_cache",
    ".ruff_cache", ".idea", ".vscode", "egg-info", ".mypy_cache",
    ".direnv", ".next", ".turbo", ".wrangler", "result",
}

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

_RE_HTML_SCRIPT = re.compile(r"""<script[^>]*src=['"]([^'"]+)['"]""", re.IGNORECASE)
_RE_HTML_LINK = re.compile(r"""<link[^>]*href=['"]([^'"]+)['"]""", re.IGNORECASE)
_RE_HTML_TITLE = re.compile(r"<title>(.*?)</title>", re.IGNORECASE | re.DOTALL)


class PolyglotEngine:
    def __init__(self, root_path: Path, extra_ignores: Optional[Set[str]] = None) -> None:
        self.root_path = root_path.resolve()
        self.ignores = STANDARD_IGNORES | (extra_ignores or set())

    def _determine_language(self, path: Path) -> LanguageKind:
        ext = path.suffix.lower()
        if ext == ".py":
            return LanguageKind.PYTHON
        if ext in (".ts", ".tsx"):
            return LanguageKind.TYPESCRIPT
        if ext in (".js", ".jsx", ".mjs", ".cjs"):
            return LanguageKind.JAVASCRIPT
        if ext == ".rs":
            return LanguageKind.RUST
        if ext in (".html", ".htm"):
            return LanguageKind.HTML
        if ext in (".css", ".scss"):
            return LanguageKind.CSS
        return LanguageKind.UNKNOWN

    def _parse_python(self, content: str, filepath: Path) -> Tuple[EntityInventory, str]:
        inventory = EntityInventory()
        summary = ""
        try:
            tree = ast.parse(content, filename=str(filepath))
            summary = ast.get_docstring(tree) or ""
            summary = summary.split("\n")[0].strip() if summary else ""

            for node in tree.body:
                if isinstance(node, ast.ClassDef):
                    inventory.classes_or_structs.append(node.name)
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    inventory.functions_or_methods.append(node.name)
                    for dec in node.decorator_list:
                        dec_str = ast.unparse(dec)
                        if any(verb in dec_str for verb in ("get(", "post(", "put(", "delete(", "patch(")):
                            inventory.routes_or_endpoints.append(f"{node.name} [{dec_str}]")
                elif isinstance(node, ast.Import):
                    for a in node.names:
                        inventory.external_imports.add(a.name.split(".")[0])
                elif isinstance(node, ast.ImportFrom):
                    if node.level and node.level > 0:
                        inventory.internal_imports.add(f".{node.module or ''}")
                    elif node.module:
                        root_pkg = node.module.split(".")[0]
                        if (self.root_path / root_pkg).is_dir() or (self.root_path / f"{root_pkg}.py").is_file():
                            inventory.internal_imports.add(root_pkg)
                        else:
                            inventory.external_imports.add(root_pkg)
        except Exception:
            pass
        return inventory, summary

    def _parse_typescript(self, content: str) -> Tuple[EntityInventory, str]:
        inventory = EntityInventory()
        for imp in _RE_TS_IMPORT.findall(content):
            if imp.startswith("."):
                inventory.internal_imports.add(imp)
            else:
                inventory.external_imports.add(imp.split("/")[0])

        inventory.classes_or_structs.extend(_RE_TS_CLASS.findall(content))
        inventory.interfaces_or_traits.extend(_RE_TS_INTERFACE.findall(content))
        inventory.type_aliases.extend(_RE_TS_TYPE.findall(content))
        inventory.functions_or_methods.extend(_RE_TS_FN.findall(content))
        inventory.functions_or_methods.extend(_RE_TS_CONST_FN.findall(content))
        return inventory, ""

    def _parse_rust(self, content: str) -> Tuple[EntityInventory, str]:
        inventory = EntityInventory()
        for u in _RE_RS_USE.findall(content):
            u_clean = u.strip()
            if u_clean.startswith("crate::") or u_clean.startswith("super::"):
                inventory.internal_imports.add(u_clean.split("::")[0])
            else:
                inventory.external_imports.add(u_clean.split("::")[0])

        inventory.classes_or_structs.extend(_RE_RS_STRUCT.findall(content))
        inventory.classes_or_structs.extend(_RE_RS_ENUM.findall(content))
        inventory.interfaces_or_traits.extend(_RE_RS_TRAIT.findall(content))
        inventory.functions_or_methods.extend(_RE_RS_FN.findall(content))
        return inventory, ""

    def _parse_html(self, content: str) -> Tuple[EntityInventory, str]:
        inventory = EntityInventory()
        inventory.internal_imports.update(_RE_HTML_SCRIPT.findall(content))
        inventory.internal_imports.update(_RE_HTML_LINK.findall(content))
        title_match = _RE_HTML_TITLE.search(content)
        summary = f"HTML Document: {title_match.group(1).strip()}" if title_match else "HTML Page"
        return inventory, summary

    def scan(self) -> RepositoryScanResult:
        result = RepositoryScanResult(root_path=self.root_path)

        if self.root_path.is_file():
            scan_targets = [self.root_path]
        else:
            scan_targets = [
                p for p in sorted(self.root_path.rglob("*"))
                if p.is_file() and not any(part in self.ignores or part.startswith("result-") for part in p.parts)
            ]

        for p in scan_targets:
            lang = self._determine_language(p)
            if lang == LanguageKind.UNKNOWN:
                continue

            try:
                raw_bytes = p.stat().st_size
                content = p.read_text(encoding="utf-8", errors="replace")
                loc = len([ln for ln in content.splitlines() if ln.strip() and not ln.strip().startswith(("#", "//", "/*"))])

                if lang == LanguageKind.PYTHON:
                    inv, summary = self._parse_python(content, p)
                elif lang in (LanguageKind.TYPESCRIPT, LanguageKind.JAVASCRIPT):
                    inv, summary = self._parse_typescript(content)
                elif lang == LanguageKind.RUST:
                    inv, summary = self._parse_rust(content)
                elif lang == LanguageKind.HTML:
                    inv, summary = self._parse_html(content)
                else:
                    inv, summary = EntityInventory(), ""

                rel_str = str(p.relative_to(self.root_path)) if self.root_path.is_dir() else p.name
                result.files[rel_str] = FileMetrics(
                    file_path=p,
                    relative_str=rel_str,
                    language=lang,
                    loc=loc,
                    raw_size_bytes=raw_bytes,
                    inventory=inv,
                    docstring_or_summary=summary,
                )
            except Exception:
                pass

        return result


def audit_rcti_boundaries(scan_result: RepositoryScanResult, max_orchestrator_loc: int = 150) -> List[str]:
    """Flags parent orchestrator shells exceeding 150 LOC when paired with *_components/."""
    violations: List[str] = []
    for rel, meta in sorted(scan_result.files.items()):
        p = meta.file_path
        has_comp_dir = (
            (p.parent / f"{p.stem}_components").is_dir()
            or (p.parent / f"{p.stem}_Components").is_dir()
        )
        if has_comp_dir:
            raw_loc = len(p.read_text(encoding="utf-8", errors="replace").splitlines())
            if raw_loc > max_orchestrator_loc:
                violations.append(f"{rel}: {raw_loc} LOC > {max_orchestrator_loc} LOC orchestrator ceiling.")
    return violations