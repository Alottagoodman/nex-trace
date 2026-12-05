"""nex_bridge.py - Integration bridges for nex-init (.pyi guaranteed before verify), ruff, basedpyright, & nex-box."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

from nex_init.router import install_component_router, invalidate_rcti_caches, render_component_stub, render_merged_parent_stub


def _materialize_stubs_tree(component_dir: Path) -> List[Path]:
    written: List[Path] = []
    for cdir in [component_dir, *sorted(p for p in component_dir.rglob("*_components") if p.is_dir())]:
        stub_p = cdir / "__init__.pyi"
        stub_p.write_text(render_component_stub(cdir, pkg_name=cdir.name, max_depth=10), encoding="utf-8")
        written.append(stub_p)
        stem = cdir.name[:-len("_components")]
        parent_py = cdir.parent / f"{stem}.py"
        if parent_py.is_file():
            p_stub = cdir.parent / f"{stem}.pyi"
            p_stub.write_text(render_merged_parent_stub(cdir, parent_py, pkg_name=cdir.name, max_depth=10), encoding="utf-8")
            written.append(p_stub)
    return written


def sync_with_nex_init(out_dir: Path, component_dir: Path) -> Dict[str, Any]:
    for pc in out_dir.rglob("_rcti_v3_*_index.json"):
        pc.unlink(missing_ok=True)
    invalidate_rcti_caches()
    synced_stubs = _materialize_stubs_tree(component_dir)
    try:
        from nex_init.core_components.stub_emitter import sync_workspace
        _, fixed = sync_workspace(out_dir, check_only=False)
        return {"status": "SYNCED", "engine": "nex_init.stub_emitter", "fixed_files": fixed, "stubs_materialized": len(synced_stubs), "stub_exists": (component_dir / "__init__.pyi").is_file()}
    except Exception:
        pass
    cli = shutil.which("nex-init")
    if cli:
        subprocess.run([cli, "sync", str(out_dir)], capture_output=True, text=True, timeout=20, check=False)
    if str(out_dir) not in sys.path:
        sys.path.insert(0, str(out_dir))
    router = install_component_router({}, str(component_dir / "__init__.py"), component_dir.name, max_depth=10)
    return {"status": "SYNCED", "engine": "nex_init.router", "exported_symbols": len(router.all_exports), "stubs_materialized": len(synced_stubs), "stub_exists": (component_dir / "__init__.pyi").is_file()}


def verify_split_in_nex_box(out_dir: Path, stem: str, run_typecheck: bool = False, allow_commit: bool = False) -> Dict[str, Any]:
    comp_dir = f"{stem}_components"
    targets = f"{stem}.py {comp_dir}"
    eager_import_py = (
        f"import importlib, pathlib, {stem}; "
        f"mods = [importlib.import_module('.'.join(p.with_suffix('').parts)) for p in sorted(pathlib.Path('{comp_dir}').rglob('*.py')) if p.name != '__init__.py']; "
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
        return {"status": "PASSED" if outcome.exit_code == 0 else "FAILED", "engine": "nex-box", "exit_code": outcome.exit_code, "stdout": outcome.stdout.strip()[:1200], "stderr": outcome.stderr.strip()[:1200]}
    except ImportError:
        proc = subprocess.run(["bash", "-c", smoke_cmd], cwd=out_dir, capture_output=True, text=True, timeout=30, check=False)
        return {"status": "PASSED" if proc.returncode == 0 else "FAILED", "engine": "host-verify", "exit_code": proc.returncode, "stdout": proc.stdout.strip()[:1200], "stderr": proc.stderr.strip()[:1200]}
