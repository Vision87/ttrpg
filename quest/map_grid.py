"""Validation of model-proposed, source-aligned map geometry."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any


MAX_GRID_EDGE = 128
MAX_GRID_CELLS = 4096
CELL_KINDS = frozenset({"floor", "wall", "door", "water", "obstacle", "void"})


@dataclass(frozen=True)
class MapCell:
    x: int
    y: int
    kind: str
    confidence: float


@dataclass(frozen=True)
class MapGrid:
    width: int
    height: int
    # Pixel coordinates on the associated source image, with a top-left origin.
    bounds: tuple[int, int, int, int]
    cells: tuple[MapCell, ...]
    confidence: float
    status: str = "pending_review"

    def to_dict(self) -> dict[str, Any]:
        return {
            "width": self.width,
            "height": self.height,
            "bounds": list(self.bounds),
            "cells": [asdict(cell) for cell in self.cells],
            "confidence": self.confidence,
            "status": self.status,
        }


def _integer(value: Any, name: str) -> int:
    if type(value) is not int:
        raise ValueError(f"{name} must be an integer")
    return value


def _confidence(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number from 0 to 1")
    if not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError(f"{name} must be a number from 0 to 1")
    return float(value)


def validate_map_grid(output: dict[str, Any], image_width: int, image_height: int) -> MapGrid:
    """Validate untrusted model output; every valid proposal requires review."""
    if not isinstance(output, dict):
        raise ValueError("Map output must be an object")
    image_width = _integer(image_width, "image width")
    image_height = _integer(image_height, "image height")
    if image_width <= 0 or image_height <= 0:
        raise ValueError("Image dimensions must be positive")
    width = _integer(output.get("width"), "grid width")
    height = _integer(output.get("height"), "grid height")
    if not (1 <= width <= MAX_GRID_EDGE and 1 <= height <= MAX_GRID_EDGE):
        raise ValueError("Grid dimensions exceed the supported limits")
    if width * height > MAX_GRID_CELLS:
        raise ValueError("Grid contains too many cells")
    bounds = output.get("bounds")
    if not isinstance(bounds, (list, tuple)) or len(bounds) != 4:
        raise ValueError("Map bounds must contain four pixel coordinates")
    left, top, right, bottom = (
        _integer(value, "map bound") for value in bounds
    )
    if not (0 <= left < right <= image_width and 0 <= top < bottom <= image_height):
        raise ValueError("Map bounds must fit the rendered image")
    confidence = _confidence(output.get("confidence"), "map confidence")
    raw_cells = output.get("cells")
    if not isinstance(raw_cells, list) or len(raw_cells) != width * height:
        raise ValueError("Map must provide exactly one cell for every grid position")
    cells = []
    seen = set()
    for raw in raw_cells:
        if not isinstance(raw, dict):
            raise ValueError("Map cell must be an object")
        x = _integer(raw.get("x"), "cell x")
        y = _integer(raw.get("y"), "cell y")
        if not (0 <= x < width and 0 <= y < height) or (x, y) in seen:
            raise ValueError("Map cells must have unique, in-bounds coordinates")
        kind = raw.get("kind")
        if not isinstance(kind, str) or kind not in CELL_KINDS:
            raise ValueError("Map cell has an unsupported kind")
        cells.append(MapCell(x, y, kind, _confidence(raw.get("confidence"), "cell confidence")))
        seen.add((x, y))
    return MapGrid(width, height, (left, top, right, bottom), tuple(cells), confidence)
