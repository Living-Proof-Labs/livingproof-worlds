<!-- SPDX-License-Identifier: Apache-2.0 -->
# Open hallway 0.15.0

`hallway-open` 0.2.0 with one added real-world feature: a shipboard watertight doorway
(robot-capability-specs #222). The floor, side walls, dimensions, trial
boundaries and named places are those of 0.2.0, except `spawn-centre`, which is
omitted because it lies where the added feature stands. Each version adds one
feature only, so scenarios stay single-focus.

## Added geometry

`jamb-left` and `jamb-right` (role `obstacle`, 2.49 m tall, 0.15 m thick along x) leave a 0.80 m clear gap, and `coaming` 0.30 m tall × 0.10 m thick spans that gap, all centred at x = 0.

Doorway jambs use role `obstacle`: the validator requires the route to keep
`clear_width / 2` from every `wall`, and an obstacle top must be below
`wall_height`, so the jambs are 2.49 m tall. Contacts with them are graded by
the `hazard-contacts` check.

Scenario: Pass through a shipboard watertight doorway (`walk-hallway-watertight-doorway`).


## Supported finish lines (0.15.0)

Derived from `hallway-open` `0.8.0` for [livingproof-worlds #143](https://github.com/Living-Proof-Labs/livingproof-worlds/issues/143).
The floor extends 1.0 m beyond `exit` (to x = +4 m); `entrance` remains a physical `floor-edge`. Walls, other geometry, places, routes, traversals, and previously
released content versions remain unchanged.

Uses world contract `0.6.0` from [robot-capability-specs v5.8.0](https://github.com/Living-Proof-Labs/robot-capability-specs/releases/tag/v5.8.0)
(`876f0e294edffde5d5a90bbe2204ea0c6122d821`).

World origin `(0, 0, 0)` stays at the centre of the 6.00 m corridor between the walls (unchanged from the source version), while the extended floor box centre shifts to `x = +0.5 m`.

## Changelog

- `0.1.0`: first release, from `specs/worlds/hallways.md` in
  robot-capability-specs v1.3.0.
- `0.2.0`: declares `boundaries`, the region a trial is locked to.
- `0.8.0`: format `livingproof-world/0.4`; adds a shipboard watertight doorway. Released versions
  0.1.0 and 0.2.0 are unchanged.
- `0.15.0`: derived from `0.8.0`; the floor extends 1.0 m beyond `exit` (to x = +4 m); `entrance` remains a physical `floor-edge` and declares finish boundary edge `exit` as `finish-line` under world contract `0.6.0`. Previously released versions are unchanged.

## Simulator support

| Simulator | Status | Known differences |
| --- | --- | --- |
| Gazebo | Accepts `finish-line` in `BOUNDARY_KINDS`; unrun for this content version | Static contract validation only here |
| MuJoCo | Must add `finish-line` to `BOUNDARY_KINDS` before adopting this content version | Not yet accepted in `world_shapes.py` |
