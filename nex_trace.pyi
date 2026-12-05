# AUTO-GENERATED MERGED PARENT ORCHESTRATOR STUB (RCTI v3.0) — DO NOT EDIT
from __future__ import annotations
from typing import Any
import argparse
import json
import sys
from pathlib import Path
from typing import Any, List, Optional
from rich.console import Console
from .nex_trace_components import CartographyReporter as CartographyReporter, CompiledSystemGraph as CompiledSystemGraph, ComponentPlan as ComponentPlan, EmitResult as EmitResult, EntityInventory as EntityInventory, FileMetrics as FileMetrics, ImportAliasItem as ImportAliasItem, ImportBinding as ImportBinding, LanguageKind as LanguageKind, MermaidGenerator as MermaidGenerator, ModuleAnalysis as ModuleAnalysis, PolyglotEngine as PolyglotEngine, RepositoryScanResult as RepositoryScanResult, STANDARD_IGNORES as STANDARD_IGNORES, SchemaContract as SchemaContract, SchemaFieldSpec as SchemaFieldSpec, SemanticFileIR as SemanticFileIR, SourceUnit as SourceUnit, SymbolContract as SymbolContract, analyze_module as analyze_module, audit_rcti_boundaries as audit_rcti_boundaries, build_module_lookup as build_module_lookup, build_partition_plan as build_partition_plan, collect_proxy_exports as collect_proxy_exports, compile_system_graph as compile_system_graph, compute_pagerank as compute_pagerank, diff_impact as diff_impact, dispatch_nex_split as dispatch_nex_split, emit_compact_ir as emit_compact_ir, emit_rcti_package as emit_rcti_package, execute_split_cli as execute_split_cli, export_llm_context as export_llm_context, extract_callable_behavior as extract_callable_behavior, extract_polyglot_semantic as extract_polyglot_semantic, extract_python_semantic as extract_python_semantic, find_invariants as find_invariants, format_file_ir_block as format_file_ir_block, inspect_unit as inspect_unit, parse_rust_cst as parse_rust_cst, parse_typescript_cst as parse_typescript_cst, render_cli_output as render_cli_output, resolve_import_mod as resolve_import_mod, resolve_symbol as resolve_symbol, run_mcp_server as run_mcp_server, run_split_api as run_split_api, safe_unparse as safe_unparse, semantic_from_cache as semantic_from_cache, semantic_to_cache as semantic_to_cache, slice_cone as slice_cone, split_cli_main as split_cli_main, subdivide_oversized_leaves as subdivide_oversized_leaves, sync_with_nex_init as sync_with_nex_init, trace_dataflow as trace_dataflow, verify_split_in_nex_box as verify_split_in_nex_box

def build_parser() -> argparse.ArgumentParser:
    ...
def main(argv: Optional[List[str]]=...) -> int:
    ...
def split_main(argv: Optional[List[str]]=...) -> int:
    ...
def nex_main(argv: Optional[List[str]]=...) -> int:
    ...

__all__ = ['CartographyReporter', 'CompiledSystemGraph', 'ComponentPlan', 'EmitResult', 'EntityInventory', 'FileMetrics', 'ImportAliasItem', 'ImportBinding', 'LanguageKind', 'MermaidGenerator', 'ModuleAnalysis', 'PolyglotEngine', 'RepositoryScanResult', 'STANDARD_IGNORES', 'SchemaContract', 'SchemaFieldSpec', 'SemanticFileIR', 'SourceUnit', 'SymbolContract', 'analyze_module', 'audit_rcti_boundaries', 'build_module_lookup', 'build_parser', 'build_partition_plan', 'collect_proxy_exports', 'compile_system_graph', 'compute_pagerank', 'diff_impact', 'dispatch_nex_split', 'emit_compact_ir', 'emit_rcti_package', 'execute_split_cli', 'export_llm_context', 'extract_callable_behavior', 'extract_polyglot_semantic', 'extract_python_semantic', 'find_invariants', 'format_file_ir_block', 'inspect_unit', 'main', 'nex_main', 'parse_rust_cst', 'parse_typescript_cst', 'render_cli_output', 'resolve_import_mod', 'resolve_symbol', 'run_mcp_server', 'run_split_api', 'safe_unparse', 'semantic_from_cache', 'semantic_to_cache', 'slice_cone', 'split_cli_main', 'split_main', 'subdivide_oversized_leaves', 'sync_with_nex_init', 'trace_dataflow', 'verify_split_in_nex_box']
