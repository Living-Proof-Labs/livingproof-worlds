<!-- SPDX-License-Identifier: Apache-2.0 -->
# Straight flight of stairs 0.1.0

A straight 1.50 m wide walled stairwell (6.00 m long) with four 0.17 m risers, three 0.28 m treads,
and a 0.68 m elevated top landing (robot-capability-specs #224). All stairs and the landing are
pure axis-aligned `step` boxes standing on the floor.

## Added geometry

- `stair-1` (`step`): 0.28 m tread × 1.50 m wide × 0.17 m tall, x ∈ [-0.42, -0.14].
- `stair-2` (`step`): 0.28 m tread × 1.50 m wide × 0.34 m tall, x ∈ [-0.14, +0.14].
- `stair-3` (`step`): 0.28 m tread × 1.50 m wide × 0.51 m tall, x ∈ [+0.14, +0.42].
- `landing-top` (`step`): 2.58 m long × 1.50 m wide × 0.68 m tall, x ∈ [+0.42, +3.00].

Scenarios: `climb-stairs-straight` (traversal `ascent`) and `descend-stairs-straight` (traversal `descent`).

## Changelog

- `0.1.0`: initial release in format `livingproof-world/0.4`.

## Simulator support

| Simulator | Status | Known differences |
| --- | --- | --- |
| MuJoCo | `livingproof-sim-mujoco` 9.4.0 loads `livingproof-world/0.4`; compiled with the default realization | None recorded |
| Gazebo | `livingproof-sim-gazebo` 2.8.6 supports `livingproof-world/0.4`; not loaded here | None recorded |
