from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = REPO_ROOT / "data"


def movingai_family(family: str) -> Path:
    return DATA_ROOT / f"{family.lower()}-map"


def movingai_scenarios(family: str) -> Path:
    return DATA_ROOT / f"{family.lower()}-scen"


def voxel_family(family: str = "warframe") -> Path:
    return DATA_ROOT / "voxels" / family.lower()


def archive_path(family: str, name: str) -> Path:
    return DATA_ROOT / "archives" / family.lower() / name


def fixture_map(name: str = "demo.map") -> Path:
    return DATA_ROOT / "fixtures" / name


def resolve_map(family: str, map_name: str) -> tuple[Path, Path]:
    if family in {"dao", "sc1"}:
        map_folder = movingai_family(family)
        scenario_folder = movingai_scenarios(family)
        map_name = map_name if map_name.endswith(".map") else map_name + ".map"
        return map_folder / map_name, scenario_folder / (map_name + ".scen")

    folder = voxel_family(family)
    map_name = map_name if map_name.endswith(".3dmap") else map_name + ".3dmap"
    return folder / map_name, folder / (map_name + ".3dscen")
