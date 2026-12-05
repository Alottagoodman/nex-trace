"""
nex_trace_components/llm_exporter.py - Proxy-Pierced PageRank & #NEX_IR v1 Brief Exporter.
"""
from __future__ import annotations

from typing import Dict

from .models import RepositoryScanResult
from .semantic_ir_components.compact_ir_emitter import emit_compact_ir
from .semantic_ir_components.proxy_and_effects import compile_system_graph


def _pagerank_scores(scan: RepositoryScanResult, damping: float = 0.85, iters: int = 24) -> Dict[str, float]:
    return compile_system_graph(scan).pagerank


def export_llm_context(
    scan: RepositoryScanResult,
    token_budget: int = 1200,
    tier: str = "auto",
    dedup_proxies: bool = True,
) -> str:
    """Emits #NEX_IR v1 proxy-pierced, token-budgeted semantic brief (~4 chars/token)."""
    return emit_compact_ir(
        scan=scan,
        tier=tier,
        token_budget=token_budget,
        dedup_proxies=dedup_proxies,
    )
