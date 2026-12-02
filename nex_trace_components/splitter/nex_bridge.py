"""nex_bridge.py - Integration bridges for nex-init, ruff, basedpyright, & nex-box."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

from nex_init.router import install_component_router


def sync_with_nex_init(out_dir: Path, component_dir: Path) -> Dict[str, Any]:
    cli = shutil.which("nex-init")
    if cli:
        proc = subprocess.run([cli, "sync", str(out_dir)], capture_output=True, text=True, timeout=20, check=False)
        if proc.returncode == 0:
            return {"status": "SYNCED", "engine": "nex-init-cli", "stdout": proc.stdout.strip()[:300]}
    if str(out_dir) not in sys.path:
        sys.path.insert(0, str(out_dir))
    router = install_component_router({}, str(component_dir / "__init__.py"), component_dir.name, max_depth=10)
    return {
        "status": "SYNCED",
        "engine": "nex_init.router",
        "exported_symbols": len(router.all_exports),
        "stub_exists": (component_dir / "__init__.pyi").is_file(),
    }


def verify_split_in_nex_box(
    out_dir: Path,
    stem: str,
    run_typecheck: bool = False,
    allow_commit: bool = False,
) -> Dict[str, Any]:
    comp_dir = f"{stem}_components"
    targets = f"{stem}.py {comp_dir}"
    eager_import_py = (
        f"import importlib, pathlib, {stem}; "
        f"mods = [importlib.import_module('.'.join(p.with_suffix('').parts)) "
        f"for p in sorted(pathlib.Path('{comp_dir}').rglob('*.py')) if p.name != '__init__.py']; "
        f"print('exports:', len(dir({stem})), 'eager_modules:', len(mods))"
    )
    steps: List[str] = [
        f"echo '[GATE:COMPILE]' && {sys.executable} -m compileall -q {targets}",
        f'echo "[GATE:IMPORT]" && {sys.executable} -c "{eager_import_py}"',
    ]
    if shutil.which("ruff"):
        steps.append(f"echo '[GATE:RUFF]' && ruff check --select F401,F821,E9 {targets}")
    if run_typecheck and shutil.which("basedpyright"):
        steps.append(f"echo '[GATE:BASEDPYRIGHT]' && basedpyright {targets}")
    smoke_cmd = " && ".join(steps)

    try:
        import nex_box
        outcome = nex_box.run(command=["bash", "-c", smoke_cmd], cwd=str(out_dir), commit=allow_commit, timeout_ms=30000, allow_net=False)
        return {
            "status": "PASSED" if outcome.exit_code == 0 else "FAILED",
            "engine": "nex-box",
            "exit_code": outcome.exit_code,
            "stdout": outcome.stdout.strip()[:1200],
            "stderr": outcome.stderr.strip()[:1200],
        }
    except ImportError:
        proc = subprocess.run(["bash", "-c", smoke_cmd], cwd=out_dir, capture_output=True, text=True, timeout=30, check=False)
        return {
            "status": "PASSED" if proc.returncode == 0 else "FAILED",
            "engine": "host-verify",
            "exit_code": proc.returncode,
            "stdout": proc.stdout.strip()[:1200],
            "stderr": proc.stderr.strip()[:1200],
        }
