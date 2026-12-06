"""scope_rw_ops.py - Scope-accurate write/read liveness & termination checks."""
from __future__ import annotations

import ast
from typing import Sequence, Set, Tuple

from ..analyzer import _collect_local_bindings
from .scope_ast_ops import _SCOPE_NODES, _collect_target_names, _expr_reads

_TRY_NODES = (ast.Try, ast.TryStar) if hasattr(ast, "TryStar") else (ast.Try,)


def _always_returns(stmts: Sequence[ast.stmt]) -> bool:
    if not stmts:
        return False
    last = stmts[-1]
    if isinstance(last, (ast.Return, ast.Raise)):
        return True
    if isinstance(last, ast.If):
        return _always_returns(last.body) and _always_returns(last.orelse)
    if isinstance(last, _TRY_NODES):
        body_ok = _always_returns(last.orelse) if last.orelse else _always_returns(last.body)
        return body_ok and bool(last.handlers) and all(_always_returns(h.body) for h in last.handlers)
    return False


def _scope_writes_and_reads(stmts: Sequence[ast.stmt]) -> Tuple[Set[str], Set[str], Set[str]]:
    uncond: Set[str] = set()
    writes: Set[str] = set()
    reads: Set[str] = set()

    def _walk_walrus(node: ast.AST) -> None:
        if isinstance(node, ast.NamedExpr):
            writes.add(node.target.id)
        for ch in ast.iter_child_nodes(node):
            if not isinstance(ch, _SCOPE_NODES):
                _walk_walrus(ch)

    def _walk_stmt(s: ast.stmt, top: bool) -> None:
        nonlocal uncond, writes, reads
        if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef)):
            writes.add(s.name)
            if top:
                uncond.add(s.name)
            fn_locals = _collect_local_bindings(s) | {s.name}
            fn_reads = {sub.id for sub in ast.walk(s) if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load)} - fn_locals
            reads |= fn_reads
            return
        if isinstance(s, ast.ClassDef):
            writes.add(s.name)
            if top:
                uncond.add(s.name)
            cls_locals = _collect_local_bindings(s)
            cls_reads = {sub.id for sub in ast.walk(s) if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load)} - cls_locals
            reads |= cls_reads
            return
        if isinstance(s, ast.Assign):
            reads |= _expr_reads(s.value)
            for t in s.targets:
                w, r = _collect_target_names(t)
                writes |= w
                reads |= r
                if top:
                    uncond |= w
        elif isinstance(s, ast.AnnAssign):
            reads |= _expr_reads(s.annotation) | _expr_reads(s.value)
            w, r = _collect_target_names(s.target)
            reads |= r
            if s.value is not None:
                writes |= w
                if top:
                    uncond |= w
        elif isinstance(s, ast.AugAssign):
            reads |= _expr_reads(s.value)
            w, r = _collect_target_names(s.target)
            writes |= w
            reads |= w | r
        elif isinstance(s, (ast.Import, ast.ImportFrom)):
            for al in s.names:
                nm = al.asname or al.name.split(".")[0]
                writes.add(nm)
                if top:
                    uncond.add(nm)
        elif isinstance(s, ast.If):
            reads |= _expr_reads(s.test)
            for sub in (*s.body, *s.orelse):
                _walk_stmt(sub, False)
        elif isinstance(s, (ast.For, ast.AsyncFor)):
            reads |= _expr_reads(s.iter)
            w, r = _collect_target_names(s.target)
            writes |= w
            reads |= r
            for sub in (*s.body, *s.orelse):
                _walk_stmt(sub, False)
        elif isinstance(s, ast.While):
            reads |= _expr_reads(s.test)
            for sub in (*s.body, *s.orelse):
                _walk_stmt(sub, False)
        elif isinstance(s, (ast.With, ast.AsyncWith)):
            for item in s.items:
                reads |= _expr_reads(item.context_expr)
                if item.optional_vars is not None:
                    w, r = _collect_target_names(item.optional_vars)
                    writes |= w
                    reads |= r
            for sub in s.body:
                _walk_stmt(sub, False)
        elif isinstance(s, _TRY_NODES):
            for sub in (*s.body, *s.orelse, *s.finalbody):
                _walk_stmt(sub, False)
            for h in s.handlers:
                reads |= _expr_reads(h.type)
                _, h_w, h_r = _scope_writes_and_reads(h.body)
                if h.name:
                    h_w.discard(h.name)
                    h_r.discard(h.name)
                writes |= h_w
                reads |= h_r
        elif hasattr(ast, "Match") and isinstance(s, ast.Match):
            reads |= _expr_reads(s.subject)
            for mc in s.cases:
                reads |= _expr_reads(mc.guard)
                for pnode in ast.walk(mc.pattern):
                    if isinstance(pnode, ast.MatchAs) and pnode.name:
                        writes.add(pnode.name)
                    elif isinstance(pnode, ast.MatchStar) and pnode.name:
                        writes.add(pnode.name)
                    elif isinstance(pnode, ast.MatchMapping) and pnode.rest:
                        writes.add(pnode.rest)
                for sub in mc.body:
                    _walk_stmt(sub, False)
        else:
            reads |= _expr_reads(s)

        _walk_walrus(s)

    for st in stmts:
        _walk_stmt(st, True)
    return uncond, writes, reads
