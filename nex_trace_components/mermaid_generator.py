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
