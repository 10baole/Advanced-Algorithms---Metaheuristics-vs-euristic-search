from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Config:
    weight: float = 1.0
    timeout: float = 30.0
    seed: int = 2026
    ants: int = 20
    rounds: int = 50
    aco_variant: str = "aco"


@dataclass(frozen=True)
class SearchResult:
    status: str
    path: tuple[Any, ...]
    length: float
    expanded: int
    generated: int
    checks: int
