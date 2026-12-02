"""
nex_trace.py - Pure CLI & Orchestrator Shell (<= 150 LOC Ceiling).
Adheres strictly to RCTI v3.0 hierarchical decomposition and parent proxy resolution.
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
        description="Polyglot AST Cartographer, RCTI v3.0 Auditor & Deep System Breakdown Engine",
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
        help="Output format: interactive terminal dashboard, Mermaid DAG, or raw JSON",
    )
    parser.add_argument("--breakdown-only", action="store_true", help="Emit deep entity breakdown inventory only")
    parser.add_argument("--audit-rcti", action="store_true", help="Audit <=150 LOC orchestrator ceilings and exit non-zero on violation")
    parser.add_argument("--ignore", nargs="*", default=[], help="Additional directory names to ignore")
    parser.add_argument("-o", "--out", type=str, default="", help="Write output directly to file path")
    return parser


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "split":
        sys.exit(_comp.dispatch_nex_split(sys.argv[2:]))

    args = build_parser().parse_args()
    console = Console()
    target_path = Path(args.target).resolve()

    if not target_path.exists():
        console.print(f"[bold red]Target path does not exist:[/bold red] {target_path}")
        sys.exit(1)

    engine = _comp.PolyglotEngine(root_path=target_path, extra_ignores=set(args.ignore))
    scan_result = engine.scan()

    if args.audit_rcti:
        violations = _comp.audit_rcti_boundaries(scan_result)
        for v in violations:
            console.print(f"[bold red][RCTI VIOLATION][/bold red] {v}")
        if not violations:
            console.print("[bold green][VERIFIED][/bold green] All RCTI v3.0 orchestrator boundaries <= 150 LOC.")
        sys.exit(1 if violations else 0)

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