# SPDX-License-Identifier: Apache-2.0
"""livingproof-world/0.4: threshold, coaming, obstacle, step and ramp roles, elevated places."""

import copy
import hashlib
import json
import math
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "src"))
import render
import validate
from livingproof_worlds import geometry as geo

FIXTURES = ROOT / "tests" / "fixtures" / "worlds-0.4"
VALID = sorted((FIXTURES / "valid").glob("*.json"))
INVALID = sorted((FIXTURES / "invalid").glob("*.json"))

EXPECTED_INVALID = {
    "coaming-top-at-wall-height": "INVALID coaming-1: coaming top z = 2.5 must be below wall_height",
    "elevated-region-negative-z": "INVALID region place at places/7: z -0.1",
    "elevated-region-wrong-z": "INVALID landing: region at z = 0.2 is not supported",
    "elevated-spawn-wrong-z": "INVALID spawn-north: point (0, 2.5, 0.3) is not on a supporting surface",
    "obstacle-negative-size": "INVALID geometry/6/size/0: -0.4",
    "obstacle-off-floor": "INVALID crate-1: obstacle must stand on the floor area",
    "obstacle-overlaps-crate": "INVALID crate-1 overlaps crate-2",
    "obstacle-zero-thickness": "INVALID geometry/6/size/2: 0 is less than or equal to the minimum of 0",
    "ramp-bad-axis": "INVALID geometry/6/axis: 'z' is not one of ['x', 'y']",
    "ramp-below-floor": "INVALID ramp-1: ramp extends below the floor",
    "ramp-missing-pitch": "INVALID ramp at geometry/6: missing ['pitch_deg']",
    "ramp-pitch-too-steep": "INVALID geometry/6/pitch_deg: 50 is greater than the maximum of 45",
    "ramp-pitch-zero": "INVALID ramp-1: ramp pitch_deg 0 out of bounds",
    "route-cuts-through-step": "leaves the supporting surface",
    "route-not-on-surface": "is not on a supporting surface",
    "step-sunk-below-floor": "INVALID stair-1: step must stand on the floor, bottom at z = 0",
    "stepped-ramp-missing-uphill": "INVALID ramp at geometry/6: missing ['uphill']",
    "stepped-ramp-one-step": "INVALID geometry/6/steps: 1 is less than the minimum of 2",
    "threshold-floating": "INVALID threshold-1: threshold must stand on the floor, bottom at z = 0",
    "threshold-on-format-0.3": "INVALID geometry/6/role: 'coaming' is not one of ['floor', 'wall']",
    "unknown-role": "UNSUPPORTED role 'kerb' at geometry/6",
}

RELEASED = {
    "worlds/hallway-open/0.1.0/world.json": "livingproof-world/0.1",
    "worlds/hallway-open/0.2.0/world.json": "livingproof-world/0.1",
    "worlds/hallway-corner/0.1.0/world.json": "livingproof-world/0.2",
    "worlds/hallway-corner/0.2.0/world.json": "livingproof-world/0.3",
    "worlds/hallway-corner/0.3.0/world.json": "livingproof-world/0.3",
}


def load(path):
    return json.loads(Path(path).read_text())


def test_schema_0_4_is_valid_draft_2020_12():
    Draft202012Validator.check_schema(load(ROOT / "schema" / "world-0.4.schema.json"))


def test_fixture_expectations_cover_every_invalid_fixture():
    assert {p.stem for p in INVALID} == set(EXPECTED_INVALID)
    assert len(VALID) >= 6


@pytest.mark.parametrize("path", VALID, ids=lambda p: p.stem)
def test_valid_0_4_fixture_passes_schema_and_validator(path):
    world = load(path)
    assert world["format"] == "livingproof-world/0.4"
    schema = load(ROOT / "schema" / "world-0.4.schema.json")
    assert list(Draft202012Validator(schema).iter_errors(world)) == []
    assert validate.validate(world) == []


@pytest.mark.parametrize("path", INVALID, ids=lambda p: p.stem)
def test_invalid_0_4_fixture_is_rejected_with_a_clear_message(path):
    errors = validate.validate(load(path))
    assert errors, path
    assert any(EXPECTED_INVALID[path.stem] in e for e in errors), errors
    assert all(e.startswith(("INVALID", "UNSUPPORTED")) for e in errors), errors


def test_every_new_role_appears_in_a_valid_fixture():
    roles = {g["role"] for p in VALID for g in load(p)["geometry"]}
    assert {"threshold", "coaming", "obstacle", "step", "ramp"} <= roles
    types = {(g["role"], g["type"]) for p in VALID for g in load(p)["geometry"]}
    assert {("ramp", "box"), ("ramp", "steps")} <= types


def test_threshold_and_coaming_are_interchangeable_shapes():
    world = load(FIXTURES / "valid" / "coaming-and-thresholds.json")
    swapped = copy.deepcopy(world)
    for g in swapped["geometry"]:
        if g["role"] == "coaming":
            g["role"] = "threshold"
        elif g["role"] == "threshold":
            g["role"] = "coaming"
    assert validate.validate(swapped) == []


@pytest.mark.parametrize("role", ["threshold", "coaming", "obstacle", "step", "ramp"])
def test_new_roles_are_rejected_on_older_formats(role):
    for path, fmt in RELEASED.items():
        world = load(ROOT / path)
        assert world["format"] == fmt
        world["geometry"].append(
            {
                "name": "new-1",
                "type": "box",
                "role": role,
                "centre": [0.0, 0.0, 0.1],
                "size": [0.2, 0.2, 0.2],
            }
        )
        errors = validate.validate(world)
        assert any("role" in e for e in errors), (path, role, errors)


def test_region_z_is_rejected_on_older_formats():
    world = load(ROOT / "worlds" / "hallway-corner" / "0.3.0" / "world.json")
    next(p for p in world["places"] if p["type"] == "region")["z"] = 0.3
    assert any("UNSUPPORTED field(s) ['z']" in e for e in validate.validate(world))


@pytest.mark.parametrize(
    "path", sorted(RELEASED), ids=lambda p: p.split("/")[1] + "-" + p.split("/")[2]
)
def test_released_worlds_stay_valid_and_render_unchanged(path):
    directory = (ROOT / path).parent
    world = load(ROOT / path)
    assert validate.validate(world, ROOT / path) == []
    for name, text in render.outputs(directory).items():
        assert (directory / name).read_text() == text, name


def test_released_world_bytes_are_unchanged_from_main():
    # Released directories are immutable; compare against the merge base with origin/main when available.
    base = subprocess.run(
        ["git", "merge-base", "HEAD", "origin/main"],
        check=False,
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if base.returncode != 0:
        pytest.skip("origin/main not available")
    for path in sorted((ROOT / "worlds").rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT).as_posix()
        old = subprocess.run(
            ["git", "show", f"{base.stdout.strip()}:{rel}"],
            check=False,
            cwd=ROOT,
            capture_output=True,
        )
        if old.returncode != 0:
            # A content version added on this branch is new, not a changed released file.
            assert (
                subprocess.run(
                    [
                        "git",
                        "cat-file",
                        "-e",
                        f"{base.stdout.strip()}:{Path(rel).parent.as_posix()}",
                    ],
                    check=False,
                    cwd=ROOT,
                    capture_output=True,
                ).returncode
                != 0
            ), rel
            continue
        assert (
            hashlib.sha256(old.stdout).hexdigest() == hashlib.sha256(path.read_bytes()).hexdigest()
        )


def view(world):
    """Display view of the first traversal, as tools/render_traversals.py builds it."""
    v = copy.deepcopy(world)
    v["format"] = "livingproof-world/0.2"
    t = world["traversals"][0]
    aliases = {t["from"]: "entrance", t["finish"]: "exit", t["route"]: "route-centreline"}
    for p in v["places"]:
        p["name"] = aliases.get(p["name"], p["name"])
    return v


@pytest.mark.parametrize("path", VALID, ids=lambda p: p.stem)
def test_0_4_svg_shows_each_new_feature(path):
    world = load(path)
    svg = render.render_svg(view(world), "light")
    assert svg == render.render_svg(view(world), "light")
    for g in world["geometry"]:
        if g["role"] in geo.NEW_ROLES:
            assert f"{g['name']}:" in svg, g["name"]
            cls = "ramp" if g["role"] == "ramp" else g["role"]
            assert f'class="{cls}"' in svg
    if any(g["role"] == "ramp" for g in world["geometry"]):
        assert 'class="slope"' in svg
    for p in world["places"]:
        if p["type"] == "region" and p.get("z", 0) > 0:
            assert 'class="elevated"' in svg
            assert f"{p['name']}: region on a raised surface" in svg


def test_0_4_outputs_use_traversal_views(tmp_path):
    directory = tmp_path / "corner-stairs-landing" / "0.1.0"
    directory.mkdir(parents=True)
    world = load(FIXTURES / "valid" / "stairs-and-landing.json")
    world["content_version"] = "0.1.0"
    (directory / "world.json").write_text(json.dumps(world))
    (directory / "notes.md").write_text("## Purpose\n\nx\n")
    out = render.outputs(directory)
    assert "forward-light.svg" in out and "reverse-light.svg" in out
    assert 'data-role="step"' in out["forward-light.svg"]


def test_pitched_ramp_geometry_matches_its_definition():
    pitch = 10.0
    g = {
        "name": "r",
        "type": "box",
        "role": "ramp",
        "axis": "x",
        "pitch_deg": pitch,
        "centre": [0.0, 0.0, 1.0],
        "size": [2.0, 1.0, 0.1],
    }
    corners = geo.pitched_ramp_corners(g)
    # Positive pitch raises the +x end.
    plus = max(c[2] for c in corners if c[0] > 0)
    minus = max(c[2] for c in corners if c[0] < 0)
    assert plus > minus
    # Edges keep their lengths: the box is rigid.
    assert geo.pitched_ramp_height(g, 1.0, 0.0) > geo.pitched_ramp_height(g, -1.0, 0.0)
    assert geo.pitched_ramp_height(g, 0.0, 0.6) is None
    # The top-face centre is half a thickness above the box centre along the tilted normal,
    # and sits slightly toward -x; directly above the box centre the surface is a little higher.
    t = math.radians(pitch)
    assert geo.pitched_ramp_height(g, -0.05 * math.sin(t), 0.0) == pytest.approx(
        1.0 + 0.05 * math.cos(t)
    )
    assert geo.pitched_ramp_height(g, 0.0, 0.0) == pytest.approx(1.0 + 0.05 / math.cos(t))


def test_stepped_ramp_steps_rise_in_uphill_direction():
    g = {
        "name": "r",
        "type": "steps",
        "role": "ramp",
        "axis": "y",
        "steps": 3,
        "uphill": "+",
        "centre": [0.0, 0.0, 0.15],
        "size": [1.0, 0.9, 0.3],
    }
    steps = geo.stepped_ramp_steps(g)
    assert [round(geo.top(s), 6) for s in steps] == [0.1, 0.2, 0.3]
    assert [round(s["centre"][1], 6) for s in steps] == [-0.3, 0.0, 0.3]
    g["uphill"] = "-"
    steps = geo.stepped_ramp_steps(g)
    assert [round(s["centre"][1], 6) for s in steps] == [0.3, 0.0, -0.3]


def test_wheel_and_sdist_carry_the_0_4_schema(tmp_path):
    out = tmp_path / "dist"
    subprocess.run(
        ["uv", "build", "--no-build-isolation", "--out-dir", str(out), str(ROOT)],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    (wheel,) = out.glob("*.whl")
    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
        assert "livingproof_worlds/schema/world-0.4.schema.json" in names
        assert "livingproof_worlds/geometry.py" in names
        assert (
            archive.read("livingproof_worlds/schema/world-0.4.schema.json")
            == (ROOT / "schema" / "world-0.4.schema.json").read_bytes()
        )
    (sdist,) = out.glob("*.tar.gz")
    listed = subprocess.run(["tar", "-tzf", str(sdist)], check=True, capture_output=True, text=True)
    assert any(n.endswith("/schema/world-0.4.schema.json") for n in listed.stdout.splitlines())
