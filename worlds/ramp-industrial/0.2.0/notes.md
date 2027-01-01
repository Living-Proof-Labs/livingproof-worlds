<!-- SPDX-License-Identifier: Apache-2.0 -->
# Industrial 1:8 ramp 0.2.0

A straight 1.50 m wide walled corridor (8.00 m long) with a 3.20 m pitched ramp at industrial 1:8
slope (7.13 deg, 12.5% grade) meeting an elevated top landing (robot-capability-specs #224).

## Added geometry

- `ramp-industrial` (`ramp`, `box`): 3.20 m long × 1.50 m wide × 0.02 m thick, pitched +7.1250 deg along `+x`, lowest corner at z = 0.
- `landing-top` (`step`): raised top landing meeting the ramp crest at z = 0.4167 m, extending to x = +5.00 m (extended +1.00 m beyond `end-top`).

Scenarios: `walk-ramp-industrial-incline` (traversal `ascent`) and `hold-ramp-industrial-slope` (traversal `ascent`, 5 s slope hold).


## Supported finish lines (0.2.0)

Derived from `ramp-industrial` `0.1.0` for [livingproof-worlds #143](https://github.com/Living-Proof-Labs/livingproof-worlds/issues/143).
The floor extends 1.0 m beyond both finish lines (to x = ±5 m) and `landing-top` extends 1.0 m beyond `end-top` (to x = +5 m, top z = 0.416757 m). Walls, other geometry, places, routes, traversals, and previously
released content versions remain unchanged.

Uses world contract `0.6.0` from [robot-capability-specs v5.8.0](https://github.com/Living-Proof-Labs/robot-capability-specs/releases/tag/v5.8.0)
(`876f0e294edffde5d5a90bbe2204ea0c6122d821`).

Note: `end-top` sits on the elevated `landing-top` (`role: step`). `livingproof-worlds` validates 1.0 m outward support on both the level `floor` (contract `0.6.0`) and `landing-top` at the finish elevation; `robot-capability-specs` v5.8.0 `tooling/world-layout.mjs` checks only `role: floor` at `z = 0`.

## Changelog

- `0.1.0`: initial release in format `livingproof-world/0.4`.
- `0.2.0`: derived from `0.1.0`; the floor extends 1.0 m beyond both finish lines (to x = ±5 m) and `landing-top` extends 1.0 m beyond `end-top` (to x = +5 m, top z = 0.416757 m) and declares finish boundary edges `end-bottom`, `end-top` as `finish-line` under world contract `0.6.0`. Previously released versions are unchanged.

## Simulator support

| Simulator | Status | Known differences |
| --- | --- | --- |
| Gazebo | Accepts `finish-line` in `BOUNDARY_KINDS`; unrun for this content version | Static contract validation only here |
| MuJoCo | Must add `finish-line` to `BOUNDARY_KINDS` before adopting this content version | Not yet accepted in `world_shapes.py` |
