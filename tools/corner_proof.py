# SPDX-License-Identifier: Apache-2.0
"""Prepare a corner proof configuration with absolute paths into this checkout."""

import argparse
import json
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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lane", choices=["old-left", "old-right", "new-left", "new-right"])
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    prepare(ROOT / "tools" / "corner-proof" / f"{args.lane}.json", args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
