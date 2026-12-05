"""nex_trace_components/polyglot_engine.py - Polyglot AST & Semantic IR Scanner with BLAKE3 Cache v3."""
from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from .ignore_rules import TraceIgnorePolicy
from .models import EntityInventory, FileMetrics, LanguageKind, RepositoryScanResult, SemanticFileIR
from .semantic_ir_components.ir_serde import semantic_from_cache, semantic_to_cache
from .semantic_ir_components.polyglot_contracts import extract_polyglot_semantic
from .semantic_ir_components.python_contracts import extract_python_semantic
from .ts_parsers import parse_rust_cst, parse_typescript_cst

try:
    import blake3 as _blake3
except ImportError:
    _blake3 = None

_CACHE_VERSION = 3
STANDARD_IGNORES: Set[str] = {
    ".git", "__pycache__", "target", "node_modules", "dist", "build", ".nexbox", ".nex_trace_wal", "cascade_outputs",
    ".venv", "venv", ".pytest_cache", ".ruff_cache", ".idea", ".vscode", "egg-info", ".mypy_cache", ".direnv", ".next", ".turbo", ".wrangler", "result",
}
_EXT_MAP: Dict[str, LanguageKind] = {
    ".py": LanguageKind.PYTHON, ".ts": LanguageKind.TYPESCRIPT, ".tsx": LanguageKind.TYPESCRIPT, ".js": LanguageKind.JAVASCRIPT,
    ".jsx": LanguageKind.JAVASCRIPT, ".mjs": LanguageKind.JAVASCRIPT, ".cjs": LanguageKind.JAVASCRIPT, ".rs": LanguageKind.RUST,
    ".html": LanguageKind.HTML, ".htm": LanguageKind.HTML, ".css": LanguageKind.CSS, ".scss": LanguageKind.CSS,
}
_RE_HTML_SCRIPT = re.compile(r"""<script[^>]*src=['"]([^'"]+)['"]""", re.IGNORECASE)
_RE_HTML_LINK = re.compile(r"""<link[^>]*href=['"]([^'"]+)['"]""", re.IGNORECASE)
_RE_HTML_TITLE = re.compile(r"<title>(.*?)</title>", re.IGNORECASE | re.DOTALL)


def _digest_bytes(data: bytes) -> str:
    return _blake3.blake3(data).hexdigest() if _blake3 is not None else hashlib.sha256(data).hexdigest()


class PolyglotEngine:
    def __init__(self, root_path: Path, extra_ignores: Optional[Set[str]] = None, use_cache: bool = True, include_nested: bool = False) -> None:
        self.root_path = root_path.resolve()
        self.ignores = STANDARD_IGNORES | (extra_ignores or set())
        self.use_cache = use_cache
        self.include_nested = include_nested
        self._policy = TraceIgnorePolicy(self.root_path, extra_ignores=sorted(extra_ignores or ()), include_nested=include_nested, base_ignores=STANDARD_IGNORES)
        self._cache_path = (self.root_path if self.root_path.is_dir() else self.root_path.parent) / ".nex_trace_cache.json"

    def _determine_language(self, path: Path) -> LanguageKind:
        return _EXT_MAP.get(path.suffix.lower(), LanguageKind.UNKNOWN)

    def _parse_python(self, content: str, filepath: Path) -> Tuple[EntityInventory, str, SemanticFileIR]:
        inv = EntityInventory()
        summary = ""
        try:
            tree = ast.parse(content, filename=str(filepath))
            doc = ast.get_docstring(tree) or ""
            summary = doc.split("\n")[0].strip() if doc else ""
            for node in tree.body:
                if isinstance(node, ast.ClassDef):
                    inv.classes_or_structs.append(node.name)
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    inv.functions_or_methods.append(node.name)
                    for dec in node.decorator_list:
                        ds = ast.unparse(dec)
                        if any(v in ds for v in ("get(", "post(", "put(", "delete(", "patch(")):
                            inv.routes_or_endpoints.append(f"{node.name} [{ds}]")
                elif isinstance(node, ast.Import):
                    inv.external_imports.update(a.name.split(".")[0] for a in node.names)
                elif isinstance(node, ast.ImportFrom):
                    if node.level and node.level > 0:
                        inv.internal_imports.add(f".{node.module or ''}")
                    elif node.module:
                        rp = node.module.split(".")[0]
                        is_loc = (self.root_path / rp).is_dir() or (self.root_path / f"{rp}.py").is_file()
                        (inv.internal_imports if is_loc else inv.external_imports).add(rp)
        except Exception:
            pass
        return inv, summary, extract_python_semantic(content, filepath)

    def _parse_html(self, content: str) -> Tuple[EntityInventory, str, SemanticFileIR]:
        inv = EntityInventory()
        inv.internal_imports.update(_RE_HTML_SCRIPT.findall(content))
        inv.internal_imports.update(_RE_HTML_LINK.findall(content))
        m = _RE_HTML_TITLE.search(content)
        return inv, (f"HTML Document: {m.group(1).strip()}" if m else "HTML Page"), SemanticFileIR(role="ASSET")

    def _load_cache(self) -> Dict[str, Any]:
        if not self.use_cache or not self._cache_path.is_file():
            return {}
        try:
            return json.loads(self._cache_path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save_cache(self, cache: Dict[str, Any]) -> None:
        if not self.use_cache or not self.root_path.is_dir():
            return
        try:
            fd, tmp = tempfile.mkstemp(prefix=".ntc_", suffix=".tmp", dir=str(self._cache_path.parent))
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(cache, fh)
            os.replace(tmp, self._cache_path)
        except Exception:
            pass

    def _collect_targets(self) -> List[Path]:
        if self.root_path.is_file():
            return [self.root_path]
        targets: List[Path] = []
        for root, dirs, files in os.walk(self.root_path, followlinks=False):
            root_p = Path(root)
            dirs[:] = sorted(d for d in dirs if not self._policy.is_excluded(root_p / d, is_dir=True))
            for fn in sorted(files):
                cand = root_p / fn
                if not self._policy.is_excluded(cand, is_dir=False):
                    targets.append(cand)
        return targets

    def scan(self) -> RepositoryScanResult:
        result = RepositoryScanResult(root_path=self.root_path)
        old_cache, new_cache, cache_dirty = self._load_cache(), {}, False
        for p in self._collect_targets():
            lang = self._determine_language(p)
            if lang == LanguageKind.UNKNOWN:
                continue
            try:
                st = p.stat()
                rel = str(p.relative_to(self.root_path)) if self.root_path.is_dir() else p.name
                c = old_cache.get(rel)
                if c and c.get("v") == _CACHE_VERSION and "sem" in c and c.get("mtime_ns") == st.st_mtime_ns and c.get("size") == st.st_size:
                    inv = EntityInventory(set(c["ext"]), set(c["int"]), list(c["cls"]), list(c["ifc"]), list(c["fns"]), list(c["typ"]), list(c["rts"]))
                    result.files[rel] = FileMetrics(p, rel, lang, c["loc"], st.st_size, inv, c["sum"], semantic_from_cache(c["sem"]))
                    new_cache[rel] = c
                    continue
                raw = p.read_bytes()
                txt = raw.decode("utf-8", errors="replace")
                loc = len([ln for ln in txt.splitlines() if ln.strip() and not ln.strip().startswith(("#", "//", "/*"))])
                if lang == LanguageKind.PYTHON:
                    inv, summary, sem = self._parse_python(txt, p)
                elif lang in (LanguageKind.TYPESCRIPT, LanguageKind.JAVASCRIPT):
                    inv, summary = parse_typescript_cst(txt, is_tsx=(p.suffix.lower() == ".tsx"), is_js=(lang == LanguageKind.JAVASCRIPT))
                    sem = extract_polyglot_semantic(txt, lang, p)
                elif lang == LanguageKind.RUST:
                    inv, summary = parse_rust_cst(txt)
                    sem = extract_polyglot_semantic(txt, lang, p)
                elif lang == LanguageKind.HTML:
                    inv, summary, sem = self._parse_html(txt)
                else:
                    inv, summary, sem = EntityInventory(), "", SemanticFileIR(role="ASSET")
                result.files[rel] = FileMetrics(p, rel, lang, loc, st.st_size, inv, summary, sem)
                new_cache[rel] = {
                    "v": _CACHE_VERSION, "mtime_ns": st.st_mtime_ns, "size": st.st_size, "digest": _digest_bytes(raw),
                    "loc": loc, "sum": summary, "ext": sorted(inv.external_imports), "int": sorted(inv.internal_imports),
                    "cls": inv.classes_or_structs, "ifc": inv.interfaces_or_traits, "fns": inv.functions_or_methods,
                    "typ": inv.type_aliases, "rts": inv.routes_or_endpoints, "sem": semantic_to_cache(sem),
                }
                cache_dirty = True
            except Exception:
                pass
        if cache_dirty or len(new_cache) != len(old_cache):
            self._save_cache(new_cache)
        return result
