"""
nex_trace_components/semantic_ir_components/ir_serde.py - Cache v2 Serialization for SemanticFileIR.
"""
from __future__ import annotations

from typing import Any, Dict

from ..models import SchemaContract, SchemaFieldSpec, SemanticFileIR, SymbolContract


def semantic_to_cache(sem: SemanticFileIR) -> Dict[str, Any]:
    return {
        "role": sem.role,
        "px": sem.is_proxy,
        "pt": sem.proxy_target,
        "imp": sem.imports_map,
        "rx": sem.reexports,
        "env": sem.env_keys,
        "cst": sem.constants,
        "sym": [
            [
                s.qualname, s.kind, s.signature, s.is_async, s.decorators,
                s.line_start, s.line_end, s.return_type, s.raises, s.calls,
                s.reads, s.writes, s.direct_effects, s.locks, s.guards, s.flow_ops,
            ]
            for s in sem.symbols
        ],
        "sch": [
            [
                sc.name, sc.base_kinds, sc.extra_policy, sc.line_start, sc.line_end,
                [[f.name, f.type_str, f.constraints] for f in sc.fields],
            ]
            for sc in sem.schemas
        ],
    }


def semantic_from_cache(data: Dict[str, Any]) -> SemanticFileIR:
    symbols = [
        SymbolContract(
            qualname=row[0], kind=row[1], signature=row[2], is_async=bool(row[3]),
            decorators=list(row[4]), line_start=int(row[5]), line_end=int(row[6]),
            return_type=row[7], raises=list(row[8]), calls=list(row[9]),
            reads=list(row[10]), writes=list(row[11]), direct_effects=row[12],
            locks=list(row[13]), guards=list(row[14]), flow_ops=list(row[15]),
        )
        for row in data.get("sym", [])
    ]
    schemas = [
        SchemaContract(
            name=row[0], base_kinds=list(row[1]), extra_policy=row[2],
            line_start=int(row[3]), line_end=int(row[4]),
            fields=[SchemaFieldSpec(name=f[0], type_str=f[1], constraints=f[2]) for f in row[5]],
        )
        for row in data.get("sch", [])
    ]
    return SemanticFileIR(
        role=data.get("role", "LEAF"),
        is_proxy=bool(data.get("px", False)),
        proxy_target=data.get("pt", ""),
        symbols=symbols,
        schemas=schemas,
        imports_map={k: list(v) for k, v in data.get("imp", {}).items()},
        reexports={k: list(v) for k, v in data.get("rx", {}).items()},
        env_keys=list(data.get("env", [])),
        constants={k: str(v) for k, v in data.get("cst", {}).items()},
    )
