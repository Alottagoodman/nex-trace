"""outline_seq_ops.py - Statement-sequence chunking, loop-carried liveness, & returning-tail outlining."""
from __future__ import annotations

import ast
import re
import textwrap
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Set, Tuple

from .scope_ast_ops import (
    _LOOP_NODES,
    _collect_target_names,
    _expr_reads,
    _has_outer_jump,
    _needs_await_in_scope,
    _stmt_span,
)
from .scope_rw_ops import _TRY_NODES, _always_returns, _scope_writes_and_reads


def _next_step_file_info(sub_dir: Path) -> Tuple[int, int]:
    if not sub_dir.is_dir():
        return 0, 1
    max_step = 0
    max_file_idx = 0
    for sp in sub_dir.glob("steps*.py"):
        txt = sp.read_text(encoding="utf-8", errors="replace")
        for num in re.findall(r"\bdef\s+step_(\d+)\b", txt):
            max_step = max(max_step, int(num))
        if sp.name == "steps.py":
            max_file_idx = max(max_file_idx, 1)
        elif m := re.match(r"^steps_(\d+)\.py$", sp.name):
            max_file_idx = max(max_file_idx, int(m.group(1)))
    return max_step, max_file_idx + 1


def _outline_stmt_seq(
    stmts: Sequence[ast.stmt],
    extra_after_reads: Set[str],
    pre_bound: Set[str],
    fn_is_async: bool,
    lines: List[str],
    min_blk: int,
    max_chunk: int,
    budget: int,
    step_offset: int,
    steps_src: List[str],
    replacements: Dict[int, Tuple[int, str]],
    *,
    allow_return_tail: bool = False,
    in_loop: bool = False,
) -> None:
    cur_pre = set(pre_bound)
    idx = 0
    n = len(stmts)
    while idx < n:
        stmt = stmts[idx]
        s_start, s_end = _stmt_span(stmt)
        s_len = s_end - s_start + 1
        loop_prev_reads = _scope_writes_and_reads(stmts[:idx])[2] if (in_loop and idx > 0) else set()

        if not _has_outer_jump(stmt) and s_len <= max_chunk:
            best_end_idx: Optional[int] = None
            best_payload: Optional[Tuple[Set[str], List[str], Set[str], Set[str]]] = None

            end_idx = idx
            while end_idx < n:
                cand = stmts[end_idx]
                if _has_outer_jump(cand):
                    break
                c_start, _ = _stmt_span(stmts[idx])
                _, c_end = _stmt_span(cand)
                c_len = c_end - c_start + 1
                if c_len > max_chunk and end_idx > idx:
                    break
                chunk = stmts[idx : end_idx + 1]
                uncond_w, all_w, chunk_r = _scope_writes_and_reads(chunk)
                if "_comp" in chunk_r:
                    break
                _, later_w, later_r = _scope_writes_and_reads(stmts[end_idx + 1 :])
                after_r = later_r | extra_after_reads | loop_prev_reads
                outputs = sorted(all_w & after_r)
                unsafe_outputs = set(outputs) - cur_pre - uncond_w
                forward_ref = bool((chunk_r - cur_pre - all_w) & later_w)
                if len(outputs) <= 8 and not unsafe_outputs and not forward_ref and c_len <= max_chunk:
                    if c_len >= min_blk:
                        best_end_idx = end_idx
                        best_payload = (uncond_w, outputs, all_w, chunk_r)
                    end_idx += 1
                else:
                    break

            if best_end_idx is not None and best_payload is not None:
                uncond_w, outputs, all_w, chunk_r = best_payload
                c_start, _ = _stmt_span(stmts[idx])
                _, c_end = _stmt_span(stmts[best_end_idx])
                b_raw = textwrap.dedent("".join(lines[c_start - 1 : c_end])).rstrip("\r\n")
                inputs = sorted((cur_pre & chunk_r) | ((set(outputs) & cur_pre) - uncond_w))
                needs_await = any(_needs_await_in_scope(s) for s in stmts[idx : best_end_idx + 1])
                h_name = f"step_{step_offset + len(steps_src) + 1}"
                sig = ", ".join(inputs)
                prefix = "async def " if needs_await else "def "
                ret_line = f"\n    return {', '.join(outputs)}" if outputs else ""
                steps_src.append(f"{prefix}{h_name}({sig}):\n{textwrap.indent(b_raw, '    ')}{ret_line}")
                indent = " " * stmts[idx].col_offset
                await_kw = "await " if (needs_await and fn_is_async) else ""
                call_expr = f"{await_kw}_comp.{h_name}({sig})"
                if not outputs:
                    repl_line = f"{indent}{call_expr}\n"
                elif len(outputs) == 1:
                    repl_line = f"{indent}{outputs[0]} = {call_expr}\n"
                else:
                    repl_line = f"{indent}{', '.join(outputs)} = {call_expr}\n"
                replacements[c_start] = (c_end, repl_line)
                cur_pre |= all_w
                idx = best_end_idx + 1
                continue

        if allow_return_tail and _always_returns(stmts[idx:]):
            tail = stmts[idx:]
            t_start, _ = _stmt_span(tail[0])
            _, t_end = _stmt_span(tail[-1])
            t_len = t_end - t_start + 1
            if min_blk <= t_len <= budget and not any(_has_outer_jump(ts, allow_return=True) for ts in tail):
                b_raw = textwrap.dedent("".join(lines[t_start - 1 : t_end])).rstrip("\r\n")
                _, _, tail_r = _scope_writes_and_reads(tail)
                if "_comp" not in tail_r:
                    inputs = sorted(cur_pre & tail_r)
                    needs_await = any(_needs_await_in_scope(ts) for ts in tail)
                    h_name = f"step_{step_offset + len(steps_src) + 1}"
                    sig = ", ".join(inputs)
                    prefix = "async def " if needs_await else "def "
                    steps_src.append(f"{prefix}{h_name}({sig}):\n{textwrap.indent(b_raw, '    ')}")
                    indent = " " * tail[0].col_offset
                    await_kw = "await " if (needs_await and fn_is_async) else ""
                    replacements[t_start] = (t_end, f"{indent}return {await_kw}_comp.{h_name}({sig})\n")
                    break

        if s_len >= max(18, min_blk):
            _, _, later_r_after = _scope_writes_and_reads(stmts[idx + 1 :])
            parent_after = extra_after_reads | later_r_after | loop_prev_reads
            if isinstance(stmt, _LOOP_NODES):
                hdr_reads = _expr_reads(stmt.test) if isinstance(stmt, ast.While) else _expr_reads(stmt.iter)
                _, loop_w, _ = _scope_writes_and_reads([stmt])
                loop_tgt_w, _ = _collect_target_names(stmt.target) if isinstance(stmt, (ast.For, ast.AsyncFor)) else (set(), set())
                _outline_stmt_seq(stmt.body, parent_after | hdr_reads, cur_pre | loop_tgt_w, fn_is_async, lines, min_blk, max_chunk, budget, step_offset, steps_src, replacements, allow_return_tail=False, in_loop=True)
                if stmt.orelse:
                    _outline_stmt_seq(stmt.orelse, parent_after, cur_pre | loop_w, fn_is_async, lines, min_blk, max_chunk, budget, step_offset, steps_src, replacements, allow_return_tail=allow_return_tail and not stmts[idx + 1 :], in_loop=in_loop)
            elif isinstance(stmt, (ast.With, ast.AsyncWith)):
                w_vars: Set[str] = set()
                for item in stmt.items:
                    if item.optional_vars is not None:
                        w_vars |= _collect_target_names(item.optional_vars)[0]
                _outline_stmt_seq(stmt.body, parent_after, cur_pre | w_vars, fn_is_async, lines, min_blk, max_chunk, budget, step_offset, steps_src, replacements, allow_return_tail=allow_return_tail and not stmts[idx + 1 :], in_loop=in_loop)
            elif isinstance(stmt, ast.If):
                tail_ok = allow_return_tail and not stmts[idx + 1 :]
                cur_if: Optional[ast.stmt] = stmt
                while isinstance(cur_if, ast.If):
                    _outline_stmt_seq(cur_if.body, parent_after, cur_pre, fn_is_async, lines, min_blk, max_chunk, budget, step_offset, steps_src, replacements, allow_return_tail=tail_ok, in_loop=in_loop)
                    if len(cur_if.orelse) == 1 and isinstance(cur_if.orelse[0], ast.If):
                        cur_if = cur_if.orelse[0]
                    else:
                        if cur_if.orelse:
                            _outline_stmt_seq(cur_if.orelse, parent_after, cur_pre, fn_is_async, lines, min_blk, max_chunk, budget, step_offset, steps_src, replacements, allow_return_tail=tail_ok, in_loop=in_loop)
                        break
            elif isinstance(stmt, _TRY_NODES):
                _, _, hf_r = _scope_writes_and_reads([*(s for h in stmt.handlers for s in h.body), *stmt.orelse, *stmt.finalbody])
                _outline_stmt_seq(stmt.body, parent_after | hf_r, cur_pre, fn_is_async, lines, min_blk, max_chunk, budget, step_offset, steps_src, replacements, allow_return_tail=False, in_loop=in_loop)
                for h in stmt.handlers:
                    h_pre = cur_pre | ({h.name} if h.name else set())
                    _, _, fin_r = _scope_writes_and_reads(stmt.finalbody)
                    _outline_stmt_seq(h.body, parent_after | fin_r, h_pre, fn_is_async, lines, min_blk, max_chunk, budget, step_offset, steps_src, replacements, allow_return_tail=False, in_loop=in_loop)

        _, s_writes, _ = _scope_writes_and_reads([stmt])
        cur_pre |= s_writes
        idx += 1
