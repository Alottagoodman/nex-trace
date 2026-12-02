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

if not seen_paths:
    raise SystemExit("[FATAL] No '### File X: <path>' blocks found in payload.")

for rel_path, content in seen_paths.items():
    target = (dest_root / rel_path.lstrip("/\\")).resolve()
    target.relative_to(dest_root.resolve())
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

for p in dest_root.rglob("__pycache__"):
    shutil.rmtree(p, ignore_errors=True)

if shutil.which("nex-init"):
    subprocess.run(["nex-init", "sync", "."], cwd=str(dest_root), check=True)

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
print("[✓] ALL TESTS PASSED CLEANLY (EXIT 0)")
NEX_PYTHON_ENGINE_EOF
exit $?

# === PASTE FULL OUTPUT BELOW THIS ===

[ACTIVE CONTEXT & DETAIL TRACKER]
- Core Objective: Unify nex_split into nex_trace, wire [fast] tree-sitter/blake3, add `nex trace` / `nex split` CLIs, `--future` Y/N preview, directory SAGA WAL + `--undo`, domain-agnostic clustering, deep RCTI/cycle audit, `--map llm`, and stdio MCP server.
- Working State & Invariants: Single PyPI package `nex-trace` (`nex`, `nex-trace`, `nextrace`, `nex-split`); orchestrator <= 150 LOC; zero pymupdf/pymupdf4llm; zero-stub complete files.
- Epistemic Vector Resolved: [D3: Production Implementation] [V3: Invariant Locked] [S2: Multi-Module & PyPI Packaging] <= (Inferred from: "Ok, lets add them all in")
- Immutable Constraint Ledger:
  1. [L-01]: Bundle nex_split inside nex_trace_components/splitter/ (self-contained PyPI distribution).
  2. [L-02]: Enforce <= 150 LOC on nex_trace.py via nex-init install_parent_proxy & Tier-2/3 install_component_router.
  3. [L-03]: Wire tree-sitter-language-pack + blake3 with zero-dep fallbacks; zero pymupdf/pymupdf4llm.
- Failure Surfaces Monitored: Missing [split] optional deps (libcst/networkx), _private symbol AttributeError on parent proxy, circular imports, setuptools py-modules omission after split.
- Architectural Topology Tree:
  nex_trace/
  ├── pyproject.toml
  ├── nex_trace.py                        [ORCHESTRATOR <= 150 LOC]
  ├── nex_trace_components/
  │   ├── __init__.py                     [TIER-2 ROUTER]
  │   ├── models.py                       [PRESERVED]
  │   ├── reporter.py                     [PRESERVED]
  │   ├── mermaid_generator.py            [PRESERVED]
  │   ├── ts_parsers.py                   [LEAF: tree-sitter + regex fallback]
  │   ├── polyglot_engine.py              [LEAF: scanner + blake3 cache]
  │   ├── rcti_auditor.py                 [LEAF: <=150/<=180, cycles, stubs]
  │   ├── llm_exporter.py                 [LEAF: PageRank --map llm]
  │   ├── mcp_server.py                   [LEAF: stdio MCP JSON-RPC]
  │   ├── split_bridge.py                 [LEAF: CLI bridge to splitter]
  │   └── splitter/
  │       ├── __init__.py                 [TIER-3 ROUTER]
  │       ├── analyzer.py                 [LEAF: LibCST + AST]
  │       ├── partitioner.py              [LEAF: Domain-agnostic clustering]
  │       ├── emitter.py                  [LEAF: _private parity + atomic write]
  │       ├── subdivider.py               [LEAF: Depth-10 subdivider]
  │       ├── batch_and_wal.py            [LEAF: Dir walk, WAL --undo, --future, pyproject]
  │       └── nex_bridge.py               [LEAF: nex-init + nex-box]
  ├── tests/test_nex_trace.py
  └── _nex_build.sh
- Multi-File Manifest Lock:
  1. pyproject.toml
  2. nex_trace.py [ORCHESTRATOR SHELL]
  3. nex_trace_components/__init__.py [TIER-2 ROUTER]
  4. nex_trace_components/ts_parsers.py [LEAF]
  5. nex_trace_components/polyglot_engine.py [LEAF]
  6. nex_trace_components/rcti_auditor.py [LEAF]
  7. nex_trace_components/llm_exporter.py [LEAF]
  8. nex_trace_components/mcp_server.py [LEAF]
  9. nex_trace_components/split_bridge.py [LEAF]
  10. nex_trace_components/splitter/__init__.py [TIER-3 ROUTER]
  11. nex_trace_components/splitter/analyzer.py [LEAF]
  12. nex_trace_components/splitter/partitioner.py [LEAF]
  13. nex_trace_components/splitter/emitter.py [LEAF]
  14. nex_trace_components/splitter/subdivider.py [LEAF]
  15. nex_trace_components/splitter/batch_and_wal.py [LEAF]
  16. nex_trace_components/splitter/nex_bridge.py [LEAF]
  17. tests/test_nex_trace.py [TESTS]
  18. _nex_build.sh [MATERIALIZER]
- Preserved Untouched Dependencies:
  - nex_trace_components/models.py (AST locked: LanguageKind, EntityInventory, FileMetrics, RepositoryScanResult)
  - nex_trace_components/reporter.py (AST locked: CartographyReporter)
  - nex_trace_components/mermaid_generator.py (AST locked: MermaidGenerator)
#############################################
```

[SPENCER-BROWN INGRESS TRIAGE]
- Marked State ($A$ — `PATH_FULL`): Multi-file PyPI package unification, tree-sitter/blake3 runtime wiring, SAGA WAL rollback, and RCTI v3.0 decomposition.
- Unmarked State ($\neg A$ — `PATH_IO`): Pure conceptual discussion without disk-materializable artifacts.
- MECE Proof: $A \cap \neg A = \emptyset$ and $A \cup \neg A = \Omega$.
- Trajectory Locked: `PATH_FULL` | Depth Resolved: $K = 2$.

[DEPTH 1 ONTOLOGICAL CASCADE]
- [LAYER 1 CUT: Unified Package & CLI Topology]
  - `UNIFIED_PKG`: Move `nex_split_components` into `nex_trace_components/splitter/` and expose `nex`, `nex-trace`, `nextrace`, `nex-split` in `[project.scripts]`. ($\Phi_1$: `pip install "nex-trace[split]"` works standalone).
  - `SEPARATE_REPO`: Keep `nex_split` external. ($\Phi_2$: breaks PyPI installs; pruned).
  - Committed Branch: `[UNIFIED_PKG]`.
- [LAYER 2 CUT: Backup & Rollback State Machine]
  - `SAGA_WAL`: Store originals in `.nex_trace_wal/<run_id>/` with `manifest.json` for atomic `--undo` (optional `--keep-og`). ($\Phi_1$: zero repo clutter + reversible).
  - `INLINE_OG`: Always write `<stem>_og.py` beside source. ($\Phi_2$: pollutes git/pytest; pruned as default).
  - Committed Branch: `[SAGA_WAL]`.

[CAUSAL LEDGER & INVARIANT LOCK]
Path: `[UNIFIED_PKG -> SAGA_WAL]`
Conserved Invariants:
1. `nex_trace.py` $\le 150$ LOC; all `*_components/__init__.py` use `nex-init` 8-line routers.
2. Iterative AST/CST traversal (zero recursion stack overflow); atomic `os.replace` writes.
3. Optional `[fast]` (`tree-sitter-language-pack`, `blake3`) and `[split]` (`libcst`, `networkx`) degrade cleanly.

---

### Moving `nex_split` into `nex_trace` (Directory Mapping)
If you want to run `_nex_build.sh` inside your `nex_trace` directory, it will materialize everything automatically. Manually, the move maps as:
- `nex_split/nex_split_components/{analyzer,partitioner,emitter,subdivider,nex_bridge}.py` $\rightarrow$ `nex_trace/nex_trace_components/splitter/` (upgraded below)
- `nex_split/nex_split.py` $\rightarrow$ absorbed into `nex_trace_components/splitter/batch_and_wal.py` + `nex_trace_components/split_bridge.py`

---

### File 1: `pyproject.toml`
```toml
[build-system]
requires = ["setuptools>=61.0.0", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "nex-trace"
version = "0.3.0"
description = "Polyglot AST Cartographer, RCTI v3.0 Auditor & Autonomous Monolith Splitter"
readme = "README.md"
requires-python = ">=3.10"
license = { text = "MIT OR Apache-2.0" }
authors = [
    { name = "The Trinity", email = "inquiries@houseoflawpc.com" }
]
keywords = ["ast", "cartography", "introspection", "polyglot", "dependencies", "ai-agents", "mermaid", "rcti", "mcp"]
classifiers = [
    "Development Status :: 5 - Production/Stable",
    "Intended Audience :: Developers",
    "Programming Language :: Python :: 3",
    "Programming Language :: Python :: 3.10",
    "Programming Language :: Python :: 3.11",
    "Programming Language :: Python :: 3.12",
    "Topic :: Software Development :: Libraries :: Python Modules",
    "Topic :: Software Development :: Quality Assurance",
    "Topic :: Scientific/Engineering :: Artificial Intelligence",
]
dependencies = [
    "rich>=13.7.0",
    "nex-init>=0.2.0",
]

[project.urls]
Homepage = "https://pypi.org/project/nex-trace/"
Repository = "https://github.com/mplepage1/nex-trace"
Documentation = "https://pypi.org/project/nex-trace/"

[project.optional-dependencies]
fast = [
    "tree-sitter>=0.22.0",
    "tree-sitter-language-pack>=0.1.0",
    "blake3>=0.3.0",
]
split = [
    "libcst>=1.4.0",
    "networkx>=3.2",
]
all = [
    "tree-sitter>=0.22.0",
    "tree-sitter-language-pack>=0.1.0",
    "blake3>=0.3.0",
    "libcst>=1.4.0",
    "networkx>=3.2",
]

[project.scripts]
nex = "nex_trace:nex_main"
nex-trace = "nex_trace:main"
nextrace = "nex_trace:main"
nex-split = "nex_trace:split_main"

[tool.setuptools]
py-modules = ["nex_trace"]

[tool.setuptools.packages.find]
where = ["."]
include = ["nex_trace_components", "nex_trace_components.*"]
```

---

### File 2: `nex_trace.py`
```python
"""
nex_trace.py - Pure CLI & Orchestrator Shell (<= 150 LOC Ceiling).
Supports `nex-trace`, `nex trace`, `nex split`, `nex-split`, and `nex-trace mcp`.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from rich.console import Console

import nex_trace_components as _comp
from nex_init.router import install_parent_proxy


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nex-trace",
        description="Polyglot AST Cartographer, RCTI v3.0 Auditor & Monolith Splitter",
    )
    parser.add_argument("target", nargs="?", default=".", help="Target directory or file (or 'map')")
    parser.add_argument("extra_target", nargs="?", default=None, help="Optional path when using `nex trace map <path>`")
    parser.add_argument("--map", choices=["terminal", "mermaid", "json", "llm"], default="terminal", help="Output format")
    parser.add_argument("--token-budget", type=int, default=1200, help="Token budget for `--map llm`")
    parser.add_argument("--breakdown-only", action="store_true", help="Emit deep entity breakdown inventory only")
    parser.add_argument("--audit-rcti", action="store_true", help="Audit <=150/<=180 LOC, cycles, and stubs")
    parser.add_argument("--max-leaf-loc", type=int, default=180, help="Leaf LOC ceiling for --audit-rcti")
    parser.add_argument("--ignore", nargs="*", default=[], help="Additional directory names to ignore")
    parser.add_argument("-o", "--out", type=str, default="", help="Write output directly to file path")
    return parser


def _run_trace_cli(argv: List[str]) -> int:
    if argv and argv[0] == "split":
        return _comp.dispatch_nex_split(argv[1:])
    if argv and argv[0] == "mcp":
        _comp.run_mcp_server()
        return 0

    args = build_parser().parse_args(argv)
    console = Console()
    raw_target = args.extra_target if args.target == "map" and args.extra_target else ("." if args.target == "map" else args.target)
    target_path = Path(raw_target).resolve()

    if not target_path.exists():
        console.print(f"[bold red]Target path does not exist:[/bold red] {target_path}")
        return 1

    engine = _comp.PolyglotEngine(root_path=target_path, extra_ignores=set(args.ignore))
    scan_result = engine.scan()

    if args.audit_rcti:
        violations = _comp.audit_rcti_boundaries(scan_result, max_leaf_loc=args.max_leaf_loc)
        for v in violations:
            console.print(f"[bold red][RCTI VIOLATION][/bold red] {v}")
        if not violations:
            console.print("[bold green][VERIFIED][/bold green] All RCTI v3.0 boundaries, cycles, and stubs passed.")
        return 1 if violations else 0

    if args.map == "mermaid":
        out_txt = _comp.MermaidGenerator.generate(scan_result)
    elif args.map == "json":
        out_txt = json.dumps(scan_result.to_dict(), indent=2)
    elif args.map == "llm":
        out_txt = _comp.export_llm_context(scan_result, token_budget=args.token_budget)
    else:
        reporter = _comp.CartographyReporter(scan_result=scan_result, console=console)
        reporter.render_full_dashboard(breakdown_only=args.breakdown_only)
        return 0

    if args.out:
        Path(args.out).write_text(out_txt, encoding="utf-8")
        console.print(f"[bold green]✓ Wrote {args.map} output to:[/bold green] {args.out}")
    else:
        print(out_txt)
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    return _run_trace_cli(sys.argv[1:] if argv is None else argv)


def split_main(argv: Optional[List[str]] = None) -> int:
    return _comp.dispatch_nex_split(sys.argv[1:] if argv is None else argv)


def nex_main(argv: Optional[List[str]] = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args and args[0] == "split":
        return _comp.dispatch_nex_split(args[1:])
    if args and args[0] == "trace":
        return _run_trace_cli(args[1:])
    return _run_trace_cli(args)


__getattr__, __dir__, __all__ = install_parent_proxy(globals(), __file__, __name__)

if __name__ == "__main__":
    sys.exit(main())
```

---

### File 3: `nex_trace_components/__init__.py`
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

### File 4: `nex_trace_components/ts_parsers.py`
```python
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
```

---

### File 5: `nex_trace_components/polyglot_engine.py`
```python
"""
nex_trace_components/polyglot_engine.py - Polyglot AST Scanner with BLAKE3 Incremental Cache.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional, Set, Tuple

from .models import EntityInventory, FileMetrics, LanguageKind, RepositoryScanResult
from .ts_parsers import parse_rust_cst, parse_typescript_cst

try:
    import blake3 as _blake3
except ImportError:
    _blake3 = None

STANDARD_IGNORES: Set[str] = {
    ".git", "__pycache__", "target", "node_modules", "dist", "build",
    ".nexbox", ".nex_trace_wal", "cascade_outputs", ".venv", "venv",
    ".pytest_cache", ".ruff_cache", ".idea", ".vscode", "egg-info",
    ".mypy_cache", ".direnv", ".next", ".turbo", ".wrangler", "result",
}

_RE_HTML_SCRIPT = re.compile(r"""<script[^>]*src=['"]([^'"]+)['"]""", re.IGNORECASE)
_RE_HTML_LINK = re.compile(r"""<link[^>]*href=['"]([^'"]+)['"]""", re.IGNORECASE)
_RE_HTML_TITLE = re.compile(r"<title>(.*?)</title>", re.IGNORECASE | re.DOTALL)


def _digest_bytes(data: bytes) -> str:
    if _blake3 is not None:
        return _blake3.blake3(data).hexdigest()
    return hashlib.sha256(data).hexdigest()


class PolyglotEngine:
    def __init__(self, root_path: Path, extra_ignores: Optional[Set[str]] = None, use_cache: bool = True) -> None:
        self.root_path = root_path.resolve()
        self.ignores = STANDARD_IGNORES | (extra_ignores or set())
        self.use_cache = use_cache
        self._cache_path = (self.root_path if self.root_path.is_dir() else self.root_path.parent) / ".nex_trace_cache.json"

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
            doc = ast.get_docstring(tree) or ""
            summary = doc.split("\n")[0].strip() if doc else ""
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

    def _parse_html(self, content: str) -> Tuple[EntityInventory, str]:
        inv = EntityInventory()
        inv.internal_imports.update(_RE_HTML_SCRIPT.findall(content))
        inv.internal_imports.update(_RE_HTML_LINK.findall(content))
        m = _RE_HTML_TITLE.search(content)
        return inv, f"HTML Document: {m.group(1).strip()}" if m else "HTML Page"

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

    def scan(self) -> RepositoryScanResult:
        result = RepositoryScanResult(root_path=self.root_path)
        targets = (
            [self.root_path]
            if self.root_path.is_file()
            else [
                p for p in sorted(self.root_path.rglob("*"))
                if p.is_file() and not any(part in self.ignores or part.startswith("result-") for part in p.parts)
            ]
        )

        old_cache = self._load_cache()
        new_cache: Dict[str, Any] = {}
        cache_dirty = False

        for p in targets:
            lang = self._determine_language(p)
            if lang == LanguageKind.UNKNOWN:
                continue
            try:
                st = p.stat()
                rel_str = str(p.relative_to(self.root_path)) if self.root_path.is_dir() else p.name
                cached = old_cache.get(rel_str)
                if cached and cached.get("mtime_ns") == st.st_mtime_ns and cached.get("size") == st.st_size:
                    inv = EntityInventory(
                        external_imports=set(cached["ext"]),
                        internal_imports=set(cached["int"]),
                        classes_or_structs=list(cached["cls"]),
                        interfaces_or_traits=list(cached["ifc"]),
                        functions_or_methods=list(cached["fns"]),
                        type_aliases=list(cached["typ"]),
                        routes_or_endpoints=list(cached["rts"]),
                    )
                    result.files[rel_str] = FileMetrics(
                        file_path=p, relative_str=rel_str, language=lang,
                        loc=cached["loc"], raw_size_bytes=st.st_size,
                        inventory=inv, docstring_or_summary=cached["sum"],
                    )
                    new_cache[rel_str] = cached
                    continue

                raw_bytes = p.read_bytes()
                digest = _digest_bytes(raw_bytes)
                content = raw_bytes.decode("utf-8", errors="replace")
                loc = len([ln for ln in content.splitlines() if ln.strip() and not ln.strip().startswith(("#", "//", "/*"))])

                if lang == LanguageKind.PYTHON:
                    inv, summary = self._parse_python(content, p)
                elif lang == LanguageKind.TYPESCRIPT:
                    inv, summary = parse_typescript_cst(content, is_tsx=(p.suffix.lower() == ".tsx"))
                elif lang == LanguageKind.JAVASCRIPT:
                    inv, summary = parse_typescript_cst(content, is_js=True)
                elif lang == LanguageKind.RUST:
                    inv, summary = parse_rust_cst(content)
                elif lang == LanguageKind.HTML:
                    inv, summary = self._parse_html(content)
                else:
                    inv, summary = EntityInventory(), ""

                result.files[rel_str] = FileMetrics(
                    file_path=p, relative_str=rel_str, language=lang,
                    loc=loc, raw_size_bytes=st.st_size, inventory=inv, docstring_or_summary=summary,
                )
                new_cache[rel_str] = {
                    "mtime_ns": st.st_mtime_ns, "size": st.st_size, "digest": digest,
                    "loc": loc, "sum": summary,
                    "ext": sorted(inv.external_imports), "int": sorted(inv.internal_imports),
                    "cls": inv.classes_or_structs, "ifc": inv.interfaces_or_traits,
                    "fns": inv.functions_or_methods, "typ": inv.type_aliases, "rts": inv.routes_or_endpoints,
                }
                cache_dirty = True
            except Exception:
                pass

        if cache_dirty or len(new_cache) != len(old_cache):
            self._save_cache(new_cache)
        return result
```

---

### File 6: `nex_trace_components/rcti_auditor.py`
```python
"""
nex_trace_components/rcti_auditor.py - Deep RCTI v3.0, Cycle & Stub Parity Auditor.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Dict, List, Set

from .models import RepositoryScanResult


def _find_import_cycles(scan_result: RepositoryScanResult) -> List[List[str]]:
    stem_to_rels: Dict[str, List[str]] = {}
    for rel in scan_result.files:
        stem = Path(rel).stem
        stem_to_rels.setdefault(stem, []).append(rel)

    adj: Dict[str, Set[str]] = {rel: set() for rel in scan_result.files}
    for rel, meta in scan_result.files.items():
        for imp in meta.inventory.internal_imports:
            clean = imp.lstrip(".").split(".")[0]
            for tgt in stem_to_rels.get(clean, []):
                if tgt != rel:
                    adj[rel].add(tgt)

    visited: Set[str] = set()
    on_stack: Set[str] = set()
    path: List[str] = []
    cycles: List[List[str]] = []

    def dfs(node: str) -> None:
        visited.add(node)
        on_stack.add(node)
        path.append(node)
        for nxt in sorted(adj.get(node, ())):
            if nxt not in visited:
                dfs(nxt)
            elif nxt in on_stack:
                idx = path.index(nxt)
                cycles.append(path[idx:] + [nxt])
        path.pop()
        on_stack.remove(node)

    for rel in sorted(adj):
        if rel not in visited:
            dfs(rel)
    return cycles


def audit_rcti_boundaries(
    scan_result: RepositoryScanResult,
    max_orchestrator_loc: int = 150,
    max_leaf_loc: int = 180,
) -> List[str]:
    """Audits orchestrator <=150 LOC, leaf <=180 LOC, import cycles, & nex-init router/stub parity."""
    violations: List[str] = []
    checked_comp_dirs: Set[Path] = set()

    for rel, meta in sorted(scan_result.files.items()):
        p = meta.file_path
        has_comp_dir = (p.parent / f"{p.stem}_components").is_dir() or (p.parent / f"{p.stem}_Components").is_dir()
        raw_loc = len(p.read_text(encoding="utf-8", errors="replace").splitlines())

        if has_comp_dir and raw_loc > max_orchestrator_loc:
            violations.append(f"[ORCHESTRATOR] {rel}: {raw_loc} LOC > {max_orchestrator_loc} LOC ceiling.")

        if p.parent.name.endswith(("_components", "_Components")) and p.name != "__init__.py":
            checked_comp_dirs.add(p.parent)
            if not has_comp_dir and raw_loc > max_leaf_loc:
                violations.append(f"[LEAF] {rel}: {raw_loc} LOC > {max_leaf_loc} LOC ceiling (needs subdivision).")

    for cdir in sorted(checked_comp_dirs):
        init_py = cdir / "__init__.py"
        if not init_py.is_file():
            violations.append(f"[ROUTER] {cdir}: missing __init__.py dynamic router.")
        else:
            txt = init_py.read_text(encoding="utf-8", errors="replace")
            if "install_component_router" not in txt and "from ." in txt:
                violations.append(f"[STATIC_BARREL] {init_py}: hardcoded static barrel detected; use nex-init router.")
        if not (cdir / "__init__.pyi").is_file():
            violations.append(f"[STUB] {cdir}: missing __init__.pyi (run `nex-init sync .`).")

    for cyc in _find_import_cycles(scan_result):
        violations.append(f"[CYCLE] Circular internal import: {' -> '.join(cyc)}")

    nex_init_cli = shutil.which("nex-init")
    if nex_init_cli and scan_result.root_path.is_dir():
        proc = subprocess.run(
            [nex_init_cli, "sync", str(scan_result.root_path), "--check"],
            capture_output=True, text=True, timeout=10, check=False,
        )
        if proc.returncode != 0:
            msg = (proc.stderr or proc.stdout).strip().splitlines()[:2]
            violations.append(f"[NEX-INIT] {' | '.join(msg) or 'stub drift detected'}")

    return violations
```

---

### File 7: `nex_trace_components/llm_exporter.py`
```python
"""
nex_trace_components/llm_exporter.py - PageRank-Ranked Context-Budgeted LLM Brief Exporter.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Set

from .models import RepositoryScanResult


def _pagerank_scores(scan: RepositoryScanResult, damping: float = 0.85, iters: int = 20) -> Dict[str, float]:
    nodes = sorted(scan.files.keys())
    n = len(nodes)
    if n == 0:
        return {}

    stem_to_rels: Dict[str, List[str]] = {}
    for rel in nodes:
        stem_to_rels.setdefault(Path(rel).stem, []).append(rel)

    out_links: Dict[str, Set[str]] = {rel: set() for rel in nodes}
    for rel, meta in scan.files.items():
        for imp in meta.inventory.internal_imports:
            clean = imp.lstrip(".").split(".")[0]
            for tgt in stem_to_rels.get(clean, []):
                if tgt != rel:
                    out_links[rel].add(tgt)

    scores = {rel: 1.0 / n for rel in nodes}
    for _ in range(iters):
        new_scores = {rel: (1.0 - damping) / n for rel in nodes}
        for src in nodes:
            targets = out_links[src]
            if targets:
                share = damping * scores[src] / len(targets)
                for tgt in targets:
                    new_scores[tgt] += share
            else:
                share = damping * scores[src] / n
                for tgt in nodes:
                    new_scores[tgt] += share
        scores = new_scores
    return scores


def export_llm_context(scan: RepositoryScanResult, token_budget: int = 1200) -> str:
    """Emits a PageRank-prioritized, token-budgeted architectural brief (~4 chars/token)."""
    char_budget = max(256, token_budget * 4)
    scores = _pagerank_scores(scan)
    ranked = sorted(scan.files.items(), key=lambda kv: (-scores.get(kv[0], 0.0), kv[0]))

    header = (
        f"# REPO SEMANTIC BRIEF: {scan.root_path.name}\n"
        f"Files: {len(scan.files)} | LOC: {scan.total_loc} | "
        f"Deps: {', '.join(sorted(scan.all_external_imports)[:15]) or 'none'}\n\n"
    )
    chunks: List[str] = [header]
    used = len(header)

    for rel, meta in ranked:
        inv = meta.inventory
        parts = [f"- **{rel}** ({meta.language.value}, {meta.loc}L, PR={scores.get(rel, 0.0):.3f})"]
        if inv.classes_or_structs:
            parts.append(f"cls:[{','.join(inv.classes_or_structs[:8])}]")
        if inv.interfaces_or_traits:
            parts.append(f"ifc:[{','.join(inv.interfaces_or_traits[:6])}]")
        if inv.functions_or_methods:
            parts.append(f"fn:[{','.join(inv.functions_or_methods[:10])}]")
        if inv.routes_or_endpoints:
            parts.append(f"routes:[{','.join(inv.routes_or_endpoints[:5])}]")
        line = " | ".join(parts) + "\n"
        if used + len(line) > char_budget:
            chunks.append(f"... [truncated at ~{token_budget} token budget]\n")
            break
        chunks.append(line)
        used += len(line)

    return "".join(chunks).rstrip()
```

---

### File 8: `nex_trace_components/mcp_server.py`
```python
"""
nex_trace_components/mcp_server.py - Zero-Dependency Stdio MCP JSON-RPC Server.
Exposes trace_repo, audit_rcti, split_plan, and split_apply to autonomous coding agents.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict

from .polyglot_engine import PolyglotEngine
from .rcti_auditor import audit_rcti_boundaries
from .split_bridge import run_split_api

_TOOLS = [
    {
        "name": "trace_repo",
        "description": "Scan a polyglot directory and return its structured JSON semantic fingerprint.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "ignore": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["path"],
        },
    },
    {
        "name": "audit_rcti",
        "description": "Audit RCTI v3.0 orchestrator/leaf ceilings, import cycles, and nex-init stub parity.",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string"}, "max_leaf_loc": {"type": "integer"}},
            "required": ["path"],
        },
    },
    {
        "name": "split_plan",
        "description": "Dry-run partition plan showing how files/directories will split into *_components/.",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string"}, "threshold": {"type": "integer"}},
            "required": ["path"],
        },
    },
    {
        "name": "split_apply",
        "description": "Split a file or directory into RCTI v3.0 components with WAL backup & optional nex-box verify.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "threshold": {"type": "integer"},
                "verify": {"type": "boolean"},
            },
            "required": ["path"],
        },
    },
]


def _handle_tool_call(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    target = Path(args["path"]).resolve()
    if name == "trace_repo":
        scan = PolyglotEngine(target, extra_ignores=set(args.get("ignore", []))).scan()
        return scan.to_dict()
    if name == "audit_rcti":
        scan = PolyglotEngine(target).scan()
        violations = audit_rcti_boundaries(scan, max_leaf_loc=int(args.get("max_leaf_loc", 180)))
        return {"passed": len(violations) == 0, "violations": violations}
    if name == "split_plan":
        return run_split_api([str(target), "--threshold", str(args.get("threshold", 150)), "--dry-run", "--json"])
    if name == "split_apply":
        argv = [str(target), "--threshold", str(args.get("threshold", 150)), "--json"]
        if args.get("verify"):
            argv.append("--verify")
        return run_split_api(argv)
    raise ValueError(f"Unknown tool: {name}")


def run_mcp_server() -> None:
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        req_id = None
        try:
            req = json.loads(line)
            req_id = req.get("id")
            method = req.get("method", "")
            params = req.get("params") or {}
            if method == "initialize":
                res: Any = {
                    "protocolVersion": "2024-11-05",
                    "serverInfo": {"name": "nex-trace", "version": "0.3.0"},
                    "capabilities": {"tools": {}},
                }
            elif method == "tools/list":
                res = {"tools": _TOOLS}
            elif method == "tools/call":
                payload = _handle_tool_call(params["name"], params.get("arguments") or {})
                res = {"content": [{"type": "text", "text": json.dumps(payload, indent=2)}]}
            elif method == "notifications/initialized":
                continue
            else:
                res = {"ok": True}
            out = {"jsonrpc": "2.0", "id": req_id, "result": res}
        except Exception as exc:
            out = {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32000, "message": str(exc)}}
        sys.stdout.write(json.dumps(out) + "\n")
        sys.stdout.flush()
```

---

### File 9: `nex_trace_components/split_bridge.py`
```python
"""
nex_trace_components/split_bridge.py - Routes `nex split`, `nex-split`, & `nex-trace split` into bundled splitter.
"""
from __future__ import annotations

import sys
from typing import Any, Dict, List


def dispatch_nex_split(argv: List[str]) -> int:
    try:
        from .splitter import batch_and_wal
    except ImportError as exc:
        sys.stderr.write(
            f"[ERROR] Splitter dependencies missing ({exc}). Install via: pip install \"nex-trace[split]\"\n"
        )
        return 1
    return int(batch_and_wal.split_cli_main(argv))


def run_split_api(argv: List[str]) -> Dict[str, Any]:
    from .splitter import batch_and_wal
    return batch_and_wal.execute_split_cli(argv, emit_stdout=False)
```

---

### File 10: `nex_trace_components/splitter/__init__.py`
```python
"""
nex_trace_components/splitter - Tier-3 Dynamic AST Router for Integrated Monolith Splitter.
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

### File 11: `nex_trace_components/splitter/analyzer.py`
```python
"""analyzer.py - Lossless libcst CST slicing + deterministic AST dependency/duplicate audit."""
from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import libcst as cst


@dataclass
class ImportAliasItem:
    local_name: str
    full_name: str
    asname: Optional[str]


@dataclass
class ImportBinding:
    kind: str
    module: Optional[str]
    level: int
    aliases: List[ImportAliasItem]
    names: Set[str]
    raw_source: str
    is_future: bool = False


@dataclass
class SourceUnit:
    uid: int
    kind: str
    names: List[str]
    reads: Set[str]
    writes: Set[str]
    start_line: int
    end_line: int
    source: str
    traits: Set[str] = field(default_factory=set)


@dataclass
class ModuleAnalysis:
    path: Path
    shebang: Optional[str]
    docstring: Optional[str]
    imports: List[ImportBinding]
    units: List[SourceUnit]
    main_guard: Optional[SourceUnit]
    duplicates: List[Tuple[str, int, int]]
    symbol_to_uid: Dict[str, int]


def _bound_names_in_target(target: ast.AST) -> Tuple[Set[str], Set[str]]:
    rebound: Set[str] = set()
    mutated: Set[str] = set()
    if isinstance(target, ast.Name):
        rebound.add(target.id)
    elif isinstance(target, (ast.Tuple, ast.List)):
        for elt in target.elts:
            r, m = _bound_names_in_target(elt)
            rebound.update(r)
            mutated.update(m)
    elif isinstance(target, (ast.Subscript, ast.Attribute)):
        root = target.value
        while isinstance(root, (ast.Subscript, ast.Attribute)):
            root = root.value
        if isinstance(root, ast.Name):
            mutated.add(root.id)
    return rebound, mutated


def _collect_local_bindings(node: ast.AST) -> Set[str]:
    locals_set: Set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if child is not node:
                locals_set.add(child.name)
            for a in (*child.args.posonlyargs, *child.args.args, *child.args.kwonlyargs):
                locals_set.add(a.arg)
            if child.args.vararg:
                locals_set.add(child.args.vararg.arg)
            if child.args.kwarg:
                locals_set.add(child.args.kwarg.arg)
        elif isinstance(child, ast.ClassDef) and child is not node:
            locals_set.add(child.name)
        elif isinstance(child, ast.ExceptHandler) and child.name:
            locals_set.add(child.name)
        elif isinstance(child, ast.comprehension):
            r, _ = _bound_names_in_target(child.target)
            locals_set.update(r)
        elif isinstance(child, ast.NamedExpr):
            locals_set.add(child.target.id)
        elif isinstance(child, (ast.Assign, ast.AnnAssign)) and child is not node:
            targets = child.targets if isinstance(child, ast.Assign) else [child.target]
            for t in targets:
                if isinstance(t, ast.Name):
                    locals_set.add(t.id)
        elif isinstance(child, ast.For) and child is not node:
            r, _ = _bound_names_in_target(child.target)
            locals_set.update(r)
        elif isinstance(child, ast.With) and child is not node:
            for item in child.items:
                if item.optional_vars:
                    r, _ = _bound_names_in_target(item.optional_vars)
                    locals_set.update(r)
    return locals_set


def _extract_reads_writes(stmt: ast.stmt) -> Tuple[Set[str], Set[str], Set[str]]:
    reads: Set[str] = set()
    writes: Set[str] = set()
    mutated: Set[str] = set()
    if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        writes.add(stmt.name)
        local_names = _collect_local_bindings(stmt)
        for sub in ast.walk(stmt):
            if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load) and sub.id not in local_names:
                reads.add(sub.id)
        return reads, writes, mutated
    if isinstance(stmt, ast.Assign):
        for t in stmt.targets:
            r, m = _bound_names_in_target(t)
            writes.update(r)
            mutated.update(m)
    elif isinstance(stmt, ast.AnnAssign):
        r, m = _bound_names_in_target(stmt.target)
        writes.update(r)
        mutated.update(m)
    elif isinstance(stmt, ast.AugAssign):
        r, m = _bound_names_in_target(stmt.target)
        writes.update(r)
        mutated.update(m)
    elif isinstance(stmt, ast.Try):
        for sub in ast.walk(stmt):
            if isinstance(sub, (ast.Import, ast.ImportFrom)):
                for alias in sub.names:
                    writes.add(alias.asname or alias.name.split(".")[0])
            elif isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                writes.add(sub.name)
            elif isinstance(sub, ast.Assign):
                for t in sub.targets:
                    r, m = _bound_names_in_target(t)
                    writes.update(r)
                    mutated.update(m)
    elif isinstance(stmt, ast.For):
        for sub in ast.walk(stmt):
            if isinstance(sub, ast.Assign):
                for t in sub.targets:
                    _, m = _bound_names_in_target(t)
                    mutated.update(m)
    for sub in ast.walk(stmt):
        if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load):
            reads.add(sub.id)
    reads -= writes
    return reads, writes, mutated


def _is_main_guard(stmt: ast.stmt) -> bool:
    if not isinstance(stmt, ast.If):
        return False
    test = stmt.test
    return (
        isinstance(test, ast.Compare)
        and isinstance(test.left, ast.Name)
        and test.left.id == "__name__"
        and len(test.comparators) == 1
        and isinstance(test.comparators[0], ast.Constant)
        and test.comparators[0].value == "__main__"
    )


def _is_capability_try(stmt: ast.stmt) -> bool:
    return isinstance(stmt, ast.Try) and any(isinstance(n, (ast.Import, ast.ImportFrom)) for n in ast.walk(stmt))


def _infer_traits(stmts: List[ast.stmt], src: str) -> Set[str]:
    traits: Set[str] = set()
    for s in stmts:
        if isinstance(s, ast.ClassDef):
            base_names = {ast.unparse(b) for b in s.bases}
            if any(b in base_names for b in ("BaseModel", "Enum", "TypedDict")):
                traits.add("SCHEMA")
            if any(b.endswith(("Exception", "Error")) for b in base_names):
                traits.add("EXCEPTION")
            if any(isinstance(d, ast.Name) and d.id == "dataclass" for d in s.decorator_list):
                traits.add("SCHEMA")
        elif isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for d in s.decorator_list:
                ds = ast.unparse(d)
                if any(v in ds for v in ("get(", "post(", "put(", "delete(", "patch(", "route(")):
                    traits.add("ROUTE")
    if any(k in src for k in ("ArgumentParser", "click.command", "typer.Typer")):
        traits.add("CLI")
    return traits


def analyze_module(file_path: Path, dedup_policy: str = "last") -> ModuleAnalysis:
    raw = file_path.read_text(encoding="utf-8")
    cst_mod = cst.parse_module(raw)
    wrapper = cst.MetadataWrapper(cst_mod)
    pos_map = wrapper.resolve(cst.metadata.PositionProvider)
    cst_mod = wrapper.module

    shebang: Optional[str] = None
    for line in cst_mod.header:
        val = cst_mod.code_for_node(line).rstrip("\r\n")
        if val.startswith("#!"):
            shebang = val
            break

    docstring: Optional[str] = None
    imports: List[ImportBinding] = []
    raw_units: List[SourceUnit] = []
    main_guard: Optional[SourceUnit] = None
    uid_seq = 0

    for idx, cst_stmt in enumerate(cst_mod.body):
        block_src = cst_mod.code_for_node(cst_stmt)
        pos = pos_map[cst_stmt]
        sub_ast = ast.parse(block_src.lstrip("\r\n"), filename=str(file_path))
        if not sub_ast.body:
            continue
        if (
            idx == 0
            and len(sub_ast.body) == 1
            and isinstance(sub_ast.body[0], ast.Expr)
            and isinstance(sub_ast.body[0].value, ast.Constant)
            and isinstance(sub_ast.body[0].value.value, str)
        ):
            docstring = block_src.strip("\r\n")
            continue
        if all(isinstance(s, (ast.Import, ast.ImportFrom)) for s in sub_ast.body):
            for s in sub_ast.body:
                assert isinstance(s, (ast.Import, ast.ImportFrom))
                is_future = isinstance(s, ast.ImportFrom) and s.module == "__future__"
                aliases = [
                    ImportAliasItem(local_name=a.asname or a.name.split(".")[0], full_name=a.name, asname=a.asname)
                    for a in s.names
                ]
                imports.append(
                    ImportBinding(
                        kind="from" if isinstance(s, ast.ImportFrom) else "import",
                        module=s.module if isinstance(s, ast.ImportFrom) else None,
                        level=s.level if isinstance(s, ast.ImportFrom) else 0,
                        aliases=aliases,
                        names={al.local_name for al in aliases},
                        raw_source=ast.unparse(s),
                        is_future=is_future,
                    )
                )
            continue
        if len(sub_ast.body) == 1 and _is_main_guard(sub_ast.body[0]):
            reads, _, _ = _extract_reads_writes(sub_ast.body[0])
            main_guard = SourceUnit(
                uid=-1, kind="MAIN_GUARD", names=["__main__"], reads=reads,
                writes=set(), start_line=pos.start.line, end_line=pos.end.line, source=block_src,
            )
            continue

        reads_all: Set[str] = set()
        writes_all: Set[str] = set()
        for s in sub_ast.body:
            r, w, m = _extract_reads_writes(s)
            reads_all.update(r | m)
            writes_all.update(w)
        reads_all -= writes_all

        first = sub_ast.body[0]
        if any(_is_capability_try(s) for s in sub_ast.body):
            kind = "CAPABILITY"
        elif isinstance(first, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            kind = "DEF"
        elif isinstance(first, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            kind = "ASSIGN"
        else:
            kind = "SIDE_EFFECT"

        traits = _infer_traits(sub_ast.body, block_src)
        if kind == "DEF" and "SCHEMA" in traits:
            kind = "SCHEMA"

        raw_units.append(
            SourceUnit(
                uid=uid_seq, kind=kind, names=sorted(writes_all), reads=reads_all,
                writes=writes_all, start_line=pos.start.line, end_line=pos.end.line,
                source=block_src, traits=traits,
            )
        )
        uid_seq += 1

    def_owners: Dict[str, List[SourceUnit]] = {}
    for u in raw_units:
        if u.kind in ("DEF", "SCHEMA"):
            for n in u.names:
                def_owners.setdefault(n, []).append(u)

    superseded_uids: Set[int] = set()
    duplicates: List[Tuple[str, int, int]] = []
    for sym, owners in sorted(def_owners.items()):
        if len(owners) > 1:
            if dedup_policy == "strict":
                raise ValueError(f"Duplicate top-level definition {sym!r} at lines: {', '.join(str(o.start_line) for o in owners)}")
            kept = owners[-1]
            for dropped in owners[:-1]:
                superseded_uids.add(dropped.uid)
                duplicates.append((sym, dropped.start_line, kept.start_line))

    units = [u for u in raw_units if u.uid not in superseded_uids]
    symbol_to_uid = {n: u.uid for u in units if u.kind in ("DEF", "SCHEMA", "ASSIGN", "CAPABILITY") for n in u.writes}

    return ModuleAnalysis(
        path=file_path, shebang=shebang, docstring=docstring,
        imports=imports, units=units, main_guard=main_guard,
        duplicates=duplicates, symbol_to_uid=symbol_to_uid,
    )
```

---

### File 12: `nex_trace_components/splitter/partitioner.py`
```python
"""partitioner.py - Domain-agnostic AST semantic clustering + NetworkX condensation DAG."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Set

import networkx as nx

from .analyzer import ModuleAnalysis, SourceUnit


@dataclass
class ComponentPlan:
    module_name: str
    unit_ids: List[int]
    defined_symbols: Set[str]
    external_reads: Set[str]


def _classify_structural_pillar(unit: SourceUnit, custom_map: Dict[str, str]) -> Optional[str]:
    for n in unit.names:
        if n in custom_map:
            return custom_map[n]
    joined = " ".join(unit.names).lower()
    if unit.kind == "CAPABILITY":
        return "capabilities"
    if "EXCEPTION" in unit.traits:
        return "exceptions"
    if "SCHEMA" in unit.traits or "model_rebuild" in unit.source:
        return "schemas"
    if "ROUTE" in unit.traits:
        return "routes"
    if "CLI" in unit.traits or joined in ("main", "cli", "build_parser"):
        return "cli"
    if unit.kind == "ASSIGN" and unit.names and all(n.isupper() for n in unit.names):
        return "config"
    return None


def _name_cluster(uids: List[int], uid_map: Dict[int, SourceUnit], fallback_idx: int) -> str:
    candidates: List[str] = []
    for uid in sorted(uids):
        u = uid_map[uid]
        if u.kind == "DEF" and u.names:
            candidates.append(u.names[0].lstrip("_").lower())
    if not candidates:
        return "config" if all(uid_map[u].kind in ("ASSIGN", "SIDE_EFFECT") for u in uids) else f"module_{fallback_idx}"
    stem = candidates[0].split("_")[0]
    return f"{stem}_ops" if len(stem) >= 3 else f"core_cluster_{fallback_idx}"


def build_partition_plan(
    analysis: ModuleAnalysis,
    custom_groups: Optional[Dict[str, List[str]]] = None,
) -> List[ComponentPlan]:
    custom_map: Dict[str, str] = {}
    if custom_groups:
        for grp, syms in custom_groups.items():
            for sym in syms:
                custom_map[sym] = grp

    uid_map: Dict[int, SourceUnit] = {u.uid: u for u in analysis.units}
    dg = nx.DiGraph()
    for u in analysis.units:
        dg.add_node(u.uid)

    sym_writers: Dict[str, List[int]] = {}
    for u in analysis.units:
        for w in u.writes:
            sym_writers.setdefault(w, []).append(u.uid)
        for r in u.reads:
            owner = analysis.symbol_to_uid.get(r)
            if owner is not None and owner != u.uid:
                dg.add_edge(u.uid, owner)

    for writers in sym_writers.values():
        if len(writers) > 1:
            for i in range(len(writers)):
                for j in range(i + 1, len(writers)):
                    dg.add_edge(writers[i], writers[j])
                    dg.add_edge(writers[j], writers[i])

    for u in analysis.units:
        if u.kind == "SIDE_EFFECT":
            for r in sorted(u.reads):
                owner = analysis.symbol_to_uid.get(r)
                if owner is not None and owner != u.uid:
                    dg.add_edge(u.uid, owner)
                    dg.add_edge(owner, u.uid)
                    break

    condensed = nx.condensation(dg)
    grouped_units: Dict[str, List[int]] = {}
    unassigned_sccs: List[int] = []
    scc_members: Dict[int, List[int]] = {}

    for scc_id, data in condensed.nodes(data=True):
        members = sorted(data["members"])
        scc_members[scc_id] = members
        votes: Dict[str, int] = {}
        for uid in members:
            pillar = _classify_structural_pillar(uid_map[uid], custom_map)
            if pillar is not None:
                votes[pillar] = votes.get(pillar, 0) + (2 if uid_map[uid].kind in ("DEF", "SCHEMA") else 1)
        if votes:
            chosen = max(sorted(votes.keys()), key=lambda k: votes[k])
            grouped_units.setdefault(chosen, []).extend(members)
        else:
            unassigned_sccs.append(scc_id)

    if unassigned_sccs:
        ug = nx.Graph()
        for sid in unassigned_sccs:
            ug.add_node(sid)
        for u_sid, v_sid in condensed.edges():
            if u_sid in ug and v_sid in ug and u_sid != v_sid:
                w = ug[u_sid][v_sid]["weight"] + 1.0 if ug.has_edge(u_sid, v_sid) else 1.0
                ug.add_edge(u_sid, v_sid, weight=w)
        communities = sorted(nx.community.greedy_modularity_communities(ug, weight="weight"), key=lambda c: min(c))
        small_bucket: List[int] = []
        cluster_idx = 1
        for comm in communities:
            uids = sorted(u for sid in comm for u in scc_members[sid])
            if len(uids) == 1 and len(uid_map[uids[0]].source.splitlines()) < 15:
                small_bucket.extend(uids)
                continue
            cname = _name_cluster(uids, uid_map, cluster_idx)
            while cname in grouped_units:
                cluster_idx += 1
                cname = f"{cname}_{cluster_idx}"
            grouped_units[cname] = uids
            cluster_idx += 1
        if small_bucket:
            small_loc = sum(len(uid_map[u].source.splitlines()) for u in small_bucket)
            if small_loc < 20 and "config" in grouped_units:
                grouped_units["config"].extend(small_bucket)
            else:
                grouped_units.setdefault("core_helpers", []).extend(small_bucket)

    sym_to_group: Dict[str, str] = {}
    for g, uids in grouped_units.items():
        for uid in uids:
            for w in uid_map[uid].writes:
                sym_to_group[w] = g

    g_dag = nx.DiGraph()
    for g in sorted(grouped_units.keys()):
        g_dag.add_node(g)
    for g, uids in grouped_units.items():
        for uid in uids:
            for r in uid_map[uid].reads:
                tgt_g = sym_to_group.get(r)
                if tgt_g and tgt_g != g:
                    g_dag.add_edge(g, tgt_g)

    g_condensed = nx.condensation(g_dag)
    merged_groups: Dict[str, List[int]] = {}
    for _, data in g_condensed.nodes(data=True):
        names = sorted(data["members"])
        primary = max(names, key=lambda n: len(grouped_units[n]))
        for n in names:
            merged_groups.setdefault(primary, []).extend(grouped_units[n])

    final_owner = {w: g for g, uids in merged_groups.items() for uid in uids for w in uid_map[uid].writes}
    out_dag = nx.DiGraph()
    for g in sorted(merged_groups.keys()):
        out_dag.add_node(g)
    for g, uids in merged_groups.items():
        for uid in uids:
            for r in uid_map[uid].reads:
                owner = final_owner.get(r)
                if owner and owner != g:
                    out_dag.add_edge(owner, g)

    plans: List[ComponentPlan] = []
    for g in nx.topological_sort(out_dag):
        uids = sorted(set(merged_groups[g]))
        defined = {w for uid in uids for w in uid_map[uid].writes}
        reads_all = {r for uid in uids for r in uid_map[uid].reads}
        plans.append(ComponentPlan(module_name=g, unit_ids=uids, defined_symbols=defined, external_reads=reads_all - defined))
    return plans
```

---

### File 13: `nex_trace_components/splitter/emitter.py`
```python
"""emitter.py - Per-alias import pruning, _private symbol parity, & atomic writes."""
from __future__ import annotations

import ast
import io
import os
import tempfile
import tokenize
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Set

from .analyzer import ImportBinding, ModuleAnalysis, SourceUnit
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


def _format_pruned_import(imp: ImportBinding, needed_names: Set[str]) -> str | None:
    kept = [a for a in imp.aliases if a.local_name in needed_names]
    if not kept:
        return None
    alias_strs = [f"{a.full_name} as {a.asname}" if a.asname else a.full_name for a in kept]
    if imp.kind == "import":
        return f"import {', '.join(alias_strs)}"
    return f"from {'.' * imp.level}{imp.module or ''} import {', '.join(alias_strs)}"


def _render_component_file(
    plan: ComponentPlan,
    analysis: ModuleAnalysis,
    uid_map: Dict[int, SourceUnit],
    sym_owner: Dict[str, str],
) -> str:
    has_capability_probes = any(uid_map[uid].kind == "CAPABILITY" for uid in plan.unit_ids)
    lines_out: List[str] = [
        f'"""{plan.module_name}.py - Auto-partitioned RCTI v3.0 leaf module."""',
        "from __future__ import annotations",
    ]
    if has_capability_probes:
        lines_out.append("# ruff: noqa: F401")
    lines_out.append("")

    needed_names = plan.external_reads | plan.defined_symbols
    seen_imp: Set[str] = set()
    for imp in analysis.imports:
        if imp.is_future:
            continue
        pruned_line = _format_pruned_import(imp, needed_names)
        if pruned_line and pruned_line not in seen_imp:
            seen_imp.add(pruned_line)
            lines_out.append(pruned_line)

    by_sibling: Dict[str, List[str]] = {}
    for sym in sorted(plan.external_reads):
        owner = sym_owner.get(sym)
        if owner and owner != plan.module_name:
            by_sibling.setdefault(owner, []).append(sym)
    if by_sibling:
        lines_out.append("")
        for sib, syms in sorted(by_sibling.items()):
            lines_out.append(f"from .{sib} import {', '.join(syms)}")

    lines_out.append("")
    for uid in plan.unit_ids:
        lines_out.append(uid_map[uid].source.strip("\r\n"))
        lines_out.append("")

    rendered = "\n".join(lines_out).rstrip() + "\n"
    ast.parse(rendered, filename=f"{plan.module_name}.py")
    return rendered


def _render_nex_init_router() -> str:
    return (
        "from __future__ import annotations\n\n"
        "from nex_init.router import install_component_router\n\n"
        "_ROUTER = install_component_router(globals(), __file__, __name__, max_depth=10)\n"
        "get_interface_hashes = _ROUTER.get_interface_hashes\n"
        "__getattr__ = _ROUTER.__getattr__\n"
        "__dir__ = _ROUTER.__dir__\n"
        "__all__ = _ROUTER.all_exports\n"
    )


def _render_orchestrator(
    analysis: ModuleAnalysis,
    comp_dir_name: str,
    owned_symbols: Set[str],
    private_by_mod: Dict[str, List[str]],
) -> str:
    parts: List[str] = []
    if analysis.shebang:
        parts.append(analysis.shebang)
    if analysis.docstring:
        parts.append(analysis.docstring.rstrip())
    parts.extend([
        "from __future__ import annotations",
        "",
        "import importlib",
        "",
        "from nex_init.router import install_parent_proxy",
        "",
    ])
    for mod_name, privs in sorted(private_by_mod.items()):
        parts.append(f"from .{comp_dir_name}.{mod_name} import {', '.join(sorted(set(privs)))}  # noqa: F401")
    if private_by_mod:
        parts.append("")
    parts.extend([
        f'_comp = importlib.import_module(f"{{__package__}}.{comp_dir_name}" if __package__ else "{comp_dir_name}")',
        "",
        "__getattr__, __dir__, __all__ = install_parent_proxy(globals(), __file__, __name__)",
    ])
    if analysis.main_guard is not None:
        parts.extend(["", _qualify_tokens_with_comp(analysis.main_guard.source.strip("\r\n"), owned_symbols)])
    rendered = "\n".join(parts).rstrip() + "\n"
    ast.parse(rendered, filename=analysis.path.name)
    return rendered


def emit_rcti_package(
    analysis: ModuleAnalysis,
    plans: List[ComponentPlan],
    out_dir: Path,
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

    for plan in plans:
        leaf_path = comp_dir / f"{plan.module_name}.py"
        _atomic_write(leaf_path, _render_component_file(plan, analysis, uid_map, sym_owner))
        files_written.append(leaf_path)

    orch_src = _render_orchestrator(analysis, comp_dir_name, owned_symbols, private_by_mod)
    orch_path = out_dir / f"{stem}.py"
    _atomic_write(orch_path, orch_src)
    files_written.append(orch_path)

    return EmitResult(
        output_dir=out_dir,
        orchestrator_path=orch_path,
        component_dir=comp_dir,
        files_written=files_written,
        orchestrator_loc=len(orch_src.splitlines()),
    )
```

---

### File 14: `nex_trace_components/splitter/subdivider.py`
```python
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
```

---

### File 15: `nex_trace_components/splitter/nex_bridge.py`
```python
"""nex_bridge.py - Integration bridges for nex-init, ruff, basedpyright, & nex-box."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

from nex_init.router import install_component_router


def sync_with_nex_init(out_dir: Path, component_dir: Path) -> Dict[str, Any]:
    cli = shutil.which("nex-init")
    if cli:
        proc = subprocess.run([cli, "sync", str(out_dir)], capture_output=True, text=True, timeout=20, check=False)
        if proc.returncode == 0:
            return {"status": "SYNCED", "engine": "nex-init-cli", "stdout": proc.stdout.strip()[:300]}
    if str(out_dir) not in sys.path:
        sys.path.insert(0, str(out_dir))
    router = install_component_router({}, str(component_dir / "__init__.py"), component_dir.name, max_depth=10)
    return {
        "status": "SYNCED",
        "engine": "nex_init.router",
        "exported_symbols": len(router.all_exports),
        "stub_exists": (component_dir / "__init__.pyi").is_file(),
    }


def verify_split_in_nex_box(
    out_dir: Path,
    stem: str,
    run_typecheck: bool = False,
    allow_commit: bool = False,
) -> Dict[str, Any]:
    comp_dir = f"{stem}_components"
    targets = f"{stem}.py {comp_dir}"
    eager_import_py = (
        f"import importlib, pathlib, {stem}; "
        f"mods = [importlib.import_module('.'.join(p.with_suffix('').parts)) "
        f"for p in sorted(pathlib.Path('{comp_dir}').rglob('*.py')) if p.name != '__init__.py']; "
        f"print('exports:', len(dir({stem})), 'eager_modules:', len(mods))"
    )
    steps: List[str] = [
        f"echo '[GATE:COMPILE]' && {sys.executable} -m compileall -q {targets}",
        f'echo "[GATE:IMPORT]" && {sys.executable} -c "{eager_import_py}"',
    ]
    if shutil.which("ruff"):
        steps.append(f"echo '[GATE:RUFF]' && ruff check --select F401,F821,E9 {targets}")
    if run_typecheck and shutil.which("basedpyright"):
        steps.append(f"echo '[GATE:BASEDPYRIGHT]' && basedpyright {targets}")
    smoke_cmd = " && ".join(steps)

    try:
        import nex_box
        outcome = nex_box.run(command=["bash", "-c", smoke_cmd], cwd=str(out_dir), commit=allow_commit, timeout_ms=30000, allow_net=False)
        return {
            "status": "PASSED" if outcome.exit_code == 0 else "FAILED",
            "engine": "nex-box",
            "exit_code": outcome.exit_code,
            "stdout": outcome.stdout.strip()[:1200],
            "stderr": outcome.stderr.strip()[:1200],
        }
    except ImportError:
        proc = subprocess.run(["bash", "-c", smoke_cmd], cwd=out_dir, capture_output=True, text=True, timeout=30, check=False)
        return {
            "status": "PASSED" if proc.returncode == 0 else "FAILED",
            "engine": "host-verify",
            "exit_code": proc.returncode,
            "stdout": proc.stdout.strip()[:1200],
            "stderr": proc.stderr.strip()[:1200],
        }
```

---

### File 16: `nex_trace_components/splitter/batch_and_wal.py`
```python
"""batch_and_wal.py - File/Dir discovery, topological sort, --future Y/N preview, SAGA WAL --undo, & pyproject sync."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import networkx as nx
from rich.box import ROUNDED
from rich.console import Console
from rich.table import Table

from ..polyglot_engine import PolyglotEngine, STANDARD_IGNORES
from .analyzer import analyze_module
from .emitter import _atomic_write, emit_rcti_package
from .nex_bridge import sync_with_nex_init, verify_split_in_nex_box
from .partitioner import ComponentPlan, build_partition_plan
from .subdivider import subdivide_oversized_leaves

_WAL_DIR_NAME = ".nex_trace_wal"


def _discover_targets(targets: List[Path], threshold: int) -> Tuple[Path, List[Path]]:
    files: List[Path] = []
    roots: List[Path] = []
    for t in targets:
        rt = t.resolve()
        if rt.is_file() and rt.suffix == ".py":
            files.append(rt)
            roots.append(rt.parent)
        elif rt.is_dir():
            roots.append(rt)
            for p in sorted(rt.rglob("*.py")):
                if any(part in STANDARD_IGNORES or part.startswith("result-") for part in p.parts):
                    continue
                if any(part.endswith(("_components", "_Components")) for part in p.parts[:-1]):
                    continue
                if "tests" in p.parts or p.name == "__init__.py" or p.name.endswith("_og.py"):
                    continue
                txt = p.read_text(encoding="utf-8", errors="replace")
                if "install_parent_proxy(" in txt:
                    continue
                if len(txt.splitlines()) > threshold:
                    files.append(p)
    if not files:
        return (roots[0] if roots else Path.cwd()), []

    workspace_root = Path(os.path.commonpath([str(r) for r in roots])) if len(roots) > 1 else roots[0]
    if workspace_root.is_file():
        workspace_root = workspace_root.parent

    scan = PolyglotEngine(workspace_root, use_cache=False).scan()
    dg = nx.DiGraph()
    by_stem = {f.stem: f for f in files}
    for f in files:
        dg.add_node(f)
    for rel, meta in scan.files.items():
        src_f = meta.file_path.resolve()
        if src_f not in by_stem.values():
            continue
        for imp in meta.inventory.internal_imports:
            dep_stem = imp.lstrip(".").split(".")[0]
            dep_f = by_stem.get(dep_stem)
            if dep_f and dep_f != src_f:
                dg.add_edge(dep_f, src_f)

    ordered: List[Path] = []
    for scc in nx.condensation(dg).nodes(data=True):
        pass  # condensation gives topological SCCs; fallback to reverse-postorder if cyclic
    try:
        ordered = list(nx.topological_sort(dg))
    except nx.NetworkXUnfeasible:
        ordered = sorted(set(files))
    return workspace_root, ordered


def _find_pyproject(start_dir: Path) -> Optional[Path]:
    for parent in [start_dir, *start_dir.parents]:
        cand = parent / "pyproject.toml"
        if cand.is_file():
            return cand
    return None


def _check_or_fix_pyproject(stems: List[str], start_dir: Path, auto_fix: bool) -> Optional[str]:
    pp = _find_pyproject(start_dir)
    if not pp:
        return None
    txt = pp.read_text(encoding="utf-8")
    missing = [s for s in stems if re.search(rf'["\']{re.escape(s)}["\']', txt) and f"{s}_components" not in txt]
    if not missing:
        return None
    additions = [f'"{s}_components*"' for s in missing]
    if auto_fix and "[tool.setuptools.packages.find]" in txt:
        new_txt = re.sub(
            r"(include\s*=\s*\[)([^\]]*)(\])",
            lambda m: f"{m.group(1)}{m.group(2).rstrip()}, {', '.join(additions)}{m.group(3)}",
            txt,
            count=1,
        )
        if new_txt != txt:
            _atomic_write(pp, new_txt)
            return f"Updated {pp} to include {', '.join(additions)}"
    return f"pyproject.toml packages.find should include: {', '.join(additions)}"


def _render_preview(
    plans_by_file: List[Tuple[Path, List[ComponentPlan], int]],
    console: Console,
    max_leaf_loc: int,
) -> None:
    table = Table(box=ROUNDED, title="🔮 NEX-SPLIT FUTURE ARCHITECTURE PREVIEW")
    table.add_column("Target File", style="bold cyan")
    table.add_column("Proposed Leaf Module", style="green")
    table.add_column("Est. LOC", style="yellow", justify="right")
    table.add_column("Symbols", style="magenta")
    table.add_column("Cross-Leaf Imports", style="dim")

    for src, plans, orig_loc in plans_by_file:
        analysis = analyze_module(src)
        uid_map = {u.uid: u for u in analysis.units}
        sym_owner = {s: p.module_name for p in plans for s in p.defined_symbols}
        for idx, p in enumerate(plans):
            est_loc = sum(len(uid_map[u].source.splitlines()) for u in p.unit_ids)
            sub_flag = " [depth-2+]" if max_leaf_loc > 0 and est_loc > max_leaf_loc else ""
            syms = ", ".join(sorted(p.defined_symbols)[:5])
            if len(p.defined_symbols) > 5:
                syms += f" (+{len(p.defined_symbols) - 5})"
            cross = ", ".join(sorted({sym_owner[r] for r in p.external_reads if r in sym_owner and sym_owner[r] != p.module_name})) or "—"
            src_lbl = f"{src.name} ({orig_loc}L -> <=15L)" if idx == 0 else ""
            table.add_row(src_lbl, f"{src.stem}_components/{p.module_name}.py{sub_flag}", str(est_loc), syms or "—", cross)
    console.print(table)


def _undo_wal(target: Path, console: Console) -> Dict[str, Any]:
    root = target.resolve() if target.is_dir() else target.resolve().parent
    wal_root = root / _WAL_DIR_NAME
    if not wal_root.is_dir():
        raise FileNotFoundError(f"No WAL rollback directory found at {wal_root}")
    runs = sorted([d for d in wal_root.iterdir() if d.is_dir() and (d / "manifest.json").is_file()])
    if not runs:
        raise FileNotFoundError(f"No rollback manifests found in {wal_root}")
    latest = runs[-1]
    manifest = json.loads((latest / "manifest.json").read_text(encoding="utf-8"))
    restored: List[str] = []
    for entry in reversed(manifest["entries"]):
        orig = Path(entry["original_path"])
        bak = Path(entry["backup_path"])
        comp_dir = Path(entry["component_dir"])
        pyi_file = orig.with_suffix(".pyi")
        if bak.is_file():
            _atomic_write(orig, bak.read_text(encoding="utf-8"))
            restored.append(str(orig))
        if comp_dir.is_dir():
            shutil.rmtree(comp_dir)
        if pyi_file.is_file():
            pyi_file.unlink()
    for pc in root.rglob("__pycache__"):
        shutil.rmtree(pc, ignore_errors=True)
    shutil.rmtree(latest)
    console.print(f"[bold green]✓ Rolled back {len(restored)} file(s) from {latest.name}[/bold green]")
    return {"status": "ROLLED_BACK", "restored": restored, "wal_run": latest.name}


def execute_split_cli(argv: List[str], emit_stdout: bool = True) -> Dict[str, Any]:
    parser = argparse.ArgumentParser(prog="nex-split", description="Autonomous RCTI v3.0 Python Monolith Splitter.")
    parser.add_argument("targets", nargs="*", type=Path, default=[Path(".")], help="Files or directories to split.")
    parser.add_argument("-o", "--out-dir", type=Path, default=None, help="Override output directory (single-file mode).")
    parser.add_argument("--plan", type=Path, default=None, help="Optional JSON mapping group -> [symbols].")
    parser.add_argument("--threshold", type=int, default=150, help="LOC threshold for directory batch splits (default: 150).")
    parser.add_argument("--max-leaf-loc", type=int, default=180, help="Recursive depth-10 sub-division ceiling.")
    parser.add_argument("--dedup", choices=["last", "strict"], default="last", help="Duplicate symbol policy.")
    parser.add_argument("--future", action="store_true", help="Preview breakdown and prompt [Y/N] before applying.")
    parser.add_argument("--dry-run", action="store_true", help="Preview breakdown without writing to disk.")
    parser.add_argument("--undo", action="store_true", help="Atomically roll back the last split via .nex_trace_wal.")
    parser.add_argument("--keep-og", action="store_true", help="Also write <stem>_og.py beside split file.")
    parser.add_argument("--fix-pyproject", action="store_true", help="Auto-update pyproject.toml packages.find.")
    parser.add_argument("--verify", action="store_true", help="Verify compile/import/ruff inside nex-box.")
    parser.add_argument("--typecheck", action="store_true", help="Include basedpyright check during --verify.")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit machine-readable JSON report.")
    args = parser.parse_args(argv)
    console = Console()

    if args.undo:
        return _undo_wal(args.targets[0], console)

    workspace_root, target_files = _discover_targets(args.targets, threshold=args.threshold)
    if not target_files:
        msg = {"status": "NO_TARGETS", "message": f"No Python files exceeding {args.threshold} LOC found."}
        if emit_stdout:
            console.print(f"[yellow]{msg['message']}[/yellow]")
        return msg

    custom_groups = json.loads(args.plan.read_text(encoding="utf-8")) if args.plan else None
    previews: List[Tuple[Path, List[ComponentPlan], int]] = []
    for src in target_files:
        analysis = analyze_module(src, dedup_policy=args.dedup)
        plans = build_partition_plan(analysis, custom_groups=custom_groups)
        orig_loc = len(src.read_text(encoding="utf-8").splitlines())
        previews.append((src, plans, orig_loc))

    if args.dry_run or args.future:
        if not args.as_json:
            _render_preview(previews, console, args.max_leaf_loc)
        if args.dry_run:
            return {
                "status": "DRY_RUN",
                "targets": [
                    {"file": str(s), "orig_loc": ol, "components": [p.module_name for p in pl]}
                    for s, pl, ol in previews
                ],
            }
        ans = input("\nProceed with split? [y/N]: ").strip().lower()
        if ans not in ("y", "yes"):
            console.print("[yellow]Aborted by user. Zero files modified.[/yellow]")
            return {"status": "ABORTED"}

    wal_run_dir = workspace_root / _WAL_DIR_NAME / str(int(time.time() * 1000))
    wal_run_dir.mkdir(parents=True, exist_ok=True)
    wal_entries: List[Dict[str, str]] = []
    results: List[Dict[str, Any]] = []

    for src, plans, _ in previews:
        out_dir = args.out_dir.resolve() if (args.out_dir and len(previews) == 1) else src.parent
        bak_path = wal_run_dir / f"{src.stem}_{abs(hash(str(src)))}.py.bak"
        shutil.copy2(src, bak_path)
        if args.keep_og and out_dir == src.parent:
            og_p = src.parent / f"{src.stem}_og.py"
            if not og_p.exists():
                shutil.copy2(src, og_p)

        comp_target = out_dir / f"{src.stem}_components"
        if comp_target.is_dir():
            shutil.rmtree(comp_target)

        analysis = analyze_module(src, dedup_policy=args.dedup)
        analysis.path = src
        emit_res = emit_rcti_package(analysis, plans, out_dir)
        sub_files = subdivide_oversized_leaves(emit_res.component_dir, max_leaf_loc=args.max_leaf_loc, max_depth=10) if args.max_leaf_loc > 0 else []
        wal_entries.append({"original_path": str(src), "backup_path": str(bak_path), "component_dir": str(emit_res.component_dir)})

        gate_info = verify_split_in_nex_box(out_dir, src.stem, run_typecheck=args.typecheck) if args.verify else {"status": "SKIPPED"}
        results.append({
            "file": str(src),
            "orchestrator_loc": emit_res.orchestrator_loc,
            "components": [p.module_name for p in plans],
            "subdivided_count": len(sub_files),
            "verification": gate_info,
        })

    _atomic_write(wal_run_dir / "manifest.json", json.dumps({"entries": wal_entries}, indent=2))
    init_info = sync_with_nex_init(workspace_root, Path(wal_entries[-1]["component_dir"]))
    pyproject_note = _check_or_fix_pyproject([s.stem for s, _, _ in previews], workspace_root, args.fix_pyproject)

    report = {
        "status": "SUCCESS",
        "wal_run": wal_run_dir.name,
        "split_count": len(results),
        "results": results,
        "nex_init": init_info,
        "pyproject_note": pyproject_note,
    }
    if emit_stdout:
        if args.as_json:
            print(json.dumps(report, indent=2))
        else:
            console.print(f"[bold green]✓ Split {len(results)} file(s). WAL rollback ID: {wal_run_dir.name}[/bold green]")
            if pyproject_note:
                console.print(f"[yellow][PACKAGING][/yellow] {pyproject_note}")
    return report


def split_cli_main(argv: Optional[List[str]] = None) -> int:
    res = execute_split_cli(os.sys.argv[1:] if argv is None else argv, emit_stdout=True)
    if res.get("status") == "SUCCESS":
        for r in res.get("results", []):
            if r.get("verification", {}).get("status") == "FAILED":
                return 1
    return 0
```

---

### File 17: `tests/test_nex_trace.py`
```python
"""
tests/test_nex_trace.py - Comprehensive Verification Suite for nex-trace + bundled nex-split.
"""
from __future__ import annotations

import importlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import nex_trace
import nex_trace_components as _comp


class TestNexTraceCore(unittest.TestCase):
    def setUp(self) -> None:
        self.test_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.test_dir.name)

        (self.root / "app.py").write_text(
            '"""Main API Entry."""\n'
            'import os\nimport fastapi\n\n'
            'class ServerConfig:\n    port: int = 8080\n\n'
            '@fastapi.get("/health")\ndef health_check():\n    return {"status": "ok"}\n',
            encoding="utf-8",
        )
        (self.root / "frontend.tsx").write_text(
            'import React from "react";\n'
            'import { Header } from "./components/Header";\n'
            'export interface UserProfile { id: string; }\n'
            'export type UserRole = "ADMIN" | "GUEST";\n'
            'export const UserView = () => <div>User</div>;\n',
            encoding="utf-8",
        )
        (self.root / "engine.rs").write_text(
            'use std::sync::Arc;\n'
            'pub struct RingBuffer { capacity: usize }\n'
            'pub trait QueueTrait { fn push(&mut self); }\n'
            'pub fn init_engine() -> bool { true }\n',
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.test_dir.cleanup()

    def test_parent_proxy_and_polyglot_scan(self) -> None:
        self.assertTrue(hasattr(nex_trace, "PolyglotEngine"))
        self.assertTrue(hasattr(nex_trace, "CartographyReporter"))
        self.assertTrue(hasattr(_comp, "MermaidGenerator"))

        scan = nex_trace.PolyglotEngine(root_path=self.root).scan()
        self.assertEqual(len(scan.files), 3)
        self.assertIn("ServerConfig", scan.files["app.py"].inventory.classes_or_structs)
        self.assertIn("UserProfile", scan.files["frontend.tsx"].inventory.interfaces_or_traits)
        self.assertIn("RingBuffer", scan.files["engine.rs"].inventory.classes_or_structs)

        # Second scan hits BLAKE3/stat incremental cache
        scan2 = nex_trace.PolyglotEngine(root_path=self.root).scan()
        self.assertEqual(len(scan2.files), 3)
        self.assertTrue((self.root / ".nex_trace_cache.json").is_file())

    def test_llm_budget_and_rcti_audit(self) -> None:
        scan = nex_trace.PolyglotEngine(root_path=self.root).scan()
        brief = _comp.export_llm_context(scan, token_budget=250)
        self.assertIn("REPO SEMANTIC BRIEF", brief)
        self.assertLessEqual(len(brief), 1200)

        # Inject circular dependency to test cycle detection
        (self.root / "a.py").write_text("from b import y\nx = 1\n", encoding="utf-8")
        (self.root / "b.py").write_text("from a import x\ny = 2\n", encoding="utf-8")
        scan_cyc = nex_trace.PolyglotEngine(root_path=self.root, use_cache=False).scan()
        violations = _comp.audit_rcti_boundaries(scan_cyc)
        self.assertTrue(any("[CYCLE]" in v for v in violations))

    def test_split_future_abort_and_wal_undo(self) -> None:
        big = self.root / "monolith.py"
        big.write_text(
            '"""Monolith fixture."""\n'
            'from __future__ import annotations\n'
            'MAX_RETRIES = 3\n\n'
            'class MonolithError(Exception):\n    pass\n\n'
            'def _helper(v: int) -> int:\n    return v * 2\n\n'
            'def run_job(x: int) -> int:\n    return _helper(x) + MAX_RETRIES\n'
            + "\n".join(f"def fn_{i}(v: int) -> int:\n    return v + {i}" for i in range(12)) + "\n",
            encoding="utf-8",
        )
        orig_text = big.read_text(encoding="utf-8")

        # 1. --future with 'n' aborts cleanly with zero disk mutation
        with mock.patch("builtins.input", return_value="n"):
            res_abort = _comp.run_split_api([str(big), "--threshold", "10", "--future"])
        self.assertEqual(res_abort["status"], "ABORTED")
        self.assertFalse((self.root / "monolith_components").exists())

        # 2. --future with 'y' splits into monolith.py + monolith_components/
        with mock.patch("builtins.input", return_value="y"):
            res_ok = _comp.run_split_api([str(big), "--threshold", "10", "--future"])
        self.assertEqual(res_ok["status"], "SUCCESS")
        self.assertTrue((self.root / "monolith_components" / "__init__.py").is_file())
        self.assertTrue((self.root / "monolith_components" / "exceptions.py").is_file())

        # Verify _private symbol parity + parent proxy execution
        sys.path.insert(0, str(self.root))
        try:
            mod = importlib.import_module("monolith")
            self.assertEqual(mod.run_job(5), 13)
            self.assertEqual(mod._helper(5), 10)
        finally:
            sys.path.remove(str(self.root))
            for k in list(sys.modules):
                if k == "monolith" or k.startswith("monolith_components"):
                    sys.modules.pop(k, None)

        # 3. --undo restores original monolith.py & removes monolith_components/
        res_undo = _comp.run_split_api([str(big), "--undo"])
        self.assertEqual(res_undo["status"], "ROLLED_BACK")
        self.assertFalse((self.root / "monolith_components").exists())
        self.assertEqual(big.read_text(encoding="utf-8"), orig_text)

    def test_cli_map_and_json(self) -> None:
        cli_path = Path(__file__).resolve().parent.parent / "nex_trace.py"
        proc = subprocess.run(
            [sys.executable, str(cli_path), "map", str(self.root), "--map", "json"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["summary"]["total_files"], 3)


if __name__ == "__main__":
    unittest.main()
```


# === PASTE FULL OUTPUT ABOVE THIS ===

