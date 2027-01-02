# SPDX-License-Identifier: Apache-2.0
"""Supported finish lines across the remaining walking worlds (livingproof-worlds#143)."""

import copy
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "src"))
import render
import validate
from livingproof_worlds import geometry as geo
from validate import BoundaryError

# (world_id, old_ver, new_ver, finishes, elevated_landing_finish)
WALKING_WORLD_PAIRS = [
    ("floor-uneven", "0.1.0", "0.2.0", ("exit",), False),
    ("hallway-open", "0.2.0", "0.9.0", ("exit",), False),
    ("hallway-open", "0.3.0", "0.10.0", ("exit",), False),
    ("hallway-open", "0.4.0", "0.11.0", ("exit",), False),
    ("hallway-open", "0.5.0", "0.12.0", ("exit",), False),
    ("hallway-open", "0.6.0", "0.13.0", ("exit",), False),
    ("hallway-open", "0.7.0", "0.14.0", ("exit",), False),
    ("hallway-open", "0.8.0", "0.15.0", ("exit",), False),
    ("ramp-ada", "0.1.0", "0.2.0", ("end-bottom", "end-top"), True),
    ("ramp-industrial", "0.1.0", "0.2.0", ("end-bottom", "end-top"), True),
    ("stairs-straight", "0.1.0", "0.2.0", ("end-bottom", "end-top"), True),
]


def load(world_id: str, version: str) -> dict:
    return json.loads((ROOT / "worlds" / world_id / version / "world.json").read_text())


def geometry(world: dict, name: str) -> dict:
    return next(g for g in world["geometry"] if g["name"] == name)


def edge(world: dict, name: str) -> dict:
    return next(e for e in world["boundaries"]["edges"] if e["name"] == name)


def supported_at_z(world: dict, point: list[float], z: float, *, roles: tuple[str, ...]) -> bool:
    return any(
        g["role"] in roles
        and abs(geo.top(g) - z) <= validate.SURFACE_TOL_M
        and all(abs(point[k] - g["centre"][k]) <= g["size"][k] / 2 + 1e-9 for k in (0, 1))
        for g in world["geometry"]
    )


@pytest.mark.parametrize(
    ("world_id", "old_ver", "new_ver", "finishes", "has_landing"),
    WALKING_WORLD_PAIRS,
    ids=[f"{w}-{n}" for w, _, n, _, _ in WALKING_WORLD_PAIRS],
)
def test_new_walking_world_validates_and_preserves_contract(
    world_id, old_ver, new_ver, finishes, has_landing
):
    old_path = ROOT / "worlds" / world_id / old_ver / "world.json"
    new_path = ROOT / "worlds" / world_id / new_ver / "world.json"
    old, new = load(world_id, old_ver), load(world_id, new_ver)

    assert validate.validate(old, old_path) == []
    assert validate.validate(new, new_path) == []

    for key in ("format", "id", "frame", "units", "dimensions", "places", "tolerances"):
        assert new[key] == old[key], key
    assert new.get("traversals") == old.get("traversals")
    assert new["boundaries"]["vertices"] == old["boundaries"]["vertices"]
    assert new["specification"]["document_revision"] == "0.6.0"
    assert new["specification"]["world_contract_revision"] == "0.6.0"
    assert new["specification"]["tag"] == "v5.8.0"
    assert new["specification"]["commit"] == "876f0e294edffde5d5a90bbe2204ea0c6122d821"
    assert new["specification"]["path"] == old["specification"]["path"]

    unchanged_names = {
        g["name"]
        for g in old["geometry"]
        if g["role"] != "floor" and not (has_landing and g["name"] == "landing-top")
    }
    assert {g["name"]: g for g in new["geometry"] if g["name"] in unchanged_names} == {
        g["name"]: g for g in old["geometry"] if g["name"] in unchanged_names
    }

    for name in finishes:
        assert edge(old, name)["kind"] == "floor-edge"
        assert edge(new, name)["kind"] == "finish-line"
    for e in new["boundaries"]["edges"]:
        if e["name"] not in finishes:
            assert e["kind"] == edge(old, e["name"])["kind"]


@pytest.mark.parametrize(
    ("world_id", "old_ver", "new_ver", "finishes", "has_landing"),
    WALKING_WORLD_PAIRS,
    ids=[f"{w}-{n}" for w, _, n, _, _ in WALKING_WORLD_PAIRS],
)
def test_surface_extends_one_metre_beyond_each_finish(
    world_id, old_ver, new_ver, finishes, has_landing
):
    old, new = load(world_id, old_ver), load(world_id, new_ver)
    places = {p["name"]: p for p in old["places"]}
    for finish in finishes:
        start, end = places[finish]["points"]
        if finish == "end-bottom":
            normal = (-1.0, 0.0)
        else:
            normal = (1.0, 0.0)
        z = places[finish]["reference"][2]
        roles = ("step",) if z > validate.SURFACE_TOL_M else ("floor",)
        for width in (0.0, 0.25, 0.5, 0.75, 1.0):
            p = [start[k] + width * (end[k] - start[k]) for k in (0, 1)]
            for distance in (0.0, 0.01, 0.25, 0.5, 0.75, 0.999, 1.0):
                q = [p[k] + distance * normal[k] for k in (0, 1)]
                assert supported_at_z(new, q, z, roles=roles), (world_id, finish, q, z)
                assert supported_at_z(new, q, 0.0, roles=("floor",)), (world_id, finish, q)
                if distance > 0:
                    assert not supported_at_z(old, q, z, roles=roles), (world_id, finish, q, z)
            beyond = [p[k] + 1.001 * normal[k] for k in (0, 1)]
            assert not supported_at_z(new, beyond, z, roles=roles)
            assert not supported_at_z(new, beyond, 0.0, roles=("floor",))

    old_floor = geometry(old, "floor")
    new_floor = geometry(new, "floor")
    assert new_floor["centre"][1:] == old_floor["centre"][1:]
    assert new_floor["size"][1:] == old_floor["size"][1:]
    if has_landing:
        old_land = geometry(old, "landing-top")
        new_land = geometry(new, "landing-top")
        assert new_land["centre"][1:] == old_land["centre"][1:]
        assert new_land["size"][1:] == old_land["size"][1:]
        assert new_land["centre"][0] - new_land["size"][0] / 2 == pytest.approx(
            old_land["centre"][0] - old_land["size"][0] / 2
        )
        assert geo.top(new_land) == pytest.approx(geo.top(old_land))
    else:
        assert new_floor["centre"][0] - new_floor["size"][0] / 2 == pytest.approx(
            old_floor["centre"][0] - old_floor["size"][0] / 2
        )
    for t in old.get("traversals") or []:
        assert validate.route_length(new, start=t["start"], route=t["route"]) == pytest.approx(
            validate.route_length(old, start=t["start"], route=t["route"])
        )


@pytest.mark.parametrize(
    ("world_id", "new_ver", "finish", "sign"),
    [
        ("floor-uneven", "0.2.0", "exit", 1),
        ("hallway-open", "0.9.0", "exit", 1),
        ("hallway-open", "0.10.0", "exit", 1),
        ("hallway-open", "0.15.0", "exit", 1),
        ("ramp-ada", "0.2.0", "end-bottom", -1),
        ("ramp-ada", "0.2.0", "end-top", 1),
        ("ramp-industrial", "0.2.0", "end-bottom", -1),
        ("ramp-industrial", "0.2.0", "end-top", 1),
        ("stairs-straight", "0.2.0", "end-bottom", -1),
        ("stairs-straight", "0.2.0", "end-top", 1),
    ],
)
def test_short_floor_beyond_finish_line_is_refused(world_id, new_ver, finish, sign):
    w = copy.deepcopy(load(world_id, new_ver))
    floor = geometry(w, "floor")
    floor["size"][0] -= 0.001
    floor["centre"][0] += sign * -0.0005
    assert BoundaryError("finish-line-unsupported", finish) in validate.boundary_errors(w)
    assert validate.validate(w)


@pytest.mark.parametrize(
    ("world_id", "new_ver"),
    [
        ("ramp-ada", "0.2.0"),
        ("ramp-industrial", "0.2.0"),
        ("stairs-straight", "0.2.0"),
    ],
)
def test_elevated_finish_line_requires_extended_landing_at_same_height(world_id, new_ver):
    short = copy.deepcopy(load(world_id, new_ver))
    landing = geometry(short, "landing-top")
    landing["size"][0] -= 0.001
    landing["centre"][0] -= 0.0005
    assert BoundaryError("finish-line-unsupported", "end-top") in validate.boundary_errors(short)
    assert validate.validate(short)

    lowered = copy.deepcopy(load(world_id, new_ver))
    landing = geometry(lowered, "landing-top")
    landing["centre"][2] -= 0.01
    assert BoundaryError("finish-line-unsupported", "end-top") in validate.boundary_errors(lowered)
    assert validate.validate(lowered)


def test_non_finish_entrance_cannot_be_marked_finish_line():
    for world_id, new_ver in (("floor-uneven", "0.2.0"), ("hallway-open", "0.9.0")):
        w = copy.deepcopy(load(world_id, new_ver))
        floor = geometry(w, "floor")
        floor["size"][0] += 1.0
        floor["centre"][0] -= 0.5
        edge(w, "entrance")["kind"] = "finish-line"
        assert BoundaryError("finish-line-not-finish", "entrance") in validate.boundary_errors(w)


def test_straight_hallway_floor_extension_rules():
    ok = load("hallway-open", "0.9.0")
    assert validate.straight_hallway_errors(ok) == []

    old_contract = copy.deepcopy(ok)
    old_contract["specification"]["document_revision"] = "0.5.0"
    old_contract["specification"]["world_contract_revision"] = "0.5.0"
    edge(old_contract, "exit")["kind"] = "floor-edge"
    assert any(
        "floor: must span x = ±length/2" in e
        for e in validate.straight_hallway_errors(old_contract)
    )

    bad_west = copy.deepcopy(ok)
    geometry(bad_west, "floor")["centre"][0] = 0.0
    geometry(bad_west, "floor")["size"][0] = 8.0
    assert any(
        "floor: must span x = -length/2 to at least +length/2" in e
        for e in validate.straight_hallway_errors(bad_west)
    )

    bad_wall = copy.deepcopy(ok)
    geometry(bad_wall, "wall-left")["size"][0] = 7.0
    geometry(bad_wall, "wall-left")["centre"][0] = 0.5
    assert any(
        "wall-left: must span x = ±length/2" in e
        for e in validate.straight_hallway_errors(bad_wall)
    )


def test_straight_hallway_0_9_0_svg_reports_floor_and_wall_lengths_cleanly():
    world_dir = ROOT / "worlds" / "hallway-open" / "0.9.0"
    world = load("hallway-open", "0.9.0")
    svg = (world_dir / "world.svg").read_text()
    assert "7.00 m floor (6.00 m walls)" in svg
    assert "6.00 m length" not in svg
    lay = render.layout(world)
    texts = [b for b in lay["boxes"] if b[0] == "text"]
    walls = [b for b in lay["boxes"] if b[0] == "wall"]
    bars = [b for b in lay["boxes"] if b[0] == "bar"]

    def overlaps(a, b):
        return a[2] > b[0] and b[2] > a[0] and a[3] > b[1] and b[3] > a[1]

    for i, a in enumerate(texts):
        for b in texts[i + 1 :]:
            assert not overlaps(a[2:], b[2:]), (a[1], b[1])
        for b in walls + bars:
            assert not overlaps(a[2:], b[2:]), (a[1], b[1])
        assert 0 <= a[2] and a[4] <= render.VIEW_W and 0 <= a[3] and a[5] <= lay["height"], a[1]
    for text in re.findall(r"<text[^>]*>([^<]*)</text>", svg):
        assert len(text) <= 90, text
    assert "7.00 m floor" in svg
    readme = (world_dir / "README.md").read_text()
    assert "| Length (walls along +x) | 6.00 m |" in readme
    assert "| Floor length (along +x) | 7.00 m |" in readme
    assert "Length (floor and walls along +x)" not in readme
    assert "7.00 m floor" in readme


def test_elevated_finish_line_rejects_mixed_z_split_step_and_sub_mm_step():
    mixed = copy.deepcopy(load("stairs-straight", "0.2.0"))
    end_top = next(p for p in mixed["places"] if p["name"] == "end-top")
    end_top["points"][0][2] = 0.65
    assert BoundaryError("finish-line-unsupported", "end-top") in validate.boundary_errors(mixed)

    split = copy.deepcopy(load("stairs-straight", "0.2.0"))
    landing = geometry(split, "landing-top")
    landing["centre"][0] = 1.96
    landing["size"][0] = 3.08  # x in [0.42, 3.5]
    split["geometry"].append(
        {
            "name": "landing-ext",
            "type": "box",
            "role": "step",
            "centre": [3.75, 0.0, 0.34],
            "size": [0.5, 1.5, 0.68],  # x in [3.5, 4.0]
        }
    )
    assert BoundaryError("finish-line-unsupported", "end-top") in validate.boundary_errors(split)

    tiny = copy.deepcopy(load("floor-uneven", "0.2.0"))
    exit_place = next(p for p in tiny["places"] if p["name"] == "exit")
    exit_place["points"][0][2] = 0.0005
    exit_place["points"][1][2] = 0.0005
    exit_place["reference"][2] = 0.0005
    assert BoundaryError("finish-line-unsupported", "exit") in validate.boundary_errors(tiny)


def test_straight_hallway_rejects_finish_line_on_0_5_0_and_extended_floor_on_floor_edge():
    old_spec = copy.deepcopy(load("hallway-open", "0.9.0"))
    old_spec["specification"]["document_revision"] = "0.5.0"
    old_spec["specification"]["world_contract_revision"] = "0.5.0"
    assert any(
        "floor: must span x = ±length/2" in e for e in validate.straight_hallway_errors(old_spec)
    )
    assert BoundaryError("finish-line-revision", "exit") in validate.boundary_errors(old_spec)

    extended_floor_edge = copy.deepcopy(load("hallway-open", "0.9.0"))
    edge(extended_floor_edge, "exit")["kind"] = "floor-edge"
    assert any(
        "floor: must span x = ±length/2" in e
        for e in validate.straight_hallway_errors(extended_floor_edge)
    )


def test_new_0_4_readmes_descriptions_and_tag_halos():
    halo_css = (
        ".tag-in,.tag-out{paint-order:stroke;stroke:var(--bg);stroke-width:4;stroke-linejoin:round}"
    )
    for world_id, _, new_ver, _, _ in WALKING_WORLD_PAIRS:
        if (world_id, new_ver) == ("hallway-open", "0.9.0"):
            continue
        d = ROOT / "worlds" / world_id / new_ver
        readme = (d / "README.md").read_text()
        assert "geometry remains unchanged from 0.1.0." not in readme, d
        assert "extends supporting surfaces 1.0 m beyond traversal finish lines" in readme, d
        for svg_path in sorted(d.glob("*.svg")):
            assert halo_css in svg_path.read_text(), svg_path
        if world_id == "hallway-open":
            desc = load(world_id, new_ver)["description"]
            assert "Floor, side walls, open ends and named places are unchanged" not in desc, d

    assert halo_css not in (ROOT / "worlds/ramp-ada/0.1.0/ascent-light.svg").read_text()
    assert "z = 0.4168 m" in (ROOT / "worlds/ramp-industrial/0.2.0/notes.md").read_text()


@pytest.mark.parametrize(
    ("extra_fields",),
    [
        ({"pitch_deg": 1.0},),
        ({"roll_deg": -0.5},),
        ({"yaw_deg": 2.0},),
        ({"pitch_deg": float("nan")},),
        ({"pitch_deg": float("inf")},),
        ({"pitch_deg": "5"},),
        ({"pitch_deg": False},),
        ({"pitch_deg": True},),
        ({"type": "steps"},),
        ({"axis": "x"},),
        ({"axis": "x", "pitch_deg": 0},),
        ({"rotation": [0.0, 0.0, 0.1]},),
        ({"quaternion": [0.0, 0.0, 0.0, 1.0]},),
        ({"matrix": [1, 0, 0, 0]},),
        ({"transform": {"yaw": 0}},),
        ({"axis": None},),
    ],
)
def test_finish_line_rejects_rotated_or_transformed_floor_and_step(extra_fields):
    bad_floor = copy.deepcopy(load("floor-uneven", "0.2.0"))
    geometry(bad_floor, "floor").update(extra_fields)
    assert BoundaryError("finish-line-unsupported", "exit") in validate.boundary_errors(bad_floor)

    bad_step = copy.deepcopy(load("stairs-straight", "0.2.0"))
    geometry(bad_step, "landing-top").update(extra_fields)
    assert BoundaryError("finish-line-unsupported", "end-top") in validate.boundary_errors(bad_step)


def test_elevated_finish_line_rejects_floating_and_zero_height_steps():
    floating = copy.deepcopy(load("stairs-straight", "0.2.0"))
    landing = geometry(floating, "landing-top")
    landing["centre"][2] = 0.50
    landing["size"][2] = 0.36  # top stays 0.68 m, bottom floats at 0.32 m
    assert BoundaryError("finish-line-unsupported", "end-top") in validate.boundary_errors(floating)

    zero_height = copy.deepcopy(load("stairs-straight", "0.2.0"))
    landing = geometry(zero_height, "landing-top")
    landing["centre"][2] = 0.0
    landing["size"][2] = 0.0
    end_top = next(p for p in zero_height["places"] if p["name"] == "end-top")
    end_top["points"][0][2] = 0.0005
    end_top["points"][1][2] = 0.0005
    end_top["reference"][2] = 0.0005
    assert BoundaryError("finish-line-unsupported", "end-top") in validate.boundary_errors(
        zero_height
    )

    neg_thickness = copy.deepcopy(load("stairs-straight", "0.2.0"))
    landing = geometry(neg_thickness, "landing-top")
    landing["size"][2] = -0.2
    landing["centre"][2] = -0.1
    assert BoundaryError("finish-line-unsupported", "end-top") in validate.boundary_errors(
        neg_thickness
    )

    nan_floor = copy.deepcopy(load("floor-uneven", "0.2.0"))
    geometry(nan_floor, "floor")["centre"][2] = float("nan")
    assert BoundaryError("finish-line-unsupported", "exit") in validate.boundary_errors(nan_floor)


def test_elevated_finish_line_checks_per_point_tolerance_and_invalid_z():
    # Each point is within 1 mm of points[0], and landing top is within 1 mm of points[0],
    # yet points[1] is 1.4 mm above landing top.
    spread = copy.deepcopy(load("stairs-straight", "0.2.0"))
    landing = geometry(spread, "landing-top")
    landing["size"][2] = 0.6794
    landing["centre"][2] = 0.6794 / 2
    end_top = next(p for p in spread["places"] if p["name"] == "end-top")
    end_top["points"][0][2] = 0.6800
    end_top["points"][1][2] = 0.6808
    end_top["reference"][2] = 0.6804
    assert BoundaryError("finish-line-unsupported", "end-top") in validate.boundary_errors(spread)

    # All points within 1 mm of each other AND of landing top still pass.
    tight = copy.deepcopy(load("stairs-straight", "0.2.0"))
    landing = geometry(tight, "landing-top")
    landing["size"][2] = 0.6802
    landing["centre"][2] = 0.6802 / 2
    end_top = next(p for p in tight["places"] if p["name"] == "end-top")
    end_top["points"][0][2] = 0.6800
    end_top["points"][1][2] = 0.6808
    end_top["reference"][2] = 0.6804
    assert validate.boundary_errors(tight) == []

    for bad_z in (-0.1, float("nan"), float("inf"), False, True, "0.68", None, 10**400):
        bad = copy.deepcopy(load("stairs-straight", "0.2.0"))
        end_top = next(p for p in bad["places"] if p["name"] == "end-top")
        end_top["reference"][2] = bad_z
        assert BoundaryError("finish-line-unsupported", "end-top") in validate.boundary_errors(bad)

    all_nan = copy.deepcopy(load("stairs-straight", "0.2.0"))
    end_top = next(p for p in all_nan["places"] if p["name"] == "end-top")
    end_top["points"][0][2] = float("nan")
    end_top["points"][1][2] = float("nan")
    end_top["reference"][2] = float("nan")
    assert BoundaryError("finish-line-unsupported", "end-top") in validate.boundary_errors(all_nan)

    false_on_0_1 = copy.deepcopy(load("hallway-open", "0.9.0"))
    exit_place = next(p for p in false_on_0_1["places"] if p["name"] == "exit")
    exit_place["reference"][2] = False
    assert BoundaryError("finish-line-unsupported", "exit") in validate.boundary_errors(
        false_on_0_1
    )

    neg_with_step = copy.deepcopy(load("stairs-straight", "0.2.0"))
    landing = geometry(neg_with_step, "landing-top")
    landing["centre"][2] = -0.025
    landing["size"][2] = 0.05
    end_top = next(p for p in neg_with_step["places"] if p["name"] == "end-top")
    end_top["points"][0][2] = -0.05
    end_top["points"][1][2] = -0.05
    end_top["reference"][2] = -0.05
    assert BoundaryError("finish-line-unsupported", "end-top") in validate.boundary_errors(
        neg_with_step
    )

    neg_on_0_1 = copy.deepcopy(load("hallway-open", "0.9.0"))
    exit_place = next(p for p in neg_on_0_1["places"] if p["name"] == "exit")
    exit_place["reference"][2] = -0.1
    assert BoundaryError("finish-line-unsupported", "exit") in validate.boundary_errors(neg_on_0_1)

    elevated_on_0_1 = copy.deepcopy(load("hallway-open", "0.9.0"))
    exit_place = next(p for p in elevated_on_0_1["places"] if p["name"] == "exit")
    exit_place["points"][0][2] = 0.2
    exit_place["points"][1][2] = 0.2
    exit_place["reference"][2] = 0.2
    assert BoundaryError("finish-line-unsupported", "exit") in validate.boundary_errors(
        elevated_on_0_1
    )

    bad_ref_none = copy.deepcopy(load("hallway-open", "0.9.0"))
    exit_place = next(p for p in bad_ref_none["places"] if p["name"] == "exit")
    exit_place["reference"] = None
    assert BoundaryError("finish-line-unsupported", "exit") in validate.boundary_errors(
        bad_ref_none
    )

    omitted_ref = copy.deepcopy(load("stairs-straight", "0.2.0"))
    end_top = next(p for p in omitted_ref["places"] if p["name"] == "end-top")
    del end_top["reference"]
    assert validate.boundary_errors(omitted_ref) == []

    points_2d = copy.deepcopy(load("stairs-straight", "0.2.0"))
    end_top = next(p for p in points_2d["places"] if p["name"] == "end-top")
    end_top["points"] = [pt[:2] for pt in end_top["points"]]
    del end_top["reference"]
    assert BoundaryError("finish-line-unsupported", "end-top") in validate.boundary_errors(
        points_2d
    )


def test_finish_line_accepts_explicit_zero_angles():
    level = copy.deepcopy(load("stairs-straight", "0.2.0"))
    geometry(level, "floor").update({"pitch_deg": 0.0, "roll_deg": 0, "yaw_deg": 0.0})
    geometry(level, "landing-top").update({"pitch_deg": 0.0, "roll_deg": 0, "yaw_deg": 0.0})
    assert validate.boundary_errors(level) == []
