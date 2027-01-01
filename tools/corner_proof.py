# SPDX-License-Identifier: Apache-2.0
"""Prepare a corner proof configuration with absolute paths into this checkout."""

import argparse
import hashlib
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def prepare(source: Path, output: Path) -> dict:
    config = json.loads(source.read_text())

    def resolve(value: str) -> str:
        path = (source.parent / value).resolve()
        if not path.exists():
            raise FileNotFoundError(path)
        return str(path)

    trial = config["trial"]
    world = trial.get("world", {})
    if "document" in world:
        world["document"] = resolve(world["document"])
    for key in ("worlds_root", "specs_root"):
        if key in trial:
            trial[key] = resolve(trial[key])
    for entries in config.get("catalog", {}).values():
        for i, entry in enumerate(entries):
            if isinstance(entry, str):
                entries[i] = resolve(entry)
            else:
                entry["path"] = resolve(entry["path"])
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(config, indent=2) + "\n")
    return config


GAZEBO_WHEEL = "livingproof_sim_gazebo-2.11.0-py3-none-any.whl"
GAZEBO_SHA256 = "8de1b9b9244c5825155bab9b23d64a7cf685fb5561d5ff2e878520ce5b530434"
GAZEBO_URL = (
    "https://github.com/Living-Proof-Labs/livingproof-sim-gazebo/releases/download/v2.11.0/"
    + GAZEBO_WHEEL
)


def download_gazebo(directory: Path, url: str = GAZEBO_URL, expected: str = GAZEBO_SHA256) -> Path:
    """Download the released Gazebo adapter wheel and verify it before writing it."""
    with urllib.request.urlopen(url) as response:
        data = response.read()
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise ValueError(f"Gazebo wheel checksum mismatch: expected {expected}, got {actual}")
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / GAZEBO_WHEEL
    path.write_bytes(data)
    (directory / "SHA256SUMS").write_text(f"{actual}  {GAZEBO_WHEEL}\n")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("prepare")
    p.add_argument("lane", choices=["old-left", "old-right", "new-left", "new-right"])
    p.add_argument("output", type=Path)
    d = commands.add_parser("download-gazebo")
    d.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.command == "download-gazebo":
        download_gazebo(args.directory)
    else:
        prepare(ROOT / "tools" / "corner-proof" / f"{args.lane}.json", args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
