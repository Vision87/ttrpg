"""Bounded extraction of reviewable map candidates from adventure PDFs."""

from __future__ import annotations

import math
from dataclasses import dataclass
from io import BytesIO
from typing import Any

from PIL import Image, ImageChops, ImageStat

from quest.map_grid import MAX_GRID_CELLS, MAX_GRID_EDGE, validate_map_grid
from quest.map_vision import MapVisionError, OllamaMapVision
from quest.pdf_map_renderer import pages_with_visual_content, render_pdf_pages


MAX_REGIONS_PER_PAGE = 8
MAX_LOCATIONS = 64
MAX_CELLS_PER_REQUEST = 128


@dataclass(frozen=True)
class MapCandidate:
    page_number: int
    name: str
    page_bounds: tuple[int, int, int, int]
    image: bytes
    width: int
    height: int
    grid_hint: dict[str, Any] | None
    grid: dict[str, Any] | None
    issue: str | None
    provider: str
    model: str


def _axis_lines(gray: Image.Image, vertical: bool, *, inverted: bool) -> list[int]:
    size = gray.width if vertical else gray.height
    scores = []
    for index in range(size):
        box = (index, 0, index + 1, gray.height) if vertical else (0, index, gray.width, index + 1)
        mean = ImageStat.Stat(gray.crop(box)).mean[0]
        scores.append(255.0 - mean if inverted else mean)
    mean = sum(scores) / len(scores)
    deviation = math.sqrt(sum((score - mean) ** 2 for score in scores) / len(scores))
    threshold = max(mean + deviation * 1.2, 2.0)
    peaks: list[int] = []
    group: list[int] = []
    for index, score in enumerate(scores + [0.0]):
        if score >= threshold:
            group.append(index)
        elif group:
            peaks.append(max(group, key=lambda value: scores[value]))
            group = []
    return peaks


def _regular_lines(peaks: list[int]) -> tuple[int, int, int] | None:
    if len(peaks) > 128:
        return None
    best: tuple[int, int, int] | None = None
    spacings = set()
    for index, left in enumerate(peaks):
        for offset, right in enumerate(peaks[index + 1:index + 9], 1):
            spacing = (right - left) / offset
            if 4 <= spacing <= 200:
                spacings.add(round(spacing * 20) / 20)
    for start_index, start in enumerate(peaks):
        for spacing in spacings:
            matches = [start]
            for peak in peaks[start_index + 1:]:
                multiple = round((peak - start) / spacing)
                if multiple >= 1 and abs(peak - start - multiple * spacing) <= max(1.5, spacing * 0.1):
                    matches.append(peak)
            if len(matches) < 5:
                continue
            count = round((matches[-1] - start) / spacing)
            if count > MAX_GRID_EDGE or len(matches) < count * 0.8:
                continue
            if best is None or count > best[2]:
                best = (start, matches[-1], count)
    return best


def detect_grid_lines(image: Image.Image) -> dict[str, Any] | None:
    """Suggest grid alignment; it is not evidence that any cell is walkable."""
    with image.convert("RGB") as rgb, image.convert("L") as gray:
        red, green, blue = rgb.split()
        try:
            with ImageChops.subtract(green, red) as cyan:
                for plane, inverted in ((gray, True), (cyan, False)):
                    x_lines = _regular_lines(_axis_lines(plane, True, inverted=inverted))
                    y_lines = _regular_lines(_axis_lines(plane, False, inverted=inverted))
                    if x_lines and y_lines and x_lines[2] * y_lines[2] <= MAX_GRID_CELLS:
                        return {
                            "width": x_lines[2],
                            "height": y_lines[2],
                            "bounds": [x_lines[0], y_lines[0], x_lines[1], y_lines[1]],
                        }
        finally:
            red.close()
            green.close()
            blue.close()
    return None


def _regions(output: dict[str, Any], width: int, height: int) -> list[tuple[str, tuple[int, int, int, int]]]:
    regions = output.get("regions")
    if not isinstance(regions, list) or len(regions) > MAX_REGIONS_PER_PAGE:
        raise ValueError("Map detection returned invalid regions")
    result = []
    for region in regions:
        if not isinstance(region, dict):
            raise ValueError("Map region must be an object")
        name, bounds = region.get("name"), region.get("bounds")
        if not isinstance(name, str) or not name.strip() or len(name) > 160:
            raise ValueError("Map region name is invalid")
        if not isinstance(bounds, list) or len(bounds) != 4 or any(type(value) is not int for value in bounds):
            raise ValueError("Map region bounds are invalid")
        left, top, right, bottom = bounds
        if not (0 <= left < right <= width and 0 <= top < bottom <= height):
            raise ValueError("Map region bounds exceed the page")
        result.append((name.strip(), (left, top, right, bottom)))
    return result


def _extract_grid(vision: OllamaMapVision, png: bytes, hint: dict[str, Any], image_width: int, image_height: int) -> dict[str, Any]:
    width, height = hint["width"], hint["height"]
    cells: list[dict[str, Any]] = []
    rows_per_request = max(1, MAX_CELLS_PER_REQUEST // width)
    for first in range(0, height, rows_per_request):
        last = min(height, first + rows_per_request)
        result = vision.analyze(
            png,
            f"Classify grid cells on this {image_width} by {image_height} pixel map. "
            f"The grid is {width} columns by {height} rows with pixel bounds {hint['bounds']}. "
            f"Only return rows y={first} through y={last - 1}, using global zero-based coordinates. "
            'Return JSON {"cells":[{"x":0,"y":0,"kind":"floor","confidence":0.0}]}. '
            "Include exactly one cell for each requested position. Kinds: floor, wall, door, "
            "water, obstacle, void. Confidence is between 0 and 1. Do not invent uncertain features.",
        )
        chunk = result.output.get("cells")
        if not isinstance(chunk, list) or len(chunk) != width * (last - first):
            raise ValueError(f"Incomplete grid output for rows {first}-{last - 1}")
        if any(not isinstance(cell, dict) or type(cell.get("y")) is not int or not first <= cell["y"] < last for cell in chunk):
            raise ValueError(f"Invalid grid coordinates for rows {first}-{last - 1}")
        cells.extend(chunk)
    output = {**hint, "cells": cells, "confidence": min(cell.get("confidence", -1) for cell in cells if isinstance(cell, dict))}
    return validate_map_grid(output, image_width, image_height).to_dict()


def extract_map_candidates(pdf_data: bytes, vision: OllamaMapVision) -> tuple[list[MapCandidate], list[str]]:
    candidates: list[MapCandidate] = []
    warnings: list[str] = []
    visual_pages = pages_with_visual_content(pdf_data)
    for page in render_pdf_pages(pdf_data):
        if page.page_number not in visual_pages:
            continue
        try:
            detection = vision.analyze(
                page.png,
                "Identify separate tactical map regions, excluding illustrations and text. "
                f"The page is {page.width} pixels wide and {page.height} pixels high. "
                'Return JSON {"regions":[{"name":"short name","bounds":[left,top,right,bottom]}]}. '
                "Use integer pixel coordinates with origin at the top left. Return an empty array if none.",
            )
        except MapVisionError as error:
            warnings.append(f"Page {page.page_number}: {error}")
            break
        try:
            regions = _regions(detection.output, page.width, page.height)
        except ValueError as error:
            warnings.append(f"Page {page.page_number}: {error}; no map regions were selected")
            continue
        with Image.open(BytesIO(page.png)) as page_image:
            for name, bounds in regions:
                if len(candidates) >= MAX_LOCATIONS:
                    warnings.append("Additional map candidates exceed the location limit")
                    return candidates, warnings
                with page_image.crop(bounds) as crop:
                    buffer = BytesIO()
                    crop.save(buffer, format="PNG")
                    png = buffer.getvalue()
                    width, height = crop.size
                    hint = detect_grid_lines(crop)
                grid = None
                issue = None
                if hint is None:
                    issue = "Grid lines could not be detected; define the grid manually"
                else:
                    try:
                        grid = _extract_grid(vision, png, hint, width, height)
                    except (MapVisionError, ValueError, TypeError) as error:
                        issue = f"Grid classification failed: {error}"
                candidates.append(MapCandidate(
                    page.page_number, name, bounds, png, width, height,
                    hint, grid, issue, detection.provider, detection.model,
                ))
    return candidates, warnings
