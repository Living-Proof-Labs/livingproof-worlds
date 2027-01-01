<!-- SPDX-License-Identifier: Apache-2.0 -->
# Straight flight of stairs 0.2.0

A straight 1.50 m wide walled stairwell (6.00 m long) with four 0.17 m risers, three 0.28 m treads,
and a 0.68 m elevated top landing (robot-capability-specs #224). All stairs and the landing are
pure axis-aligned `step` boxes standing on the floor.

## Added geometry

- `stair-1` (`step`): 0.28 m tread × 1.50 m wide × 0.17 m tall, x ∈ [-0.42, -0.14].
- `stair-2` (`step`): 0.28 m tread × 1.50 m wide × 0.34 m tall, x ∈ [-0.14, +0.14].
- `stair-3` (`step`): 0.28 m tread × 1.50 m wide × 0.51 m tall, x ∈ [+0.14, +0.42].
- `landing-top` (`step`): 3.58 m long × 1.50 m wide × 0.68 m tall, x ∈ [+0.42, +4.00] (extended +1.00 m beyond `end-top`).

Scenarios: `climb-stairs-straight` (traversal `ascent`) and `descend-stairs-straight` (traversal `descent`).


## Supported finish lines (0.2.0)

Derived from `stairs-straight` `0.1.0` for [livingproof-worlds #143](https://github.com/Living-Proof-Labs/livingproof-worlds/issues/143).
The floor extends 1.0 m beyond both finish lines (to x = ±4 m) and `landing-top` extends 1.0 m beyond `end-top` (to x = +4 m, top z = 0.68 m). Walls, other geometry, places, routes, traversals, and previously
released content versions remain unchanged.

Uses world contract `0.6.0` from [robot-capability-specs v5.8.0](https://github.com/Living-Proof-Labs/robot-capability-specs/releases/tag/v5.8.0)
(`876f0e294edffde5d5a90bbe2204ea0c6122d821`).

Note: `end-top` sits on the elevated `landing-top` (`role: step`). `livingproof-worlds` validates 1.0 m outward support on both the level `floor` (contract `0.6.0`) and `landing-top` at the finish elevation; `robot-capability-specs` v5.8.0 `tooling/world-layout.mjs` checks only `role: floor` at `z = 0`.

## Changelog

- `0.1.0`: initial release in format `livingproof-world/0.4`.
- `0.2.0`: derived from `0.1.0`; the floor extends 1.0 m beyond both finish lines (to x = ±4 m) and `landing-top` extends 1.0 m beyond `end-top` (to x = +4 m, top z = 0.68 m) and declares finish boundary edges `end-bottom`, `end-top` as `finish-line` under world contract `0.6.0`. Previously released versions are unchanged.

## Simulator support

| Simulator | Status | Known differences |
| --- | --- | --- |
| Gazebo | Accepts `finish-line` in `BOUNDARY_KINDS`; unrun for this content version | Static contract validation only here |
| MuJoCo | Must add `finish-line` to `BOUNDARY_KINDS` before adopting this content version | Not yet accepted in `world_shapes.py` |
