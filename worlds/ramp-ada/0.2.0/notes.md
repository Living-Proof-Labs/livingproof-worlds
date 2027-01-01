<!-- SPDX-License-Identifier: Apache-2.0 -->
# ADA 1:12 ramp 0.2.0

A straight 1.50 m wide walled corridor (8.00 m long) with a 3.60 m pitched ramp at ADA 1:12 slope
(4.76 deg, 8.33% grade) meeting an elevated top landing (robot-capability-specs #224).

## Added geometry

- `ramp-ada` (`ramp`, `box`): 3.60 m long × 1.50 m wide × 0.02 m thick, pitched +4.7636 deg along `+x`, lowest corner at z = 0.
- `landing-top` (`step`): raised top landing meeting the ramp crest at z = 0.3189 m, extending to x = +5.00 m (extended +1.00 m beyond `end-top`).

Scenarios: `walk-ramp-ada-incline` (traversal `ascent`) and `walk-ramp-ada-decline` (traversal `descent`).


## Supported finish lines (0.2.0)

Derived from `ramp-ada` `0.1.0` for [livingproof-worlds #143](https://github.com/Living-Proof-Labs/livingproof-worlds/issues/143).
The floor extends 1.0 m beyond both finish lines (to x = ±5 m) and `landing-top` extends 1.0 m beyond `end-top` (to x = +5 m, top z = 0.318895 m). Walls, other geometry, places, routes, traversals, and previously
released content versions remain unchanged.

Uses world contract `0.6.0` from [robot-capability-specs v5.8.0](https://github.com/Living-Proof-Labs/robot-capability-specs/releases/tag/v5.8.0)
(`876f0e294edffde5d5a90bbe2204ea0c6122d821`).

Note: `end-top` sits on the elevated `landing-top` (`role: step`). `livingproof-worlds` validates 1.0 m outward support on both the level `floor` (contract `0.6.0`) and `landing-top` at the finish elevation; `robot-capability-specs` v5.8.0 `tooling/world-layout.mjs` checks only `role: floor` at `z = 0`.

## Changelog

- `0.1.0`: initial release in format `livingproof-world/0.4`.
- `0.2.0`: derived from `0.1.0`; the floor extends 1.0 m beyond both finish lines (to x = ±5 m) and `landing-top` extends 1.0 m beyond `end-top` (to x = +5 m, top z = 0.318895 m) and declares finish boundary edges `end-bottom`, `end-top` as `finish-line` under world contract `0.6.0`. Previously released versions are unchanged.

## Simulator support

| Simulator | Status | Known differences |
| --- | --- | --- |
| Gazebo | Accepts `finish-line` in `BOUNDARY_KINDS`; unrun for this content version | Static contract validation only here |
| MuJoCo | Must add `finish-line` to `BOUNDARY_KINDS` before adopting this content version | Not yet accepted in `world_shapes.py` |
