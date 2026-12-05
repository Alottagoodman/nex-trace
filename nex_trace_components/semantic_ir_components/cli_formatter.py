"""cli_formatter.py - Zero-Fluff Terminal & Compact Report Formatter for #NEX_IR v1 & Query Results."""
from __future__ import annotations

import json
from typing import Any, Dict

from rich.box import SIMPLE
from rich.console import Console
from rich.table import Table
from rich.text import Text


def _render_ir_rich(ir_text: str, console: Console) -> None:
    for ln in ir_text.splitlines():
        if not ln:
            console.print()
        elif ln.startswith(("#NEX_IR", "#SLICE_CONE", "#L3")):
            console.print(Text(ln, style="bold cyan"))
        elif ln.startswith(("@EFF", "@PROXIES")):
            console.print(Text(ln, style="dim yellow"))
        elif ln.startswith("#F") or ln.startswith("[d="):
            t = Text()
            if " -> " in ln:
                head, tail = ln.split(" -> ", 1)
                t.append(head, style="bold green")
                t.append(" -> ", style="dim")
                t.append(tail, style="cyan")
            else:
                t.append(ln, style="bold green")
            console.print(t)
        elif ln.startswith("  S "):
            console.print(Text(ln, style="magenta"))
        elif ln.startswith(("  F ", "  AF ", "  M ", "  AM ", "  C ", "  R ")):
            t = Text()
            if " -> " in ln:
                head, tail = ln.split(" -> ", 1)
                t.append(head, style="white")
                t.append(" -> ", style="dim")
                t.append(tail, style="cyan")
            else:
                t.append(ln, style="white")
            console.print(t)
        elif ln.startswith(("    ?", "    !")):
            console.print(Text(ln, style="yellow"))
        elif ln.startswith(("    rw:", "    flow:", "    <-", "  const:", "  env:", "  props:")):
            console.print(Text(ln, style="dim"))
        else:
            console.print(ln)


def _render_dataflow_table(payload: Dict[str, Any], console: Console) -> None:
    console.print(f"[bold cyan]DATAFLOW TRACE:[/bold cyan] {payload['target']}  [dim]schemas={len(payload['schemas'])} writers={len(payload['writers'])} readers={len(payload['readers_and_callers'])} locks={len(payload['lock_holders'])}[/dim]")
    tbl = Table(box=SIMPLE, show_header=True)
    tbl.add_column("Role", style="yellow", width=8)
    tbl.add_column("Qualname", style="green")
    tbl.add_column("Lines", style="dim", justify="right", width=9)
    tbl.add_column("Effects / Detail", style="cyan")
    for s in payload["schemas"]:
        tbl.add_row("SCHEMA", s, "—", "definition")
    for w in payload["writers"]:
        tbl.add_row("WRITE", w["qualname"], f"{w['lines'][0]}-{w['lines'][1]}", f"e={w['effects']} w={','.join(w['writes'][:4])}")
    for r in payload["readers_and_callers"]:
        tbl.add_row("READ", r["qualname"], f"{r['lines'][0]}-{r['lines'][1]}", f"e={r['effects']}")
    for lk in payload["lock_holders"]:
        tbl.add_row("LOCK", lk["qualname"], f"{lk['lines'][0]}-{lk['lines'][1]}", ",".join(lk["locks"]))
    console.print(tbl)


def _render_invariants_table(payload: Dict[str, Any], console: Console) -> None:
    console.print(f"[bold cyan]INVARIANTS ({payload['scope']}):[/bold cyan] schemas={len(payload['schema_constraints'])} guards={len(payload['runtime_guards'])} locks={len(payload['lock_orders'])}")
    tbl = Table(box=SIMPLE, show_header=True)
    tbl.add_column("Kind", style="yellow", width=7)
    tbl.add_column("Symbol", style="green")
    tbl.add_column("Constraints / Guards / Raises", style="white")
    for sc in payload["schema_constraints"]:
        detail = (f"extra={sc['extra']} | " if sc["extra"] else "") + ", ".join(sc["constrained_fields"][:6])
        tbl.add_row("SCHEMA", sc["schema"], detail)
    for g in payload["runtime_guards"]:
        bits = g["guards"][:3] + ([f"raises:{','.join(g['raises'])}"] if g["raises"] else [])
        tbl.add_row("GUARD", f"{g['qualname']} [{g['lines'][0]}-{g['lines'][1]}]", " ; ".join(bits))
    for lk in payload["lock_orders"]:
        tbl.add_row("LOCK", f"{lk['qualname']} [{lk['lines'][0]}-{lk['lines'][1]}]", " -> ".join(lk["locks"]))
    console.print(tbl)


def _render_impact_table(payload: Dict[str, Any], console: Console) -> None:
    console.print(f"[bold cyan]DIFF IMPACT:[/bold cyan] seeds={len(payload['seed_symbols'])} impacted={len(payload['impacted_symbols'])} tests={len(payload['minimal_test_files'])}")
    tbl = Table(box=SIMPLE, show_header=True)
    tbl.add_column("Category", style="yellow", width=12)
    tbl.add_column("Items", style="green")
    tbl.add_row("Files", ", ".join(payload["impacted_files"]) or "none")
    tbl.add_row("Test Files", ", ".join(payload["minimal_test_files"]) or "none")
    tbl.add_row("Test Syms", ", ".join(payload["minimal_test_symbols"][:12]) or "none")
    console.print(tbl)


def render_cli_output(
    kind: str,
    payload: Any,
    console: Console,
    as_json: bool = False,
    raw_plain: bool = False,
) -> str | None:
    if as_json:
        return json.dumps(payload, indent=2) if not isinstance(payload, str) else payload
    if isinstance(payload, str):
        if raw_plain or not console.is_terminal:
            return payload
        _render_ir_rich(payload, console)
        return None
    if raw_plain or not console.is_terminal:
        lines = [f"#{kind.upper()} {json.dumps(payload, separators=(',', ':'))}"]
        return "\n".join(lines)
    if kind == "dataflow":
        _render_dataflow_table(payload, console)
    elif kind == "invariants":
        _render_invariants_table(payload, console)
    elif kind == "impact":
        _render_impact_table(payload, console)
    else:
        return json.dumps(payload, indent=2)
    return None
