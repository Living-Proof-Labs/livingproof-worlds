<!-- SPDX-License-Identifier: Apache-2.0 -->
# Uneven and cluttered floor 0.2.0

A straight 1.50 m wide walled factory/warehouse corridor (6.00 m long) with two low walkable floor
bumps and three staggered low floor debris blocks (robot-capability-specs #224).

## Added geometry

- `bump-1` (`step`): 0.60 m × 1.50 m × 0.02 m walkable floor plate at x = -0.90 m.
- `bump-2` (`step`): 0.60 m × 1.50 m × 0.03 m walkable floor plate at x = +0.60 m.
- `debris-1` (`obstacle`): 0.18 m × 0.18 m × 0.06 m block at (-1.65, -0.48).
- `debris-2` (`obstacle`): 0.20 m × 0.20 m × 0.06 m block at (-0.15, +0.45).
- `debris-3` (`obstacle`): 0.22 m × 0.20 m × 0.08 m block at (+1.35, -0.45).

Scenario: `walk-floor-uneven` (traversal `forward`).


## Supported finish lines (0.2.0)

Derived from `floor-uneven` `0.1.0` for [livingproof-worlds #143](https://github.com/Living-Proof-Labs/livingproof-worlds/issues/143).
The floor extends 1.0 m beyond `exit` (to x = +4 m); `entrance` remains a physical `floor-edge`. Walls, other geometry, places, routes, traversals, and previously
released content versions remain unchanged.

Uses world contract `0.6.0` from [robot-capability-specs v5.8.0](https://github.com/Living-Proof-Labs/robot-capability-specs/releases/tag/v5.8.0)
(`876f0e294edffde5d5a90bbe2204ea0c6122d821`).

World origin `(0, 0, 0)` stays at the centre of the 6.00 m corridor between the walls (unchanged from the source version), while the extended floor box centre shifts to `x = +0.5 m`.

## Changelog

- `0.1.0`: initial release in format `livingproof-world/0.4`.
- `0.2.0`: derived from `0.1.0`; the floor extends 1.0 m beyond `exit` (to x = +4 m); `entrance` remains a physical `floor-edge` and declares finish boundary edge `exit` as `finish-line` under world contract `0.6.0`. Previously released versions are unchanged.

## Simulator support

| Simulator | Status | Known differences |
| --- | --- | --- |
| Gazebo | Accepts `finish-line` in `BOUNDARY_KINDS`; unrun for this content version | Static contract validation only here |
| MuJoCo | Must add `finish-line` to `BOUNDARY_KINDS` before adopting this content version | Not yet accepted in `world_shapes.py` |
