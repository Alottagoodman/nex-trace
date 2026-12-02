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
