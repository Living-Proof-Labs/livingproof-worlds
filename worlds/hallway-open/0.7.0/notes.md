<!-- SPDX-License-Identifier: Apache-2.0 -->
# Open hallway 0.7.0

`hallway-open` 0.2.0 with one added real-world feature: a 0.80 m narrow doorway
(robot-capability-specs #222). The floor, side walls, dimensions, trial
boundaries and named places are those of 0.2.0, except `spawn-centre`, which is
omitted because it lies where the added feature stands. Each version adds one
feature only, so scenarios stay single-focus.

## Added geometry

`jamb-left` and `jamb-right` (role `obstacle`, 2.49 m tall, 0.15 m thick along x) leave a 0.80 m clear gap centred on the centreline, at x ∈ [-0.075, 0.075].

Doorway jambs use role `obstacle`: the validator requires the route to keep
`clear_width / 2` from every `wall`, and an obstacle top must be below
`wall_height`, so the jambs are 2.49 m tall. Contacts with them are graded by
the `hazard-contacts` check.

Scenario: Pass through a 0.8 m narrow doorway (`walk-hallway-doorway-80cm`).

## Changelog

- `0.1.0`: first release, from `specs/worlds/hallways.md` in
  robot-capability-specs v1.3.0.
- `0.2.0`: declares `boundaries`, the region a trial is locked to.
- `0.7.0`: format `livingproof-world/0.4`; adds a 0.80 m narrow doorway. Released versions
  0.1.0 and 0.2.0 are unchanged.

## Simulator support

| Simulator | Status | Known differences |
| --- | --- | --- |
| MuJoCo | `livingproof-sim-mujoco` 9.4.0 loads `livingproof-world/0.4`; compiled with the default realization | None recorded |
| Gazebo | `livingproof-sim-gazebo` 2.8.6 supports `livingproof-world/0.4`; not loaded here | None recorded |
