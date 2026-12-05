"""
nex_trace_components/semantic_ir.py - Thin RCTI Orchestrator Proxy for Semantic IR Engine.
"""
from __future__ import annotations

import importlib

from nex_init.router import install_parent_proxy

_comp = importlib.import_module(
    f"{__package__}.semantic_ir_components" if __package__ else "semantic_ir_components"
)

__getattr__, __dir__, __all__ = install_parent_proxy(globals(), __file__, __name__)
