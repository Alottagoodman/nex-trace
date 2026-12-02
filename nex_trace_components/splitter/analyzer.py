"""analyzer.py - Lossless libcst CST slicing + deterministic AST dependency/duplicate audit."""
from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import libcst as cst


@dataclass
class ImportAliasItem:
    local_name: str
    full_name: str
    asname: Optional[str]


@dataclass
class ImportBinding:
    kind: str
    module: Optional[str]
    level: int
    aliases: List[ImportAliasItem]
    names: Set[str]
    raw_source: str
    is_future: bool = False


@dataclass
class SourceUnit:
    uid: int
    kind: str
    names: List[str]
    reads: Set[str]
    writes: Set[str]
    start_line: int
    end_line: int
    source: str
    traits: Set[str] = field(default_factory=set)


@dataclass
class ModuleAnalysis:
    path: Path
    shebang: Optional[str]
    docstring: Optional[str]
    imports: List[ImportBinding]
    units: List[SourceUnit]
    main_guard: Optional[SourceUnit]
    duplicates: List[Tuple[str, int, int]]
    symbol_to_uid: Dict[str, int]


def _bound_names_in_target(target: ast.AST) -> Tuple[Set[str], Set[str]]:
    rebound: Set[str] = set()
    mutated: Set[str] = set()
    if isinstance(target, ast.Name):
        rebound.add(target.id)
    elif isinstance(target, (ast.Tuple, ast.List)):
        for elt in target.elts:
            r, m = _bound_names_in_target(elt)
            rebound.update(r)
            mutated.update(m)
    elif isinstance(target, (ast.Subscript, ast.Attribute)):
        root = target.value
        while isinstance(root, (ast.Subscript, ast.Attribute)):
            root = root.value
        if isinstance(root, ast.Name):
            mutated.add(root.id)
    return rebound, mutated


def _collect_local_bindings(node: ast.AST) -> Set[str]:
    locals_set: Set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if child is not node:
                locals_set.add(child.name)
            for a in (*child.args.posonlyargs, *child.args.args, *child.args.kwonlyargs):
                locals_set.add(a.arg)
            if child.args.vararg:
                locals_set.add(child.args.vararg.arg)
            if child.args.kwarg:
                locals_set.add(child.args.kwarg.arg)
        elif isinstance(child, ast.ClassDef) and child is not node:
            locals_set.add(child.name)
        elif isinstance(child, ast.ExceptHandler) and child.name:
            locals_set.add(child.name)
        elif isinstance(child, ast.comprehension):
            r, _ = _bound_names_in_target(child.target)
            locals_set.update(r)
        elif isinstance(child, ast.NamedExpr):
            locals_set.add(child.target.id)
        elif isinstance(child, (ast.Assign, ast.AnnAssign)) and child is not node:
            targets = child.targets if isinstance(child, ast.Assign) else [child.target]
            for t in targets:
                if isinstance(t, ast.Name):
                    locals_set.add(t.id)
        elif isinstance(child, ast.For) and child is not node:
            r, _ = _bound_names_in_target(child.target)
            locals_set.update(r)
        elif isinstance(child, ast.With) and child is not node:
            for item in child.items:
                if item.optional_vars:
                    r, _ = _bound_names_in_target(item.optional_vars)
                    locals_set.update(r)
    return locals_set


def _extract_reads_writes(stmt: ast.stmt) -> Tuple[Set[str], Set[str], Set[str]]:
    reads: Set[str] = set()
    writes: Set[str] = set()
    mutated: Set[str] = set()
    if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        writes.add(stmt.name)
        local_names = _collect_local_bindings(stmt)
        for sub in ast.walk(stmt):
            if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load) and sub.id not in local_names:
                reads.add(sub.id)
        return reads, writes, mutated
    if isinstance(stmt, ast.Assign):
        for t in stmt.targets:
            r, m = _bound_names_in_target(t)
            writes.update(r)
            mutated.update(m)
    elif isinstance(stmt, ast.AnnAssign):
        r, m = _bound_names_in_target(stmt.target)
        writes.update(r)
        mutated.update(m)
    elif isinstance(stmt, ast.AugAssign):
        r, m = _bound_names_in_target(stmt.target)
        writes.update(r)
        mutated.update(m)
    elif isinstance(stmt, ast.Try):
        for sub in ast.walk(stmt):
            if isinstance(sub, (ast.Import, ast.ImportFrom)):
                for alias in sub.names:
                    writes.add(alias.asname or alias.name.split(".")[0])
            elif isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                writes.add(sub.name)
            elif isinstance(sub, ast.Assign):
                for t in sub.targets:
                    r, m = _bound_names_in_target(t)
                    writes.update(r)
                    mutated.update(m)
    elif isinstance(stmt, ast.For):
        for sub in ast.walk(stmt):
            if isinstance(sub, ast.Assign):
                for t in sub.targets:
                    _, m = _bound_names_in_target(t)
                    mutated.update(m)
    for sub in ast.walk(stmt):
        if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load):
            reads.add(sub.id)
    reads -= writes
    return reads, writes, mutated


def _is_main_guard(stmt: ast.stmt) -> bool:
    if not isinstance(stmt, ast.If):
        return False
    test = stmt.test
    return (
        isinstance(test, ast.Compare)
        and isinstance(test.left, ast.Name)
        and test.left.id == "__name__"
        and len(test.comparators) == 1
        and isinstance(test.comparators[0], ast.Constant)
        and test.comparators[0].value == "__main__"
    )


def _is_capability_try(stmt: ast.stmt) -> bool:
    return isinstance(stmt, ast.Try) and any(isinstance(n, (ast.Import, ast.ImportFrom)) for n in ast.walk(stmt))


def _infer_traits(stmts: List[ast.stmt], src: str) -> Set[str]:
    traits: Set[str] = set()
    for s in stmts:
        if isinstance(s, ast.ClassDef):
            base_names = {ast.unparse(b) for b in s.bases}
            if any(b in base_names for b in ("BaseModel", "Enum", "TypedDict")):
                traits.add("SCHEMA")
            if any(b.endswith(("Exception", "Error")) for b in base_names):
                traits.add("EXCEPTION")
            if any(isinstance(d, ast.Name) and d.id == "dataclass" for d in s.decorator_list):
                traits.add("SCHEMA")
        elif isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for d in s.decorator_list:
                ds = ast.unparse(d)
                if any(v in ds for v in ("get(", "post(", "put(", "delete(", "patch(", "route(")):
                    traits.add("ROUTE")
    if any(k in src for k in ("ArgumentParser", "click.command", "typer.Typer")):
        traits.add("CLI")
    return traits


def analyze_module(file_path: Path, dedup_policy: str = "last") -> ModuleAnalysis:
    raw = file_path.read_text(encoding="utf-8")
    cst_mod = cst.parse_module(raw)
    wrapper = cst.MetadataWrapper(cst_mod)
    pos_map = wrapper.resolve(cst.metadata.PositionProvider)
    cst_mod = wrapper.module

    shebang: Optional[str] = None
    for line in cst_mod.header:
        val = cst_mod.code_for_node(line).rstrip("\r\n")
        if val.startswith("#!"):
            shebang = val
            break

    docstring: Optional[str] = None
    imports: List[ImportBinding] = []
    raw_units: List[SourceUnit] = []
    main_guard: Optional[SourceUnit] = None
    uid_seq = 0

    for idx, cst_stmt in enumerate(cst_mod.body):
        block_src = cst_mod.code_for_node(cst_stmt)
        pos = pos_map[cst_stmt]
        sub_ast = ast.parse(block_src.lstrip("\r\n"), filename=str(file_path))
        if not sub_ast.body:
            continue
        if (
            idx == 0
            and len(sub_ast.body) == 1
            and isinstance(sub_ast.body[0], ast.Expr)
            and isinstance(sub_ast.body[0].value, ast.Constant)
            and isinstance(sub_ast.body[0].value.value, str)
        ):
            docstring = block_src.strip("\r\n")
            continue
        if all(isinstance(s, (ast.Import, ast.ImportFrom)) for s in sub_ast.body):
            for s in sub_ast.body:
                assert isinstance(s, (ast.Import, ast.ImportFrom))
                is_future = isinstance(s, ast.ImportFrom) and s.module == "__future__"
                aliases = [
                    ImportAliasItem(local_name=a.asname or a.name.split(".")[0], full_name=a.name, asname=a.asname)
                    for a in s.names
                ]
                imports.append(
                    ImportBinding(
                        kind="from" if isinstance(s, ast.ImportFrom) else "import",
                        module=s.module if isinstance(s, ast.ImportFrom) else None,
                        level=s.level if isinstance(s, ast.ImportFrom) else 0,
                        aliases=aliases,
                        names={al.local_name for al in aliases},
                        raw_source=ast.unparse(s),
                        is_future=is_future,
                    )
                )
            continue
        if len(sub_ast.body) == 1 and _is_main_guard(sub_ast.body[0]):
            reads, _, _ = _extract_reads_writes(sub_ast.body[0])
            main_guard = SourceUnit(
                uid=-1, kind="MAIN_GUARD", names=["__main__"], reads=reads,
                writes=set(), start_line=pos.start.line, end_line=pos.end.line, source=block_src,
            )
            continue

        reads_all: Set[str] = set()
        writes_all: Set[str] = set()
        for s in sub_ast.body:
            r, w, m = _extract_reads_writes(s)
            reads_all.update(r | m)
            writes_all.update(w)
        reads_all -= writes_all

        first = sub_ast.body[0]
        if any(_is_capability_try(s) for s in sub_ast.body):
            kind = "CAPABILITY"
        elif isinstance(first, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            kind = "DEF"
        elif isinstance(first, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            kind = "ASSIGN"
        else:
            kind = "SIDE_EFFECT"

        traits = _infer_traits(sub_ast.body, block_src)
        if kind == "DEF" and "SCHEMA" in traits:
            kind = "SCHEMA"

        raw_units.append(
            SourceUnit(
                uid=uid_seq, kind=kind, names=sorted(writes_all), reads=reads_all,
                writes=writes_all, start_line=pos.start.line, end_line=pos.end.line,
                source=block_src, traits=traits,
            )
        )
        uid_seq += 1

    def_owners: Dict[str, List[SourceUnit]] = {}
    for u in raw_units:
        if u.kind in ("DEF", "SCHEMA"):
            for n in u.names:
                def_owners.setdefault(n, []).append(u)

    superseded_uids: Set[int] = set()
    duplicates: List[Tuple[str, int, int]] = []
    for sym, owners in sorted(def_owners.items()):
        if len(owners) > 1:
            if dedup_policy == "strict":
                raise ValueError(f"Duplicate top-level definition {sym!r} at lines: {', '.join(str(o.start_line) for o in owners)}")
            kept = owners[-1]
            for dropped in owners[:-1]:
                superseded_uids.add(dropped.uid)
                duplicates.append((sym, dropped.start_line, kept.start_line))

    units = [u for u in raw_units if u.uid not in superseded_uids]
    symbol_to_uid = {n: u.uid for u in units if u.kind in ("DEF", "SCHEMA", "ASSIGN", "CAPABILITY") for n in u.writes}

    return ModuleAnalysis(
        path=file_path, shebang=shebang, docstring=docstring,
        imports=imports, units=units, main_guard=main_guard,
        duplicates=duplicates, symbol_to_uid=symbol_to_uid,
    )
