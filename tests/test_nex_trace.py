"""
tests/test_nex_trace.py - Comprehensive Verification Suite for nex-trace + bundled nex-split.
"""
from __future__ import annotations

import importlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import nex_trace
import nex_trace_components as _comp


class TestNexTraceCore(unittest.TestCase):
    def setUp(self) -> None:
        self.test_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.test_dir.name)

        (self.root / "app.py").write_text(
            '"""Main API Entry."""\n'
            'import os\nimport fastapi\n\n'
            'class ServerConfig:\n    port: int = 8080\n\n'
            '@fastapi.get("/health")\ndef health_check():\n    return {"status": "ok"}\n',
            encoding="utf-8",
        )
        (self.root / "frontend.tsx").write_text(
            'import React from "react";\n'
            'import { Header } from "./components/Header";\n'
            'export interface UserProfile { id: string; }\n'
            'export type UserRole = "ADMIN" | "GUEST";\n'
            'export const UserView = () => <div>User</div>;\n',
            encoding="utf-8",
        )
        (self.root / "engine.rs").write_text(
            'use std::sync::Arc;\n'
            'pub struct RingBuffer { capacity: usize }\n'
            'pub trait QueueTrait { fn push(&mut self); }\n'
            'pub fn init_engine() -> bool { true }\n',
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.test_dir.cleanup()

    def test_parent_proxy_and_polyglot_scan(self) -> None:
        self.assertTrue(hasattr(nex_trace, "PolyglotEngine"))
        self.assertTrue(hasattr(nex_trace, "CartographyReporter"))
        self.assertTrue(hasattr(_comp, "MermaidGenerator"))

        scan = nex_trace.PolyglotEngine(root_path=self.root).scan()
        self.assertEqual(len(scan.files), 3)
        self.assertIn("ServerConfig", scan.files["app.py"].inventory.classes_or_structs)
        self.assertIn("UserProfile", scan.files["frontend.tsx"].inventory.interfaces_or_traits)
        self.assertIn("RingBuffer", scan.files["engine.rs"].inventory.classes_or_structs)

        # Second scan hits BLAKE3/stat incremental cache
        scan2 = nex_trace.PolyglotEngine(root_path=self.root).scan()
        self.assertEqual(len(scan2.files), 3)
        self.assertTrue((self.root / ".nex_trace_cache.json").is_file())

    def test_llm_budget_and_rcti_audit(self) -> None:
        scan = nex_trace.PolyglotEngine(root_path=self.root).scan()
        brief = _comp.export_llm_context(scan, token_budget=250)
        self.assertIn("REPO SEMANTIC BRIEF", brief)
        self.assertLessEqual(len(brief), 1200)

        # Inject circular dependency to test cycle detection
        (self.root / "a.py").write_text("from b import y\nx = 1\n", encoding="utf-8")
        (self.root / "b.py").write_text("from a import x\ny = 2\n", encoding="utf-8")
        scan_cyc = nex_trace.PolyglotEngine(root_path=self.root, use_cache=False).scan()
        violations = _comp.audit_rcti_boundaries(scan_cyc)
        self.assertTrue(any("[CYCLE]" in v for v in violations))

    def test_split_future_abort_and_wal_undo(self) -> None:
        big = self.root / "monolith.py"
        big.write_text(
            '"""Monolith fixture."""\n'
            'from __future__ import annotations\n'
            'MAX_RETRIES = 3\n\n'
            'class MonolithError(Exception):\n    pass\n\n'
            'def _helper(v: int) -> int:\n    return v * 2\n\n'
            'def run_job(x: int) -> int:\n    return _helper(x) + MAX_RETRIES\n'
            + "\n".join(f"def fn_{i}(v: int) -> int:\n    return v + {i}" for i in range(12)) + "\n",
            encoding="utf-8",
        )
        orig_text = big.read_text(encoding="utf-8")

        # 1. --future with 'n' aborts cleanly with zero disk mutation
        with mock.patch("builtins.input", return_value="n"):
            res_abort = _comp.run_split_api([str(big), "--threshold", "10", "--future"])
        self.assertEqual(res_abort["status"], "ABORTED")
        self.assertFalse((self.root / "monolith_components").exists())

        # 2. --future with 'y' splits into monolith.py + monolith_components/
        with mock.patch("builtins.input", return_value="y"):
            res_ok = _comp.run_split_api([str(big), "--threshold", "10", "--future"])
        self.assertEqual(res_ok["status"], "SUCCESS")
        self.assertTrue((self.root / "monolith_components" / "__init__.py").is_file())
        self.assertTrue((self.root / "monolith_components" / "exceptions.py").is_file())

        # Verify _private symbol parity + parent proxy execution
        sys.path.insert(0, str(self.root))
        try:
            mod = importlib.import_module("monolith")
            self.assertEqual(mod.run_job(5), 13)
            self.assertEqual(mod._helper(5), 10)
        finally:
            sys.path.remove(str(self.root))
            for k in list(sys.modules):
                if k == "monolith" or k.startswith("monolith_components"):
                    sys.modules.pop(k, None)

        # 3. --undo restores original monolith.py & removes monolith_components/
        res_undo = _comp.run_split_api([str(big), "--undo"])
        self.assertEqual(res_undo["status"], "ROLLED_BACK")
        self.assertFalse((self.root / "monolith_components").exists())
        self.assertEqual(big.read_text(encoding="utf-8"), orig_text)

    def test_cli_map_and_json(self) -> None:
        cli_path = ROOT / "nex_trace.py"
        proc = subprocess.run(
            [sys.executable, str(cli_path), "map", str(self.root), "--map", "json"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["summary"]["total_files"], 3)


if __name__ == "__main__":
    unittest.main()