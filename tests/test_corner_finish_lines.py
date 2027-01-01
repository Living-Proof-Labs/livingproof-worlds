# SPDX-License-Identifier: Apache-2.0
"""Supported corner finish lines in both traversal directions (livingproof-worlds#141)."""

import copy
import hashlib
import json
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import validate
from validate import BoundaryError

OLD = ROOT / "worlds/hallway-corner/0.3.0/world.json"
NEW = ROOT / "worlds/hallway-corner/0.4.0/world.json"


def load(path):
    return json.loads(path.read_text())


def supported(world, point):
    return any(
        all(abs(point[k] - g["centre"][k]) <= g["size"][k] / 2 + 1e-9 for k in (0, 1))
        and abs(g["centre"][2] + g["size"][2] / 2) <= 1e-9
        for g in world["geometry"]
        if g["role"] == "floor"
    )


def geometry(world, name):
    return next(g for g in world["geometry"] if g["name"] == name)


def edge(world, name):
    return next(e for e in world["boundaries"]["edges"] if e["name"] == name)


def test_new_corner_validates_and_preserves_the_released_corner():
    new, old = load(NEW), load(OLD)
    assert validate.validate(new, NEW) == []
    assert validate.validate(old, OLD) == []
    assert (
        hashlib.sha256(OLD.read_bytes()).hexdigest()
        == "9f9157a5365d434456f6fc81cfe30f7fe578e29a9e94954a240ba51bfdc5812b"
    )
    for key in (
        "format",
        "id",
        "frame",
        "units",
        "dimensions",
        "places",
        "traversals",
        "tolerances",
    ):
        assert new[key] == old[key], key
    assert new["boundaries"]["vertices"] == old["boundaries"]["vertices"]
    assert [g for g in new["geometry"] if g["role"] == "wall"] == [
        g for g in old["geometry"] if g["role"] == "wall"
    ]
    assert new["specification"]["world_contract_revision"] == "0.6.0"


@pytest.mark.parametrize("direction", ["forward", "reverse"])
def test_floor_continues_one_metre_beyond_each_finish(direction):
    new, old = load(NEW), load(OLD)
    t = next(t for t in old["traversals"] if t["name"] == direction)
    new_t = next(t for t in new["traversals"] if t["name"] == direction)
    assert new_t == t
    places = {p["name"]: p for p in old["places"]}
    route = places[t["route"]]["points"]
    a, b = route[-2], route[-1]
    length = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
    normal = [(b[k] - a[k]) / length for k in (0, 1)]
    start, end = places[t["finish"]]["points"]
    assert edge(new, t["finish"])["kind"] == "finish-line"
    assert edge(old, t["finish"])["kind"] == "floor-edge"

    for width in (0, 0.25, 0.5, 0.75, 1):
        p = [start[k] + width * (end[k] - start[k]) for k in (0, 1)]
        for distance in (0, 0.01, 0.25, 0.5, 0.75, 0.999, 1.0):
            q = [p[k] + distance * normal[k] for k in (0, 1)]
            assert supported(new, q), (direction, q)
            if distance > 0:
                assert not supported(old, q), (direction, q)
        beyond = [p[k] + 1.001 * normal[k] for k in (0, 1)]
        assert not supported(new, beyond)

    # The inner sides of both floor boxes stay where they were.
    first_old, first_new = geometry(old, "floor-first"), geometry(new, "floor-first")
    second_old, second_new = geometry(old, "floor-second"), geometry(new, "floor-second")
    assert first_new["centre"][0] + first_new["size"][0] / 2 == pytest.approx(
        first_old["centre"][0] + first_old["size"][0] / 2
    )
    assert second_new["centre"][1] - second_new["size"][1] / 2 == pytest.approx(
        second_old["centre"][1] - second_old["size"][1] / 2
    )
    assert validate.route_length(new, start=new_t["start"], route=new_t["route"]) == pytest.approx(
        validate.route_length(old, start=t["start"], route=t["route"])
    )


@pytest.mark.parametrize(
    ("floor", "finish", "axis", "sign"),
    [("floor-first", "end-west", 0, -1), ("floor-second", "end-north", 1, 1)],
)
def test_finish_line_without_one_metre_of_support_is_refused(floor, finish, axis, sign):
    w = load(NEW)
    f = geometry(w, floor)
    f["size"][axis] -= 0.001
    f["centre"][axis] += sign * -0.0005
    assert BoundaryError("finish-line-unsupported", finish) in validate.boundary_errors(w)
    assert validate.validate(w)

    mislabeled = load(NEW)
    edge(mislabeled, finish)["kind"] = "floor-edge"
    assert BoundaryError("floor-edge-off-floor", finish) in validate.boundary_errors(mislabeled)


def test_finish_line_requires_the_new_contract_and_a_finish_endpoint():
    w = load(NEW)
    w["specification"]["document_revision"] = "0.5.0"
    w["specification"]["world_contract_revision"] = "0.5.0"
    assert validate.schema_errors(w)
    assert BoundaryError("finish-line-revision", "end-north") in validate.boundary_errors(w)

    one_way = load(NEW)
    one_way["traversals"] = [t for t in one_way["traversals"] if t["name"] == "forward"]
    assert BoundaryError("finish-line-not-finish", "end-west") in validate.boundary_errors(one_way)

    moved = load(NEW)
    next(p for p in moved["places"] if p["name"] == "end-north")["points"][0][1] = 2.8
    assert BoundaryError("finish-line-off-segment", "end-north") in validate.boundary_errors(moved)


@pytest.mark.parametrize("fmt", ["livingproof-world/0.1", "livingproof-world/0.2"])
def test_straight_layout_accepts_a_supported_exit_only(fmt):
    w = copy.deepcopy(load(ROOT / "worlds/hallway-open/0.2.0/world.json"))
    w["format"] = fmt
    w["specification"]["document_revision"] = "0.6.0"
    w["specification"]["world_contract_revision"] = "0.6.0"
    f = geometry(w, "floor")
    f["size"][0] += 1.0
    f["centre"][0] += 0.5
    edge(w, "exit")["kind"] = "finish-line"
    assert validate.boundary_errors(w) == []

    schema = load(ROOT / "schema/world.schema.json")
    boundary_schema = {"$defs": schema["$defs"], **schema["properties"]["boundaries"]}
    assert Draft202012Validator(boundary_schema).is_valid(w["boundaries"])
    assert all(Draft202012Validator(c).is_valid(w) for c in schema["allOf"][:2])

    old_contract = copy.deepcopy(w)
    old_contract["specification"]["world_contract_revision"] = "0.5.0"
    assert not all(Draft202012Validator(c).is_valid(old_contract) for c in schema["allOf"][:2])

    f["size"][0] += 1.0
    f["centre"][0] -= 0.5
    edge(w, "entrance")["kind"] = "finish-line"
    assert BoundaryError("finish-line-not-finish", "entrance") in validate.boundary_errors(w)
