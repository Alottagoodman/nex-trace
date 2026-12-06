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

## Architectural Topology (v0.5.1)
