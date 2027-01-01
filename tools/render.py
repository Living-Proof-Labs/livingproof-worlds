# SPDX-License-Identifier: Apache-2.0
"""Render each world's top-down SVG and README from world.json.

    python tools/render.py           # regenerate world.svg, README.md and release.json
    python tools/render.py --check   # fail if any generated file is missing or stale

Output is deterministic: fixed number formatting, no timestamps, stable ordering.
"""

from __future__ import annotations

import itertools
import json
import math
import re
import sys
from pathlib import Path
from string import Template

sys.path.insert(0, str(Path(__file__).resolve().parent))
import validate

ROOT = validate.ROOT
TEMPLATE = ROOT / "tools" / "templates" / "world-README.md"
SPEC_URL = "https://github.com/{repository}/blob/{tag}/{path}"
REQUIRED_SECTIONS = [
    "Purpose",
    "Diagram",
    "Dimensions",
    "Named places",
    "Frame and tolerances",
    "Version and changelog",
    "Provenance and licence",
    "Simulator support",
]
NOTE_SECTIONS = ["Purpose", "Changelog", "Simulator support"]
VIEW_W = 800


def f(value: float, digits: int = 2) -> str:
    text = f"{value:.{digits}f}"
    return text[1:] if text.startswith("-") and float(text) == 0 else text


def esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


PAD = 16
SIDE_L = 64  # room for the IN tag and the axis glyph
SIDE_R = 160  # room for OUT and the clear-width dimension
FS_LABEL, FS_DIM, FS_TITLE, FS_TAG = 12, 13, 18, 12
TEXT_FONT = "'DM Sans', system-ui, -apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"
TITLE_FONT = "'Instrument Serif', Georgia, 'Times New Roman', serif"
CHAR_W = 0.6  # conservative average glyph width in em, used for layout and overlap tests

# Colour roles: "text" roles need 4.5:1, "line" roles 3:1 against the theme background.
PALETTE = {
    # Art's named palette (review of PR #2), including spawn blue.
    "light": {
        "bg": "#ffffff",
        "text": "#0f172a",
        "muted": "#475569",
        "wall": "#475569",
        "floor": "#f1f5f9",
        "dim": "#475569",
        "teal": "#0f766e",
        "amber": "#b45309",
        "spawn": "#1d4ed8",
        "obstacle": "#9d174d",
        "step": "#1d4ed8",
        "ramp": "#0f766e",
    },
    "dark": {
        "bg": "#0d1117",
        "text": "#e2e8f0",
        "muted": "#94a3b8",
        "wall": "#94a3b8",
        "floor": "#1e293b",
        "dim": "#94a3b8",
        "teal": "#2dd4bf",
        "amber": "#fbbf24",
        "spawn": "#60a5fa",
        "obstacle": "#f472b6",
        "step": "#93c5fd",
        "ramp": "#5eead4",
    },
}
TEXT_ROLES = ["text", "muted", "teal", "amber", "spawn"]
LINE_ROLES = ["wall", "dim", "teal", "amber", "spawn"]
# The floor is a background fill, not text or a line, so neither 4.5:1 nor 3:1 applies to it
# against the page. The wall edges carry the boundary, so walls must reach 3:1 against the floor.
FILL_ROLES = ["floor"]


FEATURE_COLOURS = ("obstacle", "step", "ramp")


def _vars(theme: str, features: bool = False) -> str:
    return ";".join(
        f"--{k}:{v}" for k, v in PALETTE[theme].items() if features or k not in FEATURE_COLOURS
    )


def _style(mode: str, features: bool = False, halo_tags: bool = False) -> str:
    rules = (
        "text{font-family:" + TEXT_FONT + ";fill:var(--text);font-size:" + f"{FS_LABEL}px" + "}"
        ".title{font-family:" + TITLE_FONT + ";font-size:" + f"{FS_TITLE}px" + "}"
        ".muted{fill:var(--muted)}.dimtext{font-size:" + f"{FS_DIM}px" + ";fill:var(--muted)}"
        ".wall{fill:var(--wall)}.floor{fill:var(--floor)}"
        ".passage{fill:var(--teal);fill-opacity:.10;stroke:var(--teal);stroke-dasharray:6 4}"
        ".centre{stroke:var(--teal);stroke-width:1.5;stroke-dasharray:2 4;fill:none}"
        ".entrance{fill:var(--teal)}.exit{stroke:var(--amber);stroke-width:6;stroke-dasharray:10 6}"
        ".tag-in{fill:var(--teal);font-weight:700}.tag-out{fill:var(--amber);font-weight:700}"
        ".spawn{fill:var(--spawn)}.yaw{fill:var(--spawn);stroke:var(--bg);stroke-width:3;"
        "paint-order:stroke;stroke-linejoin:round}"
        ".leader{stroke:var(--muted);stroke-width:1;fill:none}"
        ".dim{stroke:var(--dim);stroke-width:1;fill:none}"
        ".axis{stroke:var(--text);stroke-width:1.5;fill:none}.axishead{fill:var(--text)}"
    )
    if halo_tags:
        rules += ".tag-in,.tag-out{paint-order:stroke;stroke:var(--bg);stroke-width:4;stroke-linejoin:round}"
    if features:
        rules += FEATURE_STYLE
    if mode == "auto":
        theme = (
            ":root{" + _vars("light", features) + "}"
            "@media (prefers-color-scheme: dark){:root{" + _vars("dark", features) + "}}"
        )
    else:
        theme = ":root{" + _vars(mode, features) + "}"
    return "<style>" + theme + rules + "</style>"


def text_width(text: str, size: float) -> float:
    return len(text) * size * CHAR_W


def describe(world: dict) -> str:
    """Plain-language description shared by the SVG <desc> and the README alt text."""
    if world["format"] != validate.STRAIGHT:
        return describe_plan(world)
    d = world["dimensions"]
    floor = next(g for g in world["geometry"] if g["role"] == "floor")
    floor_length = floor["size"][0]
    places = {p["name"]: p for p in world["places"]}
    if abs(floor_length - d["length"]) <= validate.EPS:
        lead = (
            f"Top-down diagram of {world['id']} {world['content_version']}: a "
            f"{f(d['length'])} m long hallway, {f(d['clear_width'])} m clear between two "
            f"{f(d['wall_thickness'])} m walls, open at both ends."
        )
    else:
        lead = (
            f"Top-down diagram of {world['id']} {world['content_version']}: a "
            f"{f(d['length'])} m long walled hallway on a {f(floor_length)} m floor, "
            f"{f(d['clear_width'])} m clear between two {f(d['wall_thickness'])} m walls, "
            "open at both ends."
        )
    parts = [lead]
    if "entrance" in places and "exit" in places:
        parts.append(
            f"Entrance (IN) at x = {f(places['entrance']['reference'][0])}, "
            f"exit (OUT) at x = {f(places['exit']['reference'][0])}."
        )
    if "passage" in places:
        pa = places["passage"]
        parts.append(
            f"Passage from y = {f(pa['y'][0])} to {f(pa['y'][1])} m around the centreline."
        )
    spawns = [p for p in world["places"] if p["type"] == "pose"]
    if spawns:
        parts.append(
            "Spawns: "
            + "; ".join(
                f"{p['name']} at ({f(p['position'][0])}, {f(p['position'][1])}) "
                f"yaw {f(p['yaw_deg'], 0)}°"
                for p in spawns
            )
            + "."
        )
    return " ".join(parts)


def layout(world: dict) -> dict:
    """Compute every element position. Returns SVG body parts and a box model for tests."""
    if world["format"] != validate.STRAIGHT:
        return layout_plan(world)
    d = world["dimensions"]
    floor = next(g for g in world["geometry"] if g["role"] == "floor")
    xmin = floor["centre"][0] - floor["size"][0] / 2
    xmax = floor["centre"][0] + floor["size"][0] / 2
    ymin = floor["centre"][1] - floor["size"][1] / 2
    ymax = floor["centre"][1] + floor["size"][1] / 2
    scale = (VIEW_W - SIDE_L - SIDE_R) / (xmax - xmin)
    places = {p["name"]: p for p in world["places"]}
    spawns = [p for p in world["places"] if p["type"] == "pose"]
    above = spawns[0::2]
    below = spawns[1::2]
    boxes = []  # (kind, name, x0, y0, x1, y1)
    body = []

    def tbox(name, x, y, text, size, anchor="start"):
        w = text_width(text, size)
        x0 = x - w if anchor == "end" else x - w / 2 if anchor == "middle" else x
        boxes.append(("text", name, x0, y - size * 0.8, x0 + w, y + size * 0.25))
        return x0, w

    # Title and legend rows.
    y = PAD + FS_TITLE
    title = f"{world['title']} · {world['id']} {world['content_version']} · top view"
    tbox("title", PAD, y, title, FS_TITLE)
    body.append(f'<text class="title" x="{PAD}" y="{f(y, 1)}">{esc(title)}</text>')
    y += 26
    lx = PAD
    legend = [
        ("wall", '<rect class="wall" x="{x}" y="{y0}" width="16" height="8"/>'),
        ("passage", '<rect class="passage" x="{x}" y="{y0}" width="16" height="8"/>'),
        ("centreline", '<line class="centre" x1="{x}" y1="{ym}" x2="{x16}" y2="{ym}"/>'),
        ("IN entrance", '<rect class="entrance" x="{x6}" y="{y0}" width="5" height="10"/>'),
        ("OUT exit", '<line class="exit" x1="{x8}" y1="{y0}" x2="{x8}" y2="{y10}"/>'),
        ("spawn + yaw", '<circle class="spawn" cx="{x8}" cy="{ym}" r="4"/>'),
    ]
    for label, shape in legend:
        body.append(
            shape.format(
                x=f(lx, 1),
                x6=f(lx + 6, 1),
                x8=f(lx + 8, 1),
                x16=f(lx + 16, 1),
                y0=f(y - 9, 1),
                ym=f(y - 4, 1),
                y10=f(y + 1, 1),
            )
        )
        tbox("legend " + label, lx + 22, y, label, FS_LABEL)
        body.append(f'<text x="{f(lx + 22, 1)}" y="{f(y, 1)}">{esc(label)}</text>')
        lx += 22 + text_width(label, FS_LABEL) + 18
    y += 14

    def spawn_label(p):
        return f"{p['name']} ({f(p['position'][0])}, {f(p['position'][1])}) · yaw {f(p['yaw_deg'], 0)}°"

    label_row_above = y + FS_LABEL + 4 if above else y
    top = label_row_above + (14 if above else 8)

    def px(x):
        return SIDE_L + (x - xmin) * scale

    def py(v):
        return top + (ymax - v) * scale

    bottom = py(ymin)
    label_row_below = bottom + 14 + FS_LABEL if below else bottom

    # Floor outline and walls.
    body.append(
        f'<rect class="floor" x="{f(px(xmin), 1)}" y="{f(py(ymax), 1)}" '
        f'width="{f((xmax - xmin) * scale, 1)}" height="{f((ymax - ymin) * scale, 1)}"/>'
    )
    for g in world["geometry"]:
        if g["role"] != "wall":
            continue
        (cx, cy, _), (sx, sy, _) = g["centre"], g["size"]
        x0, y0 = px(cx - sx / 2), py(cy + sy / 2)
        w, h = sx * scale, sy * scale
        boxes.append(("wall", g["name"], x0, y0, x0 + w, y0 + h))
        body.append(
            f'<rect class="wall" x="{f(x0, 1)}" y="{f(y0, 1)}" width="{f(w, 1)}" height="{f(h, 1)}"/>'
        )
    if "passage" in places:
        pa = places["passage"]
        body.append(
            f'<rect class="passage" x="{f(px(pa["x"][0]), 1)}" y="{f(py(pa["y"][1]), 1)}" '
            f'width="{f((pa["x"][1] - pa["x"][0]) * scale, 1)}" '
            f'height="{f((pa["y"][1] - pa["y"][0]) * scale, 1)}"/>'
        )
    if "passage-centreline" in places:
        pts = " ".join(
            f"{f(px(x), 1)},{f(py(v), 1)}" for x, v, _ in places["passage-centreline"]["points"]
        )
        body.append(f'<polyline class="centre" points="{pts}"/>')
    # Entrance: solid teal bar + IN. Exit: dashed amber bar + OUT.
    for name, tag in (("entrance", "IN"), ("exit", "OUT")):
        if name not in places:
            continue
        (x0, y0, _), (x1, y1, _) = places[name]["points"]
        bx = px(x0)
        ya, yb = py(max(y0, y1)), py(min(y0, y1))
        boxes.append(("bar", name, bx - 3, ya, bx + 3, yb))
        if name == "entrance":
            body.append(
                f'<rect class="entrance" x="{f(bx - 3, 1)}" y="{f(ya, 1)}" width="6" '
                f'height="{f(yb - ya, 1)}"/>'
            )
            tx, anchor, cls = bx - 10, "end", "tag-in"
        else:
            body.append(
                f'<line class="exit" x1="{f(bx, 1)}" y1="{f(ya, 1)}" x2="{f(bx, 1)}" y2="{f(yb, 1)}"/>'
            )
            tx, anchor, cls = bx + 10, "start", "tag-out"
        ty = py(0) + FS_TAG * 0.35
        tbox(f"tag {tag}", tx, ty, tag, FS_TAG, anchor)
        body.append(
            f'<text class="{cls}" x="{f(tx, 1)}" y="{f(ty, 1)}" text-anchor="{anchor}">{tag}</text>'
        )
    # Spawns: filled yaw arrows with a halo, labels outside the walls with leader lines.
    for p in spawns:
        x, v, _ = p["position"]
        sx, sy = px(x), py(v)
        yaw = math.radians(p["yaw_deg"])
        ux, uy = math.cos(yaw), -math.sin(yaw)  # SVG y points down
        tip = (sx + 30 * ux, sy + 30 * uy)
        base = (sx + 6 * ux, sy + 6 * uy)
        nx, ny = -uy, ux
        shaft = 3
        head = 9
        neck = (sx + 20 * ux, sy + 20 * uy)
        pts = [
            (base[0] + shaft * nx, base[1] + shaft * ny),
            (neck[0] + shaft * nx, neck[1] + shaft * ny),
            (neck[0] + head * nx, neck[1] + head * ny),
            tip,
            (neck[0] - head * nx, neck[1] - head * ny),
            (neck[0] - shaft * nx, neck[1] - shaft * ny),
            (base[0] - shaft * nx, base[1] - shaft * ny),
        ]
        body.append(
            '<polygon class="yaw" points="'
            + " ".join(f"{f(a, 1)},{f(b, 1)}" for a, b in pts)
            + '"/>'
        )
        body.append(f'<circle class="spawn" cx="{f(sx, 1)}" cy="{f(sy, 1)}" r="6"/>')
        label = spawn_label(p)
        ly = label_row_above if p in above else label_row_below
        w = text_width(label, FS_LABEL)
        lx = min(max(sx - w / 2, PAD), VIEW_W - PAD - w)
        tbox("spawn " + p["name"], lx, ly, label, FS_LABEL)
        edge = ly + 4 if p in above else ly - FS_LABEL
        body.append(
            f'<line class="leader" x1="{f(sx, 1)}" y1="{f(sy, 1)}" x2="{f(sx, 1)}" y2="{f(edge, 1)}"/>'
        )
        body.append(f'<text x="{f(lx, 1)}" y="{f(ly, 1)}">{esc(label)}</text>')
    # Dimensions: muted lines with ticks.
    yd = label_row_below + 22
    x0, x1 = px(xmin), px(xmax)
    body.append(
        f'<line class="dim" x1="{f(x0, 1)}" y1="{f(yd, 1)}" x2="{f(x1, 1)}" y2="{f(yd, 1)}"/>'
    )
    for x in (x0, x1):
        body.append(
            f'<line class="dim" x1="{f(x, 1)}" y1="{f(yd - 5, 1)}" x2="{f(x, 1)}" y2="{f(yd + 5, 1)}"/>'
        )
    floor_length = xmax - xmin
    if abs(floor_length - d["length"]) <= validate.EPS:
        length_text = f"{f(d['length'])} m length"
    else:
        length_text = f"{f(floor_length)} m floor ({f(d['length'])} m walls)"
    ty = yd + 6 + FS_DIM
    tbox("dim length", (x0 + x1) / 2, ty, length_text, FS_DIM, "middle")
    body.append(
        f'<text class="dimtext" x="{f((x0 + x1) / 2, 1)}" y="{f(ty, 1)}" '
        f'text-anchor="middle">{length_text}</text>'
    )
    hw = d["clear_width"] / 2
    xd = px(xmax) + 40
    body.append(
        f'<line class="dim" x1="{f(xd, 1)}" y1="{f(py(hw), 1)}" x2="{f(xd, 1)}" y2="{f(py(-hw), 1)}"/>'
    )
    for v in (hw, -hw):
        body.append(
            f'<line class="dim" x1="{f(xd - 5, 1)}" y1="{f(py(v), 1)}" x2="{f(xd + 5, 1)}" y2="{f(py(v), 1)}"/>'
        )
    clear_text = f"{f(d['clear_width'])} m clear"
    cy = py(0) + FS_DIM * 0.35
    tbox("dim clear", xd + 8, cy, clear_text, FS_DIM)
    body.append(f'<text class="dimtext" x="{f(xd + 8, 1)}" y="{f(cy, 1)}">{clear_text}</text>')
    # Axis glyph in the bottom-left corner, beside the length dimension.
    ax, ay = PAD + 4, ty
    body.append(
        f'<line class="axis" x1="{f(ax, 1)}" y1="{f(ay, 1)}" x2="{f(ax + 22, 1)}" y2="{f(ay, 1)}"/>'
    )
    body.append(
        f'<line class="axis" x1="{f(ax, 1)}" y1="{f(ay, 1)}" x2="{f(ax, 1)}" y2="{f(ay - 22, 1)}"/>'
    )
    body.append(
        f'<polygon class="axishead" points="{f(ax + 28, 1)},{f(ay, 1)} {f(ax + 21, 1)},{f(ay - 4, 1)} '
        f'{f(ax + 21, 1)},{f(ay + 4, 1)}"/>'
    )
    body.append(
        f'<polygon class="axishead" points="{f(ax, 1)},{f(ay - 28, 1)} {f(ax - 4, 1)},{f(ay - 21, 1)} '
        f'{f(ax + 4, 1)},{f(ay - 21, 1)}"/>'
    )
    tbox("axis x", ax + 31, ay + 4, "+x", FS_LABEL)
    tbox("axis y", ax + 7, ay - 24, "+y", FS_LABEL)
    body.append(f'<text x="{f(ax + 31, 1)}" y="{f(ay + 4, 1)}">+x</text>')
    body.append(f'<text x="{f(ax + 7, 1)}" y="{f(ay - 24, 1)}">+y</text>')
    height = math.ceil(ty + PAD)
    return {"body": body, "boxes": boxes, "height": height}


# Format livingproof-world/0.2: any layout of axis-aligned walls. The straight-hallway
# drawing above stays exactly as it was, so hallway-open 0.1.0 renders byte-identically.
PLAN_MAX_SCALE = 96.0  # px per metre, the scale hallway-open is drawn at
PLAN_MARGIN = 120  # room each side for the IN and OUT tags and the clear-width dimension


def _route(world: dict) -> dict:
    name = validate.ROUTE[world["format"]]
    return next(p for p in world["places"] if p["name"] == name)


def _extent(world: dict) -> tuple[float, float, float, float]:
    boxes = world["geometry"]
    if any(validate.geo.is_pitched_ramp(g) for g in boxes):
        plans = [validate.geo.plan_footprint(g) for g in boxes]
        return (
            min(p[0] for p in plans),
            max(p[1] for p in plans),
            min(p[2] for p in plans),
            max(p[3] for p in plans),
        )
    return (
        min(g["centre"][0] - g["size"][0] / 2 for g in boxes),
        max(g["centre"][0] + g["size"][0] / 2 for g in boxes),
        min(g["centre"][1] - g["size"][1] / 2 for g in boxes),
        max(g["centre"][1] + g["size"][1] / 2 for g in boxes),
    )


def _route_length(route: dict) -> float:
    pts = route["points"]
    return sum(validate._dist(a, b) for a, b in itertools.pairwise(pts))


def _outward(world: dict, name: str) -> tuple[float, float]:
    """Unit floor-plane direction pointing out of the world through entrance or exit."""
    pts = _route(world)["points"]
    a, b = (pts[1], pts[0]) if name == "entrance" else (pts[-2], pts[-1])
    length = validate._dist(a, b)
    return (b[0] - a[0]) / length, (b[1] - a[1]) / length


def describe_plan(world: dict) -> str:
    d = world["dimensions"]
    places = {p["name"]: p for p in world["places"]}
    route = _route(world)
    legs = len(route["points"]) - 1
    parts = [
        (
            f"Top-down diagram of {world['id']} {world['content_version']}: "
            f"{'a hallway' if legs == 1 else f'{legs} hallways'} "
            f"{f(d['clear_width'])} m clear between {f(d['wall_thickness'])} m walls, "
            f"along a {f(_route_length(route))} m route {route['name']} through "
            + ", ".join(f"({f(x)}, {f(y)})" for x, y, _ in route["points"])
            + "."
        )
    ]
    ent, ext = places["entrance"]["reference"], places["exit"]["reference"]
    parts.append(
        f"Entrance (IN) at ({f(ent[0])}, {f(ent[1])}), exit (OUT) at ({f(ext[0])}, {f(ext[1])})."
    )
    for p in world["places"]:
        if p["type"] == "region":
            parts.append(
                f"Region {p['name']} from x = {f(p['x'][0])} to {f(p['x'][1])} m, "
                f"y = {f(p['y'][0])} to {f(p['y'][1])} m."
            )
    spawns = [p for p in world["places"] if p["type"] == "pose"]
    parts.append(
        "Spawns: "
        + "; ".join(
            f"{p['name']} at ({f(p['position'][0])}, {f(p['position'][1])}) "
            f"yaw {f(p['yaw_deg'], 0)}°"
            for p in spawns
        )
        + "."
    )
    return " ".join(parts)


def layout_plan(world: dict) -> dict:
    """Top view of any layout of axis-aligned boxes, drawn only from world.json."""
    d = world["dimensions"]
    places = {p["name"]: p for p in world["places"]}
    route = _route(world)
    regions = [p for p in world["places"] if p["type"] == "region"]
    spawns = [p for p in world["places"] if p["type"] == "pose"]
    xmin, xmax, ymin, ymax = _extent(world)
    scale = min(PLAN_MAX_SCALE, (VIEW_W - 2 * PLAN_MARGIN) / (xmax - xmin))
    left = (VIEW_W - (xmax - xmin) * scale) / 2
    boxes = []  # (kind, name, x0, y0, x1, y1)
    body = []

    def tbox(name, x, y, text, size, anchor="start"):
        w = text_width(text, size)
        x0 = x - w if anchor == "end" else x - w / 2 if anchor == "middle" else x
        boxes.append(("text", name, x0, y - size * 0.8, x0 + w, y + size * 0.25))

    def text(name, x, y, value, size=FS_LABEL, anchor="start", cls=None):
        tbox(name, x, y, value, size, anchor)
        attrs = f' class="{cls}"' if cls else ""
        attrs += f' text-anchor="{anchor}"' if anchor != "start" else ""
        body.append(f'<text{attrs} x="{f(x, 1)}" y="{f(y, 1)}">{esc(value)}</text>')

    # Title and legend rows, as for the straight hallway, naming this world's own places.
    y = PAD + FS_TITLE
    text(
        "title",
        PAD,
        y,
        f"{world['title']} · {world['id']} {world['content_version']} · top view",
        FS_TITLE,
        cls="title",
    )
    y += 26
    lx = PAD
    legend = [("wall", '<rect class="wall" x="{x}" y="{y0}" width="16" height="8"/>')]
    legend += [
        (r["name"], '<rect class="passage" x="{x}" y="{y0}" width="16" height="8"/>')
        for r in regions
    ]
    legend += [
        (route["name"], '<line class="centre" x1="{x}" y1="{ym}" x2="{x16}" y2="{ym}"/>'),
        ("IN entrance", '<rect class="entrance" x="{x6}" y="{y0}" width="5" height="10"/>'),
        ("OUT exit", '<line class="exit" x1="{x8}" y1="{y0}" x2="{x8}" y2="{y10}"/>'),
        ("spawn + yaw", '<circle class="spawn" cx="{x8}" cy="{ym}" r="4"/>'),
    ]
    present = {g["role"] for g in world["geometry"]}
    extra = [(role, FEATURE_LEGEND[role]) for role in FEATURE_LEGEND if role in present]
    for label, shape in legend + extra:
        width = 22 + text_width(label, FS_LABEL) + 18
        if extra and lx + width > VIEW_W - PAD:
            lx = PAD
            y += 20
        body.append(
            shape.format(
                x=f(lx, 1),
                x6=f(lx + 6, 1),
                x8=f(lx + 8, 1),
                x16=f(lx + 16, 1),
                y0=f(y - 9, 1),
                ym=f(y - 4, 1),
                y10=f(y + 1, 1),
            )
        )
        text("legend " + label, lx + 22, y, label)
        lx += width
    # Room above the plan for a tag and a dimension beyond an exit or entrance at the top.
    top = y + 14 + 56

    def px(x):
        return left + (x - xmin) * scale

    def py(v):
        return top + (ymax - v) * scale

    for g in world["geometry"]:
        if g["role"] == "floor":
            (cx, cy, _), (sx, sy, _) = g["centre"], g["size"]
            body.append(
                f'<rect class="floor" x="{f(px(cx - sx / 2), 1)}" y="{f(py(cy + sy / 2), 1)}" '
                f'width="{f(sx * scale, 1)}" height="{f(sy * scale, 1)}"/>'
            )
    for g in world["geometry"]:
        if g["role"] == "wall":
            (cx, cy, _), (sx, sy, _) = g["centre"], g["size"]
            x0, y0 = px(cx - sx / 2), py(cy + sy / 2)
            boxes.append(("wall", g["name"], x0, y0, x0 + sx * scale, y0 + sy * scale))
            body.append(
                f'<rect class="wall" x="{f(x0, 1)}" y="{f(y0, 1)}" '
                f'width="{f(sx * scale, 1)}" height="{f(sy * scale, 1)}"/>'
            )
    if _has_features(world):
        draw_features(world, body, boxes, text, px, py, scale, y)
    for r in regions:
        body.append(
            f'<rect class="passage" x="{f(px(r["x"][0]), 1)}" y="{f(py(r["y"][1]), 1)}" '
            f'width="{f((r["x"][1] - r["x"][0]) * scale, 1)}" '
            f'height="{f((r["y"][1] - r["y"][0]) * scale, 1)}"/>'
        )
        cx, cy = px(sum(r["x"]) / 2), py(sum(r["y"]) / 2)
        text(
            "region " + r["name"],
            cx,
            cy + FS_LABEL * 0.35 + 18,
            r["name"],
            anchor="middle",
            cls="muted",
        )
    pts = " ".join(f"{f(px(x), 1)},{f(py(v), 1)}" for x, v, _ in route["points"])
    body.append(f'<polyline class="centre" points="{pts}"/>')
    # Entrance: solid teal bar + IN. Exit: dashed amber bar + OUT. Tags sit outside the world.
    for name, tag in (("entrance", "IN"), ("exit", "OUT")):
        (x0, y0, _), (x1, y1, _) = places[name]["points"]
        a, b = (px(x0), py(y0)), (px(x1), py(y1))
        ux, uy = _outward(world, name)
        ox, oy = ux, -uy  # SVG y points down
        if name == "entrance":
            corners = [
                (a[0] + 3 * ox, a[1] + 3 * oy),
                (a[0] - 3 * ox, a[1] - 3 * oy),
                (b[0] - 3 * ox, b[1] - 3 * oy),
                (b[0] + 3 * ox, b[1] + 3 * oy),
            ]
            body.append(
                '<polygon class="entrance" points="'
                + " ".join(f"{f(cx, 1)},{f(cy, 1)}" for cx, cy in corners)
                + '"/>'
            )
            cls = "tag-in"
        else:
            body.append(
                f'<line class="exit" x1="{f(a[0], 1)}" y1="{f(a[1], 1)}" '
                f'x2="{f(b[0], 1)}" y2="{f(b[1], 1)}"/>'
            )
            cls = "tag-out"
        boxes.append(
            (
                "bar",
                name,
                min(a[0], b[0]) - 3,
                min(a[1], b[1]) - 3,
                max(a[0], b[0]) + 3,
                max(a[1], b[1]) + 3,
            )
        )
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        if abs(ox) >= abs(oy):
            anchor = "start" if ox > 0 else "end"
            text(f"tag {tag}", mx + 10 * ox, my + FS_TAG * 0.35, tag, FS_TAG, anchor, cls)
        else:
            ty = my - 10 if oy < 0 else my + 10 + FS_TAG * 0.8
            text(f"tag {tag}", mx, ty, tag, FS_TAG, "middle", cls)
    # Clear width: a dimension across the exit, beyond its tag.
    (x0, y0, _), (x1, y1, _) = places["exit"]["points"]
    ux, uy = _outward(world, "exit")
    off = 36
    a = (px(x0) + off * ux, py(y0) - off * uy)
    b = (px(x1) + off * ux, py(y1) - off * uy)
    body.append(
        f'<line class="dim" x1="{f(a[0], 1)}" y1="{f(a[1], 1)}" x2="{f(b[0], 1)}" y2="{f(b[1], 1)}"/>'
    )
    nx, ny = ux * 5, -uy * 5
    for cx, cy in (a, b):
        body.append(
            f'<line class="dim" x1="{f(cx - nx, 1)}" y1="{f(cy - ny, 1)}" '
            f'x2="{f(cx + nx, 1)}" y2="{f(cy + ny, 1)}"/>'
        )
    clear_text = f"{f(d['clear_width'])} m clear"
    end = max((a, b), key=lambda q: q[0])
    text("dim clear", end[0] + 8, end[1] + FS_DIM * 0.35, clear_text, FS_DIM, cls="dimtext")
    # Spawns: filled yaw arrows with a halo; labels in a row below the plan, with leaders.
    bottom = py(ymin)
    label_row = bottom + 14 + FS_LABEL
    for p in spawns:
        x, v, _ = p["position"]
        sx, sy = px(x), py(v)
        yaw = math.radians(p["yaw_deg"])
        ux, uy = math.cos(yaw), -math.sin(yaw)
        tip = (sx + 30 * ux, sy + 30 * uy)
        base = (sx + 6 * ux, sy + 6 * uy)
        nx, ny = -uy, ux
        neck = (sx + 20 * ux, sy + 20 * uy)
        poly = [
            (base[0] + 3 * nx, base[1] + 3 * ny),
            (neck[0] + 3 * nx, neck[1] + 3 * ny),
            (neck[0] + 9 * nx, neck[1] + 9 * ny),
            tip,
            (neck[0] - 9 * nx, neck[1] - 9 * ny),
            (neck[0] - 3 * nx, neck[1] - 3 * ny),
            (base[0] - 3 * nx, base[1] - 3 * ny),
        ]
        body.append(
            '<polygon class="yaw" points="'
            + " ".join(f"{f(q, 1)},{f(r, 1)}" for q, r in poly)
            + '"/>'
        )
        body.append(f'<circle class="spawn" cx="{f(sx, 1)}" cy="{f(sy, 1)}" r="6"/>')
        label = (
            f"{p['name']} ({f(p['position'][0])}, {f(p['position'][1])}) · "
            f"yaw {f(p['yaw_deg'], 0)}°"
        )
        w = text_width(label, FS_LABEL)
        lx = min(max(sx - w / 2, PAD), VIEW_W - PAD - w)
        body.append(
            f'<line class="leader" x1="{f(sx, 1)}" y1="{f(sy, 1)}" '
            f'x2="{f(sx, 1)}" y2="{f(label_row - FS_LABEL, 1)}"/>'
        )
        text("spawn " + p["name"], lx, label_row, label)
        label_row += FS_LABEL + 8
    # livingproof-world/0.4 feature key: one line per new geometry item and elevated place.
    key = feature_key(world)
    if key:
        label_row += 10
        text(
            "feature key title",
            PAD,
            label_row,
            "Raised and inclined geometry (heights above the floor top, z = 0)",
            cls="muted",
        )
        label_row += FS_LABEL + 6
        for i, (role, line) in enumerate(key):
            col = i % 2
            if i and col == 0:
                label_row += FS_LABEL + 6
            kx = PAD + col * (VIEW_W - 2 * PAD) / 2
            shape = FEATURE_LEGEND.get(
                role, '<rect class="elevated" x="{x}" y="{y0}" width="16" height="8"/>'
            )
            body.append(shape.format(x=f(kx, 1), y0=f(label_row - 9, 1)))
            text("feature key " + line, kx + 22, label_row, line)
        label_row += FS_LABEL + 8
    # Footer: axis glyph and the route length.
    ay = label_row + 28
    ax = PAD + 4
    body.append(
        f'<line class="axis" x1="{f(ax, 1)}" y1="{f(ay, 1)}" x2="{f(ax + 22, 1)}" y2="{f(ay, 1)}"/>'
    )
    body.append(
        f'<line class="axis" x1="{f(ax, 1)}" y1="{f(ay, 1)}" x2="{f(ax, 1)}" y2="{f(ay - 22, 1)}"/>'
    )
    body.append(
        f'<polygon class="axishead" points="{f(ax + 28, 1)},{f(ay, 1)} {f(ax + 21, 1)},{f(ay - 4, 1)} '
        f'{f(ax + 21, 1)},{f(ay + 4, 1)}"/>'
    )
    body.append(
        f'<polygon class="axishead" points="{f(ax, 1)},{f(ay - 28, 1)} {f(ax - 4, 1)},{f(ay - 21, 1)} '
        f'{f(ax + 4, 1)},{f(ay - 21, 1)}"/>'
    )
    text("axis x", ax + 31, ay + 4, "+x")
    text("axis y", ax + 7, ay - 24, "+y")
    length_text = f"{route['name']}: {f(_route_length(route))} m from entrance to exit"
    text("dim route", VIEW_W / 2, ay + 4, length_text, FS_DIM, "middle", "dimtext")
    return {"body": body, "boxes": boxes, "height": math.ceil(ay + 4 + PAD)}


def _has_features(world: dict) -> bool:
    return any(g.get("role") in validate.geo.NEW_ROLES for g in world["geometry"]) or any(
        p.get("z", 0.0) > 0 for p in world["places"]
    )


def render_svg(world: dict, mode: str = "auto") -> str:
    lay = layout(world)
    sid = f"{world['id']}-{world['content_version'].replace('.', '-')}"
    has_features = _has_features(world)
    halo_tags = (
        has_features and world.get("specification", {}).get("world_contract_revision") == "0.6.0"
    )
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {VIEW_W} {lay["height"]}" '
            f'width="{VIEW_W}" height="{lay["height"]}" role="img" '
            f'aria-labelledby="{sid}-title {sid}-desc">'
        ),
        (
            f'<title id="{sid}-title">{esc(world["title"])}, {esc(world["id"])} '
            f"{esc(world['content_version'])}: top-down diagram</title>"
        ),
        f'<desc id="{sid}-desc">{esc(describe(world))}</desc>',
        _style(mode, has_features, halo_tags=halo_tags),
        *lay["body"],
        "</svg>",
    ]
    return "\n".join(out) + "\n"


def contrast(a: str, b: str) -> float:
    def lum(hex_colour):
        rgb = [int(hex_colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]

    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def coords(p: dict) -> str:
    def pt(v):
        return "(" + ", ".join(f(c) for c in v) + ")"

    if p["type"] == "segment":
        return f"{pt(p['points'][0])} to {pt(p['points'][1])}; reference {pt(p['reference'])}"
    if p["type"] == "region":
        return f"x = [{f(p['x'][0])}, {f(p['x'][1])}], y = [{f(p['y'][0])}, {f(p['y'][1])}]"
    if p["type"] == "polyline":
        return " → ".join(pt(v) for v in p["points"])
    return f"{pt(p['position'])}, yaw {f(p['yaw_deg'], 1)}°"


def read_notes(directory: Path) -> dict[str, str]:
    path = directory / "notes.md"
    if not path.is_file():
        raise SystemExit(f"{path.relative_to(ROOT)}: missing (hand-written README sections)")
    parts = re.split(r"^## (.+)$", path.read_text(), flags=re.MULTILINE)
    notes = {parts[i].strip(): parts[i + 1].strip() for i in range(1, len(parts), 2)}
    missing = [s for s in NOTE_SECTIONS if not notes.get(s)]
    if missing:
        raise SystemExit(f"{path.relative_to(ROOT)}: missing section(s) {missing}")
    return notes


def render_readme(world: dict, notes: dict[str, str]) -> str:
    d = world["dimensions"]
    spec = world["specification"]
    if world["format"] == validate.STRAIGHT:
        floor = next(g for g in world["geometry"] if g["role"] == "floor")
        floor_length = floor["size"][0]
        if abs(floor_length - d["length"]) <= validate.EPS:
            length_rows = [("Length (floor and walls along +x)", d["length"])]
        else:
            length_rows = [
                ("Length (walls along +x)", d["length"]),
                ("Floor length (along +x)", floor_length),
            ]
        rows = [
            ("Clear width (between inner wall faces)", d["clear_width"]),
            *length_rows,
            ("Wall height (from floor top)", d["wall_height"]),
            ("Wall thickness", d["wall_thickness"]),
            ("Exterior width", d["exterior_width"]),
            ("Floor thickness", d["floor_thickness"]),
        ]
        passage = (
            "The shaded dashed region is the usable passage and the dotted\nline its centreline."
        )
    else:
        route = _route(world)
        rows = [
            ("Clear width (between inner wall faces)", d["clear_width"]),
            (f"Route length (`{route['name']}`, entrance to exit)", _route_length(route)),
            ("Wall height (from floor top)", d["wall_height"]),
            ("Wall thickness", d["wall_thickness"]),
            ("Floor thickness", d["floor_thickness"]),
        ]
        regions = [f"`{r['name']}`" for r in world["places"] if r["type"] == "region"]
        passage = (
            f"Each shaded dashed region is a named region ({', '.join(regions)}), and the\n"
            f"dotted line is the route `{route['name']}`."
        )
    dims = "\n".join(f"| {label} | {f(v)} m |" for label, v in rows)
    places = "\n".join(f"| `{p['name']}` | {p['type']} | {coords(p)} |" for p in world["places"])
    assets = world["provenance"]["assets"]
    asset_text = (
        "\n".join(f"- `{a['path']}`: {a['source']} ({a['license']})" for a in assets)
        if assets
        else "No third-party assets."
    )
    frame = world["frame"]
    return Template(TEMPLATE.read_text()).substitute(
        id=world["id"],
        version=world["content_version"],
        title=world["title"],
        description=world["description"],
        spec_url=SPEC_URL.format(**spec),
        spec_repo=spec["repository"],
        spec_tag=spec["tag"],
        spec_commit=spec["commit"],
        document_revision=spec["document_revision"],
        contract_revision=spec["world_contract_revision"],
        purpose=notes["Purpose"],
        dimensions=dims,
        places=places,
        origin=frame["origin"],
        axis_x=frame["axes"]["x"],
        axis_y=frame["axes"]["y"],
        axis_z=frame["axes"]["z"],
        pose=frame["pose"],
        tol_distance=f(world["tolerances"]["distance_m"]),
        tol_angle=f(world["tolerances"]["angle_deg"], 1),
        changelog=notes["Changelog"],
        authors=", ".join(world["provenance"]["authors"]),
        method=world["provenance"]["method"],
        assets=asset_text,
        license=world["license"],
        simulators=notes["Simulator support"],
        alt=describe(world).replace('"', "&quot;"),
        wall_thickness=f(d["wall_thickness"]),
        wall_height=f(d["wall_height"]),
        floor_thickness=f(d["floor_thickness"]),
        passage=passage,
    )


def readme_section_errors(text: str) -> list[str]:
    present = set(re.findall(r"^## (.+)$", text, flags=re.MULTILINE))
    return [f"missing section '{s}'" for s in REQUIRED_SECTIONS if s not in present]


def outputs(directory: Path) -> dict[str, str]:
    world = json.loads((directory / "world.json").read_text())
    if world["format"] in ("livingproof-world/0.3", validate.FORMAT_04):
        from render_traversals import outputs as neutral_outputs

        return neutral_outputs(world, directory)
    return {
        "world.svg": render_svg(world, "auto"),
        "world-light.svg": render_svg(world, "light"),
        "world-dark.svg": render_svg(world, "dark"),
        "README.md": render_readme(world, read_notes(directory)),
    }


def check(directories: list[Path]) -> list[str]:
    errors = []
    for directory in directories:
        rel = directory.relative_to(ROOT)
        readme = directory / "README.md"
        if not readme.is_file():
            errors.append(f"{rel}: missing README.md")
        else:
            errors += [f"{rel}/README.md: {e}" for e in readme_section_errors(readme.read_text())]
        try:
            expected = outputs(directory)
        except SystemExit as exc:
            errors.append(str(exc))
            continue
        for name, text in expected.items():
            path = directory / name
            if path.is_file() and path.read_text() != text:
                errors.append(f"{rel}/{name}: out of date with world.json; run task render")
            elif not path.is_file() and name != "README.md":
                errors.append(f"{rel}: missing {name}; run task render")
    return errors


def world_dirs() -> list[Path]:
    return [p.parent for p in validate.world_files()]


# --- livingproof-world/0.4 geometry overlay ---------------------------------------------

FEATURE_STYLE = (
    ".threshold{fill:url(#hatch-threshold);stroke:var(--amber);stroke-width:1.5}"
    ".coaming{fill:url(#hatch-coaming);stroke:var(--amber);stroke-width:2.5}"
    ".obstacle{fill:url(#hatch-obstacle);stroke:var(--obstacle);stroke-width:1.5}"
    ".step{fill:var(--step);fill-opacity:.35;stroke:var(--step);stroke-width:1.5}"
    ".ramp{fill:url(#hatch-ramp);stroke:var(--ramp);stroke-width:1.5}"
    ".slope{stroke:var(--ramp);stroke-width:2;fill:none}.slopehead{fill:var(--ramp)}"
    ".flabel{font-size:11px;font-weight:700;paint-order:stroke;stroke:var(--bg);stroke-width:3px;"
    "stroke-linejoin:round}"
    ".elevated{fill:var(--step);fill-opacity:.12;stroke:var(--step);stroke-dasharray:3 3}"
)
FEATURE_LEGEND = {
    "threshold": '<rect class="threshold" x="{x}" y="{y0}" width="16" height="8"/>',
    "coaming": '<rect class="coaming" x="{x}" y="{y0}" width="16" height="8"/>',
    "obstacle": '<rect class="obstacle" x="{x}" y="{y0}" width="16" height="8"/>',
    "step": '<rect class="step" x="{x}" y="{y0}" width="16" height="8"/>',
    "ramp": '<rect class="ramp" x="{x}" y="{y0}" width="16" height="8"/>',
}


def _feature_defs() -> str:
    def hatch(pid, colour, lines):
        return (
            f'<pattern id="{pid}" patternUnits="userSpaceOnUse" width="6" height="6">'
            f'<rect width="6" height="6" fill="var(--bg)"/>{lines.format(c=colour)}</pattern>'
        )

    return (
        "<defs>"
        + hatch(
            "hatch-threshold",
            "var(--amber)",
            '<path d="M0,6 L6,0" stroke="{c}" stroke-width="1.5"/>',
        )
        + hatch(
            "hatch-coaming",
            "var(--amber)",
            '<path d="M0,6 L6,0 M0,0 L6,6" stroke="{c}" stroke-width="1.5"/>',
        )
        + hatch(
            "hatch-obstacle",
            "var(--obstacle)",
            '<path d="M0,3 L6,3" stroke="{c}" stroke-width="1.5"/>',
        )
        + hatch(
            "hatch-ramp",
            "var(--ramp)",
            '<path d="M3,0 L3,6" stroke="{c}" stroke-width="1" stroke-opacity=".6"/>',
        )
        + "</defs>"
    )


def _height_label(g: dict) -> str:
    role = g["role"]
    if validate.geo.is_pitched_ramp(g):
        sign = "+" if g["pitch_deg"] > 0 else "-"
        return f"{g['name']} ramp {f(abs(g['pitch_deg']), 1)}° up {sign}{g['axis']}"
    if validate.geo.is_stepped_ramp(g):
        return f"{g['name']} stepped ramp ×{g['steps']} up {g['uphill']}{g['axis']}"
    return f"{g['name']} {role} h {f(validate.geo.top(g))} m"


def draw_features(world, body, boxes, text, px, py, scale, legend_y) -> None:
    """Draw 0.4 thresholds, coamings, obstacles, steps, ramps and elevated regions."""
    geo = validate.geo
    features = [g for g in world["geometry"] if g["role"] in geo.NEW_ROLES]
    if not features and not any(p.get("z", 0.0) > 0 for p in world["places"]):
        return
    body.insert(0, _feature_defs())
    for p in world["places"]:
        if p["type"] == "region" and p.get("z", 0.0) > 0:
            body.append(
                f'<rect class="elevated" x="{f(px(p["x"][0]), 1)}" y="{f(py(p["y"][1]), 1)}" '
                f'width="{f((p["x"][1] - p["x"][0]) * scale, 1)}" '
                f'height="{f((p["y"][1] - p["y"][0]) * scale, 1)}"/>'
            )
    for g in features:
        x0, x1, y0, y1 = geo.plan_footprint(g)
        if geo.is_stepped_ramp(g):
            steps = geo.stepped_ramp_steps(g)
            n = len(steps)
            for k, s in enumerate(steps):
                sx0, sx1, sy0, sy1 = geo.plan_footprint(s)
                body.append(
                    f'<rect class="ramp" fill-opacity="{f(0.25 + 0.75 * (k + 1) / n)}" '
                    f'x="{f(px(sx0), 1)}" y="{f(py(sy1), 1)}" '
                    f'width="{f((sx1 - sx0) * scale, 1)}" height="{f((sy1 - sy0) * scale, 1)}"/>'
                )
        else:
            cls = "ramp" if g["role"] == "ramp" else g["role"]
            body.append(
                f'<rect class="{cls}" data-role="{g["role"]}" x="{f(px(x0), 1)}" y="{f(py(y1), 1)}" '
                f'width="{f((x1 - x0) * scale, 1)}" height="{f((y1 - y0) * scale, 1)}"/>'
            )
        if g["role"] == "ramp":
            # Slope arrow pointing uphill.
            if geo.is_pitched_ramp(g):
                sign = 1 if g["pitch_deg"] > 0 else -1
                axis = g["axis"]
            else:
                sign = 1 if g["uphill"] == "+" else -1
                axis = g["axis"]
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            ux, uy = (sign, 0) if axis == "x" else (0, sign)
            span = (x1 - x0) if axis == "x" else (y1 - y0)
            half = max(span * scale * 0.35, 8)
            ax, ay = px(cx) - ux * half, py(cy) + uy * half
            bx, by = px(cx) + ux * half, py(cy) - uy * half
            body.append(
                f'<line class="slope" x1="{f(ax, 1)}" y1="{f(ay, 1)}" x2="{f(bx, 1)}" y2="{f(by, 1)}"/>'
            )
            nx, ny = -uy, -ux
            hx, hy = ux, -uy
            head = [
                (bx + 6 * hx, by + 6 * hy),
                (bx - 4 * hx + 4 * nx, by - 4 * hy + 4 * ny),
                (bx - 4 * hx - 4 * nx, by - 4 * hy - 4 * ny),
            ]
            body.append(
                '<polygon class="slopehead" points="'
                + " ".join(f"{f(a, 1)},{f(b, 1)}" for a, b in head)
                + '"/>'
            )
        if g["role"] in ("obstacle", "step"):
            # Short tag inside the footprint; the full description is in the feature key.
            tag = f"h {f(geo.top(g))}"
            if (x1 - x0) * scale >= text_width(tag, 11) + 4 and (y1 - y0) * scale >= 14:
                text(
                    "feature " + g["name"],
                    px((x0 + x1) / 2),
                    py((y0 + y1) / 2) + 4,
                    tag,
                    11,
                    "middle",
                    "flabel",
                )


def feature_key(world: dict) -> list[tuple[str, str]]:
    """(role, text) lines describing every 0.4 feature and elevated place."""
    geo = validate.geo
    lines = []
    for g in world["geometry"]:
        if g["role"] not in geo.NEW_ROLES:
            continue
        if geo.is_pitched_ramp(g):
            sign = "+" if g["pitch_deg"] > 0 else "-"
            zs = [geo.pitched_ramp_height(g, p[0], p[1]) for p in geo.pitched_ramp_corners(g)]
            zs = [z for z in zs if z is not None]
            detail = (
                f"pitched ramp {f(abs(g['pitch_deg']), 1)}° rising toward {sign}{g['axis']}, "
                f"top z {f(min(zs))} to {f(max(zs))} m"
            )
        elif geo.is_stepped_ramp(g):
            detail = (
                f"stepped ramp, {g['steps']} steps rising toward {g['uphill']}{g['axis']}, "
                f"top z {f(geo.top(g))} m"
            )
        else:
            sx, sy, _ = g["size"]
            detail = f"{g['role']} {f(sx)} x {f(sy)} m, top z {f(geo.top(g))} m"
        lines.append((g["role"], f"{g['name']}: {detail}"))
    for p in world["places"]:
        if p["type"] == "region":
            z = p.get("z", 0.0)
        elif p["type"] == "pose":
            z = p["position"][2]
        elif p["type"] == "segment":
            z = p["reference"][2]
        else:
            z = max(pt[2] for pt in p["points"])
        if z > 0:
            lines.append(("elevated", f"{p['name']}: {p['type']} on a raised surface, z {f(z)} m"))
    return lines


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv in (["--drafts"], ["--drafts", "--check"]):
        failed = False
        for path in sorted((ROOT / "drafts").glob("*/*/world.json")):
            errors = validate.validate(json.loads(path.read_text()), draft=True)
            if errors:
                print("\n".join(errors), file=sys.stderr)
                failed = True
                continue
            for name, text in outputs(path.parent).items():
                target = path.parent / name
                if "--check" in argv:
                    if not target.is_file() or target.read_text() != text:
                        print(f"{target}: stale or missing", file=sys.stderr)
                        failed = True
                else:
                    target.write_text(text)
        return int(failed)
    if argv == ["--check"]:
        errors = check(world_dirs())
        for e in errors:
            print(e, file=sys.stderr)
        print(f"render check: {'FAIL' if errors else 'OK'} ({len(world_dirs())} world(s))")
        return 1 if errors else 0
    for directory in world_dirs():
        for name, text in outputs(directory).items():
            (directory / name).write_text(text)
        validate.write_manifest(directory)
        print(f"rendered {directory.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
