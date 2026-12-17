# SPDX-License-Identifier: Apache-2.0
"""Verify CI runs Worlds checks and manual build inside the shared Living Proof image."""

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
SHARED_IMAGE_PATTERN = re.compile(
    r"^ghcr\.io/living-proof-labs/livingproof:"
    r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)-development"
    r"@sha256:[0-9a-f]{64}$"
)
IMAGE_DEFAULT_ENV = {
    "UV_PROJECT_ENVIRONMENT": "/opt/livingproof-dev/venv",
    "UV_CACHE_DIR": "/tmp/livingproof-uv-cache",
}


def _workflow(name: str) -> dict:
    return yaml.load((WORKFLOWS / f"{name}.yml").read_text(), Loader=yaml.BaseLoader)


def _taskfile(name: str) -> dict:
    return yaml.load((ROOT / name).read_text(), Loader=yaml.BaseLoader)


@pytest.mark.parametrize(
    ("workflow_name", "job_name", "expected_targets"),
    [
        ("verify", "verify", ("setup", "verify")),
        ("manual", "build", ("setup", "manual:verify")),
    ],
)
def test_ci_jobs_use_shared_image_and_runtime_taskfile(
    workflow_name: str, job_name: str, expected_targets: tuple[str, ...]
):
    job = _workflow(workflow_name)["jobs"][job_name]
    container = job.get("container")
    assert isinstance(container, dict), f"{workflow_name}.{job_name} must declare container"
    image = container.get("image", "")
    assert SHARED_IMAGE_PATTERN.fullmatch(image), image
    assert container.get("options") == "--user root"
    assert job.get("defaults", {}).get("run", {}).get("shell") == "bash"
    assert int(job.get("timeout-minutes", "0")) > 0

    env = job.get("env") or {}
    for var, default_value in IMAGE_DEFAULT_ENV.items():
        configured = env.get(var, "")
        assert configured, f"{workflow_name}.{job_name} must set {var}"
        assert configured != default_value, f"{workflow_name}.{job_name} must override {var}"

    steps = job["steps"]
    trust_indices = [
        idx
        for idx, step in enumerate(steps)
        if 'git config --global --add safe.directory "$GITHUB_WORKSPACE"' in step.get("run", "")
    ]
    assert trust_indices, f"{workflow_name}.{job_name} must trust $GITHUB_WORKSPACE"

    runtime_tasks = _taskfile("Taskfile.runtime.yml")["tasks"]
    observed_targets = []
    for idx, step in enumerate(steps):
        assert "setup-task" not in step.get("uses", "")
        run_script = step.get("run", "")
        assert "docker " not in run_script
        assert "docker-compose" not in run_script
        assert "run-task.sh" not in run_script
        for raw_line in run_script.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if re.match(r"^(?:exec\s+)?task(?:\s|$)", line):
                assert idx > trust_indices[0], "checkout trust must precede Task commands"
                match = re.fullmatch(
                    r"(?:exec\s+)?task\s+-t\s+Taskfile\.runtime\.yml\s+(\S+)", line
                )
                assert match, f"CI must invoke Taskfile.runtime.yml directly, got: {line!r}"
                target = match.group(1)
                assert target in runtime_tasks, f"missing Taskfile.runtime.yml target: {target}"
                observed_targets.append(target)

    assert tuple(observed_targets) == expected_targets


def test_verify_and_manual_share_exact_pinned_image():
    verify_image = _workflow("verify")["jobs"]["verify"]["container"]["image"]
    manual_image = _workflow("manual")["jobs"]["build"]["container"]["image"]
    assert verify_image == manual_image


def test_compose_uses_shared_image_and_no_dockerfile_exists():
    import json

    assert not (ROOT / "Dockerfile").exists(), "repo-specific Dockerfile must stay deleted"
    compose = yaml.load((ROOT / "compose.yaml").read_text(), Loader=yaml.BaseLoader)
    tooling = compose["services"]["tooling"]
    assert "build" not in tooling
    verify_image = _workflow("verify")["jobs"]["verify"]["container"]["image"]
    assert tooling["image"] == verify_image
    env = tooling.get("environment")
    assert isinstance(env, dict)
    assert env.get("LIVINGPROOF_TOOLING") == "1"
    volumes = tooling.get("volumes") or []
    assert any(
        isinstance(entry, str) and entry.endswith(":/opt/livingproof-dev") for entry in volumes
    ), f"compose tooling must mount persistent /opt/livingproof-dev volume: {volumes!r}"
    for var, default_value in IMAGE_DEFAULT_ENV.items():
        configured = env.get(var, "")
        assert configured, f"compose tooling must set {var}"
        assert configured != default_value, f"compose tooling must override {var}"
        assert configured.startswith("/opt/livingproof-dev/"), (
            f"compose tooling {var} must sit inside /opt/livingproof-dev: {configured!r}"
        )

    devcontainer = json.loads((ROOT / ".devcontainer" / "devcontainer.json").read_text())
    assert devcontainer.get("dockerComposeFile") == "../compose.yaml"
    assert devcontainer.get("service") == "tooling"
    assert "build" not in devcontainer
    assert "image" not in devcontainer
