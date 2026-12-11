from dataclasses import dataclass

from common.geometry import Profile
from common.grid import Point


@dataclass(frozen=True)
class Config:
    """Configure search priority, time budget, profiling and random seed."""

    weight: float = 1
    timeout: float = 30
    profile: bool = False
    seed: int = 0


@dataclass
class SearchResult:
    """Record the terminal status, reconstructed path and search counters."""

    status: str
    path: tuple[Point, ...]
    length: float
    expanded: int
    generated: int
    checks: int
    profile: Profile | None
