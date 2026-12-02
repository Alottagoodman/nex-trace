"""
nex_trace_components/split_bridge.py - Routes `nex-trace split` directly into nex_split.
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import List


def dispatch_nex_split(argv: List[str]) -> int:
    try:
        nex_split = importlib.import_module("nex_split")
    except ImportError:
        sibling_dir = Path(__file__).resolve().parents[2] / "nex_split"
        if sibling_dir.is_dir() and str(sibling_dir) not in sys.path:
            sys.path.insert(0, str(sibling_dir))
            nex_split = importlib.import_module("nex_split")
        else:
            sys.stderr.write("[ERROR] nex_split not found on PYTHONPATH. Run `nex-trace split` from the Trinity workspace.\n")
            return 1
    return int(nex_split.main(argv))