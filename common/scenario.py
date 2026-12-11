from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Scenario2D:
    id: int
    map_name: str
    start: tuple[int, int]
    goal: tuple[int, int]
    reference: float


def parse_scenarios_2d(path: str | Path, map_name: str) -> list[Scenario2D]:
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    result = []
    for row_id, line in enumerate(lines[1:], start=0):
        if not line.strip():
            continue
        fields = line.split()
        if len(fields) < 9:
            continue
        _, map_field, _, _, sx, sy, gx, gy, length, *rest = fields
        if Path(map_field).name != map_name:
            continue
        result.append(Scenario2D(row_id, map_name, (int(sx), int(sy)), (int(gx), int(gy)), float(length)))
    return result


@dataclass(frozen=True)
class Scenario3D:
    id: int
    map_name: str
    start: tuple[int, int, int]
    goal: tuple[int, int, int]
    reference: float


def parse_scenarios_3d(path: str | Path, map_name: str) -> list[Scenario3D]:
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    result = []
    for row_id, line in enumerate(lines[2:], start=0):
        if not line.strip():
            continue
        fields = line.split()
        if len(fields) < 8:
            continue
        sx, sy, sz, gx, gy, gz, length, _ = fields
        result.append(Scenario3D(row_id, map_name, (int(sx), int(sy), int(sz)), (int(gx), int(gy), int(gz)), float(length)))
    return result
