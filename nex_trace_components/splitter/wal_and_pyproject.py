"""wal_and_pyproject.py - SAGA WAL rollback & target-root-bounded pyproject.toml synchronization."""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from rich.console import Console

from .emitter import _atomic_write

_WAL_DIR_NAME = ".nex_trace_wal"


def _find_bounded_pyproject(target_root: Path, explicit_pyproject: Optional[Path] = None) -> Tuple[Optional[Path], bool]:
    if explicit_pyproject is not None:
        pp = explicit_pyproject.resolve()
        return (pp if pp.is_file() else None), True
    root = target_root.resolve()
    if (root / "pyproject.toml").is_file():
        return root / "pyproject.toml", True
    cur = root
    for _ in range(2):
        if (cur / ".git").exists() or (cur / "Cargo.toml").is_file():
            break
        parent = cur.parent
        if parent == cur:
            break
        if (parent / "pyproject.toml").is_file():
            return parent / "pyproject.toml", False
        cur = parent
    return None, False


def _check_or_fix_pyproject(
    stems: List[str],
    target_root: Path,
    auto_fix: bool,
    explicit_pyproject: Optional[Path] = None,
    allow_prompt: bool = False,
) -> Optional[str]:
    pp, is_in_target_root = _find_bounded_pyproject(target_root, explicit_pyproject=explicit_pyproject)
    if pp is None:
        return f"Explicit --pyproject not found: {explicit_pyproject}" if explicit_pyproject is not None else None
    if auto_fix and not is_in_target_root:
        if allow_prompt and sys.stdin.isatty():
            if input(f"Update ancestor pyproject outside target root ({pp})? [y/N]: ").strip().lower() not in ("y", "yes"):
                return f"[SKIPPED] Ancestor {pp} left untouched. Use --pyproject {pp} to confirm."
        else:
            return f"[SKIPPED] Refusing silent mutation of ancestor pyproject.toml outside target root ({pp}). Pass --pyproject {pp} explicitly."

    txt = pp.read_text(encoding="utf-8")
    missing = [s for s in stems if re.search(rf'["\']{re.escape(s)}["\']', txt) and f"{s}_components" not in txt]
    if not missing:
        return None
    additions = [f'"{s}_components*"' for s in missing]
    if auto_fix and "[tool.setuptools.packages.find]" in txt:
        new_txt = re.sub(r"(include\s*=\s*\[)([^\]]*)(\])", lambda m: f"{m.group(1)}{m.group(2).rstrip()}, {', '.join(additions)}{m.group(3)}", txt, count=1)
        if new_txt != txt:
            _atomic_write(pp, new_txt)
            return f"Updated {pp} to include {', '.join(additions)}"
    return f"pyproject.toml ({pp}) packages.find should include: {', '.join(additions)}"


def _undo_wal(target: Path, console: Console) -> Dict[str, Any]:
    root = target.resolve() if target.is_dir() else target.resolve().parent
    wal_root = root / _WAL_DIR_NAME
    if not wal_root.is_dir():
        raise FileNotFoundError(f"No WAL rollback directory found at {wal_root}")
    runs = sorted(d for d in wal_root.iterdir() if d.is_dir() and (d / "manifest.json").is_file())
    if not runs:
        raise FileNotFoundError(f"No rollback manifests found in {wal_root}")
    latest = runs[-1]
    manifest = json.loads((latest / "manifest.json").read_text(encoding="utf-8"))
    restored: List[str] = []
    for entry in reversed(manifest["entries"]):
        orig, bak, comp_dir = Path(entry["original_path"]), Path(entry["backup_path"]), Path(entry["component_dir"])
        if bak.is_file():
            _atomic_write(orig, bak.read_text(encoding="utf-8"))
            restored.append(str(orig))
        if comp_dir.is_dir():
            shutil.rmtree(comp_dir)
        if orig.with_suffix(".pyi").is_file():
            orig.with_suffix(".pyi").unlink()
    for pc in root.rglob("__pycache__"):
        shutil.rmtree(pc, ignore_errors=True)
    shutil.rmtree(latest)
    console.print(f"[bold green]✓ Rolled back {len(restored)} file(s) from {latest.name}[/bold green]")
    return {"status": "ROLLED_BACK", "restored": restored, "wal_run": latest.name}