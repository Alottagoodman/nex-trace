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
