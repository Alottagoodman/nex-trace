"""subdivider.py - Thin RCTI v3.0 orchestrator for recursive depth-10 leaf subdivision."""
from __future__ import annotations

import importlib

from nex_init.router import install_parent_proxy

_comp = importlib.import_module(f"{__package__}.subdivider_components" if __package__ else "subdivider_components")
_priv_common = importlib.import_module(
    f"{__package__}.subdivider_components.common_ops" if __package__ else "subdivider_components.common_ops"
)
_priv_helper = importlib.import_module(
    f"{__package__}.subdivider_components.helper_ops" if __package__ else "subdivider_components.helper_ops"
)
_build_leaf_text = _priv_common._build_leaf_text
_bump_imports = _priv_common._bump_imports
_collect_load_names = _priv_common._collect_load_names
_forward_args = _priv_common._forward_args
_rebuild_parent_with_comp = _priv_common._rebuild_parent_with_comp
_materialize_helpers = _priv_helper._materialize_helpers

__getattr__, __dir__, __all__ = install_parent_proxy(globals(), __file__, __name__)
