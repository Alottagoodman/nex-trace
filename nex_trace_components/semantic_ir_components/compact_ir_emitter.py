"""compact_ir_emitter.py - #NEX_IR v1 Positional DSL Emitter with Progressive Budget Packing."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

from ..models import FileMetrics, RepositoryScanResult, SchemaContract, SymbolContract
from .proxy_and_effects import CompiledSystemGraph, compile_system_graph

_KIND_CODE = {"fn": "F", "async_fn": "AF", "method": "M", "async_method": "AM", "class": "C", "schema": "S", "route": "R"}


def _short_call_ref(qid: str, cur_rel: str, file_ids: Dict[str, str]) -> str:
    rel, sym = qid.split("::", 1)
    return sym if rel == cur_rel else f"{file_ids.get(rel, rel)}::{sym}"


def _format_schema_line(sc: SchemaContract, max_fields: int = 8) -> str:
    bases = ",".join(sc.base_kinds)
    ext = f",{sc.extra_policy}" if sc.extra_policy else ""
    hdr = f"  S {sc.name}({bases}{ext}) [L{sc.line_start}-{sc.line_end}]"
    if not sc.fields:
        return hdr
    shown = sc.fields[:max_fields]
    flds = ", ".join(f"{f.name}:{f.type_str}" + (f"[{f.constraints}]" if f.constraints else "") for f in shown)
    if len(sc.fields) > max_fields:
        flds += f", +{len(sc.fields) - max_fields}f"
    return f"{hdr}: {flds}"


def _format_symbol_lines(rel: str, s: SymbolContract, graph: CompiledSystemGraph, tier: str) -> List[str]:
    qid = f"{rel}::{s.qualname}"
    k = _KIND_CODE.get(s.kind, "F")
    teff = graph.transitive_effects.get(qid, s.direct_effects)
    eff_lbl = s.direct_effects if teff == s.direct_effects else f"{s.direct_effects}=>{teff}"
    decs = f" @{','.join(s.decorators)}" if s.decorators else ""
    callees = graph.sym_callees.get(qid, [])
    call_sfx = (" -> " + ",".join(_short_call_ref(c, rel, graph.file_ids) for c in callees[:8])) if callees else ""
    lines = [f"  {k} {s.qualname}{s.signature} [L{s.line_start}-{s.line_end}] e={eff_lbl}{decs}{call_sfx}"]
    if tier == "L2":
        if s.guards:
            lines.append(f"    ? {' ; '.join(s.guards)}")
        if s.writes or s.reads:
            rw = ([f"r={','.join(s.reads[:8])}"] if s.reads else []) + ([f"w={','.join(s.writes[:8])}"] if s.writes else [])
            lines.append(f"    rw: {' | '.join(rw)}")
        if s.raises:
            lines.append(f"    ! raises:{','.join(s.raises)}")
        if s.flow_ops:
            lines.append(f"    flow: {' -> '.join(s.flow_ops)}")
    return lines


def format_file_ir_block(rel: str, meta: FileMetrics, graph: CompiledSystemGraph, tier: str = "L1") -> str:
    fid = graph.file_ids.get(rel, "F??")
    pr = graph.pagerank.get(rel, 0.0)
    sem = meta.semantic
    role = sem.role if sem else "LEAF"
    adj = sorted(graph.file_ids[t] for t in graph.file_adj.get(rel, set()) if t in graph.file_ids)
    adj_str = f" -> {','.join(adj)}" if adj else ""
    header = f"#{fid} {rel} [{meta.language.value[0:2]}|{meta.loc}L|{role}|pr={pr:.3f}]{adj_str}"
    if tier == "L0" or sem is None:
        return header + "\n"
    if tier == "L0_SYM":
        cls_s = f" cls:{','.join(meta.inventory.classes_or_structs[:5])}" if meta.inventory.classes_or_structs else ""
        fn_s = f" fn:{','.join(meta.inventory.functions_or_methods[:7])}" if meta.inventory.functions_or_methods else ""
        return f"{header}{cls_s}{fn_s}\n"

    lines: List[str] = [header]
    if sem.constants:
        lines.append("  const: " + ", ".join(f"{k}={v}" for k, v in sorted(sem.constants.items())[:8]))
    if sem.env_keys:
        lines.append(f"  env: {','.join(sem.env_keys)}")
    for sc in sem.schemas:
        lines.append(_format_schema_line(sc, max_fields=(8 if tier == "L1" else 20)))
    props = [s.qualname for s in sem.symbols if "property" in s.decorators and tier == "L1"]
    if props:
        lines.append(f"  props: {','.join(props)}")
    for s in sem.symbols:
        if s.kind == "schema" or ("property" in s.decorators and tier == "L1"):
            continue
        lines.extend(_format_symbol_lines(rel, s, graph, tier))
    return "\n".join(lines) + "\n"


def _format_proxy_summary(proxies: List[tuple[str, str, str]]) -> str:
    inits = sum(1 for _, rel, _ in proxies if Path(rel).name == "__init__.py")
    parents = [f"#{fid}:{Path(rel).stem}->{tgt}" for fid, rel, tgt in proxies if Path(rel).name != "__init__.py"]
    parts = ([f"__init__.py(x{inits})"] if inits else []) + parents
    return f"@PROXIES[{len(proxies)}]: " + " | ".join(parts) + "\n"


def emit_compact_ir(
    scan: RepositoryScanResult,
    graph: Optional[CompiledSystemGraph] = None,
    tier: str = "auto",
    token_budget: int = 1200,
    dedup_proxies: bool = True,
) -> str:
    g = graph or compile_system_graph(scan)
    char_budget = max(256, token_budget * 4)
    deps = ",".join(sorted(scan.all_external_imports)[:12]) or "none"
    header = (
        f"#NEX_IR v1 | REPO SEMANTIC BRIEF: {scan.root_path.name} | "
        f"files={len(scan.files)} loc={scan.total_loc} deps=[{deps}]\n"
        "@EFF L=lock D=db/ipc F=fs N=net X=exec M=mem P=pure\n"
    )
    proxies: List[tuple[str, str, str]] = []
    regular: List[str] = []
    for fid in sorted(g.id_to_file):
        rel = g.id_to_file[fid]
        sem = scan.files[rel].semantic
        if dedup_proxies and sem and sem.is_proxy and not sem.symbols:
            proxies.append((fid, rel, sem.proxy_target))
        else:
            regular.append(rel)

    chunks: List[str] = [header]
    used = len(header)
    if proxies:
        px_line = _format_proxy_summary(proxies)
        if used + len(px_line) <= char_budget:
            chunks.append(px_line)
            used += len(px_line)

    req_tier = "L1" if tier == "auto" else tier
    for idx, rel in enumerate(regular):
        rem_files = len(regular) - idx
        rem_chars = char_budget - used
        tail_reserve = min(int(char_budget * 0.35), rem_files * 52) if req_tier in ("L1", "L2") else 0
        blk = format_file_ir_block(rel, scan.files[rel], g, tier=req_tier)
        if req_tier in ("L1", "L2") and (used + len(blk) > char_budget or (rem_files > 4 and rem_chars - len(blk) < tail_reserve)):
            blk = format_file_ir_block(rel, scan.files[rel], g, tier="L0_SYM")
        if used + len(blk) > char_budget or (req_tier in ("L1", "L2") and rem_files > 4 and rem_chars - len(blk) < min(int(char_budget * 0.2), rem_files * 44)):
            blk = format_file_ir_block(rel, scan.files[rel], g, tier="L0")
        if used + len(blk) > char_budget:
            chunks.append(f"... [budget={token_budget}tok reached | {rem_files} files omitted]\n")
            break
        if "\n" in blk.rstrip("\n") and chunks and not chunks[-1].endswith("\n\n"):
            blk = "\n" + blk
        chunks.append(blk)
        used += len(blk)
    return "".join(chunks).rstrip()
