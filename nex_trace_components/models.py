"""
nex_trace_components/models.py - Strongly Typed Domain Models.
Defines entity contracts, language classifications, and scan aggregates.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Set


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
class FileMetrics:
    file_path: Path
    relative_str: str
    language: LanguageKind
    loc: int
    raw_size_bytes: int
    inventory: EntityInventory = field(default_factory=EntityInventory)
    docstring_or_summary: str = ""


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

    def to_dict(self) -> Dict[str, Any]:
        return {
            "root_path": str(self.root_path),
            "summary": {
                "total_files": len(self.files),
                "total_loc": self.total_loc,
                "total_bytes": self.total_bytes,
                "external_dependencies_count": len(self.all_external_imports),
                "classes_and_structs_count": len(self.all_classes),
                "functions_and_methods_count": len(self.all_functions),
            },
            "external_dependencies": sorted(self.all_external_imports),
            "files": {
                rel: {
                    "language": f.language.value,
                    "loc": f.loc,
                    "bytes": f.raw_size_bytes,
                    "classes": f.inventory.classes_or_structs,
                    "interfaces": f.inventory.interfaces_or_traits,
                    "functions": f.inventory.functions_or_methods,
                    "external_imports": sorted(f.inventory.external_imports),
                    "internal_imports": sorted(f.inventory.internal_imports),
                    "routes": f.inventory.routes_or_endpoints,
                    "summary": f.docstring_or_summary,
                }
                for rel, f in self.files.items()
            },
        }
