"""nex_trace_components/models.py - Strongly Typed Domain & Semantic IR Models."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Set


class LanguageKind(str, Enum):
    PYTHON = "Python"
    TYPESCRIPT = "TypeScript"
    JAVASCRIPT = "JavaScript"
    RUST = "Rust"
    HTML = "HTML"
    CSS = "CSS"
    UNKNOWN = "Unknown"


@dataclass
class EntityInventory:
    external_imports: Set[str] = field(default_factory=set)
    internal_imports: Set[str] = field(default_factory=set)
    classes_or_structs: List[str] = field(default_factory=list)
    interfaces_or_traits: List[str] = field(default_factory=list)
    functions_or_methods: List[str] = field(default_factory=list)
    type_aliases: List[str] = field(default_factory=list)
    routes_or_endpoints: List[str] = field(default_factory=list)


@dataclass
class SymbolContract:
    qualname: str
    kind: str
    signature: str
    is_async: bool = False
    decorators: List[str] = field(default_factory=list)
    line_start: int = 0
    line_end: int = 0
    return_type: str = ""
    raises: List[str] = field(default_factory=list)
    calls: List[str] = field(default_factory=list)
    reads: List[str] = field(default_factory=list)
    writes: List[str] = field(default_factory=list)
    direct_effects: str = "P"
    locks: List[str] = field(default_factory=list)
    guards: List[str] = field(default_factory=list)
    flow_ops: List[str] = field(default_factory=list)


@dataclass
class SchemaFieldSpec:
    name: str
    type_str: str
    constraints: str = ""


@dataclass
class SchemaContract:
    name: str
    base_kinds: List[str] = field(default_factory=list)
    extra_policy: str = ""
    fields: List[SchemaFieldSpec] = field(default_factory=list)
    line_start: int = 0
    line_end: int = 0


@dataclass
class SemanticFileIR:
    role: str = "LEAF"
    is_proxy: bool = False
    proxy_target: str = ""
    symbols: List[SymbolContract] = field(default_factory=list)
    schemas: List[SchemaContract] = field(default_factory=list)
    imports_map: Dict[str, List[str]] = field(default_factory=dict)
    reexports: Dict[str, List[str]] = field(default_factory=dict)
    env_keys: List[str] = field(default_factory=list)
    constants: Dict[str, str] = field(default_factory=dict)


@dataclass
class FileMetrics:
    file_path: Path
    relative_str: str
    language: LanguageKind
    loc: int
    raw_size_bytes: int
    inventory: EntityInventory = field(default_factory=EntityInventory)
    docstring_or_summary: str = ""
    semantic: Optional[SemanticFileIR] = None


@dataclass
class RepositoryScanResult:
    root_path: Path
    files: Dict[str, FileMetrics] = field(default_factory=dict)

    @property
    def total_loc(self) -> int:
        return sum(f.loc for f in self.files.values())

    @property
    def total_bytes(self) -> int:
        return sum(f.raw_size_bytes for f in self.files.values())

    @property
    def all_external_imports(self) -> Set[str]:
        return {imp for f in self.files.values() for imp in f.inventory.external_imports}

    @property
    def all_internal_imports(self) -> Set[str]:
        return {imp for f in self.files.values() for imp in f.inventory.internal_imports}

    @property
    def all_classes(self) -> List[str]:
        return [c for f in self.files.values() for c in f.inventory.classes_or_structs]

    @property
    def all_interfaces(self) -> List[str]:
        return [i for f in self.files.values() for i in f.inventory.interfaces_or_traits]

    @property
    def all_functions(self) -> List[str]:
        return [fn for f in self.files.values() for fn in f.inventory.functions_or_methods]

    def to_dict(self, include_semantic: bool = False) -> Dict[str, Any]:
        files_out: Dict[str, Any] = {}
        for rel, f in self.files.items():
            entry: Dict[str, Any] = {
                "language": f.language.value, "loc": f.loc, "bytes": f.raw_size_bytes,
                "classes": f.inventory.classes_or_structs, "interfaces": f.inventory.interfaces_or_traits,
                "functions": f.inventory.functions_or_methods,
                "external_imports": sorted(f.inventory.external_imports),
                "internal_imports": sorted(f.inventory.internal_imports),
                "routes": f.inventory.routes_or_endpoints, "summary": f.docstring_or_summary,
            }
            if include_semantic and f.semantic is not None:
                entry["semantic"] = {
                    "role": f.semantic.role, "is_proxy": f.semantic.is_proxy, "proxy_target": f.semantic.proxy_target,
                    "symbols": [
                        {"qualname": s.qualname, "kind": s.kind, "signature": s.signature,
                         "lines": [s.line_start, s.line_end], "effects": s.direct_effects,
                         "calls": s.calls, "guards": s.guards, "raises": s.raises}
                        for s in f.semantic.symbols
                    ],
                    "schemas": [
                        {"name": sc.name, "bases": sc.base_kinds, "extra": sc.extra_policy,
                         "fields": [{"name": fl.name, "type": fl.type_str, "constraints": fl.constraints} for fl in sc.fields]}
                        for sc in f.semantic.schemas
                    ],
                }
            files_out[rel] = entry
        return {
            "root_path": str(self.root_path),
            "summary": {
                "total_files": len(self.files), "total_loc": self.total_loc, "total_bytes": self.total_bytes,
                "external_dependencies_count": len(self.all_external_imports),
                "classes_and_structs_count": len(self.all_classes),
                "functions_and_methods_count": len(self.all_functions),
            },
            "external_dependencies": sorted(self.all_external_imports),
            "files": files_out,
        }
