"""Durable publication of explicitly reviewed generated scene assets."""

from __future__ import annotations

import json
import os
import re
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from quest.procedural_assets import validate_mesh
from quest.scene_assets import REQUIRED_RENDERERS


_ASSET_ID = re.compile(r"generated\.[0-9a-f]{32}\Z")
_MATERIALS = {
    "wood": r"\b(?:wood|wooden|timber)\b",
    "stone": r"\b(?:stone|stonework)\b",
    "iron": r"\b(?:iron|wrought iron)\b",
    "steel": r"\bsteel\b",
    "metal": r"\bmetal(?:lic)?\b",
    "gold": r"\b(?:gold|golden)\b",
    "glass": r"\bglass\b",
}
_STYLES = ("gothic", "medieval", "rustic", "modern", "ornate")


def source_attributes(description: str) -> tuple[str | None, str | None]:
    text = description.casefold()
    materials = [name for name, pattern in _MATERIALS.items() if re.search(pattern, text)]
    styles = [name for name in _STYLES if re.search(r"\b" + name + r"\b", text)]
    return (materials[0] if len(materials) == 1 else None,
            styles[0] if len(styles) == 1 else None)


@contextmanager
def library_lock(data_root: Path) -> Iterator[Path]:
    import fcntl

    directory = data_root / "shared-scene-assets"
    if directory.is_symlink():
        raise OSError("Shared asset library cannot be a symbolic link")
    directory.mkdir(parents=True, exist_ok=True)
    lock_path = directory / ".lock"
    if lock_path.is_symlink():
        raise OSError("Shared asset lock cannot be a symbolic link")
    descriptor = os.open(lock_path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield directory
    finally:
        fcntl.flock(descriptor, fcntl.LOCK_UN)
        os.close(descriptor)


def prepare_asset(directory: Path, record: dict[str, Any]) -> None:
    asset_id = record.get("asset_id")
    revision = record.get("revision")
    if not isinstance(asset_id, str) or not _ASSET_ID.fullmatch(asset_id) or revision != 1:
        raise ValueError("Invalid generated asset identity")
    record = {**record, "mesh": validate_mesh(record.get("mesh"))}
    path = directory / f"{asset_id}.{revision}.json"
    pending = directory / f".{asset_id}.{revision}.pending"
    if path.is_symlink() or pending.is_symlink():
        raise OSError("Shared asset records cannot be symbolic links")
    if path.exists():
        existing = json.loads(path.read_text(encoding="utf-8"))
        if existing != record:
            raise ValueError("A different shared asset revision already exists")
        return
    if pending.exists():
        existing = json.loads(pending.read_text(encoding="utf-8"))
        if existing != record:
            raise ValueError("A different pending asset revision already exists")
        return
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory, delete=False) as output:
            temporary = Path(output.name)
            json.dump(record, output, sort_keys=True, indent=2)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, pending)
        directory_fd = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def publish_asset(directory: Path, record: dict[str, Any]) -> None:
    prepare_asset(directory, record)
    asset_id, revision = record["asset_id"], record["revision"]
    path = directory / f"{asset_id}.{revision}.json"
    pending = directory / f".{asset_id}.{revision}.pending"
    if not path.exists():
        os.replace(pending, path)
        directory_fd = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)


def load_shared_assets(directory: Path) -> list[dict[str, Any]]:
    if not directory.exists() or directory.is_symlink():
        return []
    assets: list[dict[str, Any]] = []
    for path in sorted(directory.glob("generated.*.json")):
        if path.is_file() and not path.is_symlink() and not path.name.startswith("."):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
                if (
                    isinstance(record, dict)
                    and isinstance(record.get("asset_id"), str)
                    and _ASSET_ID.fullmatch(record["asset_id"])
                    and record.get("revision") == 1
                    and isinstance(record.get("kind"), str)
                    and isinstance(record.get("renderers"), list)
                    and REQUIRED_RENDERERS.issubset(record["renderers"])
                    and "mesh" in record
                ):
                    record = {**record, "mesh": validate_mesh(record["mesh"])}
                    assets.append(record)
            except Exception:
                continue
    return assets


def match_shared_asset(
    component: dict[str, Any],
    shared_assets: list[dict[str, Any]],
    supported_renderers: frozenset[str] = REQUIRED_RENDERERS,
) -> dict[str, Any] | None:
    if not isinstance(component, dict):
        return None
    comp_kind = component.get("kind", "")
    comp_desc = component.get("description", "")
    comp_mat, comp_style = source_attributes(comp_desc)
    if comp_mat is None:
        return None
    candidates = []
    for asset in shared_assets:
        if not isinstance(asset, dict):
            continue
        if asset.get("kind", "").casefold() != comp_kind.casefold():
            continue
        if asset.get("material") != comp_mat:
            continue
        if asset.get("style") != comp_style:
            continue
        asset_renderers = asset.get("renderers", [])
        if not (REQUIRED_RENDERERS.issubset(asset_renderers) and supported_renderers.issubset(asset_renderers)):
            continue
        if "mesh" not in asset:
            continue
        candidates.append(asset)
    if not candidates:
        return None
    selected = sorted(candidates, key=lambda item: (-item.get("revision", 1), item.get("asset_id", "")))[0]
    return {
        "component_id": component["id"],
        "asset_id": selected["asset_id"],
        "revision": selected["revision"],
        "name": selected.get("name", component["id"]),
        "mesh": validate_mesh(selected["mesh"]),
        "source": "shared",
    }

