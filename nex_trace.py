"""nex_trace.py - Pure CLI & Orchestrator Shell (<= 150 LOC Ceiling). Entrypoints: `nex-trace`, `nex-split`, `nex-trace split`."""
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
        description="Polyglot AST Cartographer, Semantic IR Compiler, RCTI v3.0 Auditor & Monolith Splitter",
        epilog="Note: Use `nex-trace` and `nex-split` directly when `nex` on PATH invokes NEX-APEX.",
    )
    parser.add_argument("target", nargs="?", default=".", help="Target directory or file (or 'map')")
    parser.add_argument("extra_target", nargs="?", default=None, help="Optional path when using `nex-trace map <path>`")
    parser.add_argument("--map", choices=["terminal", "mermaid", "json", "llm", "ir"], default="terminal", help="Output format")
    parser.add_argument("--tier", choices=["auto", "L0", "L1", "L2", "L3"], default="auto", help="Semantic IR resolution tier")
    parser.add_argument("--token-budget", type=int, default=1200, help="Token budget for `--map llm` / `--map ir`")
    parser.add_argument("--inspect", type=str, default="", help="Inspect file or qualname at L1/L2/L3")
    parser.add_argument("--slice", type=str, default="", help="Extract forward/backward causal cone for symbol")
    parser.add_argument("--direction", choices=["forward", "backward", "both"], default="both", help="Slice direction")
    parser.add_argument("--depth", type=int, default=3, help="Max traversal depth for `--slice`")
    parser.add_argument("--dataflow", type=str, default="", help="Trace readers/writers/locks for symbol or state")
    parser.add_argument("--invariants", action="store_true", help="Emit schema constraints, guards, raises, and lock orders")
    parser.add_argument("--impact", nargs="*", default=None, help="Compute impacted symbols & minimal test subset")
    parser.add_argument("--git-ref", type=str, default="", help="Compare against git ref for `--impact`")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Force raw JSON output for query flags")
    parser.add_argument("--raw", action="store_true", help="Disable ANSI color styling on terminal output")
    parser.add_argument("--breakdown-only", action="store_true", help="Emit deep entity breakdown inventory only")
    parser.add_argument("--audit-rcti", action="store_true", help="Audit <=150/<=180 LOC, cycles, and stubs")
    parser.add_argument("--max-leaf-loc", type=int, default=180, help="Leaf LOC ceiling for --audit-rcti")
    parser.add_argument("--ignore", nargs="*", default=[], help="Additional directory names to ignore")
    parser.add_argument("--exclude", nargs="*", default=[], help="Additional glob/directory patterns to exclude")
    parser.add_argument("--include-nested", action="store_true", help="Include subdirs with own pyproject.toml/Cargo.toml")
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
    excludes = set(args.ignore) | set(args.exclude)
    scan_result = _comp.PolyglotEngine(root_path=target_path, extra_ignores=excludes, include_nested=args.include_nested).scan()
    if args.audit_rcti:
        violations = _comp.audit_rcti_boundaries(scan_result, max_leaf_loc=args.max_leaf_loc, extra_excludes=sorted(excludes), include_nested=args.include_nested)
        for v in violations:
            console.print(f"[bold red][RCTI VIOLATION][/bold red] {v}")
        if not violations:
            console.print("[bold green][VERIFIED][/bold green] All RCTI v3.0 boundaries, cycles, and stubs passed.")
        return 1 if violations else 0
    graph = _comp.compile_system_graph(scan_result)
    kind, payload = "", None  # type: ignore[var-annotated]
    if args.inspect:
        kind, payload = "ir", _comp.inspect_unit(scan_result, graph, args.inspect, tier=("L2" if args.tier == "auto" else args.tier), as_json=args.as_json)
    elif args.slice:
        kind, payload = "ir", _comp.slice_cone(scan_result, graph, args.slice, direction=args.direction, max_depth=args.depth, tier=("L1" if args.tier == "auto" else args.tier), as_json=args.as_json)
    elif args.dataflow:
        kind, payload = "dataflow", _comp.trace_dataflow(scan_result, graph, args.dataflow)
    elif args.invariants:
        kind, payload = "invariants", _comp.find_invariants(scan_result, graph)
    elif args.impact is not None or args.git_ref:
        kind, payload = "impact", _comp.diff_impact(scan_result, graph, changed=args.impact, git_ref=args.git_ref or None)
    elif args.map == "mermaid":
        kind, payload = "raw", _comp.MermaidGenerator.generate(scan_result)
    elif args.map == "json":
        kind, payload = "raw", json.dumps(scan_result.to_dict(include_semantic=(args.tier != "auto")), indent=2)
    elif args.map in ("llm", "ir"):
        kind, payload = "ir", _comp.export_llm_context(scan_result, token_budget=args.token_budget, tier=args.tier)
    else:
        _comp.CartographyReporter(scan_result=scan_result, console=console).render_full_dashboard(breakdown_only=args.breakdown_only)
        return 0
    plain_out = _comp.render_cli_output(kind, payload, console, as_json=args.as_json, raw_plain=(args.raw or bool(args.out)))
    if args.out:
        Path(args.out).write_text(plain_out if plain_out is not None else (payload if isinstance(payload, str) else json.dumps(payload, indent=2)), encoding="utf-8")
        console.print(f"[bold green]✓ Wrote output to:[/bold green] {args.out}")
    elif plain_out is not None:
        print(plain_out)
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
