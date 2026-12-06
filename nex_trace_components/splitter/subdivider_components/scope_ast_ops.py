"""scope_ast_ops.py - Scope-aware AST span, jump, await, target, & expression read helpers."""
from __future__ import annotations

import ast
from typing import Optional, Set, Tuple

_SCOPE_NODES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
_LOOP_NODES = (ast.For, ast.AsyncFor, ast.While)
_COMP_NODES = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


def _stmt_span(stmt: ast.stmt) -> Tuple[int, int]:
    decs = getattr(stmt, "decorator_list", ())
    start = min([stmt.lineno, *(d.lineno for d in decs)])
    end = stmt.end_lineno or stmt.lineno
    return start, end


def _has_outer_jump(node: ast.AST, in_loop: bool = False, allow_return: bool = False) -> bool:
    if isinstance(node, _SCOPE_NODES):
        return any(isinstance(sub, (ast.Global, ast.Nonlocal)) for sub in ast.walk(node))
    if isinstance(node, (ast.Yield, ast.YieldFrom, ast.Global, ast.Nonlocal, ast.Delete)):
        return True
    if isinstance(node, ast.Return) and not allow_return:
        return True
    if isinstance(node, (ast.Break, ast.Continue)) and not in_loop:
        return True
    for child in ast.iter_child_nodes(node):
        if isinstance(child, _SCOPE_NODES):
            if any(isinstance(sub, (ast.Global, ast.Nonlocal)) for sub in ast.walk(child)):
                return True
            continue
        if isinstance(child, _LOOP_NODES):
            if _has_outer_jump(child, in_loop=True, allow_return=allow_return):
                return True
        elif _has_outer_jump(child, in_loop=in_loop, allow_return=allow_return):
            return True
    return False


def _needs_await_in_scope(node: ast.AST) -> bool:
    if isinstance(node, _SCOPE_NODES):
        return False
    if isinstance(node, (ast.Await, ast.AsyncWith, ast.AsyncFor)):
        return True
    for child in ast.iter_child_nodes(node):
        if isinstance(child, _SCOPE_NODES):
            continue
        if _needs_await_in_scope(child):
            return True
    return False


def _collect_target_names(target: ast.AST) -> Tuple[Set[str], Set[str]]:
    writes: Set[str] = set()
    reads: Set[str] = set()
    if isinstance(target, ast.Name):
        writes.add(target.id)
    elif isinstance(target, (ast.Tuple, ast.List)):
        for elt in target.elts:
            w, r = _collect_target_names(elt)
            writes |= w
            reads |= r
    elif isinstance(target, ast.Starred):
        w, r = _collect_target_names(target.value)
        writes |= w
        reads |= r
    else:
        reads |= _expr_reads(target)
    return writes, reads


def _expr_reads(expr: Optional[ast.AST]) -> Set[str]:
    if expr is None:
        return set()
    if isinstance(expr, ast.Name):
        return {expr.id} if isinstance(expr.ctx, ast.Load) else set()
    if isinstance(expr, ast.Lambda):
        bound = {a.arg for a in (*expr.args.posonlyargs, *expr.args.args, *expr.args.kwonlyargs)}
        if expr.args.vararg:
            bound.add(expr.args.vararg.arg)
        if expr.args.kwarg:
            bound.add(expr.args.kwarg.arg)
        defaults = set().union(*(_expr_reads(d) for d in (*expr.args.defaults, *(d for d in expr.args.kw_defaults if d))))
        return defaults | (_expr_reads(expr.body) - bound)
    if isinstance(expr, _COMP_NODES):
        reads = _expr_reads(expr.generators[0].iter)
        bound: Set[str] = set()
        for g_idx, gen in enumerate(expr.generators):
            if g_idx > 0:
                reads |= (_expr_reads(gen.iter) - bound)
            tw, tr = _collect_target_names(gen.target)
            reads |= (tr - bound)
            bound |= tw
            for cond in gen.ifs:
                reads |= (_expr_reads(cond) - bound)
        if isinstance(expr, ast.DictComp):
            reads |= ((_expr_reads(expr.key) | _expr_reads(expr.value)) - bound)
        else:
            reads |= (_expr_reads(expr.elt) - bound)
        return reads
    if isinstance(expr, ast.NamedExpr):
        return _expr_reads(expr.value)
    out: Set[str] = set()
    for child in ast.iter_child_nodes(expr):
        if isinstance(child, _SCOPE_NODES):
            continue
        out |= _expr_reads(child)
    return out
