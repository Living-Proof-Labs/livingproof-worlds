# SPDX-License-Identifier: Apache-2.0
"""livingproof-world/0.4 geometry: raised boxes, pitched and stepped ramps, and surface heights.

The helpers here are the reference semantics of the 0.4 geometry roles, shared by the validator
and the renderer and available to simulator loaders from the installed wheel.

Conventions (metres, world frame, +z up):

* ``floor`` and ``wall`` are as in 0.1-0.3.
* ``threshold``, ``coaming``, ``obstacle`` and ``step`` are axis-aligned boxes standing on the
  floor: bottom at ``z = 0``, top at ``centre_z + size_z / 2`` below ``wall_height``.
  ``threshold`` and ``coaming`` are the same shape (a low box across a passage); ``coaming``
  names a raised sill such as a ship doorway coaming.
* A pitched ramp (``role: ramp``, ``type: box``) is a box of ``size`` ``[length, width,
  thickness]`` along its own axes, pitched by ``pitch_deg`` about the horizontal axis
  perpendicular to ``axis``. ``length`` runs along ``axis``, ``width`` across it, and
  ``thickness`` is normal to its top face. Positive ``pitch_deg`` raises the ``+axis`` end.
  ``centre`` is the centre of the pitched box.
* A stepped ramp (``role: ramp``, ``type: steps``) is a staircase of ``steps`` equal steps filling
  the axis-aligned extent ``centre``/``size``, rising toward ``+axis`` (``uphill: "+"``) or
  ``-axis`` (``uphill: "-"``). Step ``k`` (1..n) from the low end has top ``k * size_z / n``
  above the bottom and runs ``run / n`` along ``axis``.
"""

from __future__ import annotations

import math

FORMAT_04 = "livingproof-world/0.4"
RAISED_ROLES = ("threshold", "coaming", "obstacle", "step")
NEW_ROLES = (*RAISED_ROLES, "ramp")
SUPPORT_ROLES = ("floor", "step", "ramp")
EPS = 1e-9

Point = tuple[float, float, float]


def top(box: dict) -> float:
    """Top of an axis-aligned box."""
    return box["centre"][2] + box["size"][2] / 2


def bottom(box: dict) -> float:
    """Bottom of an axis-aligned box."""
    return box["centre"][2] - box["size"][2] / 2


def is_pitched_ramp(g: dict) -> bool:
    return g.get("role") == "ramp" and g.get("type") == "box"


def is_stepped_ramp(g: dict) -> bool:
    return g.get("role") == "ramp" and g.get("type") == "steps"


def _axis_index(g: dict) -> int:
    return 0 if g["axis"] == "x" else 1


def pitched_ramp_corners(g: dict) -> list[Point]:
    """The eight corners of a pitched ramp box, in world coordinates."""
    a = _axis_index(g)
    c = g["centre"]
    length, width, thickness = g["size"]
    theta = math.radians(g["pitch_deg"])
    cos, sin = math.cos(theta), math.sin(theta)
    corners = []
    for su in (-1, 1):
        for sv in (-1, 1):
            for sw in (-1, 1):
                u, v, w = su * length / 2, sv * width / 2, sw * thickness / 2
                along = u * cos - w * sin
                z = c[2] + u * sin + w * cos
                p = [0.0, 0.0, z]
                p[a] = c[a] + along
                p[1 - a] = c[1 - a] + v
                corners.append((p[0], p[1], p[2]))
    return corners


def pitched_ramp_plan(g: dict) -> tuple[float, float, float, float]:
    """Floor-plane bounding rectangle (x0, x1, y0, y1) of a pitched ramp."""
    corners = pitched_ramp_corners(g)
    xs, ys = [p[0] for p in corners], [p[1] for p in corners]
    return min(xs), max(xs), min(ys), max(ys)


def pitched_ramp_height(g: dict, x: float, y: float) -> float | None:
    """Height of the top face of a pitched ramp above (x, y), or None outside its plan."""
    a = _axis_index(g)
    c = g["centre"]
    length, width, thickness = g["size"]
    theta = math.radians(g["pitch_deg"])
    cos, sin = math.cos(theta), math.sin(theta)
    p = (x, y)
    if abs(p[1 - a] - c[1 - a]) > width / 2 + EPS:
        return None
    # The walking surface is the top face, extended along its plane over the end caps where a
    # pitched end face is exposed, so the surface height is linear across the whole plan.
    along = p[a] - c[a]
    u = (along + thickness / 2 * sin) / cos
    u = max(-length / 2, min(length / 2, u))
    return c[2] + u * sin + thickness / 2 * cos


def plan_footprint(g: dict) -> tuple[float, float, float, float]:
    """Floor-plane bounding rectangle (x0, x1, y0, y1) of any geometry item."""
    if is_pitched_ramp(g):
        return pitched_ramp_plan(g)
    (cx, cy, _), (sx, sy, _) = g["centre"], g["size"]
    return cx - sx / 2, cx + sx / 2, cy - sy / 2, cy + sy / 2


def stepped_ramp_steps(g: dict) -> list[dict]:
    """The equal axis-aligned step boxes of a stepped ramp, from its low end to its high end."""
    a = _axis_index(g)
    n = g["steps"]
    run = g["size"][a] / n
    rise = g["size"][2] / n
    base = bottom(g)
    sign = 1 if g["uphill"] == "+" else -1
    start = g["centre"][a] - sign * g["size"][a] / 2
    boxes = []
    for k in range(n):
        lo, hi = sorted((start + sign * k * run, start + sign * (k + 1) * run))
        height = (k + 1) * rise
        centre = [0.0, 0.0, base + height / 2]
        size = [0.0, 0.0, height]
        centre[a], size[a] = (lo + hi) / 2, run
        centre[1 - a], size[1 - a] = g["centre"][1 - a], g["size"][1 - a]
        boxes.append({"name": f"{g['name']}-step-{k + 1}", "centre": centre, "size": size})
    return boxes


def _in_rect(x: float, y: float, rect) -> bool:
    x0, x1, y0, y1 = rect
    return x0 - EPS <= x <= x1 + EPS and y0 - EPS <= y <= y1 + EPS


def surface_heights(world: dict, x: float, y: float) -> list[tuple[float, str]]:
    """Every walkable surface height at (x, y), with the name of the geometry providing it.

    Walkable surfaces are floor tops, step tops and ramp tops. Thresholds, coamings,
    obstacles and walls are not surfaces a place sits on.
    """
    found = []
    for g in world["geometry"]:
        role = g.get("role")
        if role in ("floor", "step"):
            if _in_rect(x, y, plan_footprint(g)):
                found.append((top(g), g["name"]))
        elif is_pitched_ramp(g):
            z = pitched_ramp_height(g, x, y)
            if z is not None:
                found.append((z, g["name"]))
        elif is_stepped_ramp(g):
            for s in stepped_ramp_steps(g):
                if _in_rect(x, y, plan_footprint(s)):
                    found.append((top(s), g["name"]))
    return found


def support_at(world: dict, x: float, y: float, z: float, tol: float = EPS) -> str | None:
    """Name of a walkable surface at height z under (x, y), or None."""
    for height, name in surface_heights(world, x, y):
        if abs(height - z) <= tol:
            return name
    return None


def solid_boxes(world: dict) -> list[dict]:
    """Axis-aligned solid boxes of a world; a stepped ramp contributes its step boxes."""
    boxes = []
    for g in world["geometry"]:
        if is_stepped_ramp(g):
            boxes.extend(stepped_ramp_steps(g))
        elif not is_pitched_ramp(g):
            boxes.append(g)
    return boxes
