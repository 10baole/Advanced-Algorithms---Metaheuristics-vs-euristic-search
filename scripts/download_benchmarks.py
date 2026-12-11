"""Fetch the MovingAI benchmark maps and scenarios used by this project.

* ``random`` and ``room``: the four 512x512 maps of the team notebook.
* ``dao`` and ``sc1``: every Dragon Age: Origins and StarCraft map with its
  scenarios (https://movingai.com/benchmarks/grids.html).
* ``warframe``: every Warframe voxel map with its 3D scenarios
  (https://movingai.com/benchmarks/voxels.html).

Archives are kept under ``data/archives`` and verified against the SHA-256
digests recorded when this study was run, then unpacked flat into
``data/movingai/<family>`` and ``data/voxels/warframe``.
"""

import argparse
import hashlib
import sys
from io import BytesIO
from pathlib import Path, PurePosixPath
from urllib.request import urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1] / "data"
sys.path.insert(0, str(ROOT.parents[0]))

from benchmarks.movingai import ASSETS, parse_map, scenarios

BASE = "https://movingai.com/benchmarks/"
ARCHIVES = {
    "dao/dao-map.zip": ("dao-map", "229393af31caaec732e5f4fd923940845ab056e94dadfb96b8afc24da472d3af"),
    "dao/dao-scen.zip": ("dao-scen", "7a0072450ff4c04fd4cf2c5e4651b11bfa4078582ecdcee95784e5196abf69ef"),
    "sc1/sc1-map.zip": ("sc1-map", "81285dee93dbd7594773e7292a4984a89da6531eb45424a90c99aa2f4144e091"),
    "sc1/sc1-scen.zip": ("sc1-scen", "34c7ac3dd197d7703888b24848a4957b93875fb2ef3d272454d7479c764eb25c"),
    "warframe/warframe.zip": ("voxels/warframe", "f3059ab31472bcb2e34020602fb2d3df4b8552904b1dbadf18e819919aef19e7"),
    "warframe/warframe-3dscen.zip": ("voxels/warframe", "20e23556c7eaeee3e972b709131e7868ec3c63c9abfcc03ed29ab930eabda3f3"),
}


def fetch_archives() -> None:
    """Download, verify and unpack the DAO, SC1 and Warframe archives."""
    for remote, (folder, digest) in ARCHIVES.items():
        archive = ROOT / PurePosixPath(remote).name
        if not archive.exists():
            print(BASE + remote, flush=True)
            with urlopen(BASE + remote, timeout=120) as response:  # noqa: S310
                archive.write_bytes(response.read())
        if hashlib.sha256(archive.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Checksum mismatch for {archive}")
        target = ROOT / folder
        target.mkdir(parents=True, exist_ok=True)
        with ZipFile(archive) as bundle:
            for member in bundle.namelist():
                name = PurePosixPath(member).name
                if member.endswith("/") or name.startswith(".") or not name:
                    continue
                if not (target / name).exists():
                    (target / name).write_bytes(bundle.read(member))


def fetch_notebook_assets() -> None:
    """Download missing notebook maps and validate each map and scenario."""
    root = ROOT / "movingai"
    for family, names in ASSETS.items():
        map_folder = ROOT / f"{family}-map"
        scenario_folder = ROOT / f"{family}-scen"
        map_folder.mkdir(parents=True, exist_ok=True)
        scenario_folder.mkdir(parents=True, exist_ok=True)
        for name in names:
            for suffix, archive in [
                (".map", ".map.zip"),
                (".map.scen", ".map-scen.zip"),
            ]:
                target = (map_folder if suffix == ".map" else scenario_folder) / (name + suffix)
                url = f"{BASE}{family}/{name}{archive}"
                if target.exists():
                    data = target.read_bytes()
                else:
                    print(url, flush=True)
                    with (
                        urlopen(url, timeout=30) as response,  # noqa: S310
                        ZipFile(BytesIO(response.read())) as bundle,
                    ):
                        (member,) = [
                            p
                            for p in bundle.namelist()
                            if Path(p).name == target.name
                        ]
                        data = bundle.read(member)
                if suffix == ".map":
                    grid = parse_map(data.decode("ascii"))
                else:
                    scenarios(data.decode("ascii"), name + ".map", grid)
                if not target.exists():
                    target.write_bytes(data)


def main(argv: list[str] | None = None) -> None:
    """Fetch the requested benchmark sets (all by default).

    Pass ``argv=[]`` when calling from a notebook, whose kernel arguments
    would otherwise be parsed.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--only",
        choices=["notebook", "archives"],
        help="fetch only the notebook maps or only the DAO/SC1/3D archives",
    )
    args = parser.parse_args(argv)
    if args.only != "archives":
        fetch_notebook_assets()
    if args.only != "notebook":
        fetch_archives()


if __name__ == "__main__":
    main()
