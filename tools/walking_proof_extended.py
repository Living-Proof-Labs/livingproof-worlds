# SPDX-License-Identifier: Apache-2.0
"""Prepare extended Gazebo and MuJoCo walking finish-line proof configurations."""

import argparse
import hashlib
import urllib.request
from pathlib import Path

import walking_proof

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "tools" / "walking-proof-extended"

GAZEBO_LANES = (
    "gazebo-old-ramp-industrial-incline",
    "gazebo-new-ramp-industrial-incline",
    "gazebo-old-hallway-coaming-step-over",
    "gazebo-new-hallway-coaming-step-over",
    "gazebo-old-hallway-threshold-5cm",
    "gazebo-new-hallway-threshold-5cm",
    "gazebo-old-hallway-threshold-15cm",
    "gazebo-new-hallway-threshold-15cm",
    "gazebo-old-hallway-doorway-90cm",
    "gazebo-new-hallway-doorway-90cm",
    "gazebo-old-hallway-doorway-80cm",
    "gazebo-new-hallway-doorway-80cm",
    "gazebo-old-hallway-watertight-doorway",
    "gazebo-new-hallway-watertight-doorway",
)

MUJOCO_LANES = (
    "mujoco-old-hallway-open",
    "mujoco-new-hallway-open",
    "mujoco-old-floor-uneven",
    "mujoco-new-floor-uneven",
    "mujoco-old-ramp-ada-incline",
    "mujoco-new-ramp-ada-incline",
    "mujoco-old-ramp-ada-decline",
    "mujoco-new-ramp-ada-decline",
    "mujoco-old-ramp-industrial-incline",
    "mujoco-new-ramp-industrial-incline",
    "mujoco-old-stairs-ascent",
    "mujoco-new-stairs-ascent",
    "mujoco-old-stairs-descent",
    "mujoco-new-stairs-descent",
)

LANES = GAZEBO_LANES + MUJOCO_LANES

MUJOCO_VERSION = "9.8.5"
MUJOCO_WHEEL = f"livingproof_sim_mujoco-{MUJOCO_VERSION}-py3-none-any.whl"
MUJOCO_SHA256 = "62a413a304d0e8d14f18138218b864341a95f87bcd797b59a0c4d54d104dad7b"
MUJOCO_URL = (
    f"https://github.com/Living-Proof-Labs/livingproof-sim-mujoco/releases/download/v{MUJOCO_VERSION}/"
    + MUJOCO_WHEEL
)


def download_mujoco(directory: Path, url: str = MUJOCO_URL, expected: str = MUJOCO_SHA256) -> Path:
    """Download the released MuJoCo adapter wheel and verify it before writing it."""
    with urllib.request.urlopen(url) as response:
        data = response.read()
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise ValueError(f"MuJoCo wheel checksum mismatch: expected {expected}, got {actual}")
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / MUJOCO_WHEEL
    path.write_bytes(data)
    (directory / "SHA256SUMS").write_text(f"{actual}  {MUJOCO_WHEEL}\n")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("prepare")
    p.add_argument("lane", choices=LANES)
    p.add_argument("output", type=Path)
    g = commands.add_parser("download-gazebo")
    g.add_argument("directory", type=Path)
    m = commands.add_parser("download-mujoco")
    m.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.command == "download-gazebo":
        walking_proof.download_gazebo(args.directory)
    elif args.command == "download-mujoco":
        download_mujoco(args.directory)
    else:
        walking_proof.prepare(CONFIG_DIR / f"{args.lane}.json", args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
