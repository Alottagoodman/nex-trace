"""
tests/test_semantic_ir_and_mcp.py - Verification Suite for #NEX_IR v1, Proxy Piercing,
Transitive Effects, Slicing, Dataflow, Invariants, Diff Impact, and MCP Tools.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import nex_trace
import nex_trace_components as _comp
from nex_trace_components.mcp_server import _handle_tool_call


class TestSemanticIRAndMCP(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

        (self.root / "svc.py").write_text(
            "from nex_init.router import install_parent_proxy\n"
            "__getattr__, __dir__, __all__ = install_parent_proxy(globals(), __file__, __name__)\n",
            encoding="utf-8",
        )
        comp = self.root / "svc_components"
        comp.mkdir()
        (comp / "__init__.py").write_text(
            "from nex_init.router import install_component_router\n"
            "_R = install_component_router(globals(), __file__, __name__, max_depth=10)\n"
            "__getattr__ = _R.__getattr__\n__dir__ = _R.__dir__\n__all__ = _R.__all__\n",
            encoding="utf-8",
        )
        (comp / "schemas.py").write_text(
            "from pydantic import BaseModel, ConfigDict, Field\n"
            "class JobSpec(BaseModel):\n"
            "    model_config = ConfigDict(extra='forbid')\n"
            "    job_id: str = Field(..., min_length=3)\n",
            encoding="utf-8",
        )
        (comp / "store.py").write_text(
            "import threading, duckdb\n"
            "_LOCK = threading.Lock()\n"
            "def persist_job(job_id: str) -> int:\n"
            "    if not job_id:\n"
            "        raise ValueError('empty job_id')\n"
            "    with _LOCK:\n"
            "        con = duckdb.connect(':memory:')\n"
            "        con.execute('SELECT 1')\n"
            "    return 1\n",
            encoding="utf-8",
        )
        (self.root / "app.py").write_text(
            "import svc\n"
            "from svc import JobSpec\n"
            "def run_job(spec: JobSpec) -> int:\n"
            "    return svc.persist_job(spec.job_id)\n",
            encoding="utf-8",
        )
        (self.root / "test_app.py").write_text(
            "from app import run_job\n"
            "from svc import JobSpec\n"
            "def test_run() -> None:\n"
            "    assert run_job(JobSpec(job_id='abc')) == 1\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_proxy_piercing_transitive_effects_and_cache_v2(self) -> None:
        scan = nex_trace.PolyglotEngine(self.root).scan()
        graph = _comp.compile_system_graph(scan)

        # app.py::run_job must pierce svc.py -> svc_components/store.py::persist_job
        callees = graph.sym_callees["app.py::run_job"]
        self.assertIn("svc_components/store.py::persist_job", callees)
        # Transitive effects must propagate L+D from persist_job up to run_job
        self.assertEqual(graph.transitive_effects["svc_components/store.py::persist_job"], "L+D")
        self.assertEqual(graph.transitive_effects["app.py::run_job"], "L+D")
        # Proxy-pierced PageRank must score store.py higher than empty 2-LOC svc.py proxy
        self.assertGreater(graph.pagerank["svc_components/store.py"], graph.pagerank["svc.py"])

        # Cache v2 roundtrip preserves full semantic IR
        scan2 = nex_trace.PolyglotEngine(self.root).scan()
        self.assertEqual(
            scan2.files["svc_components/schemas.py"].semantic.schemas[0].fields[0].constraints,
            "min_length=3",
        )

    def test_compact_ir_tiers_and_mcp_slicing_surface(self) -> None:
        ir_l1 = _handle_tool_call("trace_repo", {"path": str(self.root), "tier": "L1", "token_budget": 2000})
        self.assertIn("#NEX_IR v1", ir_l1)
        self.assertIn("@PROXIES[2]:", ir_l1)
        self.assertIn("JobSpec(BaseModel,ConfigDict(extra='forbid'))", ir_l1)

        cone = _handle_tool_call("slice_cone", {"path": str(self.root), "symbol": "run_job", "direction": "forward", "max_depth": 2})
        self.assertIn("svc_components/store.py", cone)
        self.assertIn("JobSpec", cone)

        unit_l2 = _handle_tool_call("inspect_unit", {"path": str(self.root), "target": "persist_job", "tier": "L2"})
        self.assertIn("raises:ValueError", unit_l2)
        self.assertIn("sql:SELECT", unit_l2)

        unit_l3 = _handle_tool_call("inspect_unit", {"path": str(self.root), "target": "persist_job", "tier": "L3"})
        self.assertIn("def persist_job(job_id: str) -> int:", unit_l3)

        df = _handle_tool_call("trace_dataflow", {"path": str(self.root), "target": "_LOCK"})
        self.assertTrue(any("persist_job" in r["qualname"] for r in df["lock_holders"]))

        inv = _handle_tool_call("find_invariants", {"path": str(self.root)})
        self.assertTrue(any("JobSpec" in s["schema"] for s in inv["schema_constraints"]))
        self.assertTrue(any("persist_job" in g["qualname"] for g in inv["runtime_guards"]))

        res = _handle_tool_call("resolve_symbol", {"path": str(self.root), "query": "persist_job", "caller_file": "app.py"})
        self.assertEqual(res["matches"][0]["qualname"], "svc_components/store.py::persist_job")

        imp = _handle_tool_call("diff_impact", {"path": str(self.root), "changed": ["svc_components/store.py"]})
        self.assertIn("test_app.py", imp["minimal_test_files"])

    def test_self_scan_nex_trace_repo(self) -> None:
        scan = nex_trace.PolyglotEngine(ROOT).scan()
        ir = _comp.export_llm_context(scan, token_budget=1800, tier="L1")
        self.assertIn("#NEX_IR v1", ir)
        self.assertIn("PolyglotEngine", ir)


if __name__ == "__main__":
    unittest.main()
