"""nex_trace_components/mcp_server.py - Session-Cached Stdio MCP JSON-RPC Server (v0.4.0)."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, Tuple

from .models import RepositoryScanResult
from .polyglot_engine import PolyglotEngine
from .rcti_auditor import audit_rcti_boundaries
from .semantic_ir_components.compact_ir_emitter import emit_compact_ir
from .semantic_ir_components.dataflow_and_impact import diff_impact, find_invariants, trace_dataflow
from .semantic_ir_components.proxy_and_effects import CompiledSystemGraph, compile_system_graph
from .semantic_ir_components.slicer_and_queries import inspect_unit, resolve_symbol, slice_cone
from .split_bridge import run_split_api

_SESSION_CACHE: Dict[str, Tuple[Tuple[Tuple[str, int, int], ...], RepositoryScanResult, CompiledSystemGraph]] = {}

_TOOLS = [
    {"name": "trace_repo", "description": "Scan repo and emit JSON or dense #NEX_IR v1 (tier=L0|L1|L2|auto).",
     "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}, "ignore": {"type": "array", "items": {"type": "string"}}, "exclude": {"type": "array", "items": {"type": "string"}}, "include_nested": {"type": "boolean"}, "tier": {"type": "string"}, "token_budget": {"type": "integer"}}, "required": ["path"]}},
    {"name": "inspect_unit", "description": "Inspect file or symbol at L1, L2, or L3.",
     "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}, "target": {"type": "string"}, "tier": {"type": "string"}, "line_start": {"type": "integer"}, "line_end": {"type": "integer"}, "format": {"type": "string"}}, "required": ["path", "target"]}},
    {"name": "slice_cone", "description": "Extract minimal forward/backward causal subgraph from seed symbol.",
     "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}, "symbol": {"type": "string"}, "direction": {"type": "string"}, "max_depth": {"type": "integer"}, "tier": {"type": "string"}, "format": {"type": "string"}}, "required": ["path", "symbol"]}},
    {"name": "trace_dataflow", "description": "Find all schemas, writers, readers, callers, and lock holders touching a state/symbol.",
     "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}, "target": {"type": "string"}}, "required": ["path", "target"]}},
    {"name": "resolve_symbol", "description": "Resolve symbol through nex-init PEP 562 proxies to exact leaf lines.",
     "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}, "query": {"type": "string"}, "caller_file": {"type": "string"}}, "required": ["path", "query"]}},
    {"name": "find_invariants", "description": "Extract runtime guards, raises, schema constraints, and lock ordering.",
     "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}, "scope": {"type": "string"}}, "required": ["path"]}},
    {"name": "diff_impact", "description": "Compute backward impacted symbols and minimal test subset.",
     "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}, "changed": {"type": "array", "items": {"type": "string"}}, "git_ref": {"type": "string"}}, "required": ["path"]}},
    {"name": "audit_rcti", "description": "Audit RCTI v3.0 ceilings, cycles, and nex-init stub parity.",
     "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}, "max_leaf_loc": {"type": "integer"}, "exclude": {"type": "array", "items": {"type": "string"}}, "include_nested": {"type": "boolean"}}, "required": ["path"]}},
    {"name": "split_plan", "description": "Dry-run partition plan showing how files/directories will split.",
     "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}, "threshold": {"type": "integer"}, "max_leaf_loc": {"type": "integer"}, "split_classes": {"type": "boolean"}}, "required": ["path"]}},
    {"name": "split_apply", "description": "Split a file or directory into RCTI v3.0 components with WAL backup & optional verify.",
     "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}, "threshold": {"type": "integer"}, "max_leaf_loc": {"type": "integer"}, "split_classes": {"type": "boolean"}, "verify": {"type": "boolean"}}, "required": ["path"]}},
]


def _get_scan_and_graph(target: Path, ignores: Tuple[str, ...] = (), include_nested: bool = False) -> Tuple[RepositoryScanResult, CompiledSystemGraph]:
    scan = PolyglotEngine(target, extra_ignores=set(ignores), include_nested=include_nested).scan()
    sig = tuple((rel, fm.loc, fm.raw_size_bytes) for rel, fm in sorted(scan.files.items()))
    key = f"{target}::{int(include_nested)}::{','.join(sorted(ignores))}"
    cached = _SESSION_CACHE.get(key)
    if cached and cached[0] == sig:
        return cached[1], cached[2]
    graph = compile_system_graph(scan)
    _SESSION_CACHE[key] = (sig, scan, graph)
    return scan, graph


def _handle_tool_call(name: str, args: Dict[str, Any]) -> Any:
    target = Path(args["path"]).resolve()
    ignores = tuple(sorted(set(args.get("ignore", [])) | set(args.get("exclude", []))))
    include_nested = bool(args.get("include_nested", False))
    if name == "trace_repo":
        scan, graph = _get_scan_and_graph(target, ignores, include_nested=include_nested)
        tier = args.get("tier")
        if tier in ("L0", "L1", "L2", "auto", "ir"):
            return emit_compact_ir(scan, graph, tier="auto" if tier == "ir" else tier, token_budget=int(args.get("token_budget", 1200)))
        return scan.to_dict(include_semantic=bool(args.get("include_semantic", False)))
    if name == "inspect_unit":
        scan, graph = _get_scan_and_graph(target, ignores, include_nested=include_nested)
        return inspect_unit(scan, graph, args["target"], tier=args.get("tier", "L2"), line_start=args.get("line_start"), line_end=args.get("line_end"), as_json=(args.get("format") == "json"))
    if name == "slice_cone":
        scan, graph = _get_scan_and_graph(target, ignores, include_nested=include_nested)
        return slice_cone(scan, graph, args["symbol"], direction=args.get("direction", "both"), max_depth=int(args.get("max_depth", 3)), tier=args.get("tier", "L1"), as_json=(args.get("format") == "json"))
    if name == "trace_dataflow":
        scan, graph = _get_scan_and_graph(target, ignores, include_nested=include_nested)
        return trace_dataflow(scan, graph, args["target"])
    if name == "resolve_symbol":
        scan, graph = _get_scan_and_graph(target, ignores, include_nested=include_nested)
        return resolve_symbol(scan, graph, args["query"], caller_file=args.get("caller_file"))
    if name == "find_invariants":
        scan, graph = _get_scan_and_graph(target, ignores, include_nested=include_nested)
        return find_invariants(scan, graph, scope=args.get("scope"))
    if name == "diff_impact":
        scan, graph = _get_scan_and_graph(target, ignores, include_nested=include_nested)
        return diff_impact(scan, graph, changed=args.get("changed"), git_ref=args.get("git_ref"))
    if name == "audit_rcti":
        scan = PolyglotEngine(target, extra_ignores=set(ignores), include_nested=include_nested).scan()
        violations = audit_rcti_boundaries(scan, max_leaf_loc=int(args.get("max_leaf_loc", 180)), extra_excludes=ignores, include_nested=include_nested)
        return {"passed": len(violations) == 0, "violations": violations}
    if name == "split_plan":
        argv = [str(target), "--threshold", str(args.get("threshold", 150)), "--max-leaf-loc", str(args.get("max_leaf_loc", 180)), "--dry-run", "--json"]
        if args.get("split_classes"):
            argv.append("--split-classes")
        return run_split_api(argv)
    if name == "split_apply":
        argv = [str(target), "--threshold", str(args.get("threshold", 150)), "--max-leaf-loc", str(args.get("max_leaf_loc", 180)), "--json"]
        if args.get("split_classes"):
            argv.append("--split-classes")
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
            method, params = req.get("method", ""), req.get("params") or {}
            if method == "initialize":
                res: Any = {"protocolVersion": "2024-11-05", "serverInfo": {"name": "nex-trace", "version": "0.4.0"}, "capabilities": {"tools": {}}}
            elif method == "tools/list":
                res = {"tools": _TOOLS}
            elif method == "tools/call":
                payload = _handle_tool_call(params["name"], params.get("arguments") or {})
                res = {"content": [{"type": "text", "text": payload if isinstance(payload, str) else json.dumps(payload, indent=2)}]}
            elif method == "notifications/initialized":
                continue
            else:
                res = {"ok": True}
            out = {"jsonrpc": "2.0", "id": req_id, "result": res}
        except Exception as exc:
            out = {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32000, "message": str(exc)}}
        sys.stdout.write(json.dumps(out) + "\n")
        sys.stdout.flush()
