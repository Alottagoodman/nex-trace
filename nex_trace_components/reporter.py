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
