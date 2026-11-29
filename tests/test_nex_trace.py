"""
tests/test_nex_trace.py - Comprehensive Verification & Falsification Suite for nex-trace.
Validates:
1. Polyglot AST extraction (Python, TypeScript, Rust, HTML).
2. Dynamic routing and parent proxying via nex-init.
3. Resiliency against corrupted/binary files and malformed syntax.
4. CLI end-to-end execution across --map json, --map mermaid, --breakdown-only, --ignore.
5. Strict JSON serialization and schema completeness.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import nex_trace
import nex_trace_components as _comp


class TestNexTraceCore(unittest.TestCase):
    def setUp(self) -> None:
        self.test_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.test_dir.name)

        # 1. Clean Python Fixture (Decorators, Classes, Endpoints)
        (self.root / "app.py").write_text(
            '"""Main API Entry."""\n'
            'import os\n'
            'import fastapi\n\n'
            'class ServerConfig:\n'
            '    port: int = 8080\n\n'
            '@fastapi.get("/health")\n'
            'def health_check():\n'
            '    return {"status": "ok"}\n\n'
            '@fastapi.post("/submit")\n'
            'async def submit_payload(data: dict):\n'
            '    return {"received": True}\n',
            encoding="utf-8",
        )

        # 2. TypeScript / React Fixture (Interfaces, Types, Arrow Functions)
        (self.root / "frontend.tsx").write_text(
            'import React from "react";\n'
            'import { useQuery } from "@tanstack/react-query";\n'
            'import { Header } from "./components/Header";\n\n'
            'export interface UserProfile {\n'
            '    id: string;\n'
            '}\n\n'
            'export type UserRole = "ADMIN" | "GUEST";\n\n'
            'export const UserView = () => {\n'
            '    return <div>User</div>;\n'
            '};\n\n'
            'export async function fetchUser(id: string) {\n'
            '    return { id };\n'
            '}\n',
            encoding="utf-8",
        )

        # 3. Rust Fixture (Structs, Enums, Traits, Functions)
        (self.root / "engine.rs").write_text(
            'use std::sync::Arc;\n'
            'use crate::memory::Pool;\n\n'
            'pub struct RingBuffer {\n'
            '    capacity: usize,\n'
            '}\n\n'
            'pub enum State {\n'
            '    Idle,\n'
            '    Active,\n'
            '}\n\n'
            'pub trait QueueTrait {\n'
            '    fn push(&mut self);\n'
            '}\n\n'
            'pub fn init_engine() -> bool {\n'
            '    true\n'
            '}\n',
            encoding="utf-8",
        )

        # 4. HTML Fixture (Links, Scripts, Title)
        (self.root / "index.html").write_text(
            '<!DOCTYPE html>\n'
            '<html>\n'
            '<head>\n'
            '    <title>Nex Trace Dashboard</title>\n'
            '    <link rel="stylesheet" href="/styles.css">\n'
            '    <script src="/bundle.js"></script>\n'
            '</head>\n'
            '<body><h1>Dashboard</h1></body>\n'
            '</html>\n',
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.test_dir.cleanup()

    def test_parent_proxy_exports(self) -> None:
        """Verify that parent orchestrator nex_trace lazily exports component symbols."""
        self.assertTrue(hasattr(nex_trace, "PolyglotEngine"))
        self.assertTrue(hasattr(nex_trace, "CartographyReporter"))
        self.assertTrue(hasattr(_comp, "MermaidGenerator"))
        self.assertTrue(hasattr(_comp, "LanguageKind"))
        self.assertTrue(hasattr(_comp, "RepositoryScanResult"))

    def test_polyglot_scan_coverage(self) -> None:
        """Verifies multi-language entity and routing extraction."""
        engine = nex_trace.PolyglotEngine(root_path=self.root)
        scan = engine.scan()

        self.assertEqual(len(scan.files), 4)

        # Python verification
        py_meta = scan.files["app.py"]
        self.assertEqual(py_meta.language.value, "Python")
        self.assertIn("ServerConfig", py_meta.inventory.classes_or_structs)
        self.assertIn("health_check", py_meta.inventory.functions_or_methods)
        self.assertIn("submit_payload", py_meta.inventory.functions_or_methods)
        self.assertEqual(len(py_meta.inventory.routes_or_endpoints), 2)
        self.assertIn("fastapi", py_meta.inventory.external_imports)

        # TypeScript verification
        ts_meta = scan.files["frontend.tsx"]
        self.assertEqual(ts_meta.language.value, "TypeScript")
        self.assertIn("UserProfile", ts_meta.inventory.interfaces_or_traits)
        self.assertIn("UserRole", ts_meta.inventory.type_aliases)
        self.assertIn("UserView", ts_meta.inventory.functions_or_methods)
        self.assertIn("fetchUser", ts_meta.inventory.functions_or_methods)
        self.assertIn("react", ts_meta.inventory.external_imports)
        self.assertIn("./components/Header", ts_meta.inventory.internal_imports)

        # Rust verification (Normalized to root crate "std")
        rs_meta = scan.files["engine.rs"]
        self.assertEqual(rs_meta.language.value, "Rust")
        self.assertIn("RingBuffer", rs_meta.inventory.classes_or_structs)
        self.assertIn("State", rs_meta.inventory.classes_or_structs)
        self.assertIn("QueueTrait", rs_meta.inventory.interfaces_or_traits)
        self.assertIn("init_engine", rs_meta.inventory.functions_or_methods)
        self.assertIn("std", rs_meta.inventory.external_imports)

        # HTML verification
        html_meta = scan.files["index.html"]
        self.assertEqual(html_meta.language.value, "HTML")
        self.assertIn("/bundle.js", html_meta.inventory.internal_imports)
        self.assertIn("/styles.css", html_meta.inventory.internal_imports)
        self.assertIn("Nex Trace Dashboard", html_meta.docstring_or_summary)

    def test_mermaid_generation(self) -> None:
        """Verifies Mermaid diagram structure and node linkage."""
        engine = nex_trace.PolyglotEngine(root_path=self.root)
        scan = engine.scan()
        mermaid = _comp.MermaidGenerator.generate(scan)

        self.assertTrue(mermaid.startswith("```mermaid\ngraph TD"))
        self.assertIn("app.py", mermaid)
        self.assertIn("frontend.tsx", mermaid)
        self.assertIn("engine.rs", mermaid)
        self.assertIn("index.html", mermaid)
        self.assertTrue(mermaid.endswith("```"))

    def test_json_serialization_integrity(self) -> None:
        """Verifies that to_dict produces valid, fully populated JSON."""
        engine = nex_trace.PolyglotEngine(root_path=self.root)
        scan = engine.scan()
        data = scan.to_dict()

        json_str = json.dumps(data)
        parsed = json.loads(json_str)

        self.assertEqual(parsed["summary"]["total_files"], 4)
        self.assertGreater(parsed["summary"]["total_loc"], 0)
        self.assertIn("files", parsed)
        self.assertIn("app.py", parsed["files"])
        self.assertIn("frontend.tsx", parsed["files"])

    def test_resilience_to_syntax_errors_and_binary(self) -> None:
        """Ensures corrupted files, invalid syntax, and raw binary bytes do not crash the engine."""
        (self.root / "broken.py").write_text("def unclosed_syntax(\n    return 42", encoding="utf-8")
        (self.root / "corrupted.ts").write_bytes(b"\x00\xFF\xFE\xFD\x80\x81\x82\x83")
        (self.root / "empty.rs").write_text("", encoding="utf-8")

        engine = nex_trace.PolyglotEngine(root_path=self.root)
        scan = engine.scan()

        self.assertIn("broken.py", scan.files)
        self.assertIn("corrupted.ts", scan.files)
        self.assertIn("empty.rs", scan.files)


class TestNexTraceCLI(unittest.TestCase):
    """End-to-end integration tests invoking nex_trace via CLI subprocess."""

    def setUp(self) -> None:
        self.test_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.test_dir.name)
        (self.root / "example.py").write_text(
            'class Foo:\n    def bar(self): pass\n', encoding="utf-8"
        )
        self.cli_path = Path(__file__).resolve().parent.parent / "nex_trace.py"

    def tearDown(self) -> None:
        self.test_dir.cleanup()

    def test_cli_map_json(self) -> None:
        """Runs `python3 nex_trace.py <dir> --map json` and verifies valid JSON stdout."""
        proc = subprocess.run(
            [sys.executable, str(self.cli_path), str(self.root), "--map", "json"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"CLI stderr: {proc.stderr}")
        data = json.loads(proc.stdout)
        self.assertEqual(data["summary"]["total_files"], 1)
        self.assertIn("example.py", data["files"])

    def test_cli_map_mermaid(self) -> None:
        """Runs `python3 nex_trace.py <dir> --map mermaid` and verifies diagram output."""
        proc = subprocess.run(
            [sys.executable, str(self.cli_path), str(self.root), "--map", "mermaid"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"CLI stderr: {proc.stderr}")
        self.assertIn("```mermaid", proc.stdout)
        self.assertIn("example.py", proc.stdout)

    def test_cli_breakdown_only(self) -> None:
        """Runs `python3 nex_trace.py <dir> --breakdown-only`."""
        proc = subprocess.run(
            [sys.executable, str(self.cli_path), str(self.root), "--breakdown-only"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"CLI stderr: {proc.stderr}")
        self.assertIn("COMPLETE SYSTEM BREAKDOWN", proc.stdout)

    def test_cli_ignore_flag(self) -> None:
        """Verifies that the --ignore flag successfully excludes target folders."""
        secret_dir = self.root / "secret_submodule"
        secret_dir.mkdir(parents=True, exist_ok=True)
        (secret_dir / "hidden.py").write_text("class Hidden: pass\n", encoding="utf-8")

        proc = subprocess.run(
            [
                sys.executable, str(self.cli_path), str(self.root),
                "--ignore", "secret_submodule", "--map", "json"
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"CLI stderr: {proc.stderr}")
        data = json.loads(proc.stdout)
        self.assertNotIn("secret_submodule/hidden.py", data["files"])
        self.assertEqual(data["summary"]["total_files"], 1)


if __name__ == "__main__":
    unittest.main()