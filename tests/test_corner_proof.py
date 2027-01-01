# SPDX-License-Identifier: Apache-2.0
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import corner_proof


@pytest.mark.parametrize("direction", ["left", "right"])
def test_prepared_pair_changes_only_world_and_scenario_binding(tmp_path, direction):
    pair = {}
    for label, version in (("old", "0.3.0"), ("new", "0.4.0")):
        output = tmp_path / f"{label}.json"
        config = corner_proof.prepare(ROOT / f"tools/corner-proof/{label}-{direction}.json", output)
        assert json.loads(output.read_text()) == config
        trial = config["trial"]
        world_path = ROOT / f"worlds/hallway-corner/{version}/world.json"
        assert Path(trial["world"]["document"]) == world_path
        assert trial["world"]["version"] == version
        assert Path(trial["worlds_root"]) == ROOT
        for entries in config.get("catalog", {}).values():
            for entry in entries:
                assert Path(entry["path"]).is_absolute()
                assert Path(entry["path"]).is_file()
        pair[label] = config

    old, new = pair["old"]["trial"], pair["new"]["trial"]
    for key in (
        "scenario",
        "robot",
        "sim",
        "configuration",
        "duration_s",
        "command",
        "worlds_root",
    ):
        assert old[key] == new[key]
    assert pair["old"]["evaluators"] == pair["new"]["evaluators"]
    scenario = json.loads(Path(pair["new"]["catalog"]["scenarios"][0]["path"]).read_text())
    assert scenario["world"] == {"id": "hallway-corner", "content_version": "0.4.0"}
    assert f"{scenario['scenario']['id']}@{scenario['scenario']['revision']}" == new["scenario"]


def test_download_gazebo_writes_only_verified_wheel(tmp_path):
    import hashlib

    source = tmp_path / "source.whl"
    source.write_bytes(b"wheel contents")
    digest = hashlib.sha256(b"wheel contents").hexdigest()
    good = tmp_path / "good"
    wheel = corner_proof.download_gazebo(good, source.as_uri(), digest)
    assert wheel.read_bytes() == b"wheel contents"
    assert (good / "SHA256SUMS").read_text() == f"{digest}  {wheel.name}\n"

    bad = tmp_path / "bad"
    with pytest.raises(ValueError, match="checksum mismatch"):
        corner_proof.download_gazebo(bad, source.as_uri(), "0" * 64)
    assert not bad.exists()
