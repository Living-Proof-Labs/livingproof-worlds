# SPDX-License-Identifier: Apache-2.0
"""The system-test proof accepts only a run on the catalog's own world bytes."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import system_test_proof as proof

SHA = hashlib.sha256((ROOT / "worlds/hallway-open/0.2.0/world.json").read_bytes()).hexdigest()


def _run(**changes):
    run = {
        "verdict": "PASS",
        "world": {"id": "hallway-open", "version": "0.2.0", "sha256": SHA},
        "artifacts": [{"role": "x-world", "sha256": SHA}],
    }
    return {**run, **changes}


def test_a_run_on_the_catalog_world_passes():
    assert proof.check(_run(), "hallway-open", "0.2.0") == []


@pytest.mark.parametrize(
    "changes",
    [
        {"verdict": "FAIL"},
        {"world": None},
        {"world": {"id": "hallway-open", "version": "0.1.0", "sha256": SHA}},
        {"world": {"id": "hallway-open", "version": "0.2.0", "sha256": "0" * 64}},
        {"artifacts": []},
        {"artifacts": [{"role": "x-world", "sha256": "0" * 64}]},
    ],
)
def test_a_run_that_is_not_the_catalog_world_is_refused(changes):
    assert proof.check(_run(**changes), "hallway-open", "0.2.0")


def test_the_command_reads_run_json_and_sets_the_exit_status(tmp_path, capsys):
    good = tmp_path / "good.json"
    good.write_text(json.dumps(_run()))
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(_run(verdict="FAIL")))
    args = ["--world", "hallway-open", "--version", "0.2.0"]
    assert proof.main([str(good), *args]) == 0
    assert proof.main([str(bad), *args]) == 1
    assert "verdict is 'FAIL'" in capsys.readouterr().err
