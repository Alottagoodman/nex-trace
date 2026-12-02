# nex-trace ⚡

**Polyglot AST Cartographer, RCTI v3.0 Auditor, MCP Agent Server & Autonomous Monolith Splitter.**

[![pypi](https://img.shields.io/pypi/v/nex-trace.svg)](https://pypi.org/project/nex-trace/)
[![license](https://img.shields.io/badge/license-MIT%20OR%20Apache--2.0-blue.svg)](LICENSE)
[![platform](https://img.shields.io/badge/platform-macOS%20%7C%20Linux%20%7C%20Windows-lightgrey.svg)](#)
[![python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue.svg)](#)
[![trinity](https://img.shields.io/badge/engineered%20by-The%20Trinity-purple.svg)](#attribution--the-trinity-pact)

`nex-trace` solves the two hardest structural bottlenecks in autonomous software engineering:
1. **Architectural Blindness:** Instantly map, audit, and PageRank-compress an entire polyglot codebase—directory topology, internal/external dependency DAGs, import cycles, and granular entity inventory (classes, structs, traits, functions, type aliases, HTTP endpoints)—in **under 50 milliseconds** (and **< 5ms** on BLAKE3-cached repeat scans) with **zero LLM token tax**.
2. **Monolith Decomposition (`nex-split`):** Deterministically slice any oversized `.py` file, file list, or entire directory into a thin `<= 150 LOC` parent orchestrator + `<stem>_components/` leaf tree wired via `nex-init`, complete with `--future` interactive `[Y/N]` previews, SAGA WAL `--undo` rollbacks, `pyproject.toml` packaging sync, and `nex-box` CoW verification.

---

## Architectural Topology (v0.3.0 Unified)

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
│ ├── PageRank Centrality & Circular Import Cycle Detector      │
│ ├── RCTI v3.0 Orchestrator (<=150L) & Leaf (<=180L) Auditor   │
│ └── Bundled LibCST + NetworkX Monolith Splitter + SAGA WAL    │
└───────────────────────────────┬───────────────────────────────┘
                                │
        ┌───────────────────────┼───────────────────────┐
        ▼                       ▼                       ▼
[TERMINAL & DIAGRAMS]   [AI AGENT & MCP PLANE]   [AUTONOMOUS SPLIT]
├── Rich Topology Tree  ├── Stdio MCP Server     ├── nex split --future
├── Mermaid DAG         ├── --map llm (budgeted) ├── Dir Batch + Topo Sort
└── JSON AST Manifest   └── --audit-rcti CI Gate └── .nex_trace_wal --undo
```

---

## The Mechanical Reality: Solving the AI Agent Blindness Tax

In autonomous coding architectures (OpenAI Agents SDK, Claude Code, AutoGen, CrewAI), up to **18% of agent failures** stem directly from architectural blindness:

1. **The Grep & Tree Fallacy:** Standard `tree` gives file paths without semantic meaning. `grep` produces unstructured string fragments stripped of lexical scope. Autonomous agents hallucinate missing methods and mutate the wrong modules.
2. **The 50,000-Token Prompt Tax:** Naive repair loops dump entire directories of raw code into LLM context windows to diagnose a localized failure, inducing massive API billing costs and middle-context attention decay.
3. **Ghost Pass & Monolith Rot:** Oversized monolithic files (`> 500 LOC`) blow past agent edit windows, while circular imports and missing `.pyi` stubs cause silent `AttributeError` / type-checker drift.

`nex-trace` eliminates all three:
- **Context-Window Compression (`--map llm`):** Ranks files by PageRank centrality on the internal import graph and emits a token-budgeted (`--token-budget 1200`) semantic brief, slashing LLM prompt tax by up to **80%**.
- **Self-Contained Refactoring (`nex split`):** Converts any `monolith.py` into `monolith.py` (`<= 15 LOC` proxy) + `monolith_components/` (domain-clustered into `schemas.py`, `exceptions.py`, `routes.py`, `cli.py`, `config.py`, and modularity-clustered `*_ops.py`), preserving `_private` symbol parity and auto-generating `.pyi` stubs via `nex-init`.

---

## Installation

```bash
# Core cartographer & CLI (nex, nex-trace, nextrace, nex-split)
pip install nex-trace

# With Tree-Sitter CST + BLAKE3 incremental cache
pip install "nex-trace[fast]"

# With LibCST + NetworkX autonomous monolith splitter
pip install "nex-trace[split]"

# Full suite (recommended for local dev & CI)
pip install "nex-trace[all]"
# or with uv:
uv pip install "nex-trace[all]"
```

---

## Quickstart & CLI Invocations

### 1. Polyglot Cartography & Mapping
```bash
# Map current directory or any path from anywhere in your terminal
nex trace map
nex trace map /path/to/project
nex-trace /path/to/project

# Export copy-paste Mermaid architecture DAG or raw JSON manifest
nex-trace . --map mermaid
nex-trace . --map json > system_manifest.json

# PageRank-prioritized LLM context brief capped at 1,200 tokens
nex-trace . --map llm --token-budget 1200
```

### 2. Deep RCTI v3.0 & Cycle Audit (CI Gate)
Verifies parent orchestrators (`<= 150 LOC`), leaf modules (`<= 180 LOC`), circular internal imports, `*_components/__init__.py` dynamic routers, and `nex-init` `.pyi` stub parity:
```bash
nex-trace . --audit-rcti --max-leaf-loc 180
```

### 3. Autonomous Monolith Splitting (`nex split` / `nex-split`)
```bash
# Preview breakdown of a file or entire folder and confirm [y/N]
nex split monolith.py --future
nex split ./src --threshold 150 --future

# Non-interactive dry-run table (zero disk writes)
nex split ./src --dry-run

# Split entire directory in topological order, update pyproject.toml, & verify in nex-box
nex split ./src --threshold 150 --fix-pyproject --verify

# Atomic SAGA rollback from .nex_trace_wal/
nex split --undo ./src
```

### 4. Native Stdio MCP Server (Claude Code / Cursor / Agents SDK)
Exposes `trace_repo`, `audit_rcti`, `split_plan`, and `split_apply` over zero-dependency JSON-RPC stdio:
```bash
nex-trace mcp
# or:
nex trace mcp
```

---

## Programmatic Python API

```python
from pathlib import Path
from rich.console import Console
from nex_trace import PolyglotEngine, CartographyReporter
import nex_trace_components as _comp

# 1. Scan any polyglot repository (uses BLAKE3 incremental cache automatically)
engine = PolyglotEngine(root_path=Path("./my_project"))
scan = engine.scan()

print(f"Total LOC: {scan.total_loc}")
print(f"Classes: {len(scan.all_classes)} | Functions: {len(scan.all_functions)}")

# 2. Extract PageRank-ranked LLM brief under 1,200 tokens
llm_brief = _comp.export_llm_context(scan, token_budget=1200)

# 3. Audit RCTI v3.0 boundaries, leaf ceilings, and import cycles
violations = _comp.audit_rcti_boundaries(scan, max_orchestrator_loc=150, max_leaf_loc=180)

# 4. Render Rich dashboard
reporter = CartographyReporter(scan_result=scan, console=Console())
reporter.render_full_dashboard()
```

---

## The Trinity Autonomous Suite Convergence

`nex-trace` operates as the visual, structural, and refactoring sensory organ of **The Trinity** autonomous engineering suite:

| Package | Role in Autonomous Agent Loop | Latency / SLA |
| :--- | :--- | :--- |
| **`nex-box`** | Sub-millisecond Copy-on-Write (`clonefile`/`ficlone`) kernel sandbox & instant rollback | $< 3\text{ms}$ |
| **`nex-heal`** | SMT-verified parameter self-healing, categorical sort guards & affine unit-scaling proxy | $< 315\mu\text{s}$ |
| **`nex-init`** | Self-healing PEP 562 dynamic AST router & merged `.pyi` type synchronizer (`depth <= 10`) | $< 2\text{ms}$ |
| **`nex-trace`** | Polyglot AST cartographer, RCTI/cycle auditor, MCP server & bundled `nex-split` engine | $< 50\text{ms}$ ($< 5\text{ms}$ cached) |
| **`nex-avail`** | Autonomous tool projection, schema compilation & armored bridge engine | $< 10\text{ms}$ |
| **`nex-scalpel`** | Surgical AST/CST code-level extraction & precision boundary mutation engine | $< 15\text{ms}$ |
| **`nex-nix`** | Hermetic Nix flake & isolated sub-shell environment orchestrator (C++/native lib isolation) | Ephemeral |
| **`nex-arrow`** | Zero-copy PyArrow IPC lane & columnar C Data interface transport | Zero-Copy |
| **`nex-airgap`** | Airgapped VFS & deterministic DuckDB 2.0 execution sandbox | $< 5\text{ms}$ |
| **`nex-fin`** *(upcoming)* | Zero-default DPv2-IS financial convention contracts (`DayCountConvention`, `PriceBasis`, `ISO4217Currency`), Point-in-Time (`knowledge_ts <= as_of_ts`) causal lookahead gate & `nex-heal` currency/scale homogeneity morphism | Hard `UNSAT` Gate |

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

