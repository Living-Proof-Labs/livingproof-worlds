# SPDX-License-Identifier: Apache-2.0
"""Exercise the released manual's workflow guards without contacting GitHub."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SHA = "a" * 40
OTHER = "b" * 40
TAG = "v2.3.4"
RUN = "34"
ATTEMPT = "2"


def workflow(name):
    return yaml.load(
        (ROOT / ".github/workflows" / f"{name}.yml").read_text(), Loader=yaml.BaseLoader
    )


def _step(workflow_name, job, name):
    return next(s for s in workflow(workflow_name)["jobs"][job]["steps"] if s.get("name") == name)


def _run(step, path, **env):
    return subprocess.run(
        ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", step["run"]],
        cwd=path,
        env={**os.environ, **env},
        capture_output=True,
        text=True,
        check=False,
    )


def test_workflow_uses_one_read_only_build_before_writer_and_not_after():
    orchestrator = workflow("verify")
    jobs = orchestrator["jobs"]
    assert set(orchestrator["on"]) == {"push", "pull_request", "merge_group", "workflow_dispatch"}
    assert jobs["version"]["with"]["replay-tag"] == "${{ inputs.release_tag || '' }}"
    assert set(workflow("manual")["on"]) == {"workflow_call", "pull_request"}
    assert set(workflow("manual")["jobs"]) == {"build"}
    assert jobs["manual"]["needs"] == "version"
    assert jobs["manual"]["with"]["version"] == "${{ needs.version.outputs.semver-version }}"
    assert jobs["manual"]["permissions"] == {"contents": "read"}
    # Release-first (#57): verify gates the release; manual-release builds after it.
    assert set(jobs["release"]["needs"]) == {"verify"}
    assert set(jobs["deploy"]["needs"]) == {
        "version",
        "manual",
        "manual-release",
        "release",
        "publish",
    }
    assert jobs["release"]["with"] == {"draft-release": "true"}
    assert "github.event_name == 'push'" in jobs["release"]["if"]
    assert set(jobs["manual-release"]["needs"]) == {"release", "publish"}
    assert jobs["manual-release"]["with"]["version"] == "${{ needs.release.outputs.version }}"
    assert "needs.publish.result == 'success'" in jobs["deploy"]["if"]
    assert "needs.release.result == 'success'" in jobs["deploy"]["if"]
    assert "github.event_name == 'workflow_dispatch'" in jobs["deploy"]["if"]
    assert "needs.release.result == 'skipped'" in jobs["deploy"]["if"]
    for producer in ("manual", "manual-release"):
        assert f"needs.{producer}.outputs.artifact-run-id == github.run_id" in jobs["deploy"]["if"]
        assert (
            f"needs.{producer}.outputs.artifact-attempt == github.run_attempt"
            in jobs["deploy"]["if"]
        )
    assert all("actions/checkout" not in step.get("uses", "") for step in jobs["deploy"]["steps"])


@pytest.mark.parametrize(
    "run,attempt,commit,ok",
    [
        (RUN, ATTEMPT, SHA, True),
        ("9", ATTEMPT, SHA, False),
        (RUN, "1", SHA, False),
        (RUN, ATTEMPT, OTHER, False),
    ],
)
def test_plan_matches_event_checkout_and_attempt(tmp_path, run, attempt, commit, ok):
    git = tmp_path / "git"
    git.write_text(f'#!/bin/sh\n[ "$*" = "rev-parse HEAD" ] || exit 25\n echo {SHA}\n')
    git.chmod(0o755)
    step = _step("manual", "build", "Require the exact shared version plan for this attempt")
    result = _run(
        step,
        tmp_path,
        PATH=f"{tmp_path}:{os.environ['PATH']}",
        SOURCE_COMMIT=commit,
        MANUAL_VERSION="2.3.4",
        EVENT_COMMIT=SHA,
        GITHUB_RUN_ID=RUN,
        GITHUB_RUN_ATTEMPT=ATTEMPT,
        PLAN_RUN=run,
        PLAN_ATTEMPT=attempt,
    )
    assert (result.returncode == 0) == ok, result


@pytest.mark.parametrize(
    ("kind", "ok"),
    [
        ("lightweight", True),
        ("annotated", True),
        ("bare", False),
        ("no-tag", False),
        ("other-commit", False),
        ("other-version", False),
        ("draft", False),
        ("prerelease", False),
        ("not-published", False),
    ],
)
def test_exact_stable_release_gate(tmp_path, kind, ok):
    git, gh = tmp_path / "git", tmp_path / "gh"
    git.write_text(
        "#!/bin/bash\n"
        '[[ "$*" == "-c credential.helper= ls-remote --exit-code '
        "https://github.com/Living-Proof-Labs/livingproof-worlds.git refs/tags/v2.3.4 "
        'refs/tags/v2.3.4^{}" ]] || exit 40\n'
        '[ "$MOCK_TAGS" != "" ] || exit 2\n'
        'printf "%s\\n" "$MOCK_TAGS"\n'
    )
    gh.write_text(
        '#!/bin/sh\n[ "$*" = "api repos/Living-Proof-Labs/livingproof-worlds/releases/tags/v2.3.4" ] '
        '|| exit 41\n[ "$MOCK_RELEASE" != "" ] || exit 1\nprintf "%s\\n" "$MOCK_RELEASE"\n'
    )
    git.chmod(0o755)
    gh.chmod(0o755)
    ref = f"refs/tags/{TAG}"
    refs = f"{SHA}\t{ref}"
    release = {"tag_name": TAG, "draft": False, "prerelease": False, "published_at": "2026-11-22"}
    if kind == "annotated":
        refs = f"{OTHER}\t{ref}\n{SHA}\t{ref}^{{}}"
    elif kind in {"no-tag", "other-commit"}:
        refs = "" if kind == "no-tag" else f"{OTHER}\t{ref}"
    elif kind == "draft":
        release["draft"] = True
    elif kind == "prerelease":
        release["prerelease"] = True
    elif kind == "not-published":
        release["published_at"] = None
    result = _run(
        _step(
            "verify",
            "deploy",
            "Independently require the published stable release at the exact commit",
        ),
        tmp_path,
        PATH=f"{tmp_path}:{os.environ['PATH']}",
        CANDIDATE=SHA,
        GITHUB_SHA=SHA,
        VERSION="2.3.5" if kind == "other-version" else "2.3.4",
        RELEASE_TAG=TAG,
        MOCK_TAGS=refs,
        MOCK_RELEASE="" if kind == "bare" else json.dumps(release),
    )
    assert (result.returncode == 0) == ok, result


@pytest.mark.parametrize(
    "kind", ["verified", "changed-byte", "extra-file", "stale-attempt", "other-digest"]
)
def test_seal_then_check_transported_bytes(tmp_path, kind):
    site = tmp_path / "artifacts/manual/html"
    site.mkdir(parents=True)
    (site / "index.html").write_text("manual\n")
    (site / ".nojekyll").touch()
    (site / "build.json").write_text(
        json.dumps(
            {
                "source_commit": SHA,
                "source_dirty": False,
                "edition": "release",
                "version": TAG[1:],
                "run_id": RUN,
                "run_attempt": ATTEMPT,
            }
        )
    )
    outputs = tmp_path / "outputs"
    seal = _run(
        _step("manual", "build", "Seal the verified manual bytes for this attempt"),
        tmp_path,
        SOURCE_COMMIT=SHA,
        MANUAL_VERSION=TAG[1:],
        GITHUB_RUN_ID=RUN,
        GITHUB_RUN_ATTEMPT=ATTEMPT,
        GITHUB_OUTPUT=str(outputs),
    )
    assert seal.returncode == 0, seal
    recorded = dict(row.split("=", 1) for row in outputs.read_text().splitlines())
    assert recorded | {"digest": ""} == {
        "commit": SHA,
        "version": TAG[1:],
        "run-id": RUN,
        "attempt": ATTEMPT,
        "digest": "",
    }
    shutil.copytree(site.parent, tmp_path / "verified-manual")
    delivered = tmp_path / "verified-manual/html"
    if kind == "changed-byte":
        (delivered / "index.html").write_text("different manual\n")
    elif kind == "extra-file":
        (delivered / "unexpected.html").touch()
    transport = _run(
        _step("verify", "deploy", "Verify transport and package only the sealed HTML"),
        tmp_path,
        CANDIDATE=SHA,
        VERSION=TAG[1:],
        GITHUB_RUN_ID=RUN,
        GITHUB_RUN_ATTEMPT="3" if kind == "stale-attempt" else ATTEMPT,
        RUNNER_TEMP=str(tmp_path),
        GITHUB_OUTPUT=str(tmp_path / "package-outputs"),
        DIGEST="0" * 64 if kind == "other-digest" else recorded["digest"],
    )
    assert (transport.returncode == 0) == (kind == "verified"), transport
    if kind == "verified":
        artifact = tmp_path / "artifact.tar"
        assert (tmp_path / "package-outputs").read_text() == (
            "tar-sha256=" + hashlib.sha256(artifact.read_bytes()).hexdigest() + "\n"
        )
        with tarfile.open(artifact) as package:
            assert sorted(package.getnames()) == [
                ".",
                "./.nojekyll",
                "./build.json",
                "./index.html",
            ]


def test_pages_artifact_readback_checks_both_runtime_routes_with_bounded_retries():
    deploy = workflow("verify")["jobs"]["deploy"]
    assert deploy["permissions"] == {
        "contents": "read",
        "actions": "read",
        "pages": "write",
        "id-token": "write",
    }
    steps = deploy["steps"]
    assert steps[-1]["name"] == "Deploy verified manual"
    assert steps[-4]["name"] == "Require matching ID and name readback of the exact tar"
    upload = next(step for step in steps if step.get("id") == "pages-artifact")
    shared_deploy = "Living-Proof-Labs/living-proof-labs.github.io/.github/actions/deploy-pages@"
    assert steps[-1]["uses"].startswith(shared_deploy)
    assert not steps[-1]["uses"].startswith("actions/deploy-pages@")
    assert _step("verify", "deploy", "Require a valid Pages artifact ID") in steps
    for route, selector, expected in [
        ("id", "artifact-ids", "${{ steps.pages-artifact.outputs.artifact-id }}"),
        ("name", "name", upload["with"]["name"]),
    ]:
        first = next(step for step in steps if step.get("id") == f"pages-{route}-first")
        retry = next(step for step in steps if step.get("id") == f"pages-{route}-retry")
        assert first["continue-on-error"] == "true"
        assert retry["if"] == f"steps.pages-{route}-first.outcome == 'failure'"
        assert "continue-on-error" not in retry
        assert first["uses"] == retry["uses"] and "download-artifact@" in retry["uses"]
        for step in (first, retry):
            assert set(step["with"]) == {selector, "path"}
            assert step["with"][selector] == expected
        assert first["with"]["path"] != retry["with"]["path"]
        source = steps[-4]["env"][f"{route.upper()}_READBACK"]
        assert f"steps.pages-{route}-first.outcome == 'success'" in source
        assert f"steps.pages-{route}-retry.outputs.download-path" in source


@pytest.mark.parametrize(
    "kind", ["both-exact", "missing", "wrong-id-bytes", "wrong-name-bytes", "name-mismatch"]
)
def test_pages_artifact_runtime_readback_rejects_mismatched_bytes(tmp_path, kind):
    identifier, named = tmp_path / "id", tmp_path / "name"
    expected_name = "github-pages-2"
    id_location = identifier / ("github-pages-1" if kind == "name-mismatch" else expected_name)
    id_location.mkdir(parents=True)
    named.mkdir()
    (id_location / "artifact.tar").write_bytes(b"wrong" if kind == "wrong-id-bytes" else b"sealed")
    if kind != "missing":
        (named / "artifact.tar").write_bytes(b"wrong" if kind == "wrong-name-bytes" else b"sealed")
    result = _run(
        _step("verify", "deploy", "Require matching ID and name readback of the exact tar"),
        tmp_path,
        ID_READBACK=str(identifier),
        NAME_READBACK=str(named),
        EXPECTED_TAR=hashlib.sha256(b"sealed").hexdigest(),
        EXPECTED_NAME=expected_name,
    )
    assert (result.returncode == 0) == (kind == "both-exact"), result


def test_release_bundle_and_pr_preview_restore_contracts():
    manual_yml = (ROOT / ".github/workflows/manual.yml").read_text()
    assert "pr-preview.tar" in manual_yml
    assert "name: pr-preview-site" in manual_yml

    verify_yml = (ROOT / ".github/workflows/verify.yml").read_text()
    expected_name = (
        "github-pages-${{ env.RELEASE_TAG }}-${{ env.CANDIDATE }}-"
        "${{ github.run_id }}-${{ github.run_attempt }}"
    )
    assert verify_yml.count(expected_name) == 5
    assert "retention-days: 90" in verify_yml
    assert '.edition == "release"' in verify_yml
    assert "preview-workflow: verify.yml" in verify_yml

    previews_yml = (ROOT / ".github/workflows/manual-previews.yml").read_text()
    publisher_prefix = "Living-Proof-Labs/living-proof-labs.github.io/.github/actions/"
    expected_actions = {
        "manual-previews": {"resolve-latest-release", "build-manual", "publish-pr-previews", "deploy-pages"},
        "verify": {"publish-pr-previews", "deploy-pages"},
    }
    pins = set()
    for name, expected in expected_actions.items():
        seen = set()
        for job in workflow(name)["jobs"].values():
            for step in job.get("steps", []):
                uses = step.get("uses", "")
                if uses.startswith(publisher_prefix):
                    action, _, pin = uses.removeprefix(publisher_prefix).partition("@")
                    assert re.fullmatch(r"[0-9a-f]{40}", pin), uses
                    seen.add(action)
                    pins.add(pin)
        assert seen == expected
    assert len(pins) == 1
    assert "preview-workflow: verify.yml" in previews_yml
    assert "main-dir: artifacts/manual/html" in previews_yml
    assert "release-workflow:" not in previews_yml
    assert "steps.assemble.outputs.published == 'true'" in previews_yml

    build_py = (ROOT / "tools/manual/build.py").read_text()
    assert '"edition": edition' in build_py
