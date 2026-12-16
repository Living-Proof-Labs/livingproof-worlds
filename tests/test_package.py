# SPDX-License-Identifier: Apache-2.0
"""The released catalog ships in an installable package (livingproof-worlds#89).

These tests build the real sdist and wheel from this checkout, then install the wheel into a clean
environment with no source tree on its path, so what they prove is what a consumer gets.
"""

import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PRETEND_VERSION = "9.8.7"


def run(*command, **kwargs):
    return subprocess.run(command, check=True, capture_output=True, text=True, **kwargs)


@pytest.fixture(scope="module")
def dist(tmp_path_factory):
    out = tmp_path_factory.mktemp("dist")
    env = {**os.environ, "SETUPTOOLS_SCM_PRETEND_VERSION": PRETEND_VERSION}
    # Isolation off: the build tools come from the locked development group, so no network.
    run(
        "uv", "build", "--no-build-isolation", "--out-dir", str(out), str(ROOT),
        cwd=ROOT, env=env,
    )  # fmt: skip
    return out


def catalog_files():
    return {
        path.relative_to(ROOT).as_posix(): path.read_bytes()
        for path in sorted((ROOT / "worlds").rglob("*"))
        if path.is_file()
    }


def test_wheel_carries_every_world_file_byte_for_byte(dist):
    (wheel,) = dist.glob("*.whl")
    prefix = "livingproof_worlds/"
    with zipfile.ZipFile(wheel) as archive:
        bundled = {
            name.removeprefix(prefix): archive.read(name)
            for name in archive.namelist()
            if name.startswith(prefix + "worlds/")
        }
    assert bundled == catalog_files()


def test_source_archive_carries_every_world_file(dist):
    (sdist,) = dist.glob("*.tar.gz")
    names = run("tar", "-tzf", str(sdist)).stdout.splitlines()
    for relative in catalog_files():
        assert any(name.endswith("/" + relative) for name in names), relative


INSTALLED_CHECK = """
import hashlib, json, sys
import livingproof_worlds as lw

assert "site-packages" in lw.__file__, lw.__file__
digest = hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest()
assert lw.world_sha256("hallway-open", "0.2.0") == digest
assert lw.load_world("hallway-open", "0.2.0") == json.loads(lw.world_bytes("hallway-open", "0.2.0"))
assert ("hallway-open", "0.2.0") in lw.available_worlds()
for bad in [("hallway-open", "9.9.9"), ("nope", "0.2.0"), ("../worlds", "0.2.0"),
            ("hallway-open", "../0.2.0"), ("hallway-open", "0.2"), ("", "")]:
    try:
        lw.world_bytes(*bad)
    except lw.UnknownWorldError:
        continue
    raise SystemExit(f"{bad} did not raise UnknownWorldError")
print("ok")
"""


def test_clean_install_resolves_a_world_offline_with_the_catalog_digest(dist, tmp_path):
    (wheel,) = dist.glob("*.whl")
    venv = tmp_path / "venv"
    run("uv", "venv", "--python", sys.executable, str(venv))
    python = venv / "bin" / "python"
    run("uv", "pip", "install", "--offline", "--no-deps", "--python", str(python), str(wheel))
    catalog = ROOT / "worlds" / "hallway-open" / "0.2.0" / "world.json"
    # -I: no source tree on sys.path and no PYTHONPATH, only the installed wheel.
    result = run(str(python), "-I", "-c", INSTALLED_CHECK, str(catalog), cwd=tmp_path)
    assert result.stdout.strip() == "ok"
