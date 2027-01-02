# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import walking_proof

PAIRS = [
    ("hallway-open", "hallway-open", "0.2.0", "0.9.0"),
    ("floor-uneven", "floor-uneven", "0.1.0", "0.2.0"),
    ("ramp-ada-incline", "ramp-ada", "0.1.0", "0.2.0"),
    ("ramp-ada-decline", "ramp-ada", "0.1.0", "0.2.0"),
    ("stairs-ascent", "stairs-straight", "0.1.0", "0.2.0"),
    ("stairs-descent", "stairs-straight", "0.1.0", "0.2.0"),
]


@pytest.mark.parametrize(("family", "world_id", "old_ver", "new_ver"), PAIRS)
def test_prepared_pair_changes_only_world_and_scenario_binding(
    tmp_path, family, world_id, old_ver, new_ver
):
    pair = {}
    for label, version in (("old", old_ver), ("new", new_ver)):
        output = tmp_path / f"{label}.json"
        config = walking_proof.prepare(ROOT / f"tools/walking-proof/{label}-{family}.json", output)
        assert json.loads(output.read_text()) == config
        trial = config["trial"]
        world_path = ROOT / f"worlds/{world_id}/{version}/world.json"
        assert Path(trial["world"]["document"]) == world_path
        assert trial["world"]["id"] == world_id
        assert trial["world"]["version"] == version
        assert Path(trial["worlds_root"]) == ROOT
        assert trial["sim"] == f"gazebo@{walking_proof.GAZEBO_VERSION}"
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
        "command",
        "worlds_root",
    ):
        assert old[key] == new[key]
    assert "duration_s" not in old and "duration_s" not in new
    assert pair["old"]["evaluators"] == pair["new"]["evaluators"]
    old_world = json.loads(Path(old["world"]["document"]).read_text())
    new_world = json.loads(Path(new["world"]["document"]).read_text())
    assert old_world["places"] == new_world["places"]
    assert old_world["boundaries"]["vertices"] == new_world["boundaries"]["vertices"]
    assert old_world.get("traversals") == new_world.get("traversals")
    scenario = json.loads(Path(pair["new"]["catalog"]["scenarios"][0]["path"]).read_text())
    assert scenario["world"] == {"id": world_id, "content_version": new_ver}
    assert f"{scenario['scenario']['id']}@{scenario['scenario']['revision']}" == new["scenario"]


def test_lanes_cover_all_pairs():
    expected = {f"{label}-{family}" for family, *_ in PAIRS for label in ("old", "new")}
    assert set(walking_proof.LANES) == expected
    workflow = (ROOT / ".github/workflows/walking-proof.yml").read_text()
    for lane in walking_proof.LANES:
        assert f"          - {lane}\n" in workflow


def test_download_gazebo_writes_only_verified_wheel(tmp_path):
    source = tmp_path / "source.whl"
    source.write_bytes(b"wheel contents")
    digest = hashlib.sha256(b"wheel contents").hexdigest()
    good = tmp_path / "good"
    wheel = walking_proof.download_gazebo(good, source.as_uri(), digest)
    assert wheel.read_bytes() == b"wheel contents"
    assert (good / "SHA256SUMS").read_text() == f"{digest}  {wheel.name}\n"

    bad = tmp_path / "bad"
    with pytest.raises(ValueError, match="checksum mismatch"):
        walking_proof.download_gazebo(bad, source.as_uri(), "0" * 64)
    assert not bad.exists()
