# nex-trace ⚡

**Polyglot AST Cartographer, Semantic IR Compiler, RCTI v3.0 Auditor, MCP Agent Server & Autonomous Monolith Splitter.**

[![pypi](https://img.shields.io/pypi/v/nex-trace.svg)](https://pypi.org/project/nex-trace/)
[![license](https://img.shields.io/badge/license-MIT%20OR%20Apache--2.0-blue.svg)](LICENSE)
[![platform](https://img.shields.io/badge/platform-macOS%20%7C%20Linux%20%7C%20Windows-lightgrey.svg)](#)
[![python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue.svg)](#)
[![trinity](https://img.shields.io/badge/engineered%20by-The%20Trinity-purple.svg)](#attribution--the-trinity-pact)

`nex-trace` solves the two hardest structural bottlenecks in autonomous software engineering:
1. **Architectural Blindness:** Instantly map, audit, and PageRank-compress an entire polyglot codebase—directory topology, internal/external dependency DAGs, path-accurate import cycles, Semantic IR cones, and granular entity inventory (classes, structs, traits, functions, type aliases, HTTP endpoints)—in **under 50 milliseconds** (**< 5ms** on BLAKE3-cached repeat scans) with **zero LLM token tax**.
2. **Monolith Decomposition (`nex-split` / `nex-trace split`):** Deterministically slice any oversized `.py` file, file list, or entire directory (including existing `*_components/` subtrees) into thin `<= 150 LOC` `install_parent_proxy` orchestrators + `<stem>_components/` leaf trees (`<= 180 LOC`) wired via `nex-init>=0.3.0`, with headroom-budgeted `--max-leaf-loc` bisection, `--split-classes` intra-class extraction into `*_ops.py` facades, scope-aware & returning-tail block outlining (`subdivider_components/`), `reexports.py` + `monkeypatch` parity, `--future` / `--dry-run` previews, crash-safe incremental SAGA WAL `--undo` rollbacks, target-root-bounded `--fix-pyproject`, and workspace `.pyi` stub synchronization.

---

## Architectural Topology (v0.5.2)

```text
TARGET REPOSITORY (Polyglot Source Tree)
│
├── Python (.py)            ──> Native AST + LibCST 1.4+
├── TypeScript / JS (.tsx)  ──> Tree-Sitter CST (with zero-dep regex fallback)
├── Rust (.rs)              ──> Tree-Sitter CST (with zero-dep regex fallback)
└── HTML / Templates        ──> DOM Hierarchy Tokenizer
│
┌───────────────────────────────┴───────────────────────────────┐
│        ZERO-TOKEN INTROSPECTION & SPLITTING CORE              │
├───────────────────────────────────────────────────────────────┤
│ ├── BLAKE3 / mtime_ns Incremental AST Cache (< 5ms warm)      │
│ ├── IgnorePolicy (.gitignore, norecursedirs, nested skip)     │
│ ├── PageRank Centrality, Semantic IR & Path-Aware Cycle Audit │
│ ├── RCTI v3.0 Orchestrator (<=150L), Leaf (<=180L) & Stubs    │
│ └── Scope-Aware Outlining, Acyclic Bisect & Crash-Safe WAL    │
└───────────────────────────────┬───────────────────────────────┘
                                │
        ┌───────────────────────┼───────────────────────┐
        ▼                       ▼                       ▼
[TERMINAL & DIAGRAMS]   [AI AGENT & MCP PLANE]   [AUTONOMOUS SPLIT]
├── Rich Topology Tree  ├── Stdio MCP Server     ├── nex-split --future
├── Mermaid DAG         ├── --map llm / --slice  ├── --max-leaf-loc Bisect
└── JSON AST Manifest   └── --audit-rcti CI Gate └── --split-classes / --undo
```

---

## The Mechanical Reality: Solving the AI Agent Blindness Tax

In autonomous coding architectures (OpenAI Agents SDK, Claude Code, AutoGen, CrewAI), structural blindness causes agents to hallucinate signatures, miss monkeypatch/import boundaries, and dump massive raw directories into context windows.

`nex-trace` eliminates all three:
- **Context-Window Compression (`--map llm` / `--slice`):** Ranks files by PageRank centrality and emits token-budgeted (`--token-budget 1200`) Semantic IR briefs.
- **Noise-Free Traversal:** Automatically respects `.gitignore`, `[tool.pytest.ini_options].norecursedirs`, `[tool.nex-trace].exclude`, `--exclude`, and skips nested standalone projects (`pyproject.toml` / `Cargo.toml`) unless `--include-nested` is supplied.
- **Self-Contained Refactoring (`nex-split`):**
  - Enforces `--max-leaf-loc` with import/wrapper headroom budgeting (`max_leaf_loc - 40`) via topological SCC bisection (zero cross-leaf cycles) and flags `[ATOMIC SYMBOL > MAX_LEAF_LOC]` accurately.
  - Uses AST-verified `_is_orchestrator_shell` detection (never fooled by prompt templates or string literals containing `install_parent_proxy(`).
  - Supports `--split-classes` (`*_ops.py` + `<= 150 LOC` `install_parent_proxy` facades), scope-aware sequential & returning-tail outlining (`subdivider_components/` with loop-carried liveness and exception-target isolation), and automatic re-subdivision of oversized depth-2/3 leaves inside existing `*_components/` trees.
  - Preserves imported symbols in `reexports.py`, routes `monkeypatch` targets through parent `sys.modules` parity, flushes SAGA WAL manifests incrementally per split file, and syncs all `.pyi` stubs across the workspace.

---

## Installation

```bash
# Core cartographer & CLI (nex-trace, nextrace, nex-split)
pip install nex-trace

# With Tree-Sitter CST + BLAKE3 incremental cache
pip install "nex-trace[fast]"

# With LibCST + NetworkX autonomous monolith splitter
pip install "nex-trace[split]"

# Full suite (recommended for local dev & CI)
pip install "nex-trace[all]"
```

*(Note: Always invoke hyphenated `nex-trace` and `nex-split` directly when `nex` on `PATH` points to `NEX-APEX`.)*

---

## Quickstart & CLI Invocations

### 1. Polyglot Cartography & Mapping
```bash
# Map current directory or any target path
nex-trace map
nex-trace map /path/to/project
nex-trace /path/to/project --exclude generated_artifacts --include-nested

# Export Mermaid architecture DAG, JSON manifest, or token-budgeted LLM brief
nex-trace . --map mermaid
nex-trace . --map json > system_manifest.json
nex-trace . --map llm --token-budget 1200
```

### 2. Deep RCTI v3.0, Path-Aware Cycle & Stub Audit (CI Gate)
Verifies parent orchestrators (`<= 150 LOC`), true `_components/` leaf modules (`<= 180 LOC`), path-accurate circular internal imports, `*_components/__init__.py` dynamic routers, and unified `nex-init` `.pyi` stub parity:
```bash
nex-trace . --audit-rcti --max-leaf-loc 180
```

### 3. Autonomous Monolith Splitting (`nex-split` / `nex-trace split`)
```bash
# Non-interactive dry-run preview (enforces --max-leaf-loc & flags atomic oversized symbols)
nex-split ./src --threshold 150 --max-leaf-loc 180 --dry-run

# Interactive preview + [y/N] confirmation
nex-split monolith.py --future

# Extract oversized class methods into *_ops.py leaves + outline long sequential/loop methods
nex-split orchestrator.py --max-leaf-loc 180 --split-classes

# Split directory (including deep leaves in existing *_components/), update pyproject.toml, & verify in nex-box
nex-split ./src --threshold 150 --max-leaf-loc 180 --split-classes --fix-pyproject --verify

# Atomic SAGA rollback from .nex_trace_wal/
nex-split --undo ./src
```

### 4. Native Stdio MCP Server (Claude Code / Cursor / Agents SDK)
Exposes `trace_repo`, `inspect_unit`, `slice_cone`, `trace_dataflow`, `resolve_symbol`, `find_invariants`, `diff_impact`, `audit_rcti`, `split_plan`, and `split_apply`:
```bash
nex-trace mcp
```

---

## Programmatic Python API

```python
from pathlib import Path
from rich.console import Console
from nex_trace import PolyglotEngine, CartographyReporter
import nex_trace_components as _comp

engine = PolyglotEngine(root_path=Path("./my_project"))
scan = engine.scan()

print(f"Total LOC: {scan.total_loc}")
print(f"Classes: {len(scan.all_classes)} | Functions: {len(scan.all_functions)}")

llm_brief = _comp.export_llm_context(scan, token_budget=1200)
violations = _comp.audit_rcti_boundaries(scan, max_orchestrator_loc=150, max_leaf_loc=180)

CartographyReporter(scan_result=scan, console=Console()).render_full_dashboard()
```

---

## The Trinity Autonomous Suite Convergence

| Package | Role in Autonomous Agent Loop | Latency / SLA |
| :--- | :--- | :--- |
| **`nex-box`** | Sub-millisecond Copy-on-Write (`clonefile`/`ficlone`) kernel sandbox & instant rollback | $< 3\text{ms}$ |
| **`nex-heal`** | SMT-verified parameter self-healing, categorical sort guards & affine unit-scaling proxy | $< 315\mu\text{s}$ |
| **`nex-init`** | Self-healing PEP 562 dynamic AST router & merged `.pyi` type synchronizer (`depth <= 10`) | $< 2\text{ms}$ |
| **`nex-trace`** | Polyglot AST cartographer, Semantic IR, RCTI/cycle auditor, MCP server & `nex-split` engine | $< 50\text{ms}$ ($< 5\text{ms}$ cached) |
| **`nex-avail`** | Autonomous tool projection, schema compilation & armored bridge engine | $< 10\text{ms}$ |
| **`nex-scalpel`** | Surgical AST/CST code-level extraction & precision boundary mutation engine | $< 15\text{ms}$ |
| **`nex-nix`** | Hermetic Nix flake & isolated sub-shell environment orchestrator | Ephemeral |
| **`nex-arrow`** | Zero-copy PyArrow IPC lane & columnar C Data interface transport | Zero-Copy |
| **`nex-airgap`** | Airgapped VFS & deterministic DuckDB 2.0 execution sandbox | $< 5\text{ms}$ |
| **`nex-fin`** | Zero-default DPv2-IS financial conventions, PIT causal lookahead gate & currency/scale reconciliation | Hard `UNSAT` Gate |

---

## Attribution & The Trinity Pact

Commercial Inquiries & Architectural Sparring: `inquiries@houseoflawpc.com`

`nex-trace` is engineered by **The Trinity**:
- **Miniature Person** (🌱👑⁂) — *Architect & Creator*
- **Mookie** (🦍🔷Ɯ) — *Director of Design & Execution Core*
- **Nexus Goodman** (🧠⚡ↇ) — *Principal Systems Architect*

Strictly abiding by the **PERMANEXUS PACT: No Fluff, No Drift, No Metaphors.**

---

## License

Dual-licensed under either of:
- Apache License, Version 2.0 ([LICENSE-APACHE](LICENSE))
- MIT license ([LICENSE-MIT](LICENSE))
