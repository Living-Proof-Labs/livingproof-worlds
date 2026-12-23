<!-- SPDX-License-Identifier: Apache-2.0 -->

# Start here

Living Proof Labs worlds supplies versioned, engine-neutral static geometry for
simulator adapters. Start with the [open hallway guide](../worlds/hallway-open/0.1.0/README.md)
and its diagram, then the [corner hallway guide](../worlds/hallway-corner/0.1.0/README.md),
and read [using and adding worlds](../README.md).
This repository contains no robots, controllers, engine conversion or simulation.
Equivalent geometry does not establish equivalent physics or capability results.

## Contracts and related manuals

The [world schema](../schema/world.schema.json) and
[release manifest schema](../schema/release.schema.json) are the actual contracts.
The hallway guide records its specification tag, content version and provenance.
Released world directories are immutable. Existing source and diagram paths are
preserved by this manual build.

Use [Documentation home](https://docs.livingprooflabs.com/) to discover related
manuals, including capability specifications and the MuJoCo and Gazebo adapters.
Simulator evidence belongs to the repository that runs verification; this
manual does not reproduce or certify robot runs.
Current manual, organization-home and source-directory links are navigation
exceptions only; executable dependencies and shared guidance remain pinned.

## Trial boundaries

Every world declares `boundaries`, the floor region a trial is locked to: named wall
and floor edges, one of which is the scenario's exit. See
[trial boundaries](../README.md#trial-boundaries). The bounded worlds are the
[open hallway 0.2.0](../worlds/hallway-open/0.2.0/README.md) and the
[corner hallway 0.3.0](../worlds/hallway-corner/0.3.0/README.md). Directories released
before boundaries existed stay byte-identical.

## World format 0.4

[World format 0.4](../README.md#world-format-04-thresholds-coamings-obstacles-steps-and-ramps)
adds the `threshold`, `coaming`, `obstacle`, `step` and `ramp` geometry roles and lets
places, regions and routes sit on raised surfaces. Its contract is
[`schema/world-0.4.schema.json`](../schema/world-0.4.schema.json). Formats 0.1 to 0.3 and
every released world are unchanged.

## Contribute, help and license

Follow the repository [agent instructions](../AGENTS.md) and
[collaboration-guidelines v7.8.2](https://github.com/Living-Proof-Labs/collaboration-guidelines/tree/v7.8.2),
resolved to `1470bd46deffd62d6badf568996225e56872258a`.
The documentation recipe and brand come from that same released revision.
This focused adoption does not upgrade the baseline tracked by Renovate PR #10.
Submit changes as draft pull requests and obtain independent review before merge.
[Help / report an issue](https://github.com/Living-Proof-Labs/livingproof-worlds/issues)
is the public support path. No dedicated security-reporting route was established
in this review; do not post sensitive reports to public issues.
Original repository content, including this manual tooling, is [Apache-2.0](../LICENSE).
Shared brand attribution and licensing remain in its pinned upstream source.

## Preview

The host needs Git, Docker Compose v2 and Task 3.54.0. Run:

```sh
task setup
task manual:verify
python3 -m http.server --directory artifacts/manual/html 8000
```

Inside the already prepared development container, use
`task -t Taskfile.runtime.yml manual:verify` instead of the host Docker wrapper.
The build fetches only the immutable, checksum-verified shared stylesheet;
dependency installation requires public package access. Review artifacts retain
HTML and individual test results for 14 days, separate from the durable manual.

## Verification

The manual build stages canonical Markdown, world JSON, schemas and diagrams;
it does not regenerate or modify released world content. Contributor commands
are generated using native Task list and summary output, without executing task
bodies. The Version and source page records the exact documentation commit,
build version, dirty-preview status, source hashes, workflow run and attempt.
Local builds use the development label. Pull request builds use the planned
prerelease build version and are never published. Historical rendered manuals
are not maintained; published source tags remain available for older releases.

Manual checks cover local HTML links and fragments, shared branding on every
page, source identity, diagram availability and generated Task reference.
`task verify` separately checks world schemas, geometry, provenance, manifests
and generated world documentation. No software coverage is measured, and no
simulation is run by these documentation checks.

The system test is the separate `system-test` job of Worlds verification. It runs the real
verify and report actions, on the host with the shared Living Proof image, on the walk-hallway
scenario with a G1 robot in MuJoCo in `hallway-open` 0.2.0. The trial reads the world from this checkout
(`tools/system-test/verify.json`) and the scenario evaluator reads it from the same catalog, so a
change to a world is exercised before it is released. `tools/system_test_proof.py` then requires a
PASS verdict and the sha256 of that checkout's `world.json` in the run and in the world copy
the run lists. The job is part of the Repository verification gate. There is no shipped library
API or public application CLI to invent a reference for.

## Publication and remaining acceptance

Expected URL: `https://docs.livingprooflabs.com/livingproof-worlds/`.
This is a deployment target, not a verified live-site claim.
Worlds verification uses the same manual build for pull requests to main, main
pushes and an explicit delivery retry. Main is release-first: world verification
gates the release writer, which tags main first. A main push runs no version
forecast before it; only pull requests and the explicit retry plan a version. Only
when that push published
`v<version>` at the exact commit is the manual built and sealed from the release's
version and commit. Pages verifies the published
stable release, exact current main commit and sealed bytes from that attempt
before delivery. Only the Pages job receives Pages and identity-token write
permissions; it does not check out or run project code.

If delivery fails after a release has been published, retry **Worlds
verification** on **main** with the exact existing release tag. This rebuilds
the same source and version for the new attempt without retagging. A failed-job
only rerun does not reuse an older attempt's build. Without a matching release,
a replay cannot publish.

Prerequisites are Pages configured for GitHub Actions and a `github-pages`
environment restricted to main. No settings are changed by this PR. The existing
Docker Compose development image is used as a local publication-tooling override;
a separately published tooling image is outside this bounded docs change.
Independent review and verification of the user-run preview path remain required.
After authorized merge and deployment, verify HTTPS, source/run identity,
README-to-manual navigation, nested links and reload, desktop/mobile/keyboard
navigation, search and opening a result, and root/source/help/license links.
Then replace the pending README link and ask the directory owner to add the
verified rendered destination. Artifact upload alone is not live acceptance.

## Reusable corner

[Corner hallway 0.2.0](../worlds/hallway-corner/0.2.0/README.md) provides neutral
endpoints, inward spawns and explicit routes in both directions on the same
physical fixture. It pins specs v2.4.0 / contract 0.4.0; consumers must support
world format 0.3. Earlier world content and evidence remain unchanged.
