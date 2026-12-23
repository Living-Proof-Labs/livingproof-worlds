<!-- SPDX-License-Identifier: Apache-2.0 -->
# ADA 1:12 ramp 0.1.0

A straight 1.50 m wide walled corridor (8.00 m long) with a 3.60 m pitched ramp at ADA 1:12 slope
(4.76 deg, 8.33% grade) meeting an elevated top landing (robot-capability-specs #224).

## Added geometry

- `ramp-ada` (`ramp`, `box`): 3.60 m long × 1.50 m wide × 0.02 m thick, pitched +4.7636 deg along `+x`, lowest corner at z = 0.
- `landing-top` (`step`): raised top landing meeting the ramp crest at z = 0.3189 m, extending to x = +4.00 m.

Scenarios: `walk-ramp-ada-incline` (traversal `ascent`) and `walk-ramp-ada-decline` (traversal `descent`).

## Changelog

- `0.1.0`: initial release in format `livingproof-world/0.4`.

## Simulator support

| Simulator | Status | Known differences |
| --- | --- | --- |
| MuJoCo | `livingproof-sim-mujoco` 9.4.0 loads `livingproof-world/0.4`; compiled with the default realization | None recorded |
| Gazebo | `livingproof-sim-gazebo` 2.8.6 supports `livingproof-world/0.4`; not loaded here | None recorded |
