<!-- SPDX-License-Identifier: Apache-2.0 -->
# Corner hallway 0.4.0

One physical fixture serves both traversal scenarios. It has 1.5 m clear width,
2.5 m wall height, 0.15 m wall thickness and 0.1 m floor thickness. Nothing is
mirrored. Released directories and historical evidence remain unchanged.

Content 0.4.0 extends the two floor boxes of 0.3.0 by 1.0 m beyond both ends:
the floor now reaches x = -4.0 m west and y = 4.0 m north. The trial region stays
at the same vertices, closed by the inner faces of the four walls and the
supported finish lines `end-west` and `end-north`. The true drop-offs are now
1.0 m beyond those lines. A trial still ends the moment the robot's base reaches
or crosses the finish. Walls, places, routes and traversals are unchanged from
0.3.0.

| Traversal | From | Inward spawn | Ordered route | Finish | Travel |
| --- | --- | --- | --- | --- | --- |
| forward | end-west | spawn-west at (-2.5, 0, 0), yaw 0° | route-forward: (-3, 0) → (0, 0) → (0, 3) | end-north | 5.5 m |
| reverse | end-north | spawn-north at (0, 2.5, 0), yaw -90° | route-reverse: (0, 3) → (0, 0) → (-3, 0) | end-west | 5.5 m |

Both complete routes are 6 m. Travel starts 0.5 m inward. Scenarios select the
matching start, route and finish together. No scenarios are created or renamed.

## Dependency and migration

Format 0.3 and content 0.4.0 use specs contract 0.6.0 (supported finish lines; layout 0.2),
published in [robot-capability-specs v5.8.0](https://github.com/Living-Proof-Labs/robot-capability-specs/releases/tag/v5.8.0).
The tag resolves to `876f0e294edffde5d5a90bbe2204ea0c6122d821`.
World content and specs releases are separate; select a published worlds catalog
release containing this content revision.
Checksums for every content file are recorded in [release.json](release.json).

Consumers must explicitly support world format 0.3 and select one traversal's
start, route and finish together. Existing 0.1.0 content remains available with
its historical names and bytes. Do not reinterpret historical evidence using
this new content version. Downstream selection belongs to verification manifests
after the world release; no downstream pins or scenarios change here.

## Authoring and verification

Use existing segment, pose, polyline and region primitives. Read the
[reusable simple worlds guidance](https://docs.livingprooflabs.com/collaboration-guidelines/docs/developer-interface.html#reusable-simple-worlds).
Tests compare physical geometry, route endpoints and equal travel distance, and
reject missing/inconsistent references, headings and placement. These are static
contract checks. Engine execution and robot behavior are unrun; no robot PASS
is claimed.
