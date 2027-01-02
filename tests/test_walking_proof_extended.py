# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import walking_proof
import walking_proof_extended

GAZEBO_PAIRS = [
    ("ramp-industrial-incline", "ramp-industrial", "0.1.0", "0.2.0"),
    ("hallway-coaming-step-over", "hallway-open", "0.3.0", "0.10.0"),
    ("hallway-threshold-5cm", "hallway-open", "0.4.0", "0.11.0"),
    ("hallway-threshold-15cm", "hallway-open", "0.5.0", "0.12.0"),
    ("hallway-doorway-90cm", "hallway-open", "0.6.0", "0.13.0"),
    ("hallway-doorway-80cm", "hallway-open", "0.7.0", "0.14.0"),
    ("hallway-watertight-doorway", "hallway-open", "0.8.0", "0.15.0"),
]

MUJOCO_PAIRS = [
    ("hallway-open", "hallway-open", "0.2.0", "0.9.0"),
    ("floor-uneven", "floor-uneven", "0.1.0", "0.2.0"),
    ("ramp-ada-incline", "ramp-ada", "0.1.0", "0.2.0"),
    ("ramp-ada-decline", "ramp-ada", "0.1.0", "0.2.0"),
    ("ramp-industrial-incline", "ramp-industrial", "0.1.0", "0.2.0"),
    ("stairs-ascent", "stairs-straight", "0.1.0", "0.2.0"),
    ("stairs-descent", "stairs-straight", "0.1.0", "0.2.0"),
]


@pytest.mark.parametrize(
    ("sim", "expected_sim", "pairs"),
    [
        ("gazebo", f"gazebo@{walking_proof.GAZEBO_VERSION}", GAZEBO_PAIRS),
        ("mujoco", f"mujoco@{walking_proof_extended.MUJOCO_VERSION}", MUJOCO_PAIRS),
    ],
)
def test_extended_pairs_change_only_world_and_scenario_binding(tmp_path, sim, expected_sim, pairs):
    for family, world_id, old_ver, new_ver in pairs:
        pair = {}
        for label, version in (("old", old_ver), ("new", new_ver)):
            output = tmp_path / f"{sim}-{label}-{family}.json"
            source = walking_proof_extended.CONFIG_DIR / f"{sim}-{label}-{family}.json"
            config = walking_proof.prepare(source, output)
            assert json.loads(output.read_text()) == config
            trial = config["trial"]
            world_path = ROOT / f"worlds/{world_id}/{version}/world.json"
            assert Path(trial["world"]["document"]) == world_path
            assert trial["world"]["id"] == world_id
            assert trial["world"]["version"] == version
            assert Path(trial["worlds_root"]) == ROOT
            assert trial["sim"] == expected_sim
            for entries in config.get("catalog", {}).values():
                for entry in entries:
                    assert Path(entry["path"]).is_absolute()
                    assert Path(entry["path"]).is_file()
            pair[label] = config

        old, new = pair["old"]["trial"], pair["new"]["trial"]
        for key in ("scenario", "robot", "sim", "configuration", "command", "worlds_root"):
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


def test_extended_lanes_cover_all_pairs_and_match_workflow():
    expected_gazebo = {
        f"gazebo-{label}-{family}" for family, *_ in GAZEBO_PAIRS for label in ("old", "new")
    }
    expected_mujoco = {
        f"mujoco-{label}-{family}" for family, *_ in MUJOCO_PAIRS for label in ("old", "new")
    }
    assert set(walking_proof_extended.GAZEBO_LANES) == expected_gazebo
    assert set(walking_proof_extended.MUJOCO_LANES) == expected_mujoco
    assert set(walking_proof_extended.LANES) == expected_gazebo | expected_mujoco
    workflow = (ROOT / ".github/workflows/walking-proof-extended.yml").read_text()
    for lane in walking_proof_extended.LANES:
        assert f"          - {lane}\n" in workflow


def test_download_mujoco_writes_only_verified_wheel(tmp_path):
    source = tmp_path / "source.whl"
    source.write_bytes(b"mujoco wheel contents")
    digest = hashlib.sha256(b"mujoco wheel contents").hexdigest()
    good = tmp_path / "good"
    wheel = walking_proof_extended.download_mujoco(good, source.as_uri(), digest)
    assert wheel.read_bytes() == b"mujoco wheel contents"
    assert (good / "SHA256SUMS").read_text() == f"{digest}  {wheel.name}\n"

    bad = tmp_path / "bad"
    with pytest.raises(ValueError, match="checksum mismatch"):
        walking_proof_extended.download_mujoco(bad, source.as_uri(), "0" * 64)
    assert not bad.exists()
