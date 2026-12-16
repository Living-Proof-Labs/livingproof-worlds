# SPDX-License-Identifier: Apache-2.0
"""The released world catalog, read offline from the installed package.

The wheel carries every `worlds/<id>/<version>/` directory byte for byte, copied from this
repository's catalog at build time. Nothing is generated or edited, so
`world_sha256("hallway-open", "0.2.0")` equals the sha256 of that directory's `world.json`.
"""

from __future__ import annotations

import hashlib
import json
import re
from importlib.resources import files
from importlib.resources.abc import Traversable

__all__ = [
    "UnknownWorldError",
    "available_worlds",
    "load_world",
    "world_bytes",
    "world_sha256",
]

_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_VERSION = re.compile(r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)")


class UnknownWorldError(LookupError):
    """The world id or content version is not in the installed catalog."""


def _catalog() -> Traversable:
    return files(__name__).joinpath("worlds")


def _world_file(world_id: str, version: str) -> Traversable:
    # Validate before touching the filesystem: an id or version is a name, never a path.
    if not isinstance(world_id, str) or not _ID.fullmatch(world_id):
        raise UnknownWorldError(f"Unknown world id {world_id!r}")
    if not isinstance(version, str) or not _VERSION.fullmatch(version):
        raise UnknownWorldError(f"Unknown world version {version!r}")
    document = _catalog().joinpath(world_id, version, "world.json")
    if not document.is_file():
        raise UnknownWorldError(f"No world {world_id}@{version} in the installed catalog")
    return document


def world_bytes(world_id: str, version: str) -> bytes:
    """Return the exact bytes of `world.json` for `world_id` at content `version`."""
    return _world_file(world_id, version).read_bytes()


def world_sha256(world_id: str, version: str) -> str:
    """Return the sha256 hex digest of the exact `world.json` bytes."""
    return hashlib.sha256(world_bytes(world_id, version)).hexdigest()


def load_world(world_id: str, version: str) -> dict:
    """Return the parsed world document."""
    return json.loads(world_bytes(world_id, version))


def available_worlds() -> list[tuple[str, str]]:
    """Return every installed `(id, version)`, sorted."""
    found = []
    for world in _catalog().iterdir():
        if not world.is_dir():
            continue
        for release in world.iterdir():
            if release.joinpath("world.json").is_file():
                found.append((world.name, release.name))
    return sorted(found)
