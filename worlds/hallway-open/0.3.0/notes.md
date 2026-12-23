<!-- SPDX-License-Identifier: Apache-2.0 -->
# Open hallway 0.3.0

`hallway-open` 0.2.0 with one added real-world feature: a 0.30 m coaming across the passage
(robot-capability-specs #222). The floor, side walls, dimensions, trial
boundaries and named places are those of 0.2.0, except `spawn-centre`, which is
omitted because it lies where the added feature stands. Each version adds one
feature only, so scenarios stay single-focus.

## Added geometry

`coaming` 0.30 m tall × 0.10 m thick across the full 1.50 m clear width, centred at x = 0, standing on the floor.

Scenario: Step over the 30 cm submarine-doorway coaming (`walk-hallway-coaming-step-over`).

## Changelog

- `0.1.0`: first release, from `specs/worlds/hallways.md` in
  robot-capability-specs v1.3.0.
- `0.2.0`: declares `boundaries`, the region a trial is locked to.
- `0.3.0`: format `livingproof-world/0.4`; adds a 0.30 m coaming across the passage. Released versions
  0.1.0 and 0.2.0 are unchanged.

## Simulator support

| Simulator | Status | Known differences |
| --- | --- | --- |
| MuJoCo | `livingproof-sim-mujoco` 9.4.0 loads `livingproof-world/0.4`; compiled with the default realization | None recorded |
| Gazebo | `livingproof-sim-gazebo` 2.8.6 supports `livingproof-world/0.4`; not loaded here | None recorded |
