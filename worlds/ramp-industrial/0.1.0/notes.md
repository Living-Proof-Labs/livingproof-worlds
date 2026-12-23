<!-- SPDX-License-Identifier: Apache-2.0 -->
# Industrial 1:8 ramp 0.1.0

A straight 1.50 m wide walled corridor (8.00 m long) with a 3.20 m pitched ramp at industrial 1:8
slope (7.13 deg, 12.5% grade) meeting an elevated top landing (robot-capability-specs #224).

## Added geometry

- `ramp-industrial` (`ramp`, `box`): 3.20 m long × 1.50 m wide × 0.02 m thick, pitched +7.1250 deg along `+x`, lowest corner at z = 0.
- `landing-top` (`step`): raised top landing meeting the ramp crest at z = 0.4167 m, extending to x = +4.00 m.

Scenarios: `walk-ramp-industrial-incline` (traversal `ascent`) and `hold-ramp-industrial-slope` (traversal `ascent`, 5 s slope hold).

## Changelog

- `0.1.0`: initial release in format `livingproof-world/0.4`.

## Simulator support

| Simulator | Status | Known differences |
| --- | --- | --- |
| MuJoCo | `livingproof-sim-mujoco` 9.4.0 loads `livingproof-world/0.4`; compiled with the default realization | None recorded |
| Gazebo | `livingproof-sim-gazebo` 2.8.6 supports `livingproof-world/0.4`; not loaded here | None recorded |
