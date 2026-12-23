"""Local procedural-mesh proposals and validation."""

from __future__ import annotations

import math
import re
from typing import Any

from quest.map_vision import MapVisionResult, OllamaMapVision


MAX_PROPOSALS = 8
MAX_MESH_VERTICES = 256
MAX_MESH_TRIANGLES = 512
MAX_COORDINATE = 2.0
MAX_PARTS = 8
DEFAULT_ASSET_MODEL = "llama3.1:8b-instruct-q4_K_M"
_COLOR = re.compile(r"#[0-9a-fA-F]{6}\Z")


class OllamaAssetGenerator(OllamaMapVision):
    def generate(self, components: list[dict[str, str]]) -> MapVisionResult:
        if not components or len(components) > MAX_PROPOSALS:
            raise ValueError(f"Request between 1 and {MAX_PROPOSALS} missing components")
        return self._generate({
            "model": self.model,
            "format": "json",
            "stream": False,
            "prompt": (
                "Design a simple low-poly procedural 3D prop for each requested scene "
                "component. Return only JSON shaped as "
                '{"proposals":[{"component_id":"exact requested ID","name":"short label",'
                '"parts":[{"type":"box","position":[0,0,0],"size":[1,1,1],'
                '"rotation":[0,0,0],"material":"#RRGGBB"}]}]}. '
                f"Return exactly one proposal per requested component, with 1 to {MAX_PARTS} parts. "
                "Supported part types are box and cylinder. Position and size are local "
                "coordinates; rotation is in degrees around X, Y and Z. Each material "
                "is a six-digit RGB color. All assembled coordinates must be between "
                f"{-MAX_COORDINATE} and {MAX_COORDINATE}. Do not return "
                "code, paths, scripts, textures, or other fields. Geometry should be "
                "a compact recognizable low-poly silhouette.\n\n"
                f"Requested components:\n{components}"
            ),
        })


def validate_proposals(output: dict[str, Any], requested_ids: set[str]) -> list[dict[str, Any]]:
    if set(output) != {"proposals"} or not isinstance(output["proposals"], list):
        raise ValueError("Invalid asset proposal response")
    proposals = output["proposals"]
    if len(proposals) != len(requested_ids) or len(proposals) > MAX_PROPOSALS:
        raise ValueError("Asset model must return one proposal per requested component")
    seen: set[str] = set()
    validated = []
    for proposal in proposals:
        if not isinstance(proposal, dict) or set(proposal) != {"component_id", "name", "parts"}:
            raise ValueError("Invalid procedural part proposal")
        component_id = proposal["component_id"]
        name = proposal["name"]
        mesh = assemble_parts(proposal["parts"])
        if (not isinstance(component_id, str) or component_id not in requested_ids or
            component_id in seen):
            raise ValueError("Asset proposal references an unrequested or duplicate component")
        if not isinstance(name, str) or not name.strip() or len(name) > 80:
            raise ValueError("Invalid procedural mesh name")
        seen.add(component_id)
        validated.append({
            "component_id": component_id,
            "name": name.strip(),
            "mesh": mesh,
        })
    if seen != requested_ids:
        raise ValueError("Asset model omitted a requested component")
    return validated


def assemble_parts(parts: Any) -> dict[str, Any]:
    if not isinstance(parts, list) or not 1 <= len(parts) <= MAX_PARTS:
        raise ValueError("Procedural part count is outside the allowed range")
    vertices: list[list[float]] = []
    triangles: list[list[int]] = []
    materials: list[str] = []
    triangle_materials: list[int] = []
    for part in parts:
        if not isinstance(part, dict) or set(part) != {"type", "position", "size", "rotation", "material"}:
            raise ValueError("Invalid procedural part")
        if part["type"] not in ("box", "cylinder"):
            raise ValueError("Unsupported procedural part type")
        for field in ("position", "size", "rotation"):
            value = part[field]
            if not isinstance(value, list) or len(value) != 3 or any(
                type(item) not in (int, float) or abs(item) > 360 or not math.isfinite(item)
                for item in value
            ):
                raise ValueError("Procedural part transforms must contain three finite numbers")
        if any(value <= 0 or value > 4 for value in part["size"]):
            raise ValueError("Procedural part dimensions must be positive and bounded")
        if any(abs(value) > 360 for value in part["rotation"]):
            raise ValueError("Procedural part rotation must be bounded")
        material = part["material"]
        if not isinstance(material, str) or not _COLOR.fullmatch(material):
            raise ValueError("Procedural part material must be a six-digit RGB value")
        material = material.upper()
        if material not in materials:
            materials.append(material)
        material_index = materials.index(material)
        if part["type"] == "box":
            local = [[x, y, z] for x, y, z in (
                (-.5, -.5, -.5), (.5, -.5, -.5), (.5, .5, -.5), (-.5, .5, -.5),
                (-.5, -.5, .5), (.5, -.5, .5), (.5, .5, .5), (-.5, .5, .5),
            )]
            faces = [[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7],
                     [0, 1, 5], [0, 5, 4], [3, 7, 6], [3, 6, 2],
                     [0, 4, 7], [0, 7, 3], [1, 2, 6], [1, 6, 5]]
        else:
            local = [[.5 * math.cos(i * math.pi / 4), y, .5 * math.sin(i * math.pi / 4)]
                     for y in (-.5, .5) for i in range(8)]
            local += [[0, -.5, 0], [0, .5, 0]]
            faces = []
            for i in range(8):
                j = (i + 1) % 8
                faces.extend([[i, 8 + j, j], [i, 8 + i, 8 + j],
                              [16, i, j], [17, 8 + j, 8 + i]])
        base = len(vertices)
        angles = [math.radians(value) for value in part["rotation"]]
        for point in local:
            x, y, z = [point[i] * part["size"][i] for i in range(3)]
            cx, cy, cz = (math.cos(angle) for angle in angles)
            sx, sy, sz = (math.sin(angle) for angle in angles)
            y, z = y * cx - z * sx, y * sx + z * cx
            x, z = x * cy + z * sy, -x * sy + z * cy
            x, y = x * cz - y * sz, x * sz + y * cz
            vertices.append([x + part["position"][0], y + part["position"][1], z + part["position"][2]])
        triangles.extend([[base + index for index in face] for face in faces])
        triangle_materials.extend([material_index] * len(faces))
    return validate_mesh({"vertices": vertices, "triangles": triangles, "color": materials[0],
                          "materials": materials, "triangle_materials": triangle_materials})


def validate_mesh(mesh: Any) -> dict[str, Any]:
    if not isinstance(mesh, dict) or set(mesh) not in (
        {"vertices", "triangles", "color"},
        {"vertices", "triangles", "color", "materials", "triangle_materials"},
    ):
        raise ValueError("Invalid procedural mesh data")
    vertices = mesh["vertices"]
    triangles = mesh["triangles"]
    color = mesh["color"]
    if not isinstance(vertices, list) or not 3 <= len(vertices) <= MAX_MESH_VERTICES:
        raise ValueError("Procedural mesh vertex count is outside the allowed range")
    clean_vertices = []
    for vertex in vertices:
        if not isinstance(vertex, list) or len(vertex) != 3:
            raise ValueError("Each procedural mesh vertex must have three coordinates")
        if any(type(value) not in (int, float) or abs(value) > MAX_COORDINATE or not math.isfinite(value)
               for value in vertex):
            raise ValueError("Procedural mesh coordinates must be finite and bounded")
        clean_vertices.append([float(value) for value in vertex])
    if not isinstance(triangles, list) or not 1 <= len(triangles) <= MAX_MESH_TRIANGLES:
        raise ValueError("Procedural mesh triangle count is outside the allowed range")
    clean_triangles = []
    for triangle in triangles:
        if (not isinstance(triangle, list) or len(triangle) != 3 or
            any(type(index) is not int or index < 0 or index >= len(vertices) for index in triangle) or
            len(set(triangle)) != 3):
            raise ValueError("Procedural mesh triangle contains invalid indices")
        first, second, third = (clean_vertices[index] for index in triangle)
        ab = [second[index] - first[index] for index in range(3)]
        ac = [third[index] - first[index] for index in range(3)]
        cross = (
            ab[1] * ac[2] - ab[2] * ac[1],
            ab[2] * ac[0] - ab[0] * ac[2],
            ab[0] * ac[1] - ab[1] * ac[0],
        )
        if sum(value * value for value in cross) <= 1e-12:
            raise ValueError("Procedural mesh triangle must have nonzero area")
        clean_triangles.append(list(triangle))
    if not isinstance(color, str) or not _COLOR.fullmatch(color):
        raise ValueError("Procedural mesh color must be a six-digit RGB value")
    result = {"vertices": clean_vertices, "triangles": clean_triangles, "color": color.upper()}
    if "materials" in mesh:
        materials = mesh["materials"]
        assignments = mesh["triangle_materials"]
        if (not isinstance(materials, list) or not 1 <= len(materials) <= MAX_PARTS
            or any(not isinstance(item, str) or not _COLOR.fullmatch(item) for item in materials)
            or not isinstance(assignments, list) or len(assignments) != len(clean_triangles)
            or any(type(item) is not int or item < 0 or item >= len(materials) for item in assignments)
            or color.upper() != materials[0].upper()):
            raise ValueError("Invalid procedural mesh materials")
        result.update(materials=[item.upper() for item in materials], triangle_materials=list(assignments))
    return result
