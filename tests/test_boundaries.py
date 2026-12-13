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
        for key in ("content_version", "description", "boundaries", "specification"):
            world.pop(key, None)
    assert new == old


@pytest.mark.parametrize(
    "path, schema",
    [
        (OPEN, "world.schema.json"),
        (CORNER, "world-0.3.schema.json"),
        (CORNER, "world-0.3-draft.schema.json"),
    ],
)
@pytest.mark.parametrize("old_contract", ["0.2.0", "0.4.0"])
def test_a_world_with_boundaries_must_pin_world_contract_0_5_0(path, schema, old_contract):
    world = load(path)
    if "draft" in schema:
        spec = world["specification"]
        del spec["tag"], spec["commit"]
        spec["status"] = "unreleased"
    assert schema_errors(world, schema) == []
    world["specification"]["world_contract_revision"] = old_contract
    errors = schema_errors(world, schema)
    assert ("const", ["specification", "world_contract_revision"]) in [
        (e.validator, list(e.absolute_path)) for e in errors
    ]


def _wall_errors(world):
    return [e.subject for e in validate.boundary_errors(world) if e.rule == "wall-edge-off-wall"]


@pytest.mark.parametrize(
    ("opening", "refused"),
    [
        ((-1.95, -1.64), True),  # 0.31 m, between the nine points the old check sampled
        ((-0.3, 0.01), True),
        ((-2.8, -2.49), True),  # next to the start of the edge
        ((0.4, 0.71), True),  # next to the end
        ((-1.0, -0.979), True),  # just over twice the tolerance
        ((-1.0, -1.0), False),  # boxes that touch
        ((-1.0, -0.981), False),  # less than twice the tolerance
        ((-1.0, -1.2), False),  # boxes that overlap
    ],
)
def test_a_wall_edge_with_an_opening_in_its_wall_is_refused_wherever_it_is(
    corner_world, opening, refused
):
    # wall-outer-first lies along y = -0.75 from x = -3 to 0.75, on a box spanning x -3 to 0.9.
    start, end = opening
    box = next(g for g in corner_world["geometry"] if g["name"] == "wall-outer-first")
    left = {**box, "name": "wall-outer-first-a", "centre": [(-3 + start) / 2, *box["centre"][1:]]}
    left["size"] = [start + 3, *box["size"][1:]]
    right = {**box, "name": "wall-outer-first-b", "centre": [(end + 0.9) / 2, *box["centre"][1:]]}
    right["size"] = [0.9 - end, *box["size"][1:]]
    corner_world["geometry"] = [g for g in corner_world["geometry"] if g is not box] + [left, right]
    assert _wall_errors(corner_world) == (["wall-outer-first"] if refused else [])


def test_a_wall_box_that_stops_short_of_the_end_of_its_edge_is_refused(open_world):
    box = next(g for g in open_world["geometry"] if g["role"] == "wall" and g["centre"][1] < 0)
    box["size"][0] -= 0.4
    box["centre"][0] -= 0.2  # flush with the entrance end, 0.4 m short of the exit end
    assert _wall_errors(open_world) == ["wall-right"]


@pytest.mark.parametrize(
    ("start", "end", "refused"),
    [
        ((2.982, -0.9), (3, -0.882), True),  # the middle is within tolerance of both sides
        ((2.98, -0.9), (3, -0.88), True),
        ((2.5, -0.9), (3, -0.4), True),
        ((3.011, -0.75), (3, 0.75), True),  # one end just past the tolerance
        ((3, -0.9), (3, 0.75), False),  # along one side, out to the corner
        ((3.009, -0.75), (2.991, 0.75), False),  # both ends within tolerance of x = 3
    ],
)
def test_a_floor_edge_that_cuts_a_corner_of_its_floor_box_is_refused(
    open_world, start, end, refused
):
    # The floor box spans x -3..3, y -0.9..0.9; the exit is moved to run from one side toward
    # the next, near the corner at (3, -0.9).
    open_world["boundaries"]["vertices"][1] = list(start)
    open_world["boundaries"]["vertices"][2] = list(end)
    errors = [
        e.subject for e in validate.boundary_errors(open_world) if e.rule == "floor-edge-off-floor"
    ]
    assert errors == (["exit"] if refused else [])


def test_a_floor_edge_spanning_two_abutting_floor_boxes_is_refused(open_world):
    # Two boxes meeting along y = 0: the exit (x = 3, y -0.75..0.75) lies along both of them,
    # but along no single one, and the contract asks for one floor box.
    floor = next(g for g in open_world["geometry"] if g["role"] == "floor")
    low = {**floor, "name": "floor-low", "centre": [0.0, -0.45, floor["centre"][2]]}
    low["size"] = [6.0, 0.9, floor["size"][2]]
    high = {**floor, "name": "floor-high", "centre": [0.0, 0.45, floor["centre"][2]]}
    high["size"] = [6.0, 0.9, floor["size"][2]]
    open_world["geometry"] = [g for g in open_world["geometry"] if g is not floor] + [low, high]
    errors = [e for e in validate.boundary_errors(open_world) if e.rule == "floor-edge-off-floor"]
    assert BoundaryError("floor-edge-off-floor", "exit") in errors


@pytest.mark.parametrize("schema", ["world-0.3.schema.json", "world-0.3-draft.schema.json"])
@pytest.mark.parametrize(
    ("document", "contract", "refused"),
    [
        ("0.4.0", "0.5.0", True),
        ("0.5.0", "0.4.0", True),
        ("0.5.0", "0.5.0", False),
    ],
)
def test_the_document_and_contract_revisions_of_a_format_0_3_world_move_together(
    corner_world, schema, document, contract, refused
):
    spec = corner_world["specification"]
    if "draft" in schema:
        del spec["tag"], spec["commit"]
        spec["status"] = "unreleased"
    spec["document_revision"], spec["world_contract_revision"] = document, contract
    found = [(e.validator, list(e.absolute_path)) for e in schema_errors(corner_world, schema)]
    assert (("anyOf", ["specification"]) in found) is refused


def test_the_released_corner_0_2_0_with_revisions_0_4_0_still_validates():
    path = CORNER.parents[1] / "0.2.0" / "world.json"
    released = load(path)
    assert released["specification"]["document_revision"] == "0.4.0"
    assert validate.validate(released, path) == []
