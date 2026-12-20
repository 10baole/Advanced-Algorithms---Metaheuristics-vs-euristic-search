"""Fetch DAO, SC1, and Warframe benchmark maps and scenarios.

The archives are verified against their SHA-256 digests and unpacked flat into
``data/dao-map``, ``data/dao-scen``, ``data/sc1-map``, ``data/sc1-scen``, and
``data/voxels/warframe``. Downloaded archives are retained in ``data``.
"""

import argparse
import hashlib
from pathlib import Path, PurePosixPath
from urllib.request import urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1] / "data"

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
    ROOT.mkdir(parents=True, exist_ok=True)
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


def main(argv: list[str] | None = None) -> None:
    """Fetch the DAO, SC1, and Warframe benchmark sets."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--only",
        choices=["archives"],
        help="accepted for compatibility; this script downloads only these benchmark sets",
    )
    parser.parse_args(argv)
    fetch_archives()


if __name__ == "__main__":
    main()
