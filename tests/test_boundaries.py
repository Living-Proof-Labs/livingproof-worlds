# SPDX-License-Identifier: Apache-2.0
"""Trial boundaries (livingproof-verifier#73): every world declares the region a trial is locked to.

Errors are asserted by JSON Schema keyword and path, or by the validator's rule code and subject,
never by message text.
"""

import json
import shutil
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import validate
from validate import BoundaryError

OPEN = ROOT / "worlds" / "hallway-open" / "0.2.0" / "world.json"
CORNER = ROOT / "worlds" / "hallway-corner" / "0.3.0" / "world.json"
LEGACY_OPEN = ROOT / "worlds" / "hallway-open" / "0.1.0" / "world.json"
SCHEMAS = {
    "livingproof-world/0.1": "world.schema.json",
    "livingproof-world/0.2": "world.schema.json",
    "livingproof-world/0.3": "world-0.3.schema.json",
}


def load(path):
    return json.loads(path.read_text())


def schema_errors(world, name=None):
    schema = json.loads((ROOT / "schema" / (name or SCHEMAS[world["format"]])).read_text())
    return list(Draft202012Validator(schema).iter_errors(world))


@pytest.fixture
def open_world():
    return load(OPEN)


@pytest.fixture
def corner_world():
    return load(CORNER)


@pytest.mark.parametrize(
    "path, schema",
    [
        (OPEN, "world.schema.json"),
        (CORNER, "world-0.3.schema.json"),
        (CORNER, "world-0.3-draft.schema.json"),
    ],
)
def test_a_world_without_boundaries_is_refused_by_the_schema(path, schema):
    world = load(path)
    del world["boundaries"]
    if "draft" in schema:
        spec = world["specification"]
        del spec["tag"], spec["commit"]
        spec["status"] = "unreleased"
    errors = schema_errors(world, schema)
    assert [(e.validator, list(e.absolute_path)) for e in errors] == [("required", [])]
    assert "boundaries" in errors[0].validator_value
    assert "boundaries" not in errors[0].instance


@pytest.mark.parametrize("path", [OPEN, CORNER])
def test_a_world_without_boundaries_is_refused_by_the_validator(path):
    world = load(path)
    del world["boundaries"]
    assert validate.released_without_boundaries(world, None) is False
    assert validate.validate(world) != []


def test_only_the_released_bytes_skip_boundaries(tmp_path):
    copy_dir = tmp_path / "hallway-open" / "0.1.0"
    shutil.copytree(LEGACY_OPEN.parent, copy_dir)
    copied = copy_dir / "world.json"
    world = load(copied)
    assert validate.released_without_boundaries(world, copied) is True
    copied.write_text(json.dumps(world, indent=2) + "\n")
    assert validate.released_without_boundaries(world, copied) is False
    assert validate.validate(world, copied) != []


def test_a_new_version_of_a_released_world_must_declare_boundaries():
    world = load(LEGACY_OPEN)
    world["content_version"] = "0.1.1"
    assert validate.released_without_boundaries(world, None) is False
    errors = schema_errors(world)
    assert [(e.validator, list(e.absolute_path)) for e in errors] == [("required", [])]


@pytest.mark.parametrize(
    "change, keyword, path",
    [
        (lambda b: b["edges"][0].update(kind="door"), "enum", ["boundaries", "edges", 0, "kind"]),
        (
            lambda b: b["edges"][0].update(height=1.0),
            "additionalProperties",
            ["boundaries", "edges", 0],
        ),
        (lambda b: b["edges"][0].pop("kind"), "required", ["boundaries", "edges", 0]),
        (
            lambda b: b["edges"][0].update(name="Exit"),
            "pattern",
            ["boundaries", "edges", 0, "name"],
        ),
        (lambda b: b["vertices"][0].append(0.0), "maxItems", ["boundaries", "vertices", 0]),
        (
            lambda b: b["vertices"][0].__setitem__(0, "west"),
            "type",
            ["boundaries", "vertices", 0, 0],
        ),
        (lambda b: b.update(vertices=b["vertices"][:2]), "minItems", ["boundaries", "vertices"]),
        (lambda b: b.update(ceiling=2.5), "additionalProperties", ["boundaries"]),
        (lambda b: b.pop("edges"), "required", ["boundaries"]),
    ],
)
def test_a_malformed_boundary_is_refused_by_the_schema(open_world, change, keyword, path):
    change(open_world["boundaries"])
    errors = schema_errors(open_world)
    assert (keyword, path) in [(e.validator, list(e.absolute_path)) for e in errors]


def _edge(world, name):
    return next(e for e in world["boundaries"]["edges"] if e["name"] == name)


def _place(world, name):
    return next(p for p in world["places"] if p["name"] == name)


@pytest.mark.parametrize(
    "change, expected",
    [
        (lambda w: w["boundaries"]["vertices"].reverse(), ("not-counterclockwise", "vertices")),
        (lambda w: w["boundaries"]["edges"].pop(), ("edge-count", "edges")),
        (lambda w: _edge(w, "wall-left").update(name="wall-right"), ("duplicate-name", "edges")),
        (
            lambda w: w["boundaries"].update(
                vertices=[[-3.0, -0.75], [3.0, 0.75], [3.0, -0.75], [-3.0, 0.75]]
            ),
            ("self-intersecting", "wall-right/wall-left"),
        ),
        (
            lambda w: w["boundaries"]["vertices"].__setitem__(1, [-3.0, -0.75]),
            ("zero-length-edge", "vertices"),
        ),
        (lambda w: _edge(w, "exit").update(kind="wall"), ("wall-edge-off-wall", "exit")),
        (
            lambda w: _edge(w, "wall-left").update(kind="floor-edge"),
            ("floor-edge-off-floor", "wall-left"),
        ),
        (lambda w: _edge(w, "exit").update(name="far-end"), ("missing-endpoint-edge", "exit")),
        (
            lambda w: _place(w, "exit").update(points=[[3.0, -0.5, 0.0], [3.0, 0.5, 0.0]]),
            ("floor-edge-off-segment", "exit"),
        ),
        (
            lambda w: w["boundaries"].update(
                vertices=[[-2.4, -0.75], [3.0, -0.75], [3.0, 0.75], [-2.4, 0.75]]
            ),
            ("spawn-outside", "spawn-entrance"),
        ),
        (
            lambda w: w["boundaries"].update(
                vertices=[[-2.4, -0.75], [3.0, -0.75], [3.0, 0.75], [-2.4, 0.75]]
            ),
            ("route-outside", "passage-centreline"),
        ),
    ],
)
def test_a_boundary_inconsistent_with_the_world_is_refused(open_world, change, expected):
    change(open_world)
    assert BoundaryError(*expected) in validate.boundary_errors(open_world)
    assert validate.validate(open_world) != []


@pytest.mark.parametrize("endpoint", ["end-west", "end-north"])
def test_every_traversal_endpoint_has_its_own_floor_edge(corner_world, endpoint):
    _edge(corner_world, endpoint).update(name="opening")
    assert BoundaryError("missing-endpoint-edge", endpoint) in validate.boundary_errors(
        corner_world
    )


def test_a_wall_edge_across_open_floor_is_refused(corner_world):
    # Cutting the corner: an edge whose ends touch walls but whose middle crosses the floor.
    boundary = corner_world["boundaries"]
    boundary["vertices"] = [[-3.0, -0.75], [0.75, -0.75], [0.75, 3.0], [-0.75, 3.0], [-3.0, 0.75]]
    boundary["edges"] = [e for e in boundary["edges"] if e["name"] != "wall-inner-first"]
    assert BoundaryError("wall-edge-off-wall", "wall-inner-second") in validate.boundary_errors(
        corner_world
    )


def test_every_shipped_world_validates_and_only_released_ones_lack_boundaries():
    without = set()
    for path in validate.world_files():
        world = load(path)
        assert validate.validate(world, path) == [], path
        if "boundaries" in world:
            assert validate.boundary_errors(world) == [], path
        else:
            without.add((world["id"], world["content_version"]))
    assert without == set(validate.RELEASED_WITHOUT_BOUNDARIES)


@pytest.mark.parametrize("path", [OPEN, CORNER])
def test_boundaries_add_nothing_else_to_the_released_content(path):
    released = {OPEN: LEGACY_OPEN, CORNER: CORNER.parents[1] / "0.2.0" / "world.json"}[path]
    new, old = load(path), load(released)
    for world in (new, old):
        for key in ("content_version", "description", "boundaries"):
            world.pop(key, None)
    assert new == old
