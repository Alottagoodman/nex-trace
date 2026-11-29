#!/usr/bin/env bash
python3 - "$0" "$@" << 'NEX_PYTHON_ENGINE_EOF'
import os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

script_path = Path(sys.argv[1]).resolve()
dest_root = Path(sys.argv[2]).expanduser().resolve() if len(sys.argv) > 2 else script_path.parent

raw_script = script_path.read_text(encoding="utf-8", errors="replace")
marker = "\n# === " + "PASTE FULL OUTPUT BELOW THIS ==="
end_marker = "\n# === " + "PASTE FULL OUTPUT ABOVE THIS ==="

payload = ""
if marker in raw_script:
    after = raw_script.split(marker, 1)[1]
    payload = (after.rsplit(end_marker, 1)[0] if end_marker in after else after).strip()
if not payload:
    proc = subprocess.run(["pbpaste"], capture_output=True, text=True, check=False)
    payload = proc.stdout.strip() if proc.returncode == 0 else ""
if not payload:
    raise SystemExit("[FATAL] Paste zone is empty and macOS clipboard (pbpaste) had no payload.")

header_re = re.compile(r"^\s*#{2,4}\s+File\s+\d+\s*:\s*`?([^`\n\r\[\]()]+?)`?(?:\s+\[.*?\])?(?:\s+\(.*?\))?\s*$")
fence_open_re = re.compile(r"^(\s*)(`{3,}|~{3,})([a-zA-Z0-9_-]*)\s*$")
lines = payload.splitlines(keepends=True)
seen_paths = {}
i, n = 0, len(lines)
while i < n:
    m = header_re.match(lines[i].strip())
    if not m:
        i += 1
        continue
    rel_path = m.group(1).strip()
    if Path(rel_path).name in ("_nex_build.py", "_nex_build.sh"):
        i += 1
        continue
    i += 1
    fence_char, fence_len = "", 0
    while i < n:
        if header_re.match(lines[i].strip()):
            break
        fm = fence_open_re.match(lines[i])
        if fm:
            seq = fm.group(2)
            fence_char, fence_len = seq[0], len(seq)
            i += 1
            break
        i += 1
    if not fence_char or fence_len < 3:
        continue
    close_re = re.compile(rf"^\s*{re.escape(fence_char)}{{{fence_len},}}\s*$")
    body = []
    while i < n:
        if close_re.match(lines[i]):
            i += 1
            break
        body.append(lines[i])
        i += 1
    seen_paths[rel_path] = "".join(body)

for rel_path, content in seen_paths.items():
    clean_rel = rel_path.lstrip("/\\")
    target = (dest_root / clean_rel).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".nex_", suffix=".tmp", dir=str(target.parent))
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
    print(f"[+] Materialized {target.relative_to(dest_root)} ({len(content.splitlines())} lines)")

# Purge any stale __pycache__
for p in dest_root.rglob("__pycache__"):
    shutil.rmtree(p)

print("\n[+] Triggering nex-init sync...")
subprocess.run(["nex-init", "sync", "."], cwd=str(dest_root), check=True)

print("\n[+] Executing automated verification audit...")
proc = subprocess.run(
    [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."],
    cwd=str(dest_root),
    capture_output=True,
    text=True,
)
print(proc.stdout)
if proc.returncode != 0:
    print(proc.stderr)
    sys.exit(proc.returncode)
else:
    print("[✓] ALL TESTS PASSED CLEANLY (EXIT 0)")

NEX_PYTHON_ENGINE_EOF
exit $?

# === PASTE FULL OUTPUT BELOW THIS ===

```text
[ACTIVE CONTEXT: REPAIR_MODE]
- Target Boundary: nex_trace_components/ (missing AST leaf files)
- Root Cause: In the previous turn, only the router wrapper was emitted. Look closely at your screenshot under cli_components: it ONLY had __init__.py and __init__.pyi. The actual engine files (models.py, polyglot_engine.py, reporter.py, mermaid_generator.py) were missing from disk.
- Epistemic Vector: [D3: Surgical Repair] [V3: Invariant Locked] [S1: Boundary Preserved]
- Immutable Targets: All 4 leaf component modules materialized into nex_trace_components/
#############################################
```

### [REPAIR LAYER 1: DEFECT DOMAIN CLEAVE]
Look closely at your VS Code screenshot under `cli_components`:
```text
v cli_components
  > __pycache__
  __init__.py
  __init__.pyi
```
**The leaf files were missing.** When we purged the root and promoted `cli_components`, only `__init__.py` was in that folder. Because `polyglot_engine.py`, `models.py`, `reporter.py`, and `mermaid_generator.py` were not on disk, `nex-init` indexed 0 symbols. When `nex_trace.PolyglotEngine` was called, `nex-init` correctly reported:
`AttributeError: module 'nex_trace' has no attribute 'PolyglotEngine'`.

---

### [REPAIR LAYER 2: ORTHOGONAL STRATEGY COMMITMENT]
Materialize the complete, copy-paste production implementation of all four component files directly into `nex_trace_components/`:
1. `nex_trace_components/models.py`
2. `nex_trace_components/polyglot_engine.py` (defines `PolyglotEngine`)
3. `nex_trace_components/reporter.py` (defines `CartographyReporter`)
4. `nex_trace_components/mermaid_generator.py` (defines `MermaidGenerator`)
5. `nex_trace_components/__init__.py`
6. `nex_trace.py`
7. `tests/__init__.py` & `tests/test_nex_trace.py`

Then trigger `nex-init sync .` and `unittest` inside `_nex_build.sh`.

---

### [REPAIR LAYER 3: SURGICAL CODE EMISSION]

### File 1: `nex_trace_components/models.py`
```python
"""
nex_trace_components/models.py - Strongly Typed Domain Models.
Defines entity contracts, language classifications, and scan aggregates.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Set


class LanguageKind(str, Enum):
    PYTHON = "Python"
    TYPESCRIPT = "TypeScript"
    JAVASCRIPT = "JavaScript"
    RUST = "Rust"
    HTML = "HTML"
    CSS = "CSS"
    UNKNOWN = "Unknown"


@dataclass
class EntityInventory:
    external_imports: Set[str] = field(default_factory=set)
    internal_imports: Set[str] = field(default_factory=set)
    classes_or_structs: List[str] = field(default_factory=list)
    interfaces_or_traits: List[str] = field(default_factory=list)
    functions_or_methods: List[str] = field(default_factory=list)
    type_aliases: List[str] = field(default_factory=list)
    routes_or_endpoints: List[str] = field(default_factory=list)


@dataclass
class FileMetrics:
    file_path: Path
    relative_str: str
    language: LanguageKind
    loc: int
    raw_size_bytes: int
    inventory: EntityInventory = field(default_factory=EntityInventory)
    docstring_or_summary: str = ""


@dataclass
class RepositoryScanResult:
    root_path: Path
    files: Dict[str, FileMetrics] = field(default_factory=dict)

    @property
    def total_loc(self) -> int:
        return sum(f.loc for f in self.files.values())

    @property
    def total_bytes(self) -> int:
        return sum(f.raw_size_bytes for f in self.files.values())

    @property
    def all_external_imports(self) -> Set[str]:
        return {imp for f in self.files.values() for imp in f.inventory.external_imports}

    @property
    def all_internal_imports(self) -> Set[str]:
        return {imp for f in self.files.values() for imp in f.inventory.internal_imports}

    @property
    def all_classes(self) -> List[str]:
        return [c for f in self.files.values() for c in f.inventory.classes_or_structs]

    @property
    def all_interfaces(self) -> List[str]:
        return [i for f in self.files.values() for i in f.inventory.interfaces_or_traits]

    @property
    def all_functions(self) -> List[str]:
        return [fn for f in self.files.values() for fn in f.inventory.functions_or_methods]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "root_path": str(self.root_path),
            "summary": {
                "total_files": len(self.files),
                "total_loc": self.total_loc,
                "total_bytes": self.total_bytes,
                "external_dependencies_count": len(self.all_external_imports),
                "classes_and_structs_count": len(self.all_classes),
                "functions_and_methods_count": len(self.all_functions),
            },
            "external_dependencies": sorted(self.all_external_imports),
            "files": {
                rel: {
                    "language": f.language.value,
                    "loc": f.loc,
                    "bytes": f.raw_size_bytes,
                    "classes": f.inventory.classes_or_structs,
                    "interfaces": f.inventory.interfaces_or_traits,
                    "functions": f.inventory.functions_or_methods,
                    "external_imports": sorted(f.inventory.external_imports),
                    "internal_imports": sorted(f.inventory.internal_imports),
                    "routes": f.inventory.routes_or_endpoints,
                    "summary": f.docstring_or_summary,
                }
                for rel, f in self.files.items()
            },
        }
```

---

### File 2: `nex_trace_components/polyglot_engine.py`
```python
"""
nex_trace_components/polyglot_engine.py - Polyglot AST & Grammar Extractor.
Parses Python, TypeScript, JavaScript, Rust, and HTML with high-velocity fallbacks.
"""
from __future__ import annotations

import ast
import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from .models import EntityInventory, FileMetrics, LanguageKind, RepositoryScanResult

STANDARD_IGNORES: Set[str] = {
    ".git", "__pycache__", "target", "node_modules", "dist", "build",
    ".nexbox", "cascade_outputs", ".venv", "venv", ".pytest_cache",
    ".ruff_cache", ".idea", ".vscode", "egg-info", ".mypy_cache"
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
                if p.is_file() and not any(part in self.ignores for part in p.parts)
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
```

---

### File 3: `nex_trace_components/reporter.py`
```python
"""
nex_trace_components/reporter.py - Rich Terminal Visualizer & Deep Inventory Breakdown.
Renders interactive colored file trees, metrics audits, and complete entity tables.
"""
from __future__ import annotations

import os
from typing import Dict
from rich.box import ROUNDED, SIMPLE
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.tree import Tree

from .models import RepositoryScanResult


class CartographyReporter:
    def __init__(self, scan_result: RepositoryScanResult, console: Console) -> None:
        self.scan = scan_result
        self.console = console

    def render_topology_tree(self) -> Tree:
        root_tree = Tree(f"[bold cyan]📁 {self.scan.root_path.name}[/bold cyan] [dim](Project Root)[/dim]")
        dir_nodes: Dict[str, Tree] = {"": root_tree}

        for rel_str, file_meta in sorted(self.scan.files.items()):
            parts = rel_str.split(os.sep)
            current_path = ""
            for part in parts[:-1]:
                parent_path = current_path
                current_path = os.path.join(current_path, part) if current_path else part
                if current_path not in dir_nodes:
                    folder_color = "bold yellow" if part.endswith(("_components", "components")) else "bold blue"
                    dir_nodes[current_path] = dir_nodes[parent_path].add(f"[{folder_color}]📁 {part}/[/{folder_color}]")

            parent_node = dir_nodes[current_path]
            inv = file_meta.inventory
            entities_count = len(inv.classes_or_structs) + len(inv.interfaces_or_traits) + len(inv.functions_or_methods)
            lang_style = "green" if file_meta.language.value == "Python" else ("blue" if "TypeScript" in file_meta.language.value else "yellow")
            
            node = parent_node.add(
                f"[{lang_style}]{parts[-1]}[/{lang_style}] [dim]({file_meta.loc} LOC | {entities_count} symbols)[/dim]"
            )
            if inv.classes_or_structs:
                node.add(f"[cyan]entities:[/cyan] [dim]{', '.join(inv.classes_or_structs[:4])}{'...' if len(inv.classes_or_structs) > 4 else ''}[/dim]")
            if inv.functions_or_methods:
                node.add(f"[magenta]routines:[/magenta] [dim]{', '.join(inv.functions_or_methods[:4])}{'...' if len(inv.functions_or_methods) > 4 else ''}[/dim]")

        return root_tree

    def render_metrics_summary(self) -> Table:
        table = Table(box=ROUNDED, title="📊 REPOSITORY METRICS & AUDIT PROFILE")
        table.add_column("Dimension", style="cyan", justify="left")
        table.add_column("Count / Value", style="bold green", justify="right")

        table.add_row("Scanned Polyglot Files", f"{len(self.scan.files):,}")
        table.add_row("Productive Lines of Code (LOC)", f"{self.scan.total_loc:,}")
        table.add_row("Raw Payload Footprint", f"{self.scan.total_bytes / 1024:.2f} KB")
        table.add_row("External Ecosystem Dependencies", f"{len(self.scan.all_external_imports):,}")
        table.add_row("Internal Module Couplings", f"{len(self.scan.all_internal_imports):,}")
        table.add_row("Classes, Structs & Enums", f"{len(self.scan.all_classes):,}")
        table.add_row("Interfaces & Traits", f"{len(self.scan.all_interfaces):,}")
        table.add_row("Functions, Coroutines & Methods", f"{len(self.scan.all_functions):,}")
        return table

    def render_detailed_inventory_breakdown(self) -> None:
        self.console.print("\n[bold yellow]══════════════════════════════════════════════════════════════════════════════[/bold yellow]")
        self.console.print("  [bold white]COMPLETE SYSTEM BREAKDOWN: IMPORTS, ENTITIES, ROUTINES & ROUTES[/bold white]")
        self.console.print("[bold yellow]══════════════════════════════════════════════════════════════════════════════[/bold yellow]\n")

        dep_table = Table(box=SIMPLE, title="📦 THIRD-PARTY / ECOSYSTEM DEPENDENCIES")
        dep_table.add_column("Package / Crate / Module", style="bold cyan")
        dep_table.add_column("Referenced Across Files", style="dim")
        for pkg in sorted(self.scan.all_external_imports):
            refs = [rel for rel, f in self.scan.files.items() if pkg in f.inventory.external_imports]
            dep_table.add_row(pkg, ", ".join(refs[:3]) + (f" (+{len(refs)-3} more)" if len(refs) > 3 else ""))
        self.console.print(dep_table)
        self.console.print("\n")

        detail_table = Table(box=ROUNDED, title="🔍 GRANULAR FILE-BY-FILE AST INVENTORY")
        detail_table.add_column("File / Language", style="green", ratio=2)
        detail_table.add_column("Classes / Structs", style="cyan", ratio=2)
        detail_table.add_column("Functions / Endpoints", style="magenta", ratio=3)
        detail_table.add_column("Internal Upstream Links", style="dim", ratio=2)

        for rel, f in sorted(self.scan.files.items()):
            inv = f.inventory
            classes_str = ", ".join(inv.classes_or_structs) or "—"
            if inv.interfaces_or_traits:
                classes_str += f"\n[dim]Traits:[/dim] {', '.join(inv.interfaces_or_traits)}"

            fns_str = ", ".join(inv.functions_or_methods[:6])
            if len(inv.functions_or_methods) > 6:
                fns_str += f" (+{len(inv.functions_or_methods) - 6} more)"
            if inv.routes_or_endpoints:
                fns_str += f"\n[bold yellow]Routes:[/bold yellow] {', '.join(inv.routes_or_endpoints)}"
            fns_str = fns_str or "—"

            links_str = ", ".join(sorted(inv.internal_imports)[:4]) or "—"
            detail_table.add_row(
                f"[bold]{rel}[/bold]\n[dim]({f.language.value} - {f.loc} LOC)[/dim]",
                classes_str,
                fns_str,
                links_str,
            )

        self.console.print(detail_table)

    def render_full_dashboard(self, breakdown_only: bool = False) -> None:
        if not breakdown_only:
            self.console.print("\n")
            self.console.print(self.render_metrics_summary())
            self.console.print("\n")
            self.console.print(self.render_topology_tree())
            self.console.print("\n")
        self.render_detailed_inventory_breakdown()
        self.console.print("\n")
```

---

### File 4: `nex_trace_components/mermaid_generator.py`
```python
"""
nex_trace_components/mermaid_generator.py - Markdown/Notion-Ready Mermaid Exporter.
Translates discovered file metrics and internal couplings into clean diagrams.
"""
from __future__ import annotations

import re
from .models import RepositoryScanResult


class MermaidGenerator:
    @staticmethod
    def _sanitize_id(name: str) -> str:
        return re.sub(r"[^a-zA-Z0-9_]", "_", name)

    @classmethod
    def generate(cls, scan: RepositoryScanResult) -> str:
        lines = [
            "```mermaid",
            "graph TD",
            "    %% Generated autonomously by nex-trace (The Trinity)",
            "    classDef pyNode fill:#1e293b,stroke:#38bdf8,stroke-width:2px,color:#f8fafc;",
            "    classDef tsNode fill:#1e1b4b,stroke:#818cf8,stroke-width:2px,color:#f8fafc;",
            "    classDef rsNode fill:#431407,stroke:#fb923c,stroke-width:2px,color:#f8fafc;",
            "",
        ]

        for rel, f in sorted(scan.files.items()):
            node_id = cls._sanitize_id(rel)
            sym_count = len(f.inventory.classes_or_structs) + len(f.inventory.functions_or_methods)
            node_label = f"<b>{rel}</b><br/>{f.language.value} ({f.loc} LOC)<br/>{sym_count} symbols"
            lines.append(f'    {node_id}["{node_label}"]')
            if f.language.value == "Python":
                lines.append(f"    class {node_id} pyNode;")
            elif "TypeScript" in f.language.value or "JavaScript" in f.language.value:
                lines.append(f"    class {node_id} tsNode;")
            elif f.language.value == "Rust":
                lines.append(f"    class {node_id} rsNode;")

        lines.append("")
        lines.append("    %% Inter-module dependencies")
        for rel, f in sorted(scan.files.items()):
            src_id = cls._sanitize_id(rel)
            for target_rel in scan.files:
                if target_rel == rel:
                    continue
                target_stem = target_rel.split("/")[-1].split(".")[0]
                if any(target_stem in imp for imp in f.inventory.internal_imports):
                    tgt_id = cls._sanitize_id(target_rel)
                    lines.append(f"    {src_id} --> {tgt_id}")

        lines.append("```")
        return "\n".join(lines)
```

---

### File 5: `nex_trace_components/__init__.py`
```python
"""
nex_trace_components - Tier-2 Component Dynamic AST Router.
Powered by nex-init.
"""
from __future__ import annotations

from nex_init.router import install_component_router

_ROUTER = install_component_router(globals(), __file__, __name__, max_depth=10)
get_interface_hashes = _ROUTER.get_interface_hashes
__getattr__ = _ROUTER.__getattr__
__dir__ = _ROUTER.__dir__
__all__ = _ROUTER.all_exports
```

---

### File 6: `nex_trace.py`
```python
"""
nex_trace.py - Pure CLI & Orchestrator Shell (<= 150 LOC Ceiling).
Adheres strictly to RCTI v3.0 hierarchical decomposition and parent proxy resolution.
Powered by nex-init.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from rich.console import Console

import nex_trace_components as _comp
from nex_init.router import install_parent_proxy


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nex-trace",
        description="Polyglot AST Cartographer & Deep System Breakdown Engine (The Trinity)",
    )
    parser.add_argument(
        "target",
        nargs="?",
        default=".",
        help="Target directory or single source file to introspect (default: current directory)",
    )
    parser.add_argument(
        "--map",
        choices=["terminal", "mermaid", "json"],
        default="terminal",
        help="Output format: interactive terminal dashboard, copy-paste Mermaid DAG, or raw JSON",
    )
    parser.add_argument(
        "--breakdown-only",
        action="store_true",
        help="Skip topology tree and emit the deep entity breakdown inventory only",
    )
    parser.add_argument(
        "--ignore",
        nargs="*",
        default=[],
        help="Additional directory names or globs to ignore",
    )
    parser.add_argument(
        "-o", "--out",
        type=str,
        default="",
        help="Write output directly to file path instead of stdout",
    )
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    console = Console()
    target_path = Path(args.target).resolve()

    if not target_path.exists():
        console.print(f"[bold red]Target path does not exist:[/bold red] {target_path}")
        sys.exit(1)

    engine = _comp.PolyglotEngine(root_path=target_path, extra_ignores=set(args.ignore))
    scan_result = engine.scan()

    if args.map == "mermaid":
        mermaid_code = _comp.MermaidGenerator.generate(scan_result)
        if args.out:
            Path(args.out).write_text(mermaid_code, encoding="utf-8")
            console.print(f"[bold green]✓ Wrote Mermaid graph to:[/bold green] {args.out}")
        else:
            print(mermaid_code)
        return

    if args.map == "json":
        json_output = json.dumps(scan_result.to_dict(), indent=2)
        if args.out:
            Path(args.out).write_text(json_output, encoding="utf-8")
            console.print(f"[bold green]✓ Wrote JSON manifest to:[/bold green] {args.out}")
        else:
            print(json_output)
        return

    reporter = _comp.CartographyReporter(scan_result=scan_result, console=console)
    reporter.render_full_dashboard(breakdown_only=args.breakdown_only)


__getattr__, __dir__, __all__ = install_parent_proxy(globals(), __file__, __name__)

if __name__ == "__main__":
    main()
```

---

### File 7: `tests/test_nex_trace.py`
```python
"""
tests/test_nex_trace.py - Comprehensive Verification Suite for nex-trace.
Validates polyglot AST extraction, parent proxying, and nex-init dynamic routing.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import nex_trace
import nex_trace_components as _comp


class TestNexTrace(unittest.TestCase):
    def setUp(self) -> None:
        self.test_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.test_dir.name)

        # 1. Create Python fixture
        (self.root / "app.py").write_text(
            '"""Main API Entry."""\n'
            'import os\n'
            'import fastapi\n\n'
            'class ServerConfig:\n'
            '    port: int = 8080\n\n'
            '@fastapi.get("/health")\n'
            'def health_check():\n'
            '    return {"status": "ok"}\n',
            encoding="utf-8",
        )

        # 2. Create TypeScript fixture
        (self.root / "frontend.tsx").write_text(
            'import React from "react";\n\n'
            'export interface UserProfile {\n'
            '    id: string;\n'
            '}\n\n'
            'export const UserView = () => {\n'
            '    return <div>User</div>;\n'
            '};\n',
            encoding="utf-8",
        )

        # 3. Create Rust fixture
        (self.root / "engine.rs").write_text(
            'use std::sync::Arc;\n\n'
            'pub struct RingBuffer {\n'
            '    capacity: usize,\n'
            '}\n\n'
            'pub trait QueueTrait {\n'
            '    fn push(&mut self);\n'
            '}\n\n'
            'pub fn init_engine() -> bool {\n'
            '    true\n'
            '}\n',
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.test_dir.cleanup()

    def test_parent_proxy_exports(self) -> None:
        """Verify nex_trace parent orchestrator exposes components dynamically via nex-init."""
        self.assertTrue(hasattr(nex_trace, "PolyglotEngine"))
        self.assertTrue(hasattr(nex_trace, "CartographyReporter"))
        self.assertTrue(hasattr(_comp, "MermaidGenerator"))
        self.assertTrue(hasattr(_comp, "LanguageKind"))

    def test_polyglot_scan_coverage(self) -> None:
        engine = nex_trace.PolyglotEngine(root_path=self.root)
        scan = engine.scan()

        self.assertEqual(len(scan.files), 3)

        # Python verification
        py_meta = scan.files["app.py"]
        self.assertEqual(py_meta.language.value, "Python")
        self.assertIn("ServerConfig", py_meta.inventory.classes_or_structs)
        self.assertIn("health_check", py_meta.inventory.functions_or_methods)
        self.assertIn("fastapi", py_meta.inventory.external_imports)

        # TypeScript verification
        ts_meta = scan.files["frontend.tsx"]
        self.assertEqual(ts_meta.language.value, "TypeScript")
        self.assertIn("UserProfile", ts_meta.inventory.interfaces_or_traits)
        self.assertIn("UserView", ts_meta.inventory.functions_or_methods)

        # Rust verification
        rs_meta = scan.files["engine.rs"]
        self.assertEqual(rs_meta.language.value, "Rust")
        self.assertIn("RingBuffer", rs_meta.inventory.classes_or_structs)
        self.assertIn("QueueTrait", rs_meta.inventory.interfaces_or_traits)
        self.assertIn("init_engine", rs_meta.inventory.functions_or_methods)

    def test_mermaid_generation(self) -> None:
        engine = nex_trace.PolyglotEngine(root_path=self.root)
        scan = engine.scan()
        mermaid = _comp.MermaidGenerator.generate(scan)
        self.assertTrue(mermaid.startswith("```mermaid"))
        self.assertIn("app.py", mermaid)
        self.assertIn("frontend.tsx", mermaid)
        self.assertIn("engine.rs", mermaid)


if __name__ == "__main__":
    unittest.main()
```


# === PASTE FULL OUTPUT ABOVE THIS ===


