"""
nex_trace_components/split_bridge.py - Routes `nex split`, `nex-split`, & `nex-trace split` into bundled splitter.
"""
from __future__ import annotations

import sys
from typing import Any, Dict, List


def dispatch_nex_split(argv: List[str]) -> int:
    try:
        from .splitter import batch_and_wal
    except ImportError as exc:
        sys.stderr.write(
            f"[ERROR] Splitter dependencies missing ({exc}). Install via: pip install \"nex-trace[split]\"\n"
        )
        return 1
    return int(batch_and_wal.split_cli_main(argv))


def run_split_api(argv: List[str]) -> Dict[str, Any]:
    from .splitter import batch_and_wal
    return batch_and_wal.execute_split_cli(argv, emit_stdout=False)
