from io import BytesIO
import base64
import json
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

import pytest
from PIL import Image, ImageDraw
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject

from quest.pdf_map_renderer import (
    MAX_PAGE_EDGE,
    MAX_PAGE_PIXELS,
    MAX_PAGES,
    MAX_PDF_BYTES,
    render_pdf_pages,
)
from quest.map_vision import MapVisionError, MapVisionResult, OllamaMapVision
from quest.map_grid import validate_map_grid
from quest.map_extraction import MapCandidate, detect_grid_lines, extract_map_candidates
from quest.pdf_image_analysis import analyze_pdf_images
from quest.pdf_text_analysis import CHUNK_SIZE, CHUNK_OVERLAP, OllamaTextAnalysis, analyze_pdf_text
from quest.scene_blueprint import assemble_normalized_overview, assemble_scene_blueprint
from quest.blueprint_layout import validate_blueprint_layout
from quest.scene_assets import REQUIRED_RENDERERS, load_scene_assets, scene_readiness
from quest.procedural_assets import OllamaAssetGenerator, validate_proposals
from quest.scene_generation import (
    generate_deterministic_scene_draft,
    generate_location_scene_draft,
    has_spatial_evidence,
    validate_generated_layout,
    validate_scene_geometry,
)


def _pdf_with_pages(*sizes: tuple[int, int]) -> bytes:
    writer = PdfWriter()
    for width, height in sizes:
        writer.add_blank_page(width=width, height=height)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def _pdf_with_vector_map(width: int = 150, height: int = 100, pages: int = 1) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        page = writer.add_blank_page(width=width, height=height)
        stream = DecodedStreamObject()
        stream.set_data(b"0 0 0 RG 10 10 m 90 10 l 90 90 l 10 90 l h S")
        page[NameObject("/Contents")] = writer._add_object(stream)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def _pdf_with_text_only_page() -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=150, height=100)
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 10 80 Td (Ordinary adventure text) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def _pdf_with_inline_raster_page() -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=100, height=100)
    stream = DecodedStreamObject()
    stream.set_data(
        b"q 80 0 0 80 10 10 cm "
        b"BI /W 1 /H 1 /BPC 8 /CS /RGB ID \xff\x00\x00 EI Q"
    )
    page[NameObject("/Contents")] = writer._add_object(stream)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def _analyze_pdf_maps(app, adventure_id):
    status, response = app.handle(
        "POST", f"/api/rulesets/dnd35-core/adventures/{adventure_id}/analyze-maps", {},
    )
    assert status == 200
    return response["adventure"]


def _analyze_images(app, adventure_id):
    status, response = app.handle(
        "POST", f"/api/rulesets/dnd35-core/adventures/{adventure_id}/analysis/image-analysis", {},
    )
    assert status == 200
    return response["adventure"]


def _generate_text_blueprint(app, adventure_id):
    status, response = app.handle(
        "POST", f"/api/rulesets/dnd35-core/adventures/{adventure_id}/analysis/text-blueprint", {},
    )
    assert status == 200
    return response["adventure"]


def test_render_pages_in_order_with_bounded_png_dimensions() -> None:
    pages = list(render_pdf_pages(_pdf_with_pages((400, 200), (10000, 8000))))

    assert [page.page_number for page in pages] == [1, 2]
    assert pages[0].width > pages[0].height
    for page in pages:
        with Image.open(BytesIO(page.png)) as image:
            assert image.format == "PNG"
            assert image.size == (page.width, page.height)
            assert max(image.size) <= MAX_PAGE_EDGE
            assert image.width * image.height <= MAX_PAGE_PIXELS


def test_rejects_pdf_page_and_upload_limits() -> None:
    with pytest.raises(ValueError, match="at most"):
        list(render_pdf_pages(_pdf_with_pages(*([(1, 1)] * (MAX_PAGES + 1)))))
    with pytest.raises(ValueError, match="8 MiB"):
        list(render_pdf_pages(b"0" * (MAX_PDF_BYTES + 1)))


def test_invalid_or_encrypted_pdfs_report_render_error() -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.encrypt("password")
    output = BytesIO()
    writer.write(output)

    for pdf in (b"not a PDF", output.getvalue()):
        with pytest.raises(ValueError, match="Unable to render"):
            list(render_pdf_pages(pdf))


@contextmanager
def _ollama_server(status: int = 200):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args) -> None:
            pass

        def do_POST(self) -> None:
            self.server.payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self.server.payloads = getattr(self.server, "payloads", []) + [self.server.payload]
            self.server.path_requested = self.path
            payload = json.dumps({"response": '{"map": true}', "done": True}).encode()
            if self.server.payload.get("stream"):
                payload += b"\n"
            self.send_response(status)
            if status == 302:
                self.send_header("Location", "https://example.com/")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", server
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_local_vision_sends_image_and_returns_model_provenance(monkeypatch) -> None:
    monkeypatch.setenv("http_proxy", "http://example.com:3128")
    monkeypatch.setenv("no_proxy", "")
    with _ollama_server() as (endpoint, server):
        result = OllamaMapVision(endpoint, "local-vision", local_only_acknowledged=True).analyze(
            b"map image", "Describe the map as JSON"
        )
        assert server.path_requested == "/api/generate"
        assert base64.b64decode(server.payload["images"][0]) == b"map image"
        assert server.payload["model"] == "local-vision"
        assert server.payload["stream"] is False
        assert result.output == {"map": True}
        assert result.model == "local-vision"
        assert result.provider == "ollama"


@pytest.mark.parametrize("endpoint", [
    "https://127.0.0.1:11434", "http://example.com", "http://192.168.1.1",
    "http://user@127.0.0.1:11434", "http://127.0.0.1/path",
])
def test_local_vision_rejects_non_loopback_or_unsafe_endpoint(endpoint: str) -> None:
    with pytest.raises(ValueError):
        OllamaMapVision(endpoint, "vision", local_only_acknowledged=True)


def test_local_vision_requires_acknowledgment_and_rejects_redirects() -> None:
    with _ollama_server(status=302) as (endpoint, _):
        with pytest.raises(ValueError, match="Acknowledge"):
            OllamaMapVision(endpoint, "vision")
        adapter = OllamaMapVision(endpoint, "vision", local_only_acknowledged=True)
        with pytest.raises(MapVisionError, match="HTTP 302"):
            adapter.analyze(b"image", "prompt")


@pytest.mark.parametrize("final_reason,expected", [("stop", None), ("length", "generation stopped")])
def test_streaming_text_response_allows_slow_progress_and_rejects_truncation(final_reason, expected):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert request["stream"] is True
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.end_headers()
            messages = [
                {"response": '{"observations":', "done": False},
                {"response": "[", "done": False},
                {"response": "]", "done": False},
                {"response": "}", "done": True, "done_reason": final_reason},
            ]
            for message in messages:
                self.wfile.write(json.dumps(message).encode() + b"\n")
                self.wfile.flush()
                time.sleep(0.12)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        model = OllamaTextAnalysis(
            f"http://127.0.0.1:{server.server_port}", "text",
            local_only_acknowledged=True, timeout_seconds=0.25,
        )
        if expected:
            with pytest.raises(MapVisionError, match=expected):
                model.analyze_text("A hall")
        else:
            assert model.analyze_text("A hall").output == {"observations": []}
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_streaming_text_response_reports_incomplete_stream():
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"response":"{}", "done":false}\n')

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        model = OllamaTextAnalysis(
            f"http://127.0.0.1:{server.server_port}", "text", local_only_acknowledged=True,
        )
        with pytest.raises(MapVisionError, match="stream ended"):
            model.analyze_text("A hall")
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def _grid_output() -> dict:
    return {
        "width": 2,
        "height": 2,
        "bounds": [10, 20, 90, 100],
        "confidence": 1.0,
        "cells": [
            {"x": 0, "y": 0, "kind": "wall", "confidence": 1.0},
            {"x": 1, "y": 0, "kind": "door", "confidence": 0.9},
            {"x": 0, "y": 1, "kind": "floor", "confidence": 0.8},
            {"x": 1, "y": 1, "kind": "water", "confidence": 0.7},
        ],
    }


def test_valid_map_grid_is_always_pending_review() -> None:
    grid = validate_map_grid(_grid_output(), 100, 120)
    assert grid.status == "pending_review"
    assert grid.to_dict()["bounds"] == [10, 20, 90, 100]
    assert grid.to_dict()["cells"][1]["kind"] == "door"


@pytest.mark.parametrize("mutation", [
    lambda grid: grid.update(width=True),
    lambda grid: grid.update(width=129),
    lambda grid: grid.update(bounds=[10, 20, 101, 100]),
    lambda grid: grid.update(confidence=float("nan")),
    lambda grid: grid["cells"].pop(),
    lambda grid: grid["cells"][0].update(x=1),
    lambda grid: grid["cells"][0].update(kind="unknown"),
    lambda grid: grid["cells"][0].update(confidence=True),
])
def test_invalid_map_geometry_is_rejected(mutation) -> None:
    output = _grid_output()
    mutation(output)
    with pytest.raises(ValueError):
        validate_map_grid(output, 100, 120)


def test_grid_line_detection_and_blank_image() -> None:
    image = Image.new("RGB", (140, 120), "white")
    draw = ImageDraw.Draw(image)
    for x in range(10, 111, 10):
        draw.line((x, 10, x, 110), fill="black")
    for y in range(10, 111, 10):
        draw.line((10, y, 110, y), fill="black")
    assert detect_grid_lines(image) == {
        "width": 10, "height": 10, "bounds": [10, 10, 110, 110],
    }
    assert detect_grid_lines(Image.new("RGB", (100, 100), "white")) is None


def test_grid_line_detection_handles_faint_fractional_spacing() -> None:
    image = Image.new("RGB", (405, 316), "white")
    draw = ImageDraw.Draw(image)
    for column in range(31):
        x = round(2 + column * 13.4)
        if x < image.width:
            draw.line((x, 7, x, 302), fill=(220, 245, 245))
    for row in range(23):
        y = round(7 + row * 13.4)
        draw.line((2, y, 403, y), fill=(220, 245, 245))
    hint = detect_grid_lines(image)
    assert hint is not None
    assert (hint["width"], hint["height"]) == (30, 22)


def test_candidate_extraction_retains_invalid_geometry_and_crop(monkeypatch) -> None:
    class Vision:
        def analyze(self, image, prompt):
            return MapVisionResult({"regions": [
                {"name": "First", "bounds": [10, 20, 100, 120]},
                {"name": "Second", "bounds": [110, 20, 200, 120]},
            ]}, "fake")

    candidates, warnings = extract_map_candidates(_pdf_with_vector_map(), Vision())
    assert not warnings
    assert [candidate.name for candidate in candidates] == ["First", "Second"]
    assert candidates[0].page_bounds == (10, 20, 100, 120)
    assert candidates[0].grid is None
    assert candidates[0].issue
    assert Image.open(BytesIO(candidates[0].image)).size == (90, 100)


def test_incremental_grid_classification_rejects_partial_result(monkeypatch) -> None:
    class Vision:
        def __init__(self):
            self.calls = 0

        def analyze(self, image, prompt):
            self.calls += 1
            if self.calls == 1:
                return MapVisionResult({"regions": [{"name": "Map", "bounds": [0, 0, 100, 100]}]}, "fake")
            return MapVisionResult({"cells": []}, "fake")

    monkeypatch.setattr("quest.map_extraction.detect_grid_lines", lambda image: {
        "width": 2, "height": 2, "bounds": [0, 0, 100, 100],
    })
    candidates, _ = extract_map_candidates(_pdf_with_vector_map(50, 50), Vision())
    assert candidates[0].grid is None
    assert "Incomplete grid output" in candidates[0].issue
    assert candidates[0].grid_hint["width"] == 2


def test_grid_classification_is_incremental_and_stays_pending_review(monkeypatch) -> None:
    class Vision:
        def __init__(self):
            self.calls = 0

        def analyze(self, image, prompt):
            self.calls += 1
            if self.calls == 1:
                return MapVisionResult({"regions": [{"name": "Map", "bounds": [0, 0, 100, 100]}]}, "fake")
            first, last = (0, 8) if self.calls == 2 else (8, 10)
            return MapVisionResult({"cells": [
                {"x": x, "y": y, "kind": "floor", "confidence": 0.8}
                for y in range(first, last) for x in range(16)
            ]}, "fake")

    monkeypatch.setattr("quest.map_extraction.detect_grid_lines", lambda image: {
        "width": 16, "height": 10, "bounds": [0, 0, 100, 100],
    })
    vision = Vision()
    candidates, warnings = extract_map_candidates(_pdf_with_vector_map(50, 50), vision)
    assert not warnings and vision.calls == 3
    assert candidates[0].grid["status"] == "pending_review"
    assert len(candidates[0].grid["cells"]) == 160


def test_invalid_region_does_not_turn_page_into_map_candidate() -> None:
    class Vision:
        def analyze(self, image, prompt):
            return MapVisionResult({"regions": [{"name": "Bad", "bounds": [0, 0, 999, 999]}]}, "fake")

    candidates, warnings = extract_map_candidates(_pdf_with_vector_map(50, 50), Vision())
    assert "exceed the page" in warnings[0]
    assert candidates == []


def test_text_only_page_is_skipped_for_map_and_visual_analysis() -> None:
    class Vision:
        calls = 0

        def analyze(self, image, prompt):
            self.calls += 1
            return MapVisionResult({
                "regions": [{"name": "False map", "bounds": [0, 0, 100, 100]}],
                "relevant": True, "observations": [],
            }, "fake")

    pdf = _pdf_with_text_only_page()
    vision = Vision()
    candidates, warnings = extract_map_candidates(pdf, vision)
    observations = analyze_pdf_images(pdf, vision)
    assert candidates == [] and warnings == []
    assert observations == []
    assert vision.calls == 0


def test_raster_and_vector_pages_are_eligible_for_map_analysis() -> None:
    from quest.pdf_map_renderer import pages_with_visual_content

    assert pages_with_visual_content(_pdf_with_inline_raster_page()) == {1}
    assert pages_with_visual_content(_pdf_with_vector_map()) == {1}


class _EmptyVisualAnalysis:
    def analyze(self, image, prompt):
        return MapVisionResult({"relevant": False, "observations": []}, "fake")


def test_image_analysis_renders_vector_maps_and_records_provenance() -> None:
    writer = PdfWriter()
    page = writer.add_blank_page(width=100, height=100)
    stream = DecodedStreamObject()
    stream.set_data(b"0 0 0 rg 10 10 80 80 re f")
    page[NameObject("/Contents")] = writer._add_object(stream)
    pdf = BytesIO()
    writer.write(pdf)

    class Vision:
        def analyze(self, image, prompt):
            with Image.open(BytesIO(image)) as rendered:
                assert rendered.convert("RGB").getpixel((100, 100)) == (0, 0, 0)
            return MapVisionResult({
                "relevant": True,
                "observations": [{"kind": "map", "description": "Dark square", "location": "Vault"}],
            }, "local-model")

    result = analyze_pdf_images(pdf.getvalue(), Vision())
    assert result[0]["page"] == 1
    assert result[0]["observations"][0]["description"] == "Dark square"
    assert (result[0]["provider"], result[0]["model"]) == ("ollama", "local-model")


def test_image_stage_retains_partial_results_and_retries_independently(monkeypatch, tmp_path) -> None:
    from pathlib import Path
    from clients.creation_service import CharacterCreationApplication

    class Vision:
        calls = 0

        def analyze(self, image, prompt):
            self.calls += 1
            if self.calls == 2:
                raise MapVisionError("unavailable")
            return MapVisionResult({
                "relevant": True,
                "observations": [{"kind": "room", "description": "Stone walls", "location": "Hall"}],
            }, "local-model")

    app = CharacterCreationApplication(Path.cwd(), tmp_path, map_vision=Vision())
    monkeypatch.setattr(app, "_analyze_pdf_maps", lambda data: ([], []))
    monkeypatch.setattr("clients.creation_service.extract_pdf_pages", lambda data: [
        {"page": 1, "method": "native", "text": "# Quest: Test", "error": ""}
    ])
    _, payload = app.handle("POST", "/api/rulesets/dnd35-core/adventures/ingest", {
        "pdf_base64": base64.b64encode(_pdf_with_vector_map(50, 50, pages=2)).decode("ascii"),
    })
    adventure = payload["adventure"]
    route = f'/api/rulesets/dnd35-core/adventures/{adventure["id"]}/analysis/image-analysis'
    status, payload = app.handle("POST", route, {})
    assert status == 200
    adventure = payload["adventure"]
    stage = adventure["analysis_stages"]["image_analysis"]
    assert stage["status"] == "failed"
    assert stage["result"][0]["observations"][0]["description"] == "Stone walls"
    assert "Page 2" in stage["error"]
    extraction = adventure["analysis_stages"]["extraction"]
    status, payload = app.handle("POST", route, {})
    assert status == 200
    assert payload["adventure"]["analysis_stages"]["image_analysis"]["status"] == "complete"
    assert payload["adventure"]["analysis_stages"]["extraction"] == extraction
    reloaded = CharacterCreationApplication(Path.cwd(), tmp_path)
    assert reloaded._find_adventure("dnd35-core", adventure["id"])["analysis_stages"]["image_analysis"]["status"] == "complete"


def test_text_analysis_chunks_and_rejects_unsupported_quotes() -> None:
    class Model:
        def analyze_text(self, text):
            assert len(text) <= CHUNK_SIZE
            return MapVisionResult({"observations": [{
                "kind": "room", "description": "Stone walls", "location": "Hall",
                "quote": "not present",
            }]}, "text-model")

    text = "a" * (CHUNK_SIZE + 100)
    chunks = analyze_pdf_text([{"page": 3, "text": text}], Model())
    assert len(chunks) == 2
    assert chunks[1]["start"] == CHUNK_SIZE - CHUNK_OVERLAP
    assert all("unsupported source evidence" in chunk["error"] for chunk in chunks)


def test_text_analysis_combines_pages_and_preserves_valid_source_evidence() -> None:
    class Model:
        def analyze_text(self, text):
            assert text == "The stone\nhall.\n\nA wooden table."
            return MapVisionResult({"observations": [
                {"kind": "room", "description": "Stone hall", "location": "Hall",
                 "quote": "The stone hall."},
                {"kind": "furniture", "description": "Wooden table", "location": "Hall",
                 "quote": "A wooden table."},
                {"kind": "door", "description": "Imaginary door", "location": "Hall",
                 "quote": "not in the source"},
            ]}, "qwen3:8b")

    chunks = analyze_pdf_text([
        {"page": 1, "text": "The stone\nhall."},
        {"page": 2, "text": "A wooden table."},
    ], Model())
    assert len(chunks) == 1
    observations = chunks[0]["observations"]
    assert [(item["quote"], item["source_page"]) for item in observations] == [
        ("The stone\nhall.", 1), ("A wooden table.", 2),
    ]
    assert "1 observation" in chunks[0]["error"]
    stages = {
        "extraction": {"status": "complete", "result": []},
        "image_analysis": {"status": "pending", "result": None},
        "text_analysis": {"status": "failed", "result": {"chunks": chunks}},
    }
    blueprint = assemble_scene_blueprint(stages, None, include_images=False)
    assert blueprint["partial"] is True
    assert [component["evidence"][0]["page"] for component in blueprint["locations"][0]["components"]] == [1, 2]


def test_text_analysis_stops_after_model_timeout() -> None:
    class Model:
        calls = 0

        def analyze_text(self, text):
            self.calls += 1
            raise MapVisionError("Local Ollama request timed out")

    model = Model()
    chunks = analyze_pdf_text([{"page": 1, "text": "a" * (CHUNK_SIZE * 3)}], model)
    assert model.calls == 1
    assert "timed out" in chunks[0]["error"]
    assert "remaining document text was not analyzed" in chunks[0]["error"]


def test_text_stage_retries_without_changing_visual_results(monkeypatch, tmp_path) -> None:
    from pathlib import Path
    from clients.creation_service import CharacterCreationApplication

    class Model:
        fail = True

        def analyze_text(self, text):
            if self.fail:
                raise MapVisionError("model unavailable")
            return MapVisionResult({"observations": [{
                "kind": "room", "description": "Stone walls", "location": "Hall",
                "quote": "stone hall",
            }]}, "text-model")

    model = Model()
    app = CharacterCreationApplication(Path.cwd(), tmp_path, map_vision=_EmptyVisualAnalysis(), text_analysis=model)
    monkeypatch.setattr(app, "_analyze_pdf_maps", lambda data: ([], []))
    monkeypatch.setattr("clients.creation_service.extract_pdf_pages", lambda data: [
        {"page": 1, "method": "native", "text": "A stone hall", "error": ""}
    ])
    _, payload = app.handle("POST", "/api/rulesets/dnd35-core/adventures/ingest", {
        "pdf_base64": base64.b64encode(_pdf_with_pages((50, 50))).decode("ascii"),
    })
    adventure = payload["adventure"]
    assert adventure["analysis_stages"]["text_analysis"]["status"] == "pending"
    status, payload = app.handle(
        "POST", f'/api/rulesets/dnd35-core/adventures/{adventure["id"]}/analysis/text-blueprint', {}
    )
    assert status == 200
    adventure = payload["adventure"]
    assert adventure["analysis_stages"]["text_analysis"]["status"] == "failed"
    assert adventure["analysis_stages"]["blueprint"]["status"] == "pending"
    visuals = adventure["analysis_stages"]["image_analysis"]
    model.fail = False
    status, payload = app.handle(
        "POST", f'/api/rulesets/dnd35-core/adventures/{adventure["id"]}/analysis/text-blueprint', {}
    )
    assert status == 200
    stages = payload["adventure"]["analysis_stages"]
    assert stages["text_analysis"]["status"] == "complete"
    assert stages["text_analysis"]["result"]["chunks"][0]["observations"][0]["quote"] == "stone hall"
    assert stages["blueprint"]["result"]["locations"][0]["name"] == "Hall"
    assert stages["image_analysis"] == visuals


def test_text_model_uses_local_transport_without_image(monkeypatch) -> None:
    monkeypatch.setenv("http_proxy", "http://example.com:3128")
    monkeypatch.setenv("no_proxy", "")
    with _ollama_server() as (endpoint, server):
        model = OllamaTextAnalysis(endpoint, "text-model", local_only_acknowledged=True, timeout_seconds=2)
        assert model.analyze_text("A stone hall").output == {"map": True}
        model.generate_scene_layout({
            "name": "Hall",
            "components": [{"id": "layout", "kind": "layout", "description": "3 by 3 room", "evidence": []}],
        })
        model.identify_conflicts([{"id": "wall", "kind": "wall", "description": "stone"}])
        blueprint_response = model.generate_blueprint_layout([{
            "id": "hall", "name": "Hall", "components": [],
        }])
    assert blueprint_response.model == "qwen3:14b"
    assert [request["model"] for request in server.payloads] == [
        "qwen3:14b", "text-model", "qwen3:14b", "qwen3:14b",
    ]
    assert all(p["think"] is False for p in server.payloads)
    assert all(p["stream"] is True for p in server.payloads)
    assert all(p["options"]["num_ctx"] == 8192 for p in server.payloads)
    request = server.payload
    assert request["model"] == "qwen3:14b"
    assert "Source-grounded spaces" in request["prompt"]
    assert "Do not depict or place houses, furniture" in request["prompt"]
    assert "never invent or omit a space" in request["prompt"]
    assert "source evidence supports" in request["prompt"]
    assert "images" not in request
    assert server.payloads[0]["prompt"].startswith("Extract adventure metadata")
    assert server.payloads[1]["prompt"].startswith("Propose a conservative tactical floor grid")
    with pytest.raises(ValueError):
        OllamaTextAnalysis("http://example.com", "model", local_only_acknowledged=True)
    with pytest.raises(ValueError):
        OllamaTextAnalysis(endpoint, "model")
    with _ollama_server(status=302) as (redirect, _):
        with pytest.raises(MapVisionError, match="HTTP 302"):
            OllamaTextAnalysis(redirect, "model", local_only_acknowledged=True).analyze_text("text")


def test_blueprint_retains_sources_and_potential_model_conflicts() -> None:
    class Model:
        def identify_conflicts(self, observations):
            return MapVisionResult({"conflicts": [{
                "observation_ids": [item["id"] for item in observations],
                "reason": "The wall materials differ",
            }]}, "text-model")

    stages = {
        "extraction": {"status": "complete", "result": []},
        "image_analysis": {"status": "complete", "result": [{
            "page": 2, "provider": "ollama", "model": "vision",
            "observations": [{"kind": "wall", "description": "Wooden wall", "location": "Hall"}],
        }]},
        "text_analysis": {"status": "complete", "result": {"chunks": [{
            "page": 3, "provider": "ollama", "model": "text",
            "observations": [{"kind": "wall", "description": "Stone wall", "location": "hall", "quote": "stone wall"}],
        }]}},
    }
    blueprint = assemble_scene_blueprint(stages, Model())
    assert blueprint["partial"] is False
    location = blueprint["locations"][0]
    assert len(location["components"]) == 2
    assert [component["evidence"][0]["page"] for component in location["components"]] == [3, 2]
    assert location["conflicts"][0]["status"] == "potential"
    assert set(location["conflicts"][0]["observation_ids"]) == {
        component["id"] for component in location["components"]
    }
    assert all(component["certainty"] == "unknown" and component["verification"] == "unverified"
               for component in location["components"])


def test_image_evidence_refines_matching_inferred_text_component() -> None:
    stages = {
        "extraction": {"status": "complete", "result": []},
        "image_analysis": {"status": "complete", "result": [{
            "page": 2, "provider": "ollama", "model": "vision",
            "observations": [{
                "kind": "wall", "description": "Stone wall", "location": "Hall",
                "quantity": 2, "placement": "north", "certainty": "source_supported",
            }],
        }]},
        "text_analysis": {"status": "complete", "result": {"chunks": [{
            "page": 1, "provider": "ollama", "model": "text",
            "observations": [{
                "kind": "wall", "description": "stone wall", "location": "hall",
                "quote": "there is a stone wall", "quantity": 1, "placement": "west",
                "certainty": "inferred",
            }],
        }]}},
    }

    blueprint = assemble_scene_blueprint(stages, None)

    components = blueprint["locations"][0]["components"]
    assert len(components) == 1
    component = components[0]
    assert (component["certainty"], component["quantity"], component["placement"]) == (
        "source_supported", 2, "north",
    )
    assert [evidence["stage"] for evidence in component["evidence"]] == [
        "text_analysis", "image_analysis",
    ]


def test_text_blueprint_excludes_retained_image_evidence_until_visual_generation() -> None:
    stages = {
        "extraction": {"status": "complete", "result": []},
        "image_analysis": {"status": "complete", "result": [{
            "page": 2, "provider": "ollama", "model": "vision",
            "observations": [{"kind": "room", "description": "Vault", "location": "Vault"}],
        }]},
        "text_analysis": {"status": "complete", "result": {"chunks": [{
            "page": 1, "provider": "ollama", "model": "text",
            "observations": [{
                "kind": "room", "description": "Hall", "location": "Hall",
                "quote": "the hall",
            }],
        }]}},
    }

    blueprint = assemble_scene_blueprint(stages, None, include_images=False)

    assert [location["name"] for location in blueprint["locations"]] == ["Hall"]


def test_text_derived_space_blueprint_is_independent_of_missing_assets() -> None:
    class Model:
        def identify_conflicts(self, observations):
            return MapVisionResult({"conflicts": []}, "text")

        def generate_blueprint_layout(self, locations):
            return MapVisionResult({
                "width": 2, "height": 1,
                "spaces": [
                    {"location_id": item["id"], "x": index, "y": 0}
                    for index, item in enumerate(locations)
                ],
                "connections": [],
            }, "text")

    stages = {
        "extraction": {"status": "complete", "result": []},
        "image_analysis": {"status": "complete", "result": []},
        "text_analysis": {"status": "complete", "result": {"chunks": [{
            "page": 1, "provider": "ollama", "model": "text",
            "observations": [
                {"kind": "room", "description": "A narrow stone hall", "location": "Hall",
                 "quote": "narrow stone hall"},
                {"kind": "furniture", "description": "A wooden table", "location": "Hall",
                 "quote": "wooden table"},
                {"kind": "room", "description": "A cold cellar", "location": "Cellar",
                 "quote": "cold cellar"},
            ],
        }]}},
    }
    blueprint = assemble_scene_blueprint(stages, Model())
    assert blueprint["layout"]["status"] == "generated"
    assert [space["certainty"] for space in blueprint["layout"]["spaces"]] == ["inferred", "inferred"]
    assert all(len(location["components"]) == 2 if location["name"] == "Hall"
               else len(location["components"]) == 1 for location in blueprint["locations"])
    readiness = scene_readiness(
        blueprint, [], supported_renderers=REQUIRED_RENDERERS,
        location_id=blueprint["locations"][0]["id"],
    )
    assert not readiness["ready"]
    assert readiness["unresolved"][0]["description"] == "A narrow stone hall"
    assert blueprint["layout"]["spaces"][0]["location_id"] == readiness["location_id"]


def test_normalized_overview_remains_inspectable_with_incomplete_scene_status() -> None:
    class Model:
        def generate_blueprint_layout(self, locations, relationships):
            return MapVisionResult({
                "width": 2, "height": 1,
                "spaces": [
                    {"location_id": locations[0]["id"], "x": 0, "y": 0},
                    {"location_id": locations[1]["id"], "x": 1, "y": 0},
                ],
                "connections": [],
            }, "local-text")

    normalized = {
        "locations": [
            {"id": "hall", "name": "Hall", "observations": [], "entities": []},
            {"id": "vault", "name": "Vault", "observations": [], "entities": []},
        ],
        "entities": [],
        "relationships": [],
        "starting_location_id": "hall",
        "scene_status": {"hall": "complete", "vault": "failed"},
    }
    overview = assemble_normalized_overview(normalized, Model())

    assert overview["partial"] is False
    assert [location["id"] for location in overview["locations"]] == ["hall", "vault"]
    assert overview["layout"]["status"] == "generated"
    assert normalized["scene_status"]["vault"] == "failed"


def test_selected_location_scene_generation_does_not_process_unselected_locations() -> None:
    calls = []

    class Model:
        def generate_scene_layout(self, location):
            calls.append(location["name"])
            return MapVisionResult({
                "width": 3, "height": 3,
                "cells": [
                    {"x": x, "y": y, "kind": "floor"}
                    for y in range(3) for x in range(3)
                ],
                "entry_anchor": {"x": 0, "y": 0},
                "placements": [],
            }, "local-text")

    overview = {
        "layout": {
            "spaces": [
                {"location_id": "hall", "x": 0, "y": 0},
                {"location_id": "vault", "x": 1, "y": 0},
            ],
            "connections": [],
        },
    }
    draft = generate_location_scene_draft(
        {"id": "hall", "name": "Hall", "components": [], "conflicts": []},
        overview,
        Model(),
    )

    assert calls == ["Hall"]
    assert draft["grid"]["width"] == 3
    assert draft["provenance"]["model"] == "local-text"


def test_invalid_scene_model_is_repaired_once_then_uses_deterministic_fallback() -> None:
    calls = []

    class Model:
        def generate_scene_layout(self, location):
            calls.append(location.get("_scene_repair"))
            return MapVisionResult({"width": 2}, "local-text")

    location = {
        "id": "hall",
        "name": "Hall",
        "components": [
            {"id": "table", "kind": "table", "description": "wooden table", "evidence": []},
        ],
    }
    overview = {"layout": {"spaces": [{"location_id": "hall", "x": 0, "y": 0}], "connections": []}}

    draft = generate_location_scene_draft(location, overview, Model())

    assert len(calls) == 2
    assert calls[0] is None
    assert "Invalid generated scene layout" in calls[1]
    assert draft["provenance"]["provider"] == "deterministic"
    assert draft["provenance"]["repair_attempted"] is True
    assert draft["fallback_reason"]
    assert draft["grid"]["status"] == "pending_review"


def test_invalid_blueprint_layout_falls_back_to_unknown_unplaced_spaces() -> None:
    locations = [{"id": "hall", "name": "Hall"}]
    with pytest.raises(ValueError, match="unknown or duplicate ID"):
        validate_blueprint_layout({
            "width": 1, "height": 1,
            "spaces": [{"location_id": "invented", "x": 0, "y": 0}],
            "connections": [],
        }, locations)
    with pytest.raises(ValueError, match="overlap"):
        validate_blueprint_layout({
            "width": 1, "height": 1,
            "spaces": [{"location_id": "hall", "x": 0, "y": 0},
                       {"location_id": "cellar", "x": 0, "y": 0}],
            "connections": [],
        }, locations + [{"id": "cellar", "name": "Cellar"}])


def test_invalid_model_blueprint_geometry_keeps_normalized_overview_complete() -> None:
    class Model:
        def generate_blueprint_layout(self, locations, relationships):
            return MapVisionResult({
                "width": 2,
                "height": 2,
                "spaces": [
                    {"location_id": location["id"], "x": 0, "y": 0}
                    for location in locations
                ],
                "connections": [],
            }, "text-model")

    normalized = {
        "locations": [
            {"id": f"location-{index}", "name": f"Room {index}",
             "observations": [], "entities": []}
            for index in range(4)
        ],
        "entities": [],
        "relationships": [],
        "starting_location_id": None,
    }

    blueprint = assemble_normalized_overview(normalized, Model())

    assert blueprint["partial"] is False
    assert blueprint["errors"] == []
    assert blueprint["layout"]["status"] == "unknown"
    assert len(blueprint["layout"]["spaces"]) == 4


def test_blueprint_is_partial_and_exposes_invalid_conflict_output() -> None:
    class Model:
        def identify_conflicts(self, observations):
            return MapVisionResult({"conflicts": [{
                "observation_ids": [observations[0]["id"], "invented-id"], "reason": "Conflict",
            }]}, "text-model")

    stages = {
        "extraction": {"status": "complete", "result": []},
        "image_analysis": {"status": "failed", "result": [{
            "page": 1, "provider": "ollama", "model": "vision",
            "observations": [
                {"kind": "wall", "description": "Wooden wall", "location": "Hall"},
                {"kind": "wall", "description": "Stone wall", "location": "Hall"},
            ],
        }]},
        "text_analysis": {"status": "complete", "result": {"chunks": []}},
    }
    result = assemble_scene_blueprint(stages, Model())
    assert result["partial"] is True
    assert "invalid evidence" in result["errors"][0]
    assert not result["locations"][0]["conflicts"]
    assert len(result["locations"][0]["components"]) == 2


def test_blueprint_retry_preserves_existing_review(monkeypatch, tmp_path) -> None:
    from pathlib import Path
    from clients.creation_service import CharacterCreationApplication

    app = CharacterCreationApplication(Path.cwd(), tmp_path)
    monkeypatch.setattr(app, "_analyze_pdf_maps", lambda data: ([], []))
    monkeypatch.setattr("clients.creation_service.extract_pdf_pages", lambda data: [
        {"page": 1, "method": "native", "text": "The stone hall", "error": ""}
    ])
    _, payload = app.handle("POST", "/api/rulesets/dnd35-core/adventures/ingest", {
        "pdf_base64": base64.b64encode(_pdf_with_pages((50, 50))).decode("ascii"),
    })
    adventure = payload["adventure"]
    adventure["locations"] = [{"id": "reviewed", "status": "accepted", "links": [{"target": "other"}]}]
    app._write_adventure("dnd35-core", adventure)
    app._run_adventure_stage("dnd35-core", adventure["id"], "text_analysis", lambda data: {"chunks": [{
        "page": 1, "provider": "ollama", "model": "text",
        "observations": [{
            "kind": "wall", "description": "Stone walls", "location": "Hall",
            "quote": "stone hall", "quantity": 2, "placement": "north",
            "certainty": "source_supported",
        }],
    }]})
    status, payload = app.handle(
        "POST", f'/api/rulesets/dnd35-core/adventures/{adventure["id"]}/analysis/blueprint', {}
    )
    assert status == 200
    assert payload["adventure"]["locations"] == adventure["locations"]
    result = payload["adventure"]["analysis_stages"]["blueprint"]["result"]
    assert result["partial"] is True
    component = result["locations"][0]["components"][0]
    assert (component["quantity"], component["placement"], component["certainty"]) == (2, "north", "source_supported")


def test_blueprint_uses_explicit_text_start_only() -> None:
    stages = {
        "extraction": {"status": "complete", "result": []},
        "image_analysis": {"status": "complete", "result": []},
        "text_analysis": {"status": "complete", "result": {"chunks": [{
            "page": 1, "provider": "ollama", "model": "text",
            "observations": [
                {"kind": "start_location", "description": "Begins at the hall", "location": "Hall",
                 "quote": "begin in the hall", "certainty": "source_supported"},
                {"kind": "wall", "description": "Stone wall", "location": "Hall", "quote": "stone wall"},
            ],
        }]}},
    }
    blueprint = assemble_scene_blueprint(stages, None)
    location = blueprint["locations"][0]
    assert len(location["components"]) == 1
    readiness = scene_readiness(blueprint, [], supported_renderers=REQUIRED_RENDERERS)
    assert readiness["location_id"] == location["id"]
    assert readiness["unresolved"][0]["description"] == "Stone wall"
    blueprint["starting_locations"][0]["source_supported"] = False
    assert "Choose a starting location" in scene_readiness(blueprint, [])["blockers"]


def test_scene_assets_require_matching_metadata_both_renderers_and_prefab(tmp_path) -> None:
    catalog_dir = tmp_path / "content"
    catalog_dir.mkdir()
    resources = tmp_path / "UnityClient" / "Assets" / "Resources" / "scene"
    resources.mkdir(parents=True)
    prefab = resources / "stone_wall.prefab"
    prefab.write_text("asset", encoding="utf-8")
    asset = {
        "id": "wall.stone", "revision": 1, "kind": "wall", "tags": ["stone", "wall"],
        "renderers": ["2d-tactical", "3d-immersive"], "resource": "scene/stone_wall",
        "source": "project fixture",
    }
    (catalog_dir / "scene-assets.json").write_text(json.dumps({"version": 1, "assets": [asset]}))
    blueprint = {
        "partial": False, "starting_locations": [{"location_id": "hall", "source_supported": True}],
        "locations": [{"id": "hall", "components": [{
            "id": "wall", "kind": "wall", "description": "stone wall", "evidence": [],
        }], "conflicts": []}], "unassigned": [],
    }
    assets = load_scene_assets(tmp_path)
    assert scene_readiness(blueprint, assets, supported_renderers=REQUIRED_RENDERERS)["ready"]
    assert not scene_readiness(blueprint, assets)["ready"]
    blueprint["locations"][0]["components"][0]["description"] = "wooden wall"
    assert not scene_readiness(blueprint, assets, supported_renderers=REQUIRED_RENDERERS)["ready"]
    prefab.unlink()
    assert load_scene_assets(tmp_path) == []


def test_procedural_mesh_validation_rejects_unsafe_or_unrequested_output() -> None:
    part = {"type": "box", "position": [0, 0, 0], "size": [1, 1, 1],
            "rotation": [0, 0, 0], "material": "#808080"}
    proposal = {
        "component_id": "wall-1", "name": "Stone wall",
        "parts": [part],
    }
    valid = validate_proposals({"proposals": [proposal]}, {"wall-1"})
    assert len(valid[0]["mesh"]["vertices"]) == 8
    for mutation in (
        {"parts": [{**part, "position": [3, 0, 0]}]},
        {"parts": [{**part, "size": [0, 1, 1]}]},
        {"parts": [{**part, "type": "arbitrary"}]},
        {"component_id": "unrequested"},
        {"parts": [{**part, "material": "not-a-color"}]},
    ):
        invalid = {**proposal, **mutation}
        with pytest.raises(ValueError):
            validate_proposals({"proposals": [invalid]}, {"wall-1"})
    with pytest.raises(ValueError, match="Invalid procedural part proposal"):
        validate_proposals({"proposals": [{**proposal, "script": "malicious"}]}, {"wall-1"})
    colored = validate_proposals({"proposals": [{**proposal, "parts": [
        part, {**part, "type": "cylinder", "material": "#112233"},
    ]}]}, {"wall-1"})[0]["mesh"]
    assert colored["materials"] == ["#808080", "#112233"]
    assert set(colored["triangle_materials"]) == {0, 1}


def test_procedural_asset_generator_is_loopback_only_and_acknowledged() -> None:
    with pytest.raises(ValueError, match="Acknowledge"):
        OllamaAssetGenerator("http://127.0.0.1:11434", "model")
    with pytest.raises(ValueError, match="loopback"):
        OllamaAssetGenerator("http://example.org", "model", local_only_acknowledged=True)


def test_generated_scene_geometry_requires_evidence_and_connected_walkable_grid() -> None:
    location = {
        "id": "hall", "name": "Hall", "components": [
            {"id": "layout", "kind": "layout", "description": "3 by 3 chamber",
             "evidence": [{"quote": "3 by 3 chamber"}]},
            {"id": "wall", "kind": "wall", "description": "stone wall", "evidence": []},
        ],
    }
    assert has_spatial_evidence(location)
    grid = {
        "width": 3, "height": 3,
        "cells": [
            {"x": x, "y": y, "kind": "floor" if (x, y) == (1, 1) else "wall"}
            for y in range(3) for x in range(3)
        ],
    }
    layout = {
        **grid, "entry_anchor": {"x": 1, "y": 1},
        "placements": [{"component_id": "wall", "x": 1, "y": 0}],
    }
    result = validate_generated_layout(layout, location)
    assert result["grid"]["status"] == "pending_review"
    assert result["placements"] == [{"component_id": "wall", "x": 1, "y": 0, "certainty": "inferred"}]

    with pytest.raises(ValueError, match="connect"):
        validate_scene_geometry(
            {"width": 3, "height": 3, "cells": [
                {"x": x, "y": y, "kind": "floor" if (x, y) in ((0, 0), (2, 2)) else "wall"}
                for y in range(3) for x in range(3)
            ]},
            {"x": 0, "y": 0}, [{"component_id": "wall", "x": 1, "y": 0}], location,
        )
    with pytest.raises(ValueError, match="walkable"):
        validate_scene_geometry(grid, {"x": 0, "y": 0}, layout["placements"], location)
    assert not has_spatial_evidence({
        "components": [{"kind": "wall", "description": "stone wall", "evidence": []}],
    })


def test_deterministic_scene_draft_is_bounded_connected_and_places_evidence_components() -> None:
    location = {
        "id": "room",
        "name": "Wide Room",
        "components": [
            {
                "id": "dimensions", "kind": "dimensions", "description": "3 by 4 feet",
                "evidence": [{"quote": "3 by 4 feet"}],
            },
            {
                "id": "door", "kind": "door", "description": "entrance door",
                "placement": "left side", "evidence": [{"quote": "left door"}],
            },
            {
                "id": "table", "kind": "table", "description": "wooden table",
                "placement": "left", "evidence": [{"quote": "table on the left"}],
            },
        ],
    }

    draft = generate_deterministic_scene_draft(location)

    assert (draft["grid"]["width"], draft["grid"]["height"]) == (3, 4)
    assert draft["entry_anchor"] == {"x": 1, "y": 1}
    assert draft["provenance"] == {
        "provider": "deterministic", "model": None, "fallback": True,
    }
    assert {item["component_id"] for item in draft["placements"]} == {"door", "table"}
    assert all(item["certainty"] == "inferred" for item in draft["placements"])


def test_asset_model_transport_sends_bounded_text_over_local_ollama(monkeypatch) -> None:
    monkeypatch.setenv("http_proxy", "http://example.com:3128")
    monkeypatch.setenv("no_proxy", "")
    with _ollama_server() as (endpoint, server):
        model = OllamaAssetGenerator(endpoint, "llama3.1:8b-instruct-q4_K_M",
                                     local_only_acknowledged=True, timeout_seconds=2)
        result = model.generate([{"component_id": "wall-1", "kind": "wall", "description": "stone wall"}])
    assert result.output == {"map": True}
    assert server.path_requested == "/api/generate"
    assert server.payload["model"] == "llama3.1:8b-instruct-q4_K_M"
    assert "stone wall" in server.payload["prompt"]
    assert "images" not in server.payload


def test_missing_asset_generation_requires_review_and_then_unblocks_readiness(monkeypatch, tmp_path) -> None:
    from pathlib import Path
    from clients.creation_service import CharacterCreationApplication

    parts = [{"type": "box", "position": [0, 0, 0], "size": [1, 1, 1],
              "rotation": [0, 0, 0], "material": "#808080"}]

    class TextModel:
        def analyze_text(self, text):
            return MapVisionResult({"observations": [{
                "kind": "wall", "description": "stone wall", "location": "Hall",
                "quote": "stone wall", "certainty": "source_supported",
            }]}, "text")

        def generate_blueprint_layout(self, locations):
            return MapVisionResult({
                "width": 1, "height": 1,
                "spaces": [{"location_id": locations[0]["id"], "x": 0, "y": 0}],
                "connections": [],
            }, "text")

    class AssetModel:
        def generate(self, components):
            return MapVisionResult({"proposals": [{
                "component_id": components[0]["component_id"], "name": "Stone wall", "parts": parts,
            }]}, "asset")

    app = CharacterCreationApplication(
        Path.cwd(), tmp_path, map_vision=_EmptyVisualAnalysis(),
        text_analysis=TextModel(), asset_generator=AssetModel(),
    )
    monkeypatch.setattr(app, "_analyze_pdf_maps", lambda data: ([], []))
    monkeypatch.setattr("clients.creation_service.extract_pdf_pages", lambda data: [
        {"page": 1, "method": "native", "text": "The stone wall", "error": ""}
    ])
    _, payload = app.handle("POST", "/api/rulesets/dnd35-core/adventures/ingest", {
        "pdf_base64": base64.b64encode(_pdf_with_pages((50, 50))).decode("ascii"),
    })
    adventure = _generate_text_blueprint(app, payload["adventure"]["id"])
    adventure = _analyze_images(app, adventure["id"])
    blueprint = adventure["analysis_stages"]["blueprint"]["result"]
    location_id = blueprint["locations"][0]["id"]
    readiness_route = f'/api/rulesets/dnd35-core/adventures/{adventure["id"]}/analysis/readiness'
    status, readiness = app.handle("POST", readiness_route, {"location_id": location_id})
    assert status == 200 and not readiness["ready"]
    assert readiness["unresolved"][0]["description"] == "stone wall"
    assert adventure["analysis_stages"]["blueprint"]["result"]["layout"]["status"] == "generated"

    job_route = f'/api/rulesets/dnd35-core/adventures/{adventure["id"]}/analysis/assets/jobs'
    status, job = app.handle("POST", job_route, {"location_id": location_id})
    assert status == 202
    for _ in range(100):
        status, result = app.handle("GET", job_route + "/" + job["job_id"])
        if result["status"] != "running":
            break
        time.sleep(0.01)
    assert status == 200 and result["status"] == "complete"
    proposal = result["proposals"][0]
    assert proposal["status"] == "draft"
    status, readiness = app.handle("POST", readiness_route, {"location_id": location_id})
    assert status == 200 and not readiness["ready"]
    scene_jobs = f"/api/rulesets/dnd35-core/adventures/{adventure['id']}/analysis/scene-drafts/jobs"
    blocked_status, blocked = app.handle("POST", scene_jobs, {"location_id": location_id})
    assert blocked_status == 409
    assert "Missing asset" in blocked["error"]["message"]

    accept_route = f'/api/rulesets/dnd35-core/adventures/{adventure["id"]}/analysis/assets/accept'
    assert not list((tmp_path / "shared-scene-assets").glob("*.json"))
    with patch.object(app, "_write_adventure", side_effect=OSError("interrupted")):
        with pytest.raises(OSError, match="interrupted"):
            app._accept_scene_asset_proposals("dnd35-core", adventure["id"], {
                "proposal_ids": [proposal["proposal_id"]],
            })
    assert app._find_adventure("dnd35-core", adventure["id"])["asset_generation"]["proposals"][0]["status"] == "draft"
    assert not list((tmp_path / "shared-scene-assets").glob("*.json"))
    with patch("clients.creation_service.publish_asset", side_effect=OSError("interrupted")):
        with pytest.raises(OSError, match="interrupted"):
            app._accept_scene_asset_proposals("dnd35-core", adventure["id"], {
                "proposal_ids": [proposal["proposal_id"]],
            })
    assert not list((tmp_path / "shared-scene-assets").glob("*.json"))
    CharacterCreationApplication(Path.cwd(), tmp_path)
    assert len(list((tmp_path / "shared-scene-assets").glob("*.json"))) == 1
    status, accepted = app.handle("POST", accept_route, {"proposal_ids": [proposal["proposal_id"]]})
    assert status == 200
    status, _ = app.handle("POST", accept_route, {"proposal_ids": [proposal["proposal_id"]]})
    assert status == 200
    records = list((tmp_path / "shared-scene-assets").glob("*.json"))
    assert len(records) == 1
    record = json.loads(records[0].read_text())
    assert record["asset_id"] == proposal["asset_id"]
    assert record["kind"] == "wall" and record["material"] == "stone"
    assert set(record["renderers"]) == set(REQUIRED_RENDERERS)
    assert record["source"]["adventure_id"] == adventure["id"]
    status, readiness = app.handle("POST", readiness_route, {"location_id": location_id})
    assert status == 200 and readiness["ready"]
    assert readiness["matches"][0]["mesh"] == proposal["mesh"]
    reloaded = CharacterCreationApplication(Path.cwd(), tmp_path)
    persisted = reloaded._find_adventure("dnd35-core", adventure["id"])
    assert persisted["asset_generation"]["proposals"][0]["status"] == "accepted"


def test_scene_draft_job_requires_review_and_preserves_existing_maps(monkeypatch, tmp_path) -> None:
    from pathlib import Path
    from clients.creation_service import CharacterCreationApplication

    parts = [{"type": "box", "position": [0, 0, 0], "size": [1, 1, 1],
              "rotation": [0, 0, 0], "material": "#808080"}]

    class TextModel:
        def analyze_text(self, text):
            return MapVisionResult({"observations": [
                {"kind": "layout", "description": "A 3 by 3 chamber", "location": "Hall",
                 "quote": "3 by 3 chamber"},
                {"kind": "wall", "description": "stone wall", "location": "Hall",
                 "quote": "stone wall"},
            ]}, "text")

        def identify_conflicts(self, observations):
            return MapVisionResult({"conflicts": []}, "text")

        def generate_blueprint_layout(self, locations):
            return MapVisionResult({
                "width": 1, "height": 1,
                "spaces": [{"location_id": locations[0]["id"], "x": 0, "y": 0}],
                "connections": [],
            }, "text")

        def generate_scene_layout(self, location):
            assert location["adventure_layout"]["space"]["certainty"] == "inferred"
            return MapVisionResult({
                "width": 3, "height": 3,
                "cells": [
                    {"x": x, "y": y, "kind": "floor" if (x, y) == (1, 1) else "wall"}
                    for y in range(3) for x in range(3)
                ],
                "entry_anchor": {"x": 1, "y": 1},
                "placements": [{"component_id": location["components"][1]["id"], "x": 1, "y": 0}],
            }, "text")

    class AssetModel:
        def generate(self, components):
            return MapVisionResult({"proposals": [{
                "component_id": components[0]["component_id"], "name": "Stone wall", "parts": parts,
            }]}, "asset")

    app = CharacterCreationApplication(
        Path.cwd(), tmp_path, map_vision=_EmptyVisualAnalysis(),
        text_analysis=TextModel(), asset_generator=AssetModel(),
    )
    monkeypatch.setattr(app, "_analyze_pdf_maps", lambda data: ([], []))
    monkeypatch.setattr("clients.creation_service.extract_pdf_pages", lambda data: [
        {"page": 1, "method": "native", "text": "The 3 by 3 chamber has a stone wall.", "error": ""}
    ])
    _, payload = app.handle("POST", "/api/rulesets/dnd35-core/adventures/ingest", {
        "pdf_base64": base64.b64encode(_pdf_with_pages((50, 50))).decode("ascii"),
    })
    adventure = _generate_text_blueprint(app, payload["adventure"]["id"])
    adventure = _analyze_images(app, adventure["id"])
    adventure_id = adventure["id"]
    adventure["locations"] = [{
        "id": "previously-accepted", "status": "accepted",
        "entry_anchor": {"x": 1, "y": 1}, "links": [{"target": "other"}],
    }]
    app._write_adventure("dnd35-core", adventure)
    blueprint = adventure["analysis_stages"]["blueprint"]["result"]
    location_id = blueprint["locations"][0]["id"]

    asset_jobs = f"/api/rulesets/dnd35-core/adventures/{adventure_id}/analysis/assets/jobs"
    _, asset_job = app.handle("POST", asset_jobs, {"location_id": location_id})
    for _ in range(100):
        _, asset_result = app.handle("GET", asset_jobs + "/" + asset_job["job_id"])
        if asset_result["status"] != "running":
            break
        time.sleep(0.01)
    assert asset_result["status"] == "complete"
    proposal = asset_result["proposals"][0]
    app.handle("POST", f"/api/rulesets/dnd35-core/adventures/{adventure_id}/analysis/assets/accept",
               {"proposal_ids": [proposal["proposal_id"]]})

    locations_before = app._find_adventure("dnd35-core", adventure_id)["locations"]
    scene_jobs = f"/api/rulesets/dnd35-core/adventures/{adventure_id}/analysis/scene-drafts/jobs"
    status, scene_job = app.handle("POST", scene_jobs, {"location_id": location_id})
    assert status == 202
    for _ in range(100):
        _, scene_result = app.handle("GET", scene_jobs + "/" + scene_job["job_id"])
        if scene_result["status"] != "running":
            break
        time.sleep(0.01)
    assert scene_result["status"] == "complete"
    draft = scene_result["drafts"][0]
    assert draft["status"] == "pending_review"
    assert draft["geometry_certainty"] == "inferred"
    assert app._find_adventure("dnd35-core", adventure_id).get("generated_scene") is None

    review = f"/api/rulesets/dnd35-core/adventures/{adventure_id}/analysis/scene-drafts/review"
    status, invalid = app.handle("POST", review, {
        "draft_id": draft["draft_id"], "decision": "accept", "grid": draft["grid"],
        "entry_anchor": {"x": 0, "y": 0}, "placements": draft["placements"],
    })
    assert status == 400
    assert invalid["error"]["message"]
    assert app._find_adventure("dnd35-core", adventure_id)["scene_generation"]["drafts"][0]["status"] == "pending_review"
    status, response = app.handle("POST", review, {
        "draft_id": draft["draft_id"], "decision": "accept", "grid": draft["grid"],
        "entry_anchor": draft["entry_anchor"], "placements": draft["placements"],
    })
    assert status == 200
    accepted = response["adventure"]["generated_scene"]
    assert accepted["review_status"] == "accepted"
    assert accepted["entry_anchor"] == {"x": 1, "y": 1}
    assert accepted["geometry_certainty"] == "inferred"
    assert response["adventure"]["locations"] == locations_before


def test_invalid_asset_model_output_fails_job_without_storing_proposals(monkeypatch, tmp_path) -> None:
    from pathlib import Path
    from clients.creation_service import CharacterCreationApplication

    class TextModel:
        def analyze_text(self, text):
            return MapVisionResult({"observations": [{
                "kind": "wall", "description": "stone wall", "location": "Hall", "quote": "stone wall",
            }]}, "text")

    class InvalidAssetModel:
        def generate(self, components):
            return MapVisionResult({"proposals": [{
                "component_id": components[0]["component_id"], "name": "Bad mesh",
                "parts": [{"type": "sphere", "position": [0, 0, 0], "size": [1, 1, 1],
                           "rotation": [0, 0, 0], "material": "#808080"}],
            }]}, "asset")

    app = CharacterCreationApplication(
        Path.cwd(), tmp_path, map_vision=_EmptyVisualAnalysis(),
        text_analysis=TextModel(), asset_generator=InvalidAssetModel(),
    )
    monkeypatch.setattr(app, "_analyze_pdf_maps", lambda data: ([], []))
    monkeypatch.setattr("clients.creation_service.extract_pdf_pages", lambda data: [
        {"page": 1, "method": "native", "text": "The stone wall", "error": ""}
    ])
    _, payload = app.handle("POST", "/api/rulesets/dnd35-core/adventures/ingest", {
        "pdf_base64": base64.b64encode(_pdf_with_pages((50, 50))).decode("ascii"),
    })
    payload["adventure"] = _generate_text_blueprint(app, payload["adventure"]["id"])
    payload["adventure"] = _analyze_images(app, payload["adventure"]["id"])
    adventure_id = payload["adventure"]["id"]
    location_id = payload["adventure"]["analysis_stages"]["blueprint"]["result"]["locations"][0]["id"]
    route = f"/api/rulesets/dnd35-core/adventures/{adventure_id}/analysis/assets/jobs"
    _, job = app.handle("POST", route, {"location_id": location_id})
    for _ in range(100):
        _, result = app.handle("GET", route + "/" + job["job_id"])
        if result["status"] != "running":
            break
        time.sleep(0.01)
    assert result["status"] == "failed"
    assert "Unsupported procedural part type" in result["error"]
    assert not result["proposals"]


def test_asset_generation_retries_failed_components_without_losing_drafts(monkeypatch, tmp_path) -> None:
    from pathlib import Path
    from clients.creation_service import CharacterCreationApplication

    class TextModel:
        def analyze_text(self, text):
            return MapVisionResult({"observations": [
                {"kind": "chair", "description": "wooden chair", "location": "Hall", "quote": "wooden chair"},
                {"kind": "table", "description": "wooden table", "location": "Hall", "quote": "wooden table"},
            ]}, "text")

        def identify_conflicts(self, observations):
            return MapVisionResult({"conflicts": []}, "text")

    class AssetModel:
        failed = False

        def generate(self, components):
            assert len(components) == 1
            component = components[0]
            if component["kind"] == "table" and not self.failed:
                self.failed = True
                raise MapVisionError("Timed out")
            return MapVisionResult({"proposals": [{
                "component_id": component["component_id"], "name": component["description"],
                "parts": [{"type": "box", "position": [0, 0, 0], "size": [1, 1, 1],
                           "rotation": [0, 0, 0], "material": "#808080"}],
            }]}, "asset")

    app = CharacterCreationApplication(
        Path.cwd(), tmp_path, map_vision=_EmptyVisualAnalysis(),
        text_analysis=TextModel(), asset_generator=AssetModel(),
    )
    monkeypatch.setattr(app, "_analyze_pdf_maps", lambda data: ([], []))
    monkeypatch.setattr("clients.creation_service.extract_pdf_pages", lambda data: [
        {"page": 1, "method": "native", "text": "A wooden chair and a wooden table.", "error": ""}
    ])
    _, payload = app.handle("POST", "/api/rulesets/dnd35-core/adventures/ingest", {
        "pdf_base64": base64.b64encode(_pdf_with_pages((50, 50))).decode("ascii"),
    })
    adventure = _analyze_images(app, _generate_text_blueprint(app, payload["adventure"]["id"])["id"])
    location_id = adventure["analysis_stages"]["blueprint"]["result"]["locations"][0]["id"]
    route = f"/api/rulesets/dnd35-core/adventures/{adventure['id']}/analysis/assets/jobs"

    def run_job():
        status, job = app.handle("POST", route, {"location_id": location_id})
        assert status == 202
        for _ in range(100):
            _, result = app.handle("GET", route + "/" + job["job_id"])
            if result["status"] != "running":
                return result
            time.sleep(0.01)
        pytest.fail("Asset job did not finish")

    first = run_job()
    assert first["status"] == "failed"
    assert len(first["proposals"]) == len(first["failures"]) == 1
    assert first["failures"][0]["error"] == "Timed out"
    first_id = first["proposals"][0]["proposal_id"]
    second = run_job()
    assert second["status"] == "complete"
    assert len(second["proposals"]) == 2
    assert second["proposals"][0]["proposal_id"] == first_id
    assert len({item["component_id"] for item in second["proposals"]}) == 2
    other = CharacterCreationApplication(Path.cwd(), tmp_path)
    barrier = threading.Barrier(2)
    responses = []

    def accept(client, proposal_id):
        barrier.wait()
        responses.append(client.handle(
            "POST", route.replace("/jobs", "/accept"), {"proposal_ids": [proposal_id]},
        ))

    threads = [
        threading.Thread(target=accept, args=(client, proposal["proposal_id"]))
        for client, proposal in zip((app, other), second["proposals"])
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=5)
        assert not thread.is_alive()
    assert sorted(status for status, _ in responses) == [200, 200]
    saved = other._find_adventure("dnd35-core", adventure["id"])["asset_generation"]["proposals"]
    assert all(proposal["status"] == "accepted" for proposal in saved)
    assert len(list((tmp_path / "shared-scene-assets").glob("*.json"))) == 2



def test_pdf_import_persists_multiple_candidate_assets(monkeypatch, tmp_path) -> None:
    from pathlib import Path
    from clients.creation_service import CharacterCreationApplication

    app = CharacterCreationApplication(Path.cwd(), tmp_path, map_vision=_EmptyVisualAnalysis())
    image = BytesIO()
    Image.new("RGB", (20, 20), "white").save(image, format="PNG")
    candidates = [
        MapCandidate(1, name, (0, 0, 20, 20), image.getvalue(), 20, 20, None, None,
                     "Define the grid", "ollama", "local-model")
        for name in ("Floor 1", "Floor 2")
    ]
    monkeypatch.setattr("clients.creation_service.extract_pdf_text", lambda data: "# Quest: Test")
    monkeypatch.setattr("clients.creation_service.extract_map_candidates", lambda data, vision: (candidates, []))
    source_pdf = _pdf_with_vector_map(50, 50)
    status, payload = app.handle("POST", "/api/rulesets/dnd35-core/adventures/ingest", {
        "pdf_base64": base64.b64encode(source_pdf).decode("ascii"),
    })
    assert status == 201
    adventure = _analyze_pdf_maps(app, payload["adventure"]["id"])
    assert adventure["starting_location"] is None
    assert len(adventure["locations"]) == 2
    directory = tmp_path / "adventures" / "dnd35-core"
    assert (directory / adventure["id"] / "source.pdf").read_bytes() == source_pdf
    assert adventure["map_analysis"]["has_pdf_source"] is True
    for location in adventure["locations"]:
        assert location["status"] == "pending_review"
        assert location["entry_anchor"] is None and location["links"] == []
        assert (directory / location["source"]["image"]).read_bytes() == image.getvalue()
    assert json.loads((directory / f'{adventure["id"]}.json').read_text()) == adventure


def test_retry_pdf_analysis_preserves_reviews_and_adds_new_candidates(monkeypatch, tmp_path) -> None:
    from pathlib import Path
    from clients.creation_service import CharacterCreationApplication

    app = CharacterCreationApplication(Path.cwd(), tmp_path, map_vision=_EmptyVisualAnalysis())
    pdf = _pdf_with_pages((50, 50))
    candidate = MapCandidate(1, "Map", (0, 0, 20, 20), b"map", 20, 20, None, None,
                             "Grid classification failed", "ollama", "local-model")
    monkeypatch.setattr("clients.creation_service.extract_pdf_text", lambda data: "# Quest: Test")
    monkeypatch.setattr("clients.creation_service.extract_map_candidates", lambda data, vision: ([candidate], ["Page 2: unavailable"]))
    _, payload = app.handle("POST", "/api/rulesets/dnd35-core/adventures/ingest", {
        "pdf_base64": base64.b64encode(pdf).decode("ascii"),
    })
    adventure = _analyze_pdf_maps(app, payload["adventure"]["id"])
    route = f'/api/rulesets/dnd35-core/adventures/{adventure["id"]}'
    record_path = tmp_path / "adventures" / "dnd35-core" / f'{adventure["id"]}.json'
    adventure["locations"][0]["status"] = "rejected"
    adventure["narrative_fallback"] = {"entry_anchor": {"x": 1, "y": 1}, "links": []}
    adventure["starting_location"] = "narrative"
    record_path.write_text(json.dumps(adventure))
    new_candidate = MapCandidate(2, "New map", (0, 0, 20, 20), b"new", 20, 20,
                                 None, None, "Define grid", "ollama", "local-model")
    monkeypatch.setattr("clients.creation_service.extract_map_candidates", lambda data, vision: ([candidate, new_candidate], []))
    status, result = app.handle("POST", route + "/analyze-maps", {})
    assert status == 200
    updated = result["adventure"]
    assert updated["locations"][0] == adventure["locations"][0]
    assert len(updated["locations"]) == 2
    assert updated["locations"][1]["status"] == "pending_review"
    assert updated["narrative_fallback"] == adventure["narrative_fallback"]
    assert updated["starting_location"] == "narrative"
    assert updated["map_analysis"]["warnings"] == []
    assert app.handle("POST", route + "/analyze-maps", {})[1]["adventure"]["locations"] == updated["locations"]


def test_retry_legacy_pdf_requires_source_and_saves_it(monkeypatch, tmp_path) -> None:
    from pathlib import Path
    from clients.creation_service import CharacterCreationApplication

    app = CharacterCreationApplication(Path.cwd(), tmp_path)
    pdf = _pdf_with_pages((50, 50))
    monkeypatch.setattr("clients.creation_service.extract_pdf_text", lambda data: "# Quest: Legacy")
    _, payload = app.handle("POST", "/api/rulesets/dnd35-core/adventures/ingest", {
        "pdf_base64": base64.b64encode(pdf).decode("ascii"),
    })
    adventure = payload["adventure"]
    root = tmp_path / "adventures" / "dnd35-core"
    (root / adventure["id"] / "source.pdf").unlink()
    adventure["map_analysis"].pop("has_pdf_source")
    (root / f'{adventure["id"]}.json').write_text(json.dumps(adventure))
    route = f'/api/rulesets/dnd35-core/adventures/{adventure["id"]}/analyze-maps'
    assert app.handle("POST", route, {})[0] == 400
    assert app.handle("POST", route, {"pdf_base64": "!!!"})[0] == 400
    status, response = app.handle("POST", route, {"pdf_base64": base64.b64encode(pdf).decode("ascii")})
    assert status == 200
    assert response["adventure"]["map_analysis"]["has_pdf_source"]
    assert (root / adventure["id"] / "source.pdf").read_bytes() == pdf
    assert app.handle("POST", route, {"pdf_base64": base64.b64encode(pdf).decode("ascii")})[0] == 400


def test_retry_retains_failed_candidate_and_adds_successful_grid(monkeypatch, tmp_path) -> None:
    from pathlib import Path
    from clients.creation_service import CharacterCreationApplication

    app = CharacterCreationApplication(Path.cwd(), tmp_path, map_vision=_EmptyVisualAnalysis())
    failed = MapCandidate(1, "Map", (0, 0, 100, 120), b"map", 100, 120,
                          None, None, "Grid classification failed", "ollama", "local-model")
    success = MapCandidate(1, "Map", (0, 0, 100, 120), b"map", 100, 120,
                           None, _grid_output(), None, "ollama", "local-model")
    monkeypatch.setattr("clients.creation_service.extract_pdf_text", lambda data: "# Quest: Test")
    monkeypatch.setattr("clients.creation_service.extract_map_candidates", lambda data, vision: ([failed], []))
    _, payload = app.handle("POST", "/api/rulesets/dnd35-core/adventures/ingest", {
        "pdf_base64": base64.b64encode(_pdf_with_pages((50, 50))).decode("ascii"),
    })
    payload["adventure"] = _analyze_pdf_maps(app, payload["adventure"]["id"])
    route = f'/api/rulesets/dnd35-core/adventures/{payload["adventure"]["id"]}/analyze-maps'
    monkeypatch.setattr("clients.creation_service.extract_map_candidates", lambda data, vision: ([success], []))
    status, result = app.handle("POST", route, {})
    assert status == 200
    locations = result["adventure"]["locations"]
    assert locations[0] == payload["adventure"]["locations"][0]
    assert locations[1]["grid"] == _grid_output()
    assert locations[1]["status"] == "pending_review"
    assert len(app.handle("POST", route, {})[1]["adventure"]["locations"]) == 2


def test_retry_conflicting_review_does_not_overwrite_changes(monkeypatch, tmp_path) -> None:
    from pathlib import Path
    from clients.creation_service import CharacterCreationApplication

    app = CharacterCreationApplication(Path.cwd(), tmp_path, map_vision=_EmptyVisualAnalysis())
    monkeypatch.setattr("clients.creation_service.extract_pdf_text", lambda data: "# Quest: Test")
    monkeypatch.setattr("clients.creation_service.extract_map_candidates", lambda data, vision: ([], []))
    _, payload = app.handle("POST", "/api/rulesets/dnd35-core/adventures/ingest", {
        "pdf_base64": base64.b64encode(_pdf_with_pages((50, 50))).decode("ascii"),
    })
    adventure = payload["adventure"]
    record = tmp_path / "adventures" / "dnd35-core" / f'{adventure["id"]}.json'
    def concurrent_change(data, vision):
        changed = json.loads(record.read_text())
        changed["title"] = "Changed"
        record.write_text(json.dumps(changed))
        return [], []
    monkeypatch.setattr("clients.creation_service.extract_map_candidates", concurrent_change)
    route = f'/api/rulesets/dnd35-core/adventures/{adventure["id"]}/analyze-maps'
    status, error = app.handle("POST", route, {})
    assert status == 400
    assert "changed during analysis" in error["error"]["message"]
    assert json.loads(record.read_text())["title"] == "Changed"


def test_retry_job_returns_immediately_and_reports_result(monkeypatch, tmp_path) -> None:
    from pathlib import Path
    from clients.creation_service import CharacterCreationApplication

    app = CharacterCreationApplication(Path.cwd(), tmp_path, map_vision=_EmptyVisualAnalysis())
    monkeypatch.setattr("clients.creation_service.extract_pdf_text", lambda data: "# Quest: Test")
    monkeypatch.setattr("clients.creation_service.extract_map_candidates", lambda data, vision: ([], []))
    _, payload = app.handle("POST", "/api/rulesets/dnd35-core/adventures/ingest", {
        "pdf_base64": base64.b64encode(_pdf_with_pages((50, 50))).decode("ascii"),
    })
    route = f'/api/rulesets/dnd35-core/adventures/{payload["adventure"]["id"]}/analyze-maps/jobs'
    started = threading.Event()
    release = threading.Event()
    finished = threading.Event()
    def slow_analysis(data, vision):
        started.set()
        if not release.wait(5):
            raise RuntimeError("test timed out waiting for release")
        return [], ["Local model timed out"]
    monkeypatch.setattr("clients.creation_service.extract_map_candidates", slow_analysis)
    original = app._run_map_analysis_job
    def tracked_job(*args):
        try:
            original(*args)
        finally:
            finished.set()
    monkeypatch.setattr(app, "_run_map_analysis_job", tracked_job)
    status, job = app.handle("POST", route, {})
    assert status == 202
    try:
        assert started.wait(5)
        job_route = route + "/" + job["job_id"]
        assert app.handle("GET", job_route)[1]["status"] == "running"
        assert app.handle("POST", route, {})[0] == 400
        assert app.handle("GET", job_route.replace("dnd35-core", "dark-heresy-core"))[0] == 404
    finally:
        release.set()
        assert finished.wait(5)
    status, result = app.handle("GET", job_route)
    assert status == 200 and result["status"] == "complete"
    assert "timed out" in result["adventure"]["map_analysis"]["warnings"][0]


def test_retry_job_reports_worker_failure(monkeypatch, tmp_path) -> None:
    from pathlib import Path
    from clients.creation_service import CharacterCreationApplication

    app = CharacterCreationApplication(Path.cwd(), tmp_path)
    monkeypatch.setattr("clients.creation_service.extract_pdf_text", lambda data: "# Quest: Test")
    _, payload = app.handle("POST", "/api/rulesets/dnd35-core/adventures/ingest", {
        "pdf_base64": base64.b64encode(_pdf_with_pages((50, 50))).decode("ascii"),
    })
    adventure = payload["adventure"]
    (tmp_path / "adventures" / "dnd35-core" / adventure["id"] / "source.pdf").unlink()
    done = threading.Event()
    original = app._run_map_analysis_job
    def tracked_job(*args):
        try:
            original(*args)
        finally:
            done.set()
    monkeypatch.setattr(app, "_run_map_analysis_job", tracked_job)
    route = f'/api/rulesets/dnd35-core/adventures/{adventure["id"]}/analyze-maps/jobs'
    status, job = app.handle("POST", route, {})
    assert status == 202 and done.wait(5)
    _, result = app.handle("GET", route + "/" + job["job_id"])
    assert result["status"] == "failed"
    assert "saved journey PDF is missing" in result["message"]


def test_pdf_import_job_returns_before_extraction_and_persists_result(monkeypatch, tmp_path) -> None:
    from pathlib import Path
    from clients.creation_service import CharacterCreationApplication

    started, release = threading.Event(), threading.Event()

    def slow_extract(data):
        started.set()
        if not release.wait(5):
            raise RuntimeError("test timed out waiting for release")
        return [{"page": 1, "method": "native", "text": "# Quest: Import", "error": ""}]

    app = CharacterCreationApplication(
        Path.cwd(), tmp_path, map_vision=_EmptyVisualAnalysis(),
    )
    monkeypatch.setattr("clients.creation_service.extract_pdf_pages", slow_extract)
    route = "/api/rulesets/dnd35-core/adventures/ingest/jobs"
    assert app.handle("POST", route, {"pdf_base64": "!!!"})[0] == 400
    status, job = app.handle("POST", route, {
        "pdf_base64": base64.b64encode(_pdf_with_pages((50, 50))).decode("ascii"),
    })
    assert status == 202
    try:
        assert started.wait(5)
        assert app.handle("GET", route + "/" + job["job_id"])[1]["status"] == "running"
    finally:
        release.set()
    _, result = app.handle("GET", route + "/" + job["job_id"])
    for _ in range(100):
        if result["status"] != "running":
            break
        time.sleep(0.01)
        _, result = app.handle("GET", route + "/" + job["job_id"])
    assert result["status"] == "complete"
    adventure = result["adventure"]
    assert adventure["title"] == "Import"
    assert adventure["analysis_stages"]["extraction"]["status"] == "complete"
    assert adventure["analysis_stages"]["text_analysis"]["status"] == "pending"
    assert adventure["analysis_stages"]["image_analysis"]["status"] == "pending"
    assert adventure["analysis_stages"]["blueprint"]["status"] == "pending"
    assert app._find_adventure("dnd35-core", adventure["id"]) == adventure


def test_review_accepts_valid_maps_and_links_atomically(monkeypatch, tmp_path) -> None:
    from pathlib import Path
    from clients.creation_service import CharacterCreationApplication

    app = CharacterCreationApplication(Path.cwd(), tmp_path, map_vision=_EmptyVisualAnalysis())
    image = BytesIO()
    Image.new("RGB", (100, 120), "white").save(image, format="PNG")
    candidates = [
        MapCandidate(1, name, (0, 0, 100, 120), image.getvalue(), 100, 120, None, None,
                     "Define the grid", "ollama", "local-model")
        for name in ("Floor 1", "Floor 2")
    ]
    monkeypatch.setattr("clients.creation_service.extract_pdf_text", lambda data: "# Quest: Test")
    monkeypatch.setattr("clients.creation_service.extract_map_candidates", lambda data, vision: (candidates, []))
    status, payload = app.handle("POST", "/api/rulesets/dnd35-core/adventures/ingest", {
        "pdf_base64": base64.b64encode(_pdf_with_pages((50, 50))).decode("ascii"),
    })
    assert status == 201
    adventure = _analyze_pdf_maps(app, payload["adventure"]["id"])
    ids = [location["id"] for location in adventure["locations"]]
    assert len(ids) == 2, adventure["map_analysis"]
    route = f'/api/rulesets/dnd35-core/adventures/{adventure["id"]}'
    image_status, image_data, image_type = app.handle_image("GET", f"{route}/locations/{ids[0]}/image")
    assert (image_status, image_data, image_type) == (200, image.getvalue(), "image/png")
    assert app.handle_image("GET", f"{route}/locations/unknown/image")[0] == 404
    reviews = [{
        "id": location_id, "status": "accepted", "has_grid": True, "grid": _grid_output(),
        "has_entry": True, "entry_anchor": {"x": 1, "y": 0}, "links": [],
    } for location_id in ids]
    reviews[0]["links"] = [{
        "source": {"x": 0, "y": 1}, "destination_location": ids[1],
        "destination_entry": {"x": 1, "y": 0},
    }]
    request = {"locations": reviews, "starting_location": ids[0]}
    status, response = app.handle("PUT", f"{route}/review", request)
    assert status == 200
    assert response["adventure"]["starting_location"] == ids[0]
    request["locations"][0]["links"][0]["destination_entry"] = {"x": 0, "y": 0}
    status, error = app.handle("PUT", f"{route}/review", request)
    assert status == 400
    assert "walkable" in error["error"]["message"]
    assert app._find_adventure("dnd35-core", adventure["id"]) == response["adventure"]
    request["locations"][0]["links"][0]["destination_entry"] = {"x": 1, "y": 0}
    reviews[1]["grid"]["cells"].pop()
    status, error = app.handle("PUT", f"{route}/review", request)
    assert status == 400
    assert "exactly one cell" in error["error"]["message"]
    assert app._find_adventure("dnd35-core", adventure["id"]) == response["adventure"]


def test_review_narrative_fallback_start_and_bidirectional_links(monkeypatch, tmp_path) -> None:
    from pathlib import Path
    from clients.creation_service import CharacterCreationApplication

    app = CharacterCreationApplication(Path.cwd(), tmp_path, map_vision=_EmptyVisualAnalysis())
    image = BytesIO()
    Image.new("RGB", (100, 120), "white").save(image, format="PNG")
    candidate = MapCandidate(1, "Map", (0, 0, 100, 120), image.getvalue(), 100, 120,
                             None, None, "Define grid", "ollama", "local-model")
    monkeypatch.setattr("clients.creation_service.extract_pdf_pages", lambda data: [{
        "page": 1, "method": "native",
        "text": "# Quest: Test\n## Area 1: Room\nDimensions: 6x6\n", "error": "",
    }])
    monkeypatch.setattr("clients.creation_service.extract_map_candidates", lambda data, vision: ([candidate], []))
    _, payload = app.handle("POST", "/api/rulesets/dnd35-core/adventures/ingest", {
        "pdf_base64": base64.b64encode(_pdf_with_pages((50, 50))).decode("ascii"),
    })
    adventure = _analyze_pdf_maps(app, payload["adventure"]["id"])
    route = f'/api/rulesets/dnd35-core/adventures/{adventure["id"]}/review'
    status, review = app.handle("GET", route)
    assert status == 200
    assert any(tile["x"] == 1 and tile["y"] == 1 and tile["walkable"] for tile in review["fallback"]["tiles"])
    location_id = adventure["locations"][0]["id"]
    map_review = {
        "id": location_id, "status": "accepted", "has_grid": True, "grid": _grid_output(),
        "has_entry": True, "entry_anchor": {"x": 1, "y": 0},
        "links": [{"source": {"x": 1, "y": 0}, "destination_location": "narrative",
                   "destination_entry": {"x": 1, "y": 1}}],
    }
    request = {
        "locations": [map_review], "starting_location": "narrative",
        "fallback": {"has_entry": True, "entry_anchor": {"x": 1, "y": 1},
                     "links": [{"source": {"x": 1, "y": 1}, "destination_location": location_id,
                                "destination_entry": {"x": 1, "y": 0}}]},
    }
    status, response = app.handle("PUT", route, request)
    assert status == 200
    assert response["adventure"]["starting_location"] == "narrative"
    assert response["adventure"]["narrative_fallback"]["links"] == request["fallback"]["links"]
    request["fallback"]["entry_anchor"] = {"x": 0, "y": 0}
    status, error = app.handle("PUT", route, request)
    assert status == 400
    assert "walkable" in error["error"]["message"]
    assert app._find_adventure("dnd35-core", adventure["id"]) == response["adventure"]


def test_narrative_review_supports_legacy_adventure_without_maps(tmp_path) -> None:
    from pathlib import Path
    from clients.creation_service import CharacterCreationApplication

    app = CharacterCreationApplication(Path.cwd(), tmp_path)
    _, result = app.handle("POST", "/api/rulesets/dnd35-core/adventures/ingest", {
        "text": "# Quest: Empty"
    })
    route = f'/api/rulesets/dnd35-core/adventures/{result["adventure"]["id"]}/review'
    status, response = app.handle("GET", route)
    assert status == 200 and response["fallback"]["tiles"] == []
    status, error = app.handle("PUT", route, {
        "locations": [], "starting_location": "narrative",
        "fallback": {"has_entry": True, "entry_anchor": {"x": 0, "y": 0}, "links": []},
    })
    assert status == 400 and "walkable" in error["error"]["message"]


@pytest.mark.parametrize("configured", [False, True])
def test_unavailable_inference_preserves_import_and_reports_fallback(monkeypatch, tmp_path, configured) -> None:
    from pathlib import Path
    from clients.creation_service import CharacterCreationApplication

    class Unavailable:
        def analyze(self, image, prompt):
            raise MapVisionError("local model unavailable")

    app = CharacterCreationApplication(Path.cwd(), tmp_path, map_vision=Unavailable() if configured else None)
    monkeypatch.setattr("clients.creation_service.extract_pdf_pages", lambda data: [{
        "page": 1, "method": "native",
        "text": "# Quest: Test\n## Area 1: Room\nDimensions: 6x6\n", "error": "",
    }])
    status, payload = app.handle("POST", "/api/rulesets/dnd35-core/adventures/ingest", {
        "pdf_base64": base64.b64encode(_pdf_with_vector_map(50, 50)).decode("ascii"),
    })
    assert status == 201
    adventure = _analyze_pdf_maps(app, payload["adventure"]["id"])
    warning = adventure["map_analysis"]["warnings"][0]
    assert ("unavailable" if configured else "not configured") in warning
    assert "narrative fallback" in warning
    assert not adventure.get("locations")
    board = app._narrative_board(adventure)
    assert board.get_tile(1, 1).walkable


def test_partial_local_grid_is_never_used_for_synthesis(monkeypatch) -> None:
    from quest.parser import parse_quest_text
    from quest.synthesizer import synthesize_board

    class PartialVision:
        def __init__(self):
            self.calls = 0

        def analyze(self, image, prompt):
            self.calls += 1
            if self.calls == 1:
                return MapVisionResult({"regions": [{"name": "Map", "bounds": [0, 0, 100, 100]}]}, "fake")
            return MapVisionResult({"cells": [{"x": 0, "y": 0, "kind": "wall", "confidence": 1}]}, "fake")

    monkeypatch.setattr("quest.map_extraction.detect_grid_lines", lambda image: {
        "width": 2, "height": 2, "bounds": [0, 0, 100, 100],
    })
    candidates, _ = extract_map_candidates(_pdf_with_vector_map(50, 50), PartialVision())
    candidate = candidates[0]
    assert candidate.grid is None and "Incomplete" in candidate.issue
    manifest = parse_quest_text("# Quest: Test\n## Area 1: Room\nDimensions: 6x6")
    fallback = synthesize_board(manifest, location={"status": "pending_review", "grid": candidate.grid})
    assert fallback.tiles == synthesize_board(manifest).tiles
    assert fallback.fallback_reason


def test_conservative_shared_asset_matching_rules() -> None:
    from quest.shared_scene_assets import match_shared_asset

    dummy_mesh = {
        "vertices": [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
        "triangles": [[0, 1, 2]],
        "color": "#7A7A7A",
    }
    shared_assets = [
        {
            "asset_id": "generated.00000000000000000000000000000001",
            "revision": 1,
            "kind": "altar",
            "material": "stone",
            "style": "gothic",
            "renderers": ["2d-tactical", "3d-immersive"],
            "mesh": dummy_mesh,
        },
        {
            "asset_id": "generated.00000000000000000000000000000002",
            "revision": 1,
            "kind": "altar",
            "material": "wood",
            "style": None,
            "renderers": ["2d-tactical", "3d-immersive"],
            "mesh": dummy_mesh,
        },
    ]

    # Exact match: altar + stone + gothic
    comp_exact = {"id": "c1", "kind": "altar", "description": "A gothic stone altar"}
    match = match_shared_asset(comp_exact, shared_assets)
    assert match is not None
    assert match["asset_id"] == "generated.00000000000000000000000000000001"
    assert match["source"] == "shared"

    # Conflicting style: asks for rustic stone altar
    comp_wrong_style = {"id": "c2", "kind": "altar", "description": "A rustic stone altar"}
    assert match_shared_asset(comp_wrong_style, shared_assets) is None

    # Conflicting material: asks for iron altar
    comp_wrong_mat = {"id": "c3", "kind": "altar", "description": "An iron altar"}
    assert match_shared_asset(comp_wrong_mat, shared_assets) is None

    # Unknown material: no material mentioned
    comp_no_mat = {"id": "c4", "kind": "altar", "description": "A large altar"}
    assert match_shared_asset(comp_no_mat, shared_assets) is None

    # Ambiguous material: both wood and stone mentioned
    comp_ambiguous = {"id": "c5", "kind": "altar", "description": "An altar of wood and stone"}
    assert match_shared_asset(comp_ambiguous, shared_assets) is None

    # Different kind: door instead of altar
    comp_wrong_kind = {"id": "c6", "kind": "door", "description": "A wooden door"}
    assert match_shared_asset(comp_wrong_kind, shared_assets) is None

    # Deterministic tie-breaking: prefer higher revision then lower asset_id
    shared_tie = [
        {
            "asset_id": "generated.bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
            "revision": 1,
            "kind": "table",
            "material": "wood",
            "style": None,
            "renderers": ["2d-tactical", "3d-immersive"],
            "mesh": dummy_mesh,
        },
        {
            "asset_id": "generated.aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            "revision": 1,
            "kind": "table",
            "material": "wood",
            "style": None,
            "renderers": ["2d-tactical", "3d-immersive"],
            "mesh": dummy_mesh,
        },
    ]
    comp_table = {"id": "c7", "kind": "table", "description": "A wooden table"}
    tie_match = match_shared_asset(comp_table, shared_tie)
    assert tie_match is not None
    assert tie_match["asset_id"] == "generated.aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"


def test_cross_journey_shared_asset_reuse_and_pinned_scene_preservation(tmp_path) -> None:
    from pathlib import Path
    from clients.creation_service import CharacterCreationApplication
    from quest.shared_scene_assets import publish_asset

    dummy_mesh = {
        "vertices": [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
        "triangles": [[0, 1, 2]],
        "color": "#7A7A7A",
    }
    app = CharacterCreationApplication(Path.cwd(), tmp_path)
    library_dir = tmp_path / "shared-scene-assets"
    library_dir.mkdir(parents=True, exist_ok=True)

    shared_record = {
        "asset_id": "generated.1234567890abcdef1234567890abcdef",
        "revision": 1,
        "name": "Carved Stone Altar",
        "kind": "altar",
        "material": "stone",
        "style": "gothic",
        "renderers": ["2d-tactical", "3d-immersive"],
        "mesh": dummy_mesh,
        "source": {"adventure_id": "adv-1", "component_id": "altar_1"},
    }
    publish_asset(library_dir, shared_record)

    blueprint = {
        "revision": 1,
        "partial": False,
        "locations": [
            {
                "id": "loc-1",
                "components": [
                    {"id": "comp-1", "kind": "altar", "description": "A gothic stone altar", "evidence": "quote"}
                ],
            }
        ],
        "starting_locations": [{"location_id": "loc-1", "source_supported": True}],
        "unassigned": [],
    }
    adventure = {
        "id": "adv-2",
        "analysis_stages": {"blueprint": {"status": "complete", "result": blueprint}},
        "asset_generation": {"proposals": []},
    }

    readiness = app._check_scene_readiness(adventure, blueprint, "loc-1")
    shared_matches = [m for m in readiness["matches"] if m["asset_id"] == shared_record["asset_id"]]
    assert len(shared_matches) == 1
    assert shared_matches[0]["source"] == "shared"
    assert shared_matches[0]["revision"] == 1

    # Pin the asset in an accepted generated scene
    adventure["generated_scene"] = {
        "review_status": "accepted",
        "location_id": "loc-1",
        "assets": shared_matches,
    }
    pinned_readiness = app._check_scene_readiness(adventure, blueprint, "loc-1")
    pinned_matches = [m for m in pinned_readiness["matches"] if m["asset_id"] == shared_record["asset_id"]]
    assert len(pinned_matches) == 1
    assert pinned_matches[0]["mesh"] == dummy_mesh


