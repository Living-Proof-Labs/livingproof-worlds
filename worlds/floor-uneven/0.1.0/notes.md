<!-- SPDX-License-Identifier: Apache-2.0 -->
# Uneven and cluttered floor 0.1.0

A straight 1.50 m wide walled factory/warehouse corridor (6.00 m long) with two low walkable floor
bumps and three staggered low floor debris blocks (robot-capability-specs #224).

## Added geometry

- `bump-1` (`step`): 0.60 m × 1.50 m × 0.02 m walkable floor plate at x = -0.90 m.
- `bump-2` (`step`): 0.60 m × 1.50 m × 0.03 m walkable floor plate at x = +0.60 m.
- `debris-1` (`obstacle`): 0.18 m × 0.18 m × 0.06 m block at (-1.65, -0.48).
- `debris-2` (`obstacle`): 0.20 m × 0.20 m × 0.06 m block at (-0.15, +0.45).
- `debris-3` (`obstacle`): 0.22 m × 0.20 m × 0.08 m block at (+1.35, -0.45).

Scenario: `walk-floor-uneven` (traversal `forward`).

## Changelog

- `0.1.0`: initial release in format `livingproof-world/0.4`.

## Simulator support

| Simulator | Status | Known differences |
| --- | --- | --- |
| MuJoCo | `livingproof-sim-mujoco` 9.4.0 loads `livingproof-world/0.4`; compiled with the default realization | None recorded |
| Gazebo | `livingproof-sim-gazebo` 2.8.6 supports `livingproof-world/0.4`; not loaded here | None recorded |
