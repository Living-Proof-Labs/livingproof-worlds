# SPDX-License-Identifier: Apache-2.0
"""Validate every world description against the schema and its own geometry.

Unknown fields, geometry types and place types are reported as UNSUPPORTED
errors; they are never ignored.

Every world must meet the layout rules of robot-capability-specs world contract
0.3.0 ("Any layout"): axis-aligned box floors and walls that do not overlap,
``entrance`` and ``exit`` segments across the clear width, a route polyline from
the entrance to the exit that stays at least half the clear width from every
wall, and ``spawn-entrance`` on the route facing along it. A
``livingproof-world/0.1`` world is also a straight hallway along x, with the
stricter checks that held before 0.2 existed.

Every world also declares ``boundaries`` (specs world contract 0.5.0): the floor region a
trial is locked to. ``boundary_errors`` checks it against the world's geometry and places.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import math
import sys
from pathlib import Path
from typing import NamedTuple

from jsonschema import Draft202012Validator

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from livingproof_worlds import geometry as geo

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((ROOT / "schema" / "world.schema.json").read_text())
RELEASE_SCHEMA = json.loads((ROOT / "schema" / "release.schema.json").read_text())
MANIFEST = "release.json"
EPS = 1e-9
SPAWN_CLEARANCE = 0.25
STRAIGHT = "livingproof-world/0.1"
FORMAT_04 = "livingproof-world/0.4"
# The route polyline each format names. hallway-open 0.1.0 predates route-centreline.
ROUTE = {STRAIGHT: "passage-centreline", "livingproof-world/0.2": "route-centreline"}
REQUIRED_PLACES = {"entrance": "segment", "exit": "segment", "spawn-entrance": "pose"}


# Released before boundaries existed. Released directories are immutable, so these worlds keep
# validating without ``boundaries``: read from disk only with these exact world.json bytes, and
# in memory (the rule tests) by id and content version. Any other world must declare them.
RELEASED_WITHOUT_BOUNDARIES = {
    ("hallway-corner", "0.1.0"): "8393881e8b38a090f51c3a424ca444623a901f642f75186cb4d41ac7482898f5",
    ("hallway-corner", "0.2.0"): "f398f2705e630750f7b7ef3035ba4b5aed076de1f417165e58540e973150678e",
    ("hallway-open", "0.1.0"): "d60bb8aa6a72c8403fb6674cc9d803962c1484bc3e163527988e8c57ccec775c",
}
# A wall edge may leave a gap of this many metres between wall boxes (rounding), no more.
COVERAGE_GAP_M = 1e-6


class BoundaryError(NamedTuple):
    """One boundary problem: ``rule`` is a stable code and ``subject`` names what broke it."""

    rule: str
    subject: str

    def __str__(self) -> str:
        return f"INVALID boundaries: {self.rule} {self.subject}"


def released_without_boundaries(world: dict, path: Path | None) -> bool:
    """True for a released pre-boundary world; from disk, only with its exact released bytes."""
    key = (world.get("id"), world.get("content_version"))
    expected = RELEASED_WITHOUT_BOUNDARIES.get(key)
    if expected is None or "boundaries" in world:
        return False
    return path is None or (path.is_file() and sha256(path) == expected)


def boundary_edges(world: dict) -> list[tuple[str, str, tuple, tuple]]:
    """(name, kind, start, end) for each edge: edge i runs from vertices[i] to vertices[i + 1]."""
    vertices = [tuple(v) for v in world["boundaries"]["vertices"]]
    n = len(vertices)
    return [
        (edge["name"], edge["kind"], vertices[i], vertices[(i + 1) % n])
        for i, edge in enumerate(world["boundaries"]["edges"])
    ]


def _on_polygon(point, vertices) -> bool:
    n = len(vertices)
    p = (point[0], point[1])
    return any(_nearest_on_leg(p, vertices[i], vertices[(i + 1) % n])[0] <= EPS for i in range(n))


def _inside(point, vertices) -> bool:
    """Strictly inside the polygon (even-odd rule); a point on an edge is not inside."""
    if _on_polygon(point, vertices):
        return False
    inside = False
    n = len(vertices)
    for i in range(n):
        (x0, y0), (x1, y1) = vertices[i], vertices[(i + 1) % n]
        if (y0 > point[1]) != (y1 > point[1]):
            x = x0 + (point[1] - y0) * (x1 - x0) / (y1 - y0)
            if point[0] < x:
                inside = not inside
    return inside


def _on_box_border(point, box, tol) -> bool:
    (cx, cy, _), (sx, sy, _) = box["centre"], box["size"]
    dx, dy = abs(point[0] - cx) - sx / 2, abs(point[1] - cy) - sy / 2
    return dx <= tol and dy <= tol and (abs(dx) <= tol or abs(dy) <= tol)


def _endpoint_segments(world: dict) -> set[str]:
    """The endpoint segments a trial starts beside or finishes through."""
    if world["format"] in ("livingproof-world/0.3", FORMAT_04):
        return {t[key] for t in world["traversals"] for key in ("from", "finish")}
    return {"entrance", "exit"}


def _near_interval(a, b, box, tol) -> tuple[float, float] | None:
    """The part [t0, t1] of edge a-b within tol of box, or None.

    The distance along an edge to a box is convex, so the nearest point is found by a ternary
    search and each end of the interval by a bisection. This is the same search the
    robot-capability-specs world checker (tooling/world-layout.mjs) runs, step for step.
    """

    def distance(t):
        return _point_to_box((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t), box)

    lo, hi = 0.0, 1.0
    for _ in range(100):
        m1, m2 = lo + (hi - lo) / 3, hi - (hi - lo) / 3
        if distance(m1) <= distance(m2):
            hi = m2
        else:
            lo = m1
    best = (lo + hi) / 2
    if distance(best) > tol:
        return None

    def edge_end(inside, outside):
        if distance(outside) <= tol:
            return outside
        i, o = inside, outside
        for _ in range(100):
            mid = (i + o) / 2
            if distance(mid) <= tol:
                i = mid
            else:
                o = mid
        return i

    return edge_end(best, 0.0), edge_end(best, 1.0)


def _walls_cover(a, b, walls, tol) -> bool:
    """True when the wall boxes cover edge a-b end to end: no opening wider than 2 * tol."""
    gap = COVERAGE_GAP_M / _dist(a, b)
    spans = sorted(s for s in (_near_interval(a, b, w, tol) for w in walls) if s)
    reached = 0.0
    for t0, t1 in spans:
        if t0 > reached + gap:
            return False
        reached = max(reached, t1)
    return reached >= 1 - gap


def _on_one_side(a, b, box, tol) -> bool:
    """Both ends of a-b on the box border and within tol of the same side line.

    The band around one side is convex, so the whole edge then lies along that side. An edge
    that cuts a corner (one end on each of two sides) is refused however short the cut is.
    """
    if not (_on_box_border(a, box, tol) and _on_box_border(b, box, tol)):
        return False
    return any(
        abs(a[k] - (box["centre"][k] + s * box["size"][k] / 2)) <= tol
        and abs(b[k] - (box["centre"][k] + s * box["size"][k] / 2)) <= tol
        for k in (0, 1)
        for s in (1, -1)
    )


def _polygon_errors(names: list[str], vertices: list[tuple]) -> list[BoundaryError]:
    if len(names) != len(vertices):
        return [BoundaryError("edge-count", "edges")]
    if len(names) != len(set(names)):
        return [BoundaryError("duplicate-name", "edges")]
    n = len(vertices)
    if any(_dist(vertices[i], vertices[(i + 1) % n]) <= EPS for i in range(n)):
        return [BoundaryError("zero-length-edge", "vertices")]
    for i, j in itertools.combinations(range(n), 2):
        if (j - i) % n in (1, n - 1):
            continue
        a, b = vertices[i], vertices[(i + 1) % n]
        c, d = vertices[j], vertices[(j + 1) % n]
        touching = min(_nearest_on_leg(a, c, d)[0], _nearest_on_leg(c, a, b)[0]) <= EPS
        if _legs_cross(a, b, c, d) or touching:
            return [BoundaryError("self-intersecting", f"{names[i]}/{names[j]}")]
    area = sum(
        vertices[i][0] * vertices[(i + 1) % n][1] - vertices[(i + 1) % n][0] * vertices[i][1]
        for i in range(n)
    )
    if area <= EPS:
        return [BoundaryError("not-counterclockwise", "vertices")]
    return []


def _is_finite_number(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _is_level_box(box: dict) -> bool:
    """Whether a geometry item is an unrotated axis-aligned box (specs v5.8.1)."""
    if box.get("type", "box") != "box":
        return False
    for key in ("pitch_deg", "roll_deg", "yaw_deg"):
        if key in box and (not _is_finite_number(box[key]) or abs(box[key]) > EPS):
            return False
    return all(key not in box for key in ("axis", "rotation", "quaternion", "matrix", "transform"))


def _swept_on_box(start: tuple, end: tuple, box: dict) -> bool:
    """Whether one level axis-aligned box covers edge start->end swept 1.0 m outward."""
    if not _is_level_box(box):
        return False
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = math.sqrt(dx * dx + dy * dy)
    nx, ny = dy / length, -dx / length
    corners = [q for point in (start, end) for q in (point, (point[0] + nx, point[1] + ny))]
    return all(
        abs(q[k] - box["centre"][k]) <= box["size"][k] / 2 + EPS for q in corners for k in (0, 1)
    )


def _supports_finish_line(start: tuple, end: tuple, floor: dict) -> bool:
    """Whether one level floor box supports the whole edge swept 1.0 m outward (0.6.0)."""
    if not _is_level_box(floor):
        return False
    if not (abs(floor["centre"][2] + floor["size"][2] / 2) <= EPS):
        return False
    return _swept_on_box(start, end, floor)


def _supports_elevated_finish_line(start: tuple, end: tuple, seg_points: list, world: dict) -> bool:
    """Whether one level step box standing on z = 0 supports the 1.0 m outward sweep."""
    if not seg_points:
        return False
    zs = [pt[2] if isinstance(pt, (list, tuple)) and len(pt) > 2 else None for pt in seg_points]
    if any(not _is_finite_number(z) or z < -EPS for z in zs):
        return False
    if max(zs) - min(zs) > SURFACE_TOL_M:
        return False
    return any(
        g["role"] == "step"
        and _is_level_box(g)
        and g["size"][2] > 0
        and abs(geo.bottom(g)) <= EPS
        and all(abs(geo.top(g) - z) <= SURFACE_TOL_M for z in zs)
        and _swept_on_box(start, end, g)
        for g in world["geometry"]
    )


def boundary_errors(world: dict) -> list[BoundaryError]:
    """Check ``boundaries`` against the world's own geometry and places.

    The edges close a simple counterclockwise polygon on the floor. A ``wall`` edge lies on
    the footprint of the world's wall boxes along its whole length, end to end: an opening wider
    than twice the distance tolerance anywhere along it is refused. A ``floor-edge`` lies along
    one side of one floor box (both ends within the tolerance of the same side, so an edge that
    cuts a corner, or spans two abutting boxes, is refused) and, when it shares its name with a segment place, matches
    that segment's two points. Every endpoint segment has a floor-edge or a supported finish-line of its own name,
    every spawn pose is strictly inside, and every route vertex is inside or on the boundary.
    """
    boundary = world["boundaries"]
    vertices = [tuple(v) for v in boundary["vertices"]]
    errors = _polygon_errors([e["name"] for e in boundary["edges"]], vertices)
    if errors:
        return errors
    tol = world["tolerances"]["distance_m"]
    walls = [g for g in world["geometry"] if g["role"] == "wall"]
    floors = [g for g in world["geometry"] if g["role"] == "floor"]
    places = {p["name"]: p for p in world["places"]}
    floor_edges = set()
    finishes = (
        {t["finish"] for t in world["traversals"]}
        if isinstance(world.get("traversals"), list)
        else {"exit"}
    )
    for name, kind, start, end in boundary_edges(world):
        if kind == "wall":
            if not _walls_cover(start, end, walls, tol):
                errors.append(BoundaryError("wall-edge-off-wall", name))
            continue
        floor_edges.add(name)
        finish = kind == "finish-line"
        segment = places.get(name)
        if finish:
            if world.get("specification", {}).get("world_contract_revision") != "0.6.0":
                errors.append(BoundaryError("finish-line-revision", name))
            if name not in finishes:
                errors.append(BoundaryError("finish-line-not-finish", name))
            seg_points = (
                [*segment["points"], segment["reference"]]
                if segment is not None
                and segment.get("type") == "segment"
                and isinstance(segment.get("points"), list)
                and "reference" in segment
                else (
                    list(segment["points"])
                    if segment is not None
                    and segment.get("type") == "segment"
                    and isinstance(segment.get("points"), list)
                    else None
                )
            )
            elevated = seg_points is not None and any(
                not isinstance(pt, (list, tuple))
                or len(pt) <= 2
                or not _is_finite_number(pt[2])
                or abs(pt[2]) > EPS
                for pt in seg_points
            )
            if not any(_supports_finish_line(start, end, f) for f in floors) or (
                elevated and not _supports_elevated_finish_line(start, end, seg_points, world)
            ):
                errors.append(BoundaryError("finish-line-unsupported", name))
        elif not any(_on_one_side(start, end, f, tol) for f in floors):
            errors.append(BoundaryError("floor-edge-off-floor", name))
        if segment is not None and segment["type"] == "segment":
            ends = sorted(tuple(pt[:2]) for pt in segment["points"])
            if any(_dist(p, q) > tol for p, q in zip(ends, sorted([start, end]))):
                errors.append(
                    BoundaryError(
                        "finish-line-off-segment" if finish else "floor-edge-off-segment", name
                    )
                )
    for name in sorted(_endpoint_segments(world) - floor_edges):
        errors.append(BoundaryError("missing-endpoint-edge", name))
    for p in world["places"]:
        if p["type"] == "pose" and not _inside(p["position"], vertices):
            errors.append(BoundaryError("spawn-outside", p["name"]))
        if p["type"] == "polyline" and not all(
            _inside(pt, vertices) or _on_polygon(pt, vertices) for pt in p["points"]
        ):
            errors.append(BoundaryError("route-outside", p["name"]))
    return errors


GEOMETRY_ROLES_04 = ("floor", "wall", *geo.NEW_ROLES)


def _geometry_item_errors(error) -> list[str]:
    """Readable messages for a livingproof-world/0.4 geometry item that matches no shape."""
    item = error.instance
    where = _label(error)
    if not isinstance(item, dict):
        return [f"INVALID {where}: {error.message}"]
    role, kind = item.get("role"), item.get("type")
    if role not in GEOMETRY_ROLES_04:
        return [f"UNSUPPORTED role {role!r} at {where}"]
    if kind not in ("box", "steps") or (kind == "steps" and role != "ramp"):
        return [f"UNSUPPORTED type {kind!r} for role {role!r} at {where}"]
    if role == "ramp" and kind == "box":
        branch = error.schema["oneOf"][2]
    elif role == "ramp":
        branch = error.schema["oneOf"][3]
    elif role in ("floor", "wall"):
        branch = error.schema["oneOf"][0]
    else:
        branch = error.schema["oneOf"][1]
    out = []
    extra = sorted(set(item) - set(branch["properties"]))
    missing = sorted(set(branch["required"]) - set(item))
    if extra:
        out.append(f"UNSUPPORTED field(s) {extra} at {where}")
    if missing:
        out.append(f"INVALID {role} at {where}: missing {missing}")
    if not extra and not missing:
        schema = json.loads((ROOT / "schema" / "world-0.4.schema.json").read_text())
        index = error.schema["oneOf"].index(branch)
        scoped = {**branch, "$defs": schema["$defs"]}
        sub = [e for e in error.context if e.relative_schema_path[0] == index]
        sub = sorted(sub, key=lambda e: list(e.relative_path)) or sorted(
            Draft202012Validator(scoped).iter_errors(item), key=lambda e: list(e.absolute_path)
        )
        for e in sub:
            path = "/".join(str(x) for x in getattr(e, "relative_path", e.absolute_path))
            out.append(f"INVALID {where}{'/' + path if path else ''}: {e.message}")
    return out or [f"INVALID {where}: {error.message}"]


def _label(error) -> str:
    return "/".join(str(p) for p in error.absolute_path) or "<root>"


def schema_errors(world: dict, *, draft: bool = False, legacy: bool = False) -> list[str]:
    schema = SCHEMA
    if world.get("format") == "livingproof-world/0.3":
        name = "world-0.3-draft.schema.json" if draft else "world-0.3.schema.json"
        schema = json.loads((ROOT / "schema" / name).read_text())
    if world.get("format") == FORMAT_04:
        schema = json.loads((ROOT / "schema" / "world-0.4.schema.json").read_text())
    if legacy:
        schema = {**schema, "required": [k for k in schema["required"] if k != "boundaries"]}
    validator = Draft202012Validator(schema)
    messages = []
    for error in sorted(validator.iter_errors(world), key=lambda e: list(e.absolute_path)):
        if error.validator == "additionalProperties":
            extra = sorted(set(error.instance) - set(error.schema.get("properties", {})))
            messages.append(f"UNSUPPORTED field(s) {extra} at {_label(error)}")
        elif (
            error.validator in ("enum", "const")
            and error.absolute_path
            and (error.absolute_path[-1] == "type")
        ):
            messages.append(f"UNSUPPORTED type {error.instance!r} at {_label(error)}")
        elif error.validator == "oneOf" and list(error.absolute_path)[:1] == ["geometry"]:
            messages.extend(_geometry_item_errors(error))
        elif error.validator == "oneOf":
            kind = error.instance.get("type") if isinstance(error.instance, dict) else None
            branch = next(
                (b for b in error.schema["oneOf"] if b["properties"]["type"]["const"] == kind),
                None,
            )
            if branch is None:
                continue  # the enum error on "type" already reports it as UNSUPPORTED
            extra = sorted(set(error.instance) - set(branch["properties"]))
            missing = sorted(set(branch["required"]) - set(error.instance))
            if extra:
                messages.append(f"UNSUPPORTED field(s) {extra} at {_label(error)}")
            if missing:
                messages.append(f"INVALID {kind} place at {_label(error)}: missing {missing}")
            elif not extra:
                index = error.schema["oneOf"].index(branch)
                inner = [e for e in error.context if e.relative_schema_path[0] == index]
                detail = inner[0].message if inner else "does not match its type"
                where = "/".join(str(p) for p in inner[0].relative_path) if inner else ""
                messages.append(f"INVALID {kind} place at {_label(error)}: {where} {detail}")
        else:
            messages.append(f"INVALID {_label(error)}: {error.message}")
    return messages


def geometry_errors(world: dict) -> list[str]:
    names = [g["name"] for g in world["geometry"]] + [p["name"] for p in world["places"]]
    if len(names) != len(set(names)):
        return ["INVALID names: geometry and place names must be unique"]
    if world["format"] == FORMAT_04:
        return traversal_errors(world) + feature_errors(world)
    if world["format"] == "livingproof-world/0.3":
        return traversal_errors(world)
    errors = straight_hallway_errors(world) if world["format"] == STRAIGHT else []
    return errors + [e for e in layout_errors(world) if e not in errors]


def _dist(a, b) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _nearest_on_leg(p, a, b) -> tuple[float, float]:
    """Floor-plane distance from p to leg a-b, and the fraction along a-b of the nearest point."""
    ab = (b[0] - a[0], b[1] - a[1])
    denominator = ab[0] ** 2 + ab[1] ** 2
    if denominator <= EPS**2:
        # A vertical leg of a 0.4 route (straight up a step face) is a point on the floor.
        return _dist(p, a), 0.0
    t = ((p[0] - a[0]) * ab[0] + (p[1] - a[1]) * ab[1]) / denominator
    t = max(0.0, min(1.0, t))
    return _dist(p, (a[0] + t * ab[0], a[1] + t * ab[1])), t


def _point_to_box(p, box) -> float:
    dx = max(abs(p[0] - box["centre"][0]) - box["size"][0] / 2, 0.0)
    dy = max(abs(p[1] - box["centre"][1]) - box["size"][1] / 2, 0.0)
    return math.hypot(dx, dy)


def _legs_cross(a, b, c, d) -> bool:
    def cross(o, p, q):
        return (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])

    return cross(c, d, a) * cross(c, d, b) < 0 and cross(a, b, c) * cross(a, b, d) < 0


def _leg_to_box(a, b, box) -> float:
    """Floor-plane distance from leg a-b to the footprint of an axis-aligned box."""
    (cx, cy, _), (sx, sy, _) = box["centre"], box["size"]
    hx, hy = sx / 2, sy / 2
    corners = [(cx - hx, cy - hy), (cx + hx, cy - hy), (cx + hx, cy + hy), (cx - hx, cy + hy)]
    if _point_to_box(a, box) == 0 or _point_to_box(b, box) == 0:
        return 0.0
    if any(_legs_cross(a, b, corners[i], corners[(i + 1) % 4]) for i in range(4)):
        return 0.0
    return min(
        _point_to_box(a, box),
        _point_to_box(b, box),
        *(_nearest_on_leg(c, a, b)[0] for c in corners),
    )


def route_station(route: dict, point) -> tuple[float, float, float]:
    """(distance to the route, distance along it to the nearest point, route length)."""
    best, walked = (math.inf, 0.0), 0.0
    for a, b in itertools.pairwise(route["points"]):
        dist, t = _nearest_on_leg(point, a, b)
        if dist < best[0] - EPS:
            best = (dist, walked + t * _dist(a, b))
        walked += _dist(a, b)
    return best[0], best[1], walked


def route_length(world: dict, route: str, start: str = "spawn-entrance") -> float:
    """Distance along polyline ``route`` from the point on it nearest pose ``start`` to its
    last point, which the layout rules place at the exit reference point."""
    places = {p["name"]: p for p in world["places"]}
    _, station, length = route_station(places[route], places[start]["position"])
    return length - station


def layout_errors(world: dict, traversal: dict | None = None) -> list[str]:
    """Rules for any layout of axis-aligned walls (specs world contract 0.3.0)."""
    errors = []
    d = world["dimensions"]
    tol, ang_tol = world["tolerances"]["distance_m"], world["tolerances"]["angle_deg"]
    half_w = d["clear_width"] / 2
    walls = [g for g in world["geometry"] if g["role"] == "wall"]
    raised = world["format"] == FORMAT_04
    for g in world["geometry"]:
        (_, _, cz), (sx, sy, sz) = g["centre"], g["size"]
        if raised and g["role"] in geo.NEW_ROLES:
            continue  # checked by feature_errors
        if g["role"] == "floor":
            if abs(cz + sz / 2) > EPS or abs(sz - d["floor_thickness"]) > EPS:
                errors.append(f"INVALID {g['name']}: top must be z = 0, thickness floor_thickness")
        elif g["role"] == "wall":
            if abs(cz - sz / 2) > EPS or abs(sz - d["wall_height"]) > EPS:
                errors.append(f"INVALID {g['name']}: must rise from z = 0 to wall_height")
            if abs(min(sx, sy) - d["wall_thickness"]) > EPS:
                errors.append(f"INVALID {g['name']}: must be wall_thickness thick")
        else:
            errors.append(f"UNSUPPORTED role {g['role']!r} for {g['name']}")
    if not raised:
        errors += _overlap_errors(world["geometry"])
    places = {p["name"]: p for p in world["places"]}
    traversal = traversal or {
        "from": "entrance",
        "finish": "exit",
        "start": "spawn-entrance",
        "route": ROUTE[world["format"]],
    }
    source, finish, start = traversal["from"], traversal["finish"], traversal["start"]
    route_name = traversal["route"]
    required = {source: "segment", finish: "segment", start: "pose", route_name: "polyline"}
    for name, kind in required.items():
        if name not in places:
            errors.append(f"INVALID places: missing {kind} {name!r}")
        elif places[name]["type"] != kind:
            errors.append(f"INVALID {name}: must be a {kind}")
    if errors:
        return errors
    for name in (source, finish):
        (x0, y0, z0), (x1, y1, z1) = places[name]["points"]
        ref = places[name]["reference"]
        if not raised and (abs(z0) > EPS or abs(z1) > EPS or abs(ref[2]) > EPS):
            errors.append(f"INVALID {name}: must lie on the floor, z = 0")
        if abs(_dist((x0, y0), (x1, y1)) - d["clear_width"]) > EPS:
            errors.append(f"INVALID {name}: must span the clear width")
        if _dist(ref, ((x0 + x1) / 2, (y0 + y1) / 2)) > EPS:
            errors.append(f"INVALID {name}: reference must be the segment midpoint")
    route = places[route_name]
    points = route["points"]
    legs = list(itertools.pairwise(points))
    if not raised and any(abs(pt[2]) > EPS for pt in points):
        errors.append(f"INVALID {route_name}: must lie on the floor, z = 0")
    # Preserve the original straight-hallway checks; layout routes forbid any repeated vertex.
    vertex_pairs = legs if world["format"] == STRAIGHT else itertools.combinations(points, 2)
    if raised:
        # A 0.4 route may rise straight up a step face: same (x, y), different z.
        repeated = any(math.dist(a, b) <= EPS for a, b in itertools.combinations(points, 2))
    else:
        repeated = any(_dist(a, b) <= EPS for a, b in vertex_pairs)
    if repeated:
        errors.append(f"INVALID {route_name}: repeated point")
        return errors
    if _dist(points[0], places[source]["reference"]) > tol:
        errors.append(f"INVALID {route_name}: must start at the {source} reference point")
    if _dist(points[-1], places[finish]["reference"]) > tol:
        errors.append(f"INVALID {route_name}: must end at the {finish} reference point")
    for w in walls:
        if any(_leg_to_box(a, b, w) < half_w - tol for a, b in legs):
            errors.append(f"INVALID {route_name}: passes closer than clear_width/2 to {w['name']}")
    for p in world["places"]:
        if p["type"] == "pose":
            gap = min((_point_to_box(p["position"], w) for w in walls), default=math.inf)
            if gap < SPAWN_CLEARANCE - EPS:
                errors.append(f"INVALID {p['name']}: spawn closer than 0.25 m to a wall")
    spawn = places[start]
    dist, station, _ = route_station(route, spawn["position"])
    if dist > tol:
        errors.append(f"INVALID {start}: must lie on {route_name}")
    else:
        walked = 0.0
        for a, b in legs:
            if station <= walked + _dist(a, b) + EPS:
                heading = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
                diff = abs((spawn["yaw_deg"] - heading + 180) % 360 - 180)
                if diff > ang_tol:
                    errors.append(f"INVALID {start}: must face along {route_name}")
                break
            walked += _dist(a, b)
    return errors


def traversal_errors(world: dict) -> list[str]:
    """Validate every declared traversal, using existing place primitives."""
    errors = []
    raised = world["format"] == FORMAT_04
    places = {p["name"]: p for p in world["places"]}
    names = [t["name"] for t in world["traversals"]]
    if len(names) != len(set(names)):
        errors.append("INVALID traversals: names must be unique")
    for t in world["traversals"]:
        missing = False
        for key, kind in {
            "from": "segment",
            "finish": "segment",
            "start": "pose",
            "route": "polyline",
        }.items():
            if places.get(t[key], {}).get("type") != kind:
                errors.append(f"INVALID {t['name']}: {key} must reference a {kind}: {t[key]}")
                missing = True
        if missing:
            continue
        if t["from"] == t["finish"]:
            errors.append(f"INVALID {t['name']}: endpoints must be distinct")
        errors.extend(f"{t['name']}: {e}" for e in layout_errors(world, t))
        route, spawn = places[t["route"]], places[t["start"]]
        points = route["points"]
        if any(_dist(a, b) <= EPS for a, b in itertools.pairwise(points)):
            continue
        if raised and any(math.dist(a, b) <= EPS for a, b in itertools.pairwise(points)):
            errors.append(f"INVALID {route['name']}: repeated point")
            continue
        _, station, _ = route_station(route, spawn["position"])
        if (not raised and abs(spawn["position"][2]) > EPS) or not EPS < station < _dist(
            points[0], points[1]
        ) - EPS:
            errors.append(
                f"INVALID {t['name']}: start must lie strictly inside the first route leg on the floor"
            )
        for endpoint, a, b in (
            (t["from"], points[0], points[1]),
            (t["finish"], points[-2], points[-1]),
        ):
            e0, e1 = places[endpoint]["points"]
            edge, leg = (e1[0] - e0[0], e1[1] - e0[1]), (b[0] - a[0], b[1] - a[1])
            denominator = math.hypot(*edge) * math.hypot(*leg)
            if denominator <= EPS:
                errors.append(f"INVALID {endpoint}: endpoint segment has zero length")
                continue
            deviation = math.degrees(
                math.asin(min(1, abs(sum(x * y for x, y in zip(edge, leg))) / denominator))
            )
            if deviation > world["tolerances"]["angle_deg"]:
                errors.append(f"INVALID {t['name']}: {endpoint} must be perpendicular to route")
    return errors


def _overlap_errors(boxes: list[dict]) -> list[str]:
    errors = []
    for i, a in enumerate(boxes):
        for b in boxes[i + 1 :]:
            overlap = [
                min(ca + sa / 2, cb + sb / 2) - max(ca - sa / 2, cb - sb / 2)
                for ca, sa, cb, sb in zip(a["centre"], a["size"], b["centre"], b["size"])
            ]
            if all(o > EPS for o in overlap):
                errors.append(f"INVALID {a['name']} overlaps {b['name']}")
    return errors


def straight_hallway_errors(world: dict) -> list[str]:
    """Checks for a livingproof-world/0.1 straight hallway along x, unchanged from v1.1.8."""
    errors = []
    d = world["dimensions"]
    half_w, half_l = d["clear_width"] / 2, d["length"] / 2
    if abs(d["exterior_width"] - (d["clear_width"] + 2 * d["wall_thickness"])) > EPS:
        errors.append("INVALID dimensions: exterior_width != clear_width + 2 * wall_thickness")
    exit_is_finish_line = world.get("specification", {}).get(
        "world_contract_revision"
    ) == "0.6.0" and any(
        e.get("name") == "exit" and e.get("kind") == "finish-line"
        for e in world.get("boundaries", {}).get("edges", [])
    )
    for g in world["geometry"]:
        (cx, cy, cz), (sx, sy, sz) = g["centre"], g["size"]
        if g["role"] == "floor" and exit_is_finish_line:
            if abs((cx - sx / 2) + half_l) > EPS or (cx + sx / 2) < half_l - EPS:
                errors.append(f"INVALID {g['name']}: must span x = -length/2 to at least +length/2")
        elif abs(sx - d["length"]) > EPS or abs(cx) > EPS:
            errors.append(f"INVALID {g['name']}: must span x = ±length/2")
        if g["role"] == "floor":
            if abs(cz + sz / 2) > EPS or abs(sz - d["floor_thickness"]) > EPS:
                errors.append(f"INVALID {g['name']}: top must be z = 0, thickness floor_thickness")
            if abs(sy - d["exterior_width"]) > EPS or abs(cy) > EPS:
                errors.append(f"INVALID {g['name']}: must span the exterior width")
        elif g["role"] == "wall":
            inner = abs(cy) - sy / 2
            if abs(inner - half_w) > EPS or abs(sy - d["wall_thickness"]) > EPS:
                errors.append(f"INVALID {g['name']}: inner face must be |y| = clear_width/2")
            if abs(cz - sz / 2) > EPS or abs(sz - d["wall_height"]) > EPS:
                errors.append(f"INVALID {g['name']}: must rise from z = 0 to wall_height")
        else:
            errors.append(f"UNSUPPORTED role {g['role']!r} for {g['name']}")
    errors += _overlap_errors(world["geometry"])
    places = {p["name"]: p for p in world["places"]}
    passage = places.get("passage")
    for p in world["places"]:
        if p["type"] == "pose" and passage:
            x, y, _ = p["position"]
            if not (
                passage["x"][0] <= x <= passage["x"][1] and passage["y"][0] <= y <= passage["y"][1]
            ):
                errors.append(f"INVALID {p['name']}: spawn outside passage")
        if p["type"] == "pose" and half_w - abs(p["position"][1]) < SPAWN_CLEARANCE - EPS:
            errors.append(f"INVALID {p['name']}: spawn closer than 0.25 m to a wall")
        if p["type"] == "segment" and abs(abs(p["reference"][0]) - half_l) > EPS:
            errors.append(f"INVALID {p['name']}: must lie on an open end x = ±length/2")
        if p["type"] == "segment":
            (x0, y0, z0), (x1, y1, z1) = p["points"]
            rx = p["reference"][0]
            if abs(x0 - rx) > EPS or abs(x1 - rx) > EPS or abs(z0) > EPS or abs(z1) > EPS:
                errors.append(f"INVALID {p['name']}: endpoints must lie at x = {rx}, z = 0")
            if abs(min(y0, y1) + half_w) > EPS or abs(max(y0, y1) - half_w) > EPS:
                errors.append(f"INVALID {p['name']}: endpoints must span y = ±clear_width/2")
            if abs(p["reference"][1] - (y0 + y1) / 2) > EPS or abs(p["reference"][2]) > EPS:
                errors.append(f"INVALID {p['name']}: reference must be the segment midpoint")
    return errors


def validate(world: dict, path: Path | None = None, *, draft: bool = False) -> list[str]:
    if draft and path is not None:
        return ["INVALID draft: unpublished dependencies cannot enter the release catalog"]
    legacy = released_without_boundaries(world, path)
    errors = schema_errors(world, draft=draft, legacy=legacy)
    if (
        path is not None
        and not errors
        and (path.parent.name != world["content_version"] or path.parent.parent.name != world["id"])
    ):
        errors.append(f"INVALID {path}: must live at worlds/<id>/<content_version>/world.json")
    if errors:
        return errors
    errors = geometry_errors(world)
    if not errors and not legacy:
        errors = [str(e) for e in boundary_errors(world)]
    if path is not None:
        errors += provenance_errors(world, path.parent)
    return errors


# --- livingproof-world/0.4 features -------------------------------------------------------

MAX_PITCH_DEG = 45.0
SURFACE_TOL_M = 0.001


def _fmt(value: float) -> str:
    return f"{value:.4g}"


def _obb(g: dict) -> tuple[list, list, list]:
    """(centre, unit axes, half extents) of a box, pitched if it is a pitched ramp."""
    centre = list(g["centre"])
    half = [s / 2 for s in g["size"]]
    axes = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    if geo.is_pitched_ramp(g):
        theta = math.radians(g["pitch_deg"])
        c, s = math.cos(theta), math.sin(theta)
        if g["axis"] == "x":
            axes = [[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]]
        else:
            axes = [[0.0, c, s], [1.0, 0.0, 0.0], [0.0, -s, c]]
    return centre, axes, half


def _dot(a, b) -> float:
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b) -> list[float]:
    return [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]


def _solids_overlap(a: dict, b: dict) -> bool:
    """True when two boxes (pitched or not) share interior volume; touching faces do not."""
    ca, aa, ha = _obb(a)
    cb, ab, hb = _obb(b)
    t = [y - x for x, y in zip(ca, cb)]
    candidates = [*aa, *ab, *(_cross(x, y) for x in aa for y in ab)]
    for axis in candidates:
        norm = math.sqrt(_dot(axis, axis))
        if norm <= 1e-12:
            continue
        length = [v / norm for v in axis]
        ra = sum(h * abs(_dot(x, length)) for h, x in zip(ha, aa))
        rb = sum(h * abs(_dot(x, length)) for h, x in zip(hb, ab))
        if abs(_dot(t, length)) >= ra + rb - EPS:
            return False
    return True


def _solids(world: dict) -> list[tuple[str, dict]]:
    out = []
    for g in world["geometry"]:
        if geo.is_stepped_ramp(g):
            out.extend((g["name"], s) for s in geo.stepped_ramp_steps(g))
        else:
            out.append((g["name"], g))
    return out


def _overlap_errors_04(world: dict) -> list[str]:
    errors = []
    solids = _solids(world)
    reported = set()
    for i, (na, a) in enumerate(solids):
        for nb, b in solids[i + 1 :]:
            if na == nb or (na, nb) in reported:
                continue
            if _solids_overlap(a, b):
                errors.append(f"INVALID {na} overlaps {nb}")
                reported.add((na, nb))
    return errors


def _floor_rects(world: dict) -> list[tuple[float, float, float, float]]:
    return [geo.plan_footprint(g) for g in world["geometry"] if g["role"] == "floor"]


def _rect_inside_floors(rect, floors) -> bool:
    """The rectangle lies inside the union of floor rectangles (sampled on a grid)."""
    x0, x1, y0, y1 = rect
    n = 8
    for i in range(n + 1):
        for j in range(n + 1):
            x = x0 + (x1 - x0) * i / n
            y = y0 + (y1 - y0) * j / n
            if not any(
                fx0 - EPS <= x <= fx1 + EPS and fy0 - EPS <= y <= fy1 + EPS
                for fx0, fx1, fy0, fy1 in floors
            ):
                return False
    return True


def _raised_geometry_errors(world: dict) -> list[str]:
    errors = []
    d = world["dimensions"]
    floors = _floor_rects(world)
    for g in world["geometry"]:
        role = g["role"]
        if role not in geo.NEW_ROLES:
            continue
        name = g["name"]
        if role in geo.RAISED_ROLES:
            if abs(geo.bottom(g)) > EPS:
                errors.append(
                    f"INVALID {name}: {role} must stand on the floor, bottom at z = 0 "
                    f"(bottom is z = {_fmt(geo.bottom(g))})"
                )
            if geo.top(g) >= d["wall_height"] - EPS:
                errors.append(
                    f"INVALID {name}: {role} top z = {_fmt(geo.top(g))} must be below "
                    f"wall_height {_fmt(d['wall_height'])}"
                )
        elif geo.is_pitched_ramp(g):
            pitch = g["pitch_deg"]
            if abs(pitch) <= EPS or abs(pitch) > MAX_PITCH_DEG + EPS:
                errors.append(
                    f"INVALID {name}: ramp pitch_deg {_fmt(pitch)} out of bounds: "
                    f"0 < |pitch_deg| <= {MAX_PITCH_DEG:g}"
                )
            zs = [p[2] for p in geo.pitched_ramp_corners(g)]
            if min(zs) < -EPS:
                errors.append(
                    f"INVALID {name}: ramp extends below the floor, lowest point z = {_fmt(min(zs))}"
                )
            top_zs = [geo.pitched_ramp_height(g, p[0], p[1]) for p in geo.pitched_ramp_corners(g)]
            high = max(z for z in top_zs if z is not None)
            if high >= d["wall_height"] - EPS:
                errors.append(
                    f"INVALID {name}: ramp top z = {_fmt(high)} must be below "
                    f"wall_height {_fmt(d['wall_height'])}"
                )
        elif geo.is_stepped_ramp(g):
            if abs(geo.bottom(g)) > EPS:
                errors.append(
                    f"INVALID {name}: stepped ramp must stand on the floor, bottom at z = 0 "
                    f"(bottom is z = {_fmt(geo.bottom(g))})"
                )
            if geo.top(g) >= d["wall_height"] - EPS:
                errors.append(
                    f"INVALID {name}: ramp top z = {_fmt(geo.top(g))} must be below "
                    f"wall_height {_fmt(d['wall_height'])}"
                )
        if not _rect_inside_floors(geo.plan_footprint(g), floors):
            errors.append(f"INVALID {name}: {role} must stand on the floor area")
    return errors


def _place_z(p: dict) -> float:
    return p.get("z", 0.0)


def _unsupported(world, x, y, z, tol) -> bool:
    return geo.support_at(world, x, y, z, tol) is None


def _surface_text(world, x, y) -> str:
    heights = sorted({round(h, 6) for h, _ in geo.surface_heights(world, x, y)})
    if not heights:
        return "no floor, step or ramp surface there"
    return "surface heights there: " + ", ".join(_fmt(h) for h in heights)


def _elevation_errors(world: dict) -> list[str]:
    """Places and routes of a 0.4 world lie on a walkable surface at their own z.

    Heights match within 1 mm: ramps are pitched boxes whose edge positions involve
    trigonometry, so authored coordinates are rounded.
    """
    errors = []
    tol = SURFACE_TOL_M
    for p in world["places"]:
        name, kind = p["name"], p["type"]
        if kind == "region":
            z = _place_z(p)
            if z < -EPS:
                errors.append(f"INVALID {name}: region z = {_fmt(z)} must not be negative")
                continue
            (x0, x1), (y0, y1) = p["x"], p["y"]
            bad = None
            n = 6
            for i in range(n + 1):
                for j in range(n + 1):
                    x = x0 + (x1 - x0) * i / n
                    y = y0 + (y1 - y0) * j / n
                    if _unsupported(world, x, y, z, tol):
                        bad = (x, y)
                        break
                if bad:
                    break
            if bad:
                errors.append(
                    f"INVALID {name}: region at z = {_fmt(z)} is not supported by a surface at "
                    f"({_fmt(bad[0])}, {_fmt(bad[1])}); {_surface_text(world, *bad)}"
                )
            continue
        if kind == "pose":
            pts = [p["position"]]
        elif kind == "segment":
            pts = [*p["points"], p["reference"]]
        else:
            pts = list(p["points"])
        for x, y, z in pts:
            if z < -EPS:
                errors.append(f"INVALID {name}: z = {_fmt(z)} must not be negative")
            elif _unsupported(world, x, y, z, tol):
                errors.append(
                    f"INVALID {name}: point ({_fmt(x)}, {_fmt(y)}, {_fmt(z)}) is not on a "
                    f"supporting surface; {_surface_text(world, x, y)}"
                )
        if kind == "polyline":
            for a, b in itertools.pairwise(pts):
                if _dist(a, b) <= EPS:
                    # A vertical leg straight up or down a step face, at the edge of a raised
                    # surface: both ends are checked above; every height between is reachable.
                    continue
                steps = max(2, math.ceil(_dist(a, b) / 0.01))
                for k in range(1, steps):
                    t = k / steps
                    x, y, z = (a[i] + (b[i] - a[i]) * t for i in range(3))
                    if _unsupported(world, x, y, z, SURFACE_TOL_M):
                        errors.append(
                            f"INVALID {name}: route leg from ({_fmt(a[0])}, {_fmt(a[1])}) to "
                            f"({_fmt(b[0])}, {_fmt(b[1])}) leaves the supporting surface at "
                            f"({_fmt(x)}, {_fmt(y)}, {_fmt(z)}); {_surface_text(world, x, y)}"
                        )
                        break
    return errors


def feature_errors(world: dict) -> list[str]:
    """livingproof-world/0.4 rules: raised and inclined geometry, overlaps, elevated places."""
    return _raised_geometry_errors(world) + _overlap_errors_04(world) + _elevation_errors(world)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def provenance_errors(world: dict, directory: Path) -> list[str]:
    """Check the release manifest and every declared asset against files on disk."""
    errors = []
    manifest_path = directory / MANIFEST
    if not manifest_path.is_file():
        return [f"INVALID {directory.name}: missing {MANIFEST}"]
    manifest = json.loads(manifest_path.read_text())
    for error in Draft202012Validator(RELEASE_SCHEMA).iter_errors(manifest):
        errors.append(f"INVALID {MANIFEST} {_label(error)}: {error.message}")
    if errors:
        return errors
    if (manifest["id"], manifest["content_version"]) != (world["id"], world["content_version"]):
        errors.append(f"INVALID {MANIFEST}: id/content_version does not match world.json")
    on_disk = sorted(
        str(f.relative_to(directory))
        for f in directory.rglob("*")
        if f.is_file() and f.name != MANIFEST
    )
    for name in sorted(set(on_disk) - set(manifest["files"])):
        errors.append(f"INVALID {MANIFEST}: {name} is not listed")
    for name, digest in sorted(manifest["files"].items()):
        path = directory / name
        if not path.is_file():
            errors.append(f"INVALID {MANIFEST}: listed file {name} is missing")
        elif sha256(path) != digest:
            errors.append(f"INVALID {MANIFEST}: checksum mismatch for {name}")
    for asset in world["provenance"]["assets"]:
        path = directory / asset["path"]
        if not path.is_file():
            errors.append(f"INVALID asset {asset['path']}: file is missing")
        elif sha256(path) != asset["sha256"]:
            errors.append(f"INVALID asset {asset['path']}: checksum mismatch")
    return errors


def write_manifest(directory: Path) -> None:
    world = json.loads((directory / "world.json").read_text())
    files = {
        str(f.relative_to(directory)): sha256(f)
        for f in sorted(directory.rglob("*"))
        if f.is_file() and f.name != MANIFEST
    }
    manifest = {"id": world["id"], "content_version": world["content_version"], "files": files}
    (directory / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n")


def world_files() -> list[Path]:
    return sorted((ROOT / "worlds").glob("*/*/world.json"))


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--write-manifest"]:
        for directory in argv[1:]:
            write_manifest(Path(directory))
        return 0
    failed = False
    for path in world_files():
        errors = validate(json.loads(path.read_text()), path)
        rel = path.relative_to(ROOT)
        for message in errors:
            print(f"{rel}: {message}", file=sys.stderr)
        print(f"{rel}: {'FAIL' if errors else 'OK'}")
        failed |= bool(errors)
    if not world_files():
        print("no worlds found", file=sys.stderr)
        return 1
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
