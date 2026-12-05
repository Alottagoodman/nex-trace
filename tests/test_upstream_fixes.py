"""tests/test_upstream_fixes.py - Acceptance tests for Issues 1-6 across nex-trace, nex-split, & nex-init."""
from __future__ import annotations

import importlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import nex_trace_components as _comp


class TestUpstreamFixes(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_issue1_import_reexport_and_monkeypatch_parity(self) -> None:
        pkg, tests_dir = self.root / "engine_components", self.root / "tests"
        pkg.mkdir()
        tests_dir.mkdir()
        (pkg / "__init__.py").write_text("", encoding="utf-8")
        (pkg / "in_ram_validators.py").write_text("def run_basedpyright_check(t: str) -> str:\n    return f'REAL:{t}'\ndef sync_with_nex_init(p: str) -> str:\n    return f'SYNC:{p}'\n", encoding="utf-8")
        target = pkg / "verify_common.py"
        target.write_text(
            "from __future__ import annotations\nfrom .in_ram_validators import run_basedpyright_check, sync_with_nex_init\n\n"
            "def check_project(p: str) -> str:\n    return run_basedpyright_check(p) + '|' + sync_with_nex_init(p)\n\n"
            + "\n".join(f"def helper_{i}(x: int) -> int:\n    return x + {i}\n" for i in range(6)),
            encoding="utf-8",
        )
        (tests_dir / "test_safety.py").write_text("from engine_components import verify_common\ndef test_patch(monkeypatch):\n    monkeypatch.setattr(verify_common, 'run_basedpyright_check', lambda x: f'PATCHED:{x}')\n", encoding="utf-8")
        res = _comp.run_split_api([str(target), "--threshold", "5", "--max-leaf-loc", "40"])
        self.assertEqual(res["status"], "SUCCESS")
        self.assertTrue((pkg / "verify_common_components" / "__init__.pyi").is_file())
        self.assertTrue((pkg / "verify_common.pyi").is_file())
        sys.path.insert(0, str(self.root))
        try:
            vc = importlib.import_module("engine_components.verify_common")
            self.assertTrue(hasattr(vc, "run_basedpyright_check"))
            self.assertEqual(vc.check_project("a"), "REAL:a|SYNC:a")
            with mock.patch.object(vc, "run_basedpyright_check", lambda x: f"PATCHED:{x}"):
                self.assertEqual(vc.check_project("a"), "PATCHED:a|SYNC:a")
        finally:
            sys.path.remove(str(self.root))
            for k in list(sys.modules):
                if k.startswith("engine_components"):
                    sys.modules.pop(k, None)

    def test_issue2_cluster_bisection_and_split_classes(self) -> None:
        big = self.root / "format_heavy.py"
        big.write_text("\n".join(f"def format_item_{i}(v: int) -> int:\n    x = v + {i}\n    y = x * 2\n    return y + 1\n" for i in range(10)), encoding="utf-8")
        dry = _comp.run_split_api([str(big), "--threshold", "10", "--max-leaf-loc", "30", "--dry-run", "--json"])
        self.assertGreaterEqual(len(dry["targets"][0]["components"]), 2)
        cls_mod = self.root / "big_orch.py"
        cls_mod.write_text("class DagSynthesisOrchestrator:\n" + "\n".join(f"    def read_step_{i}(self, x: int) -> int:\n        a = x + {i}\n        b = a * 2\n        return b + 3\n" for i in range(8)), encoding="utf-8")
        dry_cls = _comp.run_split_api([str(cls_mod), "--threshold", "10", "--max-leaf-loc", "25", "--dry-run", "--json"])
        self.assertEqual(len(dry_cls["targets"][0]["atomic_oversized"]), 1)
        apply_cls = _comp.run_split_api([str(cls_mod), "--threshold", "10", "--max-leaf-loc", "25", "--split-classes"])
        self.assertGreater(apply_cls["results"][0]["class_split_count"], 0)
        self.assertTrue(list((self.root / "big_orch_components").rglob("*_ops.py")))

    def test_issue3_4_5_stubs_pyproject_bound_and_nested_excludes(self) -> None:
        ancestor_pp = self.root / "pyproject.toml"
        orig_pp = '[project]\nname = "mono"\n[tool.setuptools.packages.find]\ninclude = ["submod*"]\n'
        ancestor_pp.write_text(orig_pp, encoding="utf-8")
        sub = self.root / "subpkg"
        sub.mkdir()
        (sub / "submod.py").write_text("\n".join(f"def f_{i}(x): return x + {i}" for i in range(20)), encoding="utf-8")
        res = _comp.run_split_api([str(sub), "--threshold", "5", "--fix-pyproject"])
        self.assertEqual(ancestor_pp.read_text(encoding="utf-8"), orig_pp)
        self.assertIn("SKIPPED", res["pyproject_note"] or "")
        (sub / ".gitignore").write_text("ignored_out/\n", encoding="utf-8")
        nested = sub / "nested_app"
        (nested / "foo_components").mkdir(parents=True)
        (nested / "pyproject.toml").write_text('[project]\nname = "nested"\n', encoding="utf-8")
        (nested / "foo.py").write_text("x = 1\n", encoding="utf-8")
        (nested / "foo_components" / "leaf.py").write_text("x = 1\n", encoding="utf-8")
        scan = _comp.PolyglotEngine(sub, use_cache=False).scan()
        self.assertFalse(any("nested_app" in rel for rel in scan.files))
        self.assertEqual(_comp.audit_rcti_boundaries(scan), [])


if __name__ == "__main__":
    unittest.main()
