"""
nex_trace_components/mcp_server.py - Zero-Dependency Stdio MCP JSON-RPC Server.
Exposes trace_repo, audit_rcti, split_plan, and split_apply to autonomous coding agents.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict

from .polyglot_engine import PolyglotEngine
from .rcti_auditor import audit_rcti_boundaries
from .split_bridge import run_split_api

_TOOLS = [
    {
        "name": "trace_repo",
        "description": "Scan a polyglot directory and return its structured JSON semantic fingerprint.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "ignore": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["path"],
        },
    },
    {
        "name": "audit_rcti",
        "description": "Audit RCTI v3.0 orchestrator/leaf ceilings, import cycles, and nex-init stub parity.",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string"}, "max_leaf_loc": {"type": "integer"}},
            "required": ["path"],
        },
    },
    {
        "name": "split_plan",
        "description": "Dry-run partition plan showing how files/directories will split into *_components/.",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string"}, "threshold": {"type": "integer"}},
            "required": ["path"],
        },
    },
    {
        "name": "split_apply",
        "description": "Split a file or directory into RCTI v3.0 components with WAL backup & optional nex-box verify.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "threshold": {"type": "integer"},
                "verify": {"type": "boolean"},
            },
            "required": ["path"],
        },
    },
]


def _handle_tool_call(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    target = Path(args["path"]).resolve()
    if name == "trace_repo":
        scan = PolyglotEngine(target, extra_ignores=set(args.get("ignore", []))).scan()
        return scan.to_dict()
    if name == "audit_rcti":
        scan = PolyglotEngine(target).scan()
        violations = audit_rcti_boundaries(scan, max_leaf_loc=int(args.get("max_leaf_loc", 180)))
        return {"passed": len(violations) == 0, "violations": violations}
    if name == "split_plan":
        return run_split_api([str(target), "--threshold", str(args.get("threshold", 150)), "--dry-run", "--json"])
    if name == "split_apply":
        argv = [str(target), "--threshold", str(args.get("threshold", 150)), "--json"]
        if args.get("verify"):
            argv.append("--verify")
        return run_split_api(argv)
    raise ValueError(f"Unknown tool: {name}")


def run_mcp_server() -> None:
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        req_id = None
        try:
            req = json.loads(line)
            req_id = req.get("id")
            method = req.get("method", "")
            params = req.get("params") or {}
            if method == "initialize":
                res: Any = {
                    "protocolVersion": "2024-11-05",
                    "serverInfo": {"name": "nex-trace", "version": "0.3.1"},
                    "capabilities": {"tools": {}},
                }
            elif method == "tools/list":
                res = {"tools": _TOOLS}
            elif method == "tools/call":
                payload = _handle_tool_call(params["name"], params.get("arguments") or {})
                res = {"content": [{"type": "text", "text": json.dumps(payload, indent=2)}]}
            elif method == "notifications/initialized":
                continue
            else:
                res = {"ok": True}
            out = {"jsonrpc": "2.0", "id": req_id, "result": res}
        except Exception as exc:
            out = {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32000, "message": str(exc)}}
        sys.stdout.write(json.dumps(out) + "\n")
        sys.stdout.flush()
