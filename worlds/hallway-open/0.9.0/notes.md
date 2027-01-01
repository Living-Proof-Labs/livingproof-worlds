## Purpose

Derived from `hallway-open` `0.2.0` (`livingproof-world/0.1`) for [livingproof-worlds #143](https://github.com/Living-Proof-Labs/livingproof-worlds/issues/143).
The floor extends 1.0 m beyond `exit` (to x = +4 m); `entrance` remains a physical `floor-edge`. Walls, `dimensions.length` (the 6.00 m wall span), named places,
route `passage-centreline`, and previously released content versions remain unchanged.

Uses world contract `0.6.0` from [robot-capability-specs v5.8.0](https://github.com/Living-Proof-Labs/robot-capability-specs/releases/tag/v5.8.0)
(`876f0e294edffde5d5a90bbe2204ea0c6122d821`).

World origin `(0, 0, 0)` stays at the centre of the 6.00 m corridor between the walls (unchanged from the source version), while the extended floor box centre shifts to `x = +0.5 m`.

## Changelog

- `0.1.0`: first release, from `specs/worlds/hallways.md` in
  robot-capability-specs v1.3.0.
- `0.2.0`: declares `boundaries`, the region a trial is locked to.
- `0.9.0`: derived from `0.2.0`; extends the floor 1.0 m beyond `exit`
  and declares `exit` as `finish-line` under world contract `0.6.0`.
  `entrance` remains `floor-edge`. Released versions remain unchanged.

## Simulator support

| Simulator | Status | Known differences |
| --- | --- | --- |
| Gazebo | Accepts `finish-line` in `BOUNDARY_KINDS`; unrun for this content version | Static contract validation only here |
| MuJoCo | Must add `finish-line` to `BOUNDARY_KINDS` before adopting this content version | Not yet accepted in `world_shapes.py` |
