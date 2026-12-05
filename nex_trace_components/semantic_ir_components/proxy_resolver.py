"""proxy_resolver.py - PEP 562 nex-init Proxy Unwrapping & Proxy-Pierced PageRank."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Set

from ..models import RepositoryScanResult


def build_module_lookup(scan: RepositoryScanResult) -> Dict[str, str]:
    mod_map: Dict[str, str] = {}
    for rel in sorted(scan.files):
        p = Path(rel)
        if p.suffix != ".py":
            continue
        parts = list(p.with_suffix("").parts)
        if parts and parts[-1] == "__init__":
            dotted = ".".join(parts[:-1])
            if dotted:
                mod_map[dotted] = rel
        else:
            mod_map[".".join(parts)] = rel
        mod_map.setdefault(p.stem, rel)
    return mod_map


def resolve_import_mod(caller_rel: str, mod_spec: str, mod_map: Dict[str, str]) -> str | None:
    if not mod_spec:
        return None
    if mod_spec.startswith("."):
        dots = len(mod_spec) - len(mod_spec.lstrip("."))
        tail = mod_spec.lstrip(".")
        base_parts = list(Path(caller_rel).parent.parts)
        up = max(0, dots - 1)
        if up <= len(base_parts):
            base_parts = base_parts[: len(base_parts) - up] if up else base_parts
        cand = ".".join([*base_parts, *(tail.split(".") if tail else [])])
        return mod_map.get(cand) or (mod_map.get(tail) if tail else None)
    return mod_map.get(mod_spec) or mod_map.get(mod_spec.split(".")[-1])


def collect_proxy_exports(scan: RepositoryScanResult) -> Dict[str, Dict[str, str]]:
    by_dir: Dict[str, List[str]] = {}
    for rel in sorted(scan.files):
        by_dir.setdefault(str(Path(rel).parent), []).append(rel)

    exports_cache: Dict[str, Dict[str, str]] = {}

    def walk_dir(dir_key: str, depth: int) -> Dict[str, str]:
        if depth > 10:
            return {}
        out: Dict[str, str] = {}
        for rel in by_dir.get(dir_key, []):
            p = Path(rel)
            if p.name == "__init__.py" or p.suffix != ".py":
                continue
            sem = scan.files[rel].semantic
            if sem is None:
                continue
            if sem.is_proxy:
                sub_dir = str(p.parent / sem.proxy_target) if sem.proxy_target != "." else dir_key
                for sym, target_rel in walk_dir(sub_dir, depth + 1).items():
                    if not sym.startswith("_"):
                        out.setdefault(sym, target_rel)
            else:
                for sc in sem.schemas:
                    if not sc.name.startswith("_"):
                        out.setdefault(sc.name, rel)
                for sym in sem.symbols:
                    top = sym.qualname.split(".", 1)[0]
                    if ("." not in sym.qualname or sym.kind in ("class", "schema")) and not top.startswith("_"):
                        out.setdefault(top, rel)
        return out

    for rel, fm in sorted(scan.files.items()):
        sem = fm.semantic
        if sem is None or not sem.is_proxy:
            continue
        p = Path(rel)
        target_dir = str(p.parent) if sem.proxy_target == "." else str(p.parent / sem.proxy_target)
        exports_cache[rel] = walk_dir(target_dir, 1)
    return exports_cache


def compute_pagerank(nodes: List[str], adj: Dict[str, Set[str]], damping: float = 0.85, iters: int = 24) -> Dict[str, float]:
    n = len(nodes)
    if n == 0:
        return {}
    scores = {u: 1.0 / n for u in nodes}
    for _ in range(iters):
        nxt = {u: (1.0 - damping) / n for u in nodes}
        for u in nodes:
            tgts = adj.get(u, set())
            share = damping * scores[u] / (len(tgts) if tgts else n)
            for v in (tgts if tgts else nodes):
                nxt[v] += share
        scores = nxt
    return scores
