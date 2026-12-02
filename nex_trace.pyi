# AUTO-GENERATED MERGED PARENT ORCHESTRATOR STUB (RCTI v3.0) — DO NOT EDIT
from __future__ import annotations
from typing import Any
import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional
from rich.console import Console
from .nex_trace_components import CartographyReporter as CartographyReporter, ComponentPlan as ComponentPlan, EmitResult as EmitResult, EntityInventory as EntityInventory, FileMetrics as FileMetrics, ImportAliasItem as ImportAliasItem, ImportBinding as ImportBinding, LanguageKind as LanguageKind, MermaidGenerator as MermaidGenerator, ModuleAnalysis as ModuleAnalysis, PolyglotEngine as PolyglotEngine, RepositoryScanResult as RepositoryScanResult, STANDARD_IGNORES as STANDARD_IGNORES, SourceUnit as SourceUnit, analyze_module as analyze_module, audit_rcti_boundaries as audit_rcti_boundaries, build_partition_plan as build_partition_plan, dispatch_nex_split as dispatch_nex_split, emit_rcti_package as emit_rcti_package, execute_split_cli as execute_split_cli, export_llm_context as export_llm_context, parse_rust_cst as parse_rust_cst, parse_typescript_cst as parse_typescript_cst, run_mcp_server as run_mcp_server, run_split_api as run_split_api, split_cli_main as split_cli_main, subdivide_oversized_leaves as subdivide_oversized_leaves, sync_with_nex_init as sync_with_nex_init, verify_split_in_nex_box as verify_split_in_nex_box

def build_parser() -> argparse.ArgumentParser:
    ...
def main(argv: Optional[List[str]]=...) -> int:
    ...
def split_main(argv: Optional[List[str]]=...) -> int:
    ...
def nex_main(argv: Optional[List[str]]=...) -> int:
    ...

__all__ = ['CartographyReporter', 'ComponentPlan', 'EmitResult', 'EntityInventory', 'FileMetrics', 'ImportAliasItem', 'ImportBinding', 'LanguageKind', 'MermaidGenerator', 'ModuleAnalysis', 'PolyglotEngine', 'RepositoryScanResult', 'STANDARD_IGNORES', 'SourceUnit', 'analyze_module', 'audit_rcti_boundaries', 'build_parser', 'build_partition_plan', 'dispatch_nex_split', 'emit_rcti_package', 'execute_split_cli', 'export_llm_context', 'main', 'nex_main', 'parse_rust_cst', 'parse_typescript_cst', 'run_mcp_server', 'run_split_api', 'split_cli_main', 'split_main', 'subdivide_oversized_leaves', 'sync_with_nex_init', 'verify_split_in_nex_box']
