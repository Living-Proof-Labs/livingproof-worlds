# SPDX-License-Identifier: Apache-2.0
"""Check that a verifier run used this checkout's world, byte for byte.

The system test (verify.yml) runs the real verify and report actions on a trial in the
catalog's hallway-open 0.2.0 world and passes the saved run.json here. The run must have a
PASS verdict and name the world with the sha256 of the world.json in this checkout, and the
copy of the world listed in its artifacts must carry the same sha256.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROLE_WORLD = "x-world"


def check(run: dict, world_id: str, version: str, catalog: Path = ROOT / "worlds") -> list[str]:
    """Return what is wrong with the run, or an empty list when it proves the catalog world."""
    expected = hashlib.sha256(
        (catalog / world_id / version / "world.json").read_bytes()
    ).hexdigest()
    problems = []
    if run.get("verdict") != "PASS":
        problems.append(f"verdict is {run.get('verdict')!r}, not 'PASS'")
    named = run.get("world")
    if not isinstance(named, dict):
        problems.append("run.json does not name a world")
    else:
        if (named.get("id"), named.get("version")) != (world_id, version):
            problems.append(f"run names world {named.get('id')}@{named.get('version')}")
        if named.get("sha256") != expected:
            problems.append(
                f"run world sha256 {named.get('sha256')} is not the catalog's {expected}"
            )
    copies = [item for item in run.get("artifacts", []) if item.get("role") == ROLE_WORLD]
    if [item.get("sha256") for item in copies] != [expected]:
        problems.append(f"world copies in the run are {[item.get('sha256') for item in copies]}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_json", type=Path)
    parser.add_argument("--world", required=True, help="world id, as hallway-open")
    parser.add_argument("--version", required=True, help="world content version, as 0.2.0")
    args = parser.parse_args(argv)
    problems = check(json.loads(args.run_json.read_text()), args.world, args.version)
    for problem in problems:
        print(f"system test: {problem}", file=sys.stderr)
    if not problems:
        print(f"system test: the run used the catalog's {args.world}@{args.version} byte for byte")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
