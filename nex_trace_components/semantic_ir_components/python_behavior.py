"""python_behavior.py - Intra-Procedural Python Behavioral Digest & Exact Effect Classifier."""
from __future__ import annotations

import ast
import re
from typing import Dict, List, Set, Tuple

_EFFECT_ORDER = ("L", "D", "F", "N", "X", "M")
_LOCK_SEGMENTS = {"Lock", "RLock", "Semaphore", "BoundedSemaphore", "flock", "duckdb_flock", "acquire", "release"}
_DB_ROOTS = {"duckdb", "sqlite3", "lancedb", "SharedMemoryArrow"}
_DB_METHODS = {"connect", "cursor", "execute", "executemany", "appender"}
_FS_BARE = {"open"}
_FS_IO_METHODS = {
    "read_text", "write_text", "read_bytes", "write_bytes", "unlink", "mkdir",
    "rmtree", "copy2", "mkstemp", "exists", "is_file", "is_dir", "glob", "rglob", "iterdir", "stat", "lstat",
}
_NET_ROOTS = {"openai", "httpx", "requests", "urllib", "socket", "aiohttp"}
_NET_BARE = {"urlopen", "fetch"}
_EXEC_ROOTS = {"subprocess", "nex_box", "ctypes"}
_EXEC_BARE = {"eval", "exec", "compile"}
_EXEC_DOTTED = {"subprocess.run", "subprocess.Popen", "subprocess.call", "os.system", "os.popen", "nex_box.run", "ctypes.CDLL"}
_MUTATING_METHODS = {"append", "extend", "insert", "pop", "remove", "clear", "update", "setdefault", "add", "discard"}
_SQL_RE = re.compile(
    r"\b(?:SELECT\s+(?:\d+|\*|[A-Za-z_][A-Za-z0-9_,\s]*\s+FROM)|INSERT\s+INTO|UPDATE\s+\S+\s+SET|DELETE\s+FROM|(?:CREATE|DROP|ALTER)\s+(?:TABLE|INDEX|VIEW|SECRET)|ATTACH\s+)",
    re.IGNORECASE,
)


def safe_unparse(node: ast.AST, max_len: int = 56) -> str:
    try:
        txt = " ".join(ast.unparse(node).split())
    except Exception:
        return "<expr>"
    return txt if len(txt) <= max_len else txt[: max_len - 3] + "..."


def _call_target_name(node: ast.AST) -> str:
    parts: List[str] = []
    cur: ast.AST = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
    return ".".join(reversed(parts))


def _collect_locals(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> Set[str]:
    locs: Set[str] = {a.arg for a in (*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs)}
    if fn.args.vararg:
        locs.add(fn.args.vararg.arg)
    if fn.args.kwarg:
        locs.add(fn.args.kwarg.arg)
    for sub in ast.walk(fn):
        if sub is fn:
            continue
        if isinstance(sub, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            for t in (sub.targets if isinstance(sub, ast.Assign) else [sub.target]):
                locs.update(n.id for n in ast.walk(t) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store))
        elif isinstance(sub, (ast.For, ast.AsyncFor)):
            locs.update(n.id for n in ast.walk(sub.target) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store))
        elif isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            locs.add(sub.name)
        elif isinstance(sub, ast.ExceptHandler) and sub.name:
            locs.add(sub.name)
    return locs


def _classify_call_effects(target: str, eff: Set[str], locks: List[str]) -> None:
    segs = target.split(".")
    root, tail = segs[0], segs[-1]
    if set(segs) & _LOCK_SEGMENTS:
        eff.add("L")
        if target not in locks:
            locks.append(target)
    if root in _DB_ROOTS or (len(segs) > 1 and tail in _DB_METHODS):
        eff.add("D")
    if target in _FS_BARE or tail in _FS_IO_METHODS or (root in ("os", "shutil", "tempfile") and tail in ("replace", "remove", "rename", "listdir", "scandir", "fdopen")):
        eff.add("F")
    if root in _NET_ROOTS or target in _NET_BARE:
        eff.add("N")
    if root in _EXEC_ROOTS or target in _EXEC_BARE or target in _EXEC_DOTTED:
        eff.add("X")


def _extract_guards_and_flow(
    fn: ast.FunctionDef | ast.AsyncFunctionDef,
    locks: List[str],
) -> Tuple[List[str], List[str], Set[str]]:
    guards: List[str] = []
    flow: List[str] = []
    eff: Set[str] = set()
    for stmt in fn.body:
        if isinstance(stmt, ast.Assert):
            guards.append(f"assert {safe_unparse(stmt.test, 48)}")
        elif isinstance(stmt, ast.If) and len(stmt.body) <= 2 and not stmt.orelse:
            last = stmt.body[-1]
            if isinstance(last, ast.Raise):
                exc = safe_unparse(last.exc, 32) if last.exc else "re-raise"
                guards.append(f"?{safe_unparse(stmt.test, 42)}->raise {exc}")
            elif isinstance(last, ast.Return):
                guards.append(f"?{safe_unparse(stmt.test, 42)}->ret {safe_unparse(last.value, 24) if last.value else 'None'}")
        elif isinstance(stmt, (ast.For, ast.AsyncFor)):
            flow.append(f"loop({safe_unparse(stmt.iter, 28)})")
        elif isinstance(stmt, ast.While):
            flow.append(f"while({safe_unparse(stmt.test, 28)})")
        elif isinstance(stmt, ast.Try):
            flow.append("try/except")
    for sub in ast.walk(fn):
        if isinstance(sub, (ast.With, ast.AsyncWith)):
            ctxs = [safe_unparse(it.context_expr, 28) for it in sub.items[:2]]
            lbl = f"with({','.join(ctxs)})"
            if lbl not in flow:
                flow.append(lbl)
            for ctx in ctxs:
                if "lock" in ctx.lower():
                    eff.add("L")
                    if ctx not in locks:
                        locks.append(ctx)
        elif isinstance(sub, (ast.Await, ast.AsyncWith, ast.AsyncFor)) and "await" not in flow:
            flow.append("await")
        elif isinstance(sub, ast.Constant) and isinstance(sub.value, str) and len(sub.value) < 400:
            m = _SQL_RE.search(sub.value)
            if m:
                verb = f"sql:{m.group(0).split()[0].upper()}"
                if verb not in flow:
                    flow.append(verb)
                eff.add("D")
    return guards[:8], flow[:8], eff


def extract_callable_behavior(
    fn: ast.FunctionDef | ast.AsyncFunctionDef,
    module_globals: Set[str],
    imports_map: Dict[str, List[str]],
) -> Dict[str, object]:
    locals_set = _collect_locals(fn)
    calls: List[str] = []
    reads: Set[str] = set()
    writes: Set[str] = set()
    raises: List[str] = []
    locks: List[str] = []
    guards, flow, eff = _extract_guards_and_flow(fn, locks)

    for sub in ast.walk(fn):
        if isinstance(sub, ast.Call):
            tgt = _call_target_name(sub.func)
            if tgt:
                if tgt not in calls:
                    calls.append(tgt)
                _classify_call_effects(tgt, eff, locks)
                if "." in tgt and tgt.rsplit(".", 1)[-1] in _MUTATING_METHODS:
                    root = tgt.split(".", 1)[0]
                    if root in ("self", "cls") or root not in locals_set:
                        writes.add(tgt.rsplit(".", 1)[0])
                        eff.add("M")
        elif isinstance(sub, ast.Raise) and sub.exc is not None:
            rname = safe_unparse(sub.exc, 32).split("(", 1)[0]
            if rname not in raises:
                raises.append(rname)
        elif isinstance(sub, ast.Global):
            writes.update(sub.names)
            eff.add("M")
        elif isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name) and sub.value.id in ("self", "cls"):
            attr_ref = f"{sub.value.id}.{sub.attr}"
            (writes if isinstance(sub.ctx, ast.Store) else reads).add(attr_ref)
            if isinstance(sub.ctx, ast.Store):
                eff.add("M")
        elif isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load):
            if sub.id not in locals_set and (sub.id in module_globals or sub.id in imports_map):
                reads.add(sub.id)
        elif isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Store) and sub.id in module_globals:
            writes.add(sub.id)
            eff.add("M")

    return {
        "calls": calls[:24], "reads": sorted(reads)[:16], "writes": sorted(writes)[:16],
        "raises": raises[:8], "guards": guards, "flow_ops": flow,
        "direct_effects": "+".join(b for b in _EFFECT_ORDER if b in eff) or "P", "locks": locks[:6],
    }
