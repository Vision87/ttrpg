import json
import threading
from functools import partial
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch
import zlib

import pytest

from clients.creation_service import CharacterCreationApplication
from clients.portrait_generation import GeneratedImage
from tools.serve_webgl import CharacterServiceWebGLHandler


def test_map_model_timeout_is_configurable() -> None:
    from tools.serve_webgl import main

    args = [
        "serve_webgl.py", "--map-ollama-model", "local-model",
        "--acknowledge-map-ollama-local-only", "--map-ollama-timeout", "900",
    ]
    with patch("sys.argv", args), \
         patch("tools.serve_webgl.OllamaMapVision") as vision, \
         patch("tools.serve_webgl.CharacterCreationApplication"), \
         patch("tools.serve_webgl.ThreadingHTTPServer"):
        main()
    assert vision.call_args.kwargs["timeout_seconds"] == 900


def test_text_model_requires_local_only_acknowledgment() -> None:
    from tools.serve_webgl import main

    args = ["serve_webgl.py", "--text-ollama-model", "text-model"]
    with patch("sys.argv", args), pytest.raises(SystemExit):
        main()


def test_runner_reports_missing_required_model() -> None:
    from tools.run_platform import ensure_ollama

    with patch("tools.run_platform.get_json", return_value={"models": []}), \
         pytest.raises(RuntimeError, match="qwen3:14b"):
        ensure_ollama(("qwen3:14b",), pull_models=False)


def test_text_model_is_configured_separately() -> None:
    from tools.serve_webgl import main

    args = [
        "serve_webgl.py", "--text-ollama-model", "text-model",
        "--blueprint-ollama-model", "qwen3:8b",
        "--acknowledge-text-ollama-local-only", "--text-ollama-timeout", "850",
    ]
    with patch("sys.argv", args), \
         patch("tools.serve_webgl.OllamaTextAnalysis") as text_model, \
         patch("tools.serve_webgl.CharacterCreationApplication"), \
         patch("tools.serve_webgl.ThreadingHTTPServer"):
        main()
    assert text_model.call_args.args[1] == "text-model"
    assert text_model.call_args.kwargs["timeout_seconds"] == 850
    assert text_model.call_args.kwargs["local_only_acknowledged"] is True
    assert text_model.call_args.kwargs["blueprint_layout_model"] == "qwen3:8b"


def test_blueprint_model_defaults_to_qwen3_14b() -> None:
    from tools.serve_webgl import main

    args = [
        "serve_webgl.py", "--text-ollama-model", "text-model",
        "--acknowledge-text-ollama-local-only",
    ]
    with patch("sys.argv", args), \
         patch("tools.serve_webgl.OllamaTextAnalysis") as text_model, \
         patch("tools.serve_webgl.CharacterCreationApplication"), \
         patch("tools.serve_webgl.ThreadingHTTPServer"):
        main()
    assert text_model.call_args.kwargs["blueprint_layout_model"] == "qwen3:14b"


def test_asset_model_requires_acknowledgment_and_uses_configured_default() -> None:
    from tools.serve_webgl import main

    args = ["serve_webgl.py", "--acknowledge-asset-ollama-local-only"]
    with patch("sys.argv", args), \
         patch("tools.serve_webgl.OllamaAssetGenerator") as asset_model, \
         patch("tools.serve_webgl.CharacterCreationApplication"), \
         patch("tools.serve_webgl.ThreadingHTTPServer"):
        main()
    assert asset_model.call_args.args[1] == "llama3.1:8b-instruct-q4_K_M"
    assert asset_model.call_args.kwargs["local_only_acknowledged"] is True


def _png_image() -> bytes:
    def chunk(name: bytes, data: bytes) -> bytes:
        content = name + data
        return (
            struct.pack(">I", len(data))
            + content
            + struct.pack(">I", zlib.crc32(content) & 0xFFFFFFFF)
        )

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">2I5B", 1, 1, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b"\x00\x00\x00\x00"))
        + chunk(b"IEND", b"")
    )


def test_webgl_server_serves_api_static_files_and_gzip_headers() -> None:
    with TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "index.html").write_text("<html>demo</html>")
        (root / "app.js.gz").write_bytes(b"compressed")
        app = CharacterCreationApplication(Path.cwd(), root / "data")
        handler = partial(
            CharacterServiceWebGLHandler,
            directory=str(root),
            application=app,
        )
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base_url = f"http://127.0.0.1:{server.server_port}"
        try:
            with urlopen(f"{base_url}/api/rulesets") as response:
                rulesets = json.loads(response.read())
                assert response.status == 200
                assert len(rulesets["rulesets"]) == 2
                assert (
                    response.headers["Cross-Origin-Opener-Policy"]
                    == "same-origin"
                )
                assert (
                    response.headers["Cross-Origin-Embedder-Policy"]
                    == "require-corp"
                )

            with urlopen(f"{base_url}/") as response:
                assert response.read() == b"<html>demo</html>"
                assert (
                    response.headers["Cross-Origin-Opener-Policy"]
                    == "same-origin"
                )
                assert (
                    response.headers["Cross-Origin-Embedder-Policy"]
                    == "require-corp"
                )

            with urlopen(f"{base_url}/app.js.gz") as response:
                assert response.headers["Content-Encoding"] == "gzip"
                assert response.headers["Content-Type"] == "application/javascript"

            create_request = Request(
                f"{base_url}/api/drafts",
                data=json.dumps(
                    {"ruleset_id": "dnd35-core", "name": "Delete over HTTP"}
                ).encode(),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(create_request) as response:
                draft_id = json.loads(response.read())["draft"]["id"]
            delete_request = Request(
                f"{base_url}/api/drafts/{draft_id}",
                method="DELETE",
            )
            with urlopen(delete_request) as response:
                assert response.status == 200
                assert json.loads(response.read()) == {"deleted": draft_id}

            request = Request(
                f"{base_url}/api/drafts",
                data=b"{broken",
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                urlopen(request)
            except HTTPError as error:
                assert error.code == 400
                assert json.loads(error.read())["error"]["code"] == "invalid-json"
            else:
                raise AssertionError("expected malformed JSON request to fail")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


def test_webgl_server_allows_larger_adventure_ingestion_requests() -> None:
    class EchoApplication:
        def handle(self, method, path, payload):
            return 200, {"text_length": len(payload["text"])}

    with TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "index.html").write_text("<html>demo</html>")
        handler = partial(
            CharacterServiceWebGLHandler,
            directory=str(root),
            application=EchoApplication(),
        )
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base_url = f"http://127.0.0.1:{server.server_port}"
        payload = json.dumps({"text": "x" * 1_100_000}).encode()
        try:
            ingest = Request(
                f"{base_url}/api/rulesets/dnd35-core/adventures/ingest",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(ingest) as response:
                assert response.status == 200
                assert json.loads(response.read())["text_length"] == 1_100_000

            ingest_job = Request(
                f"{base_url}/api/rulesets/dnd35-core/adventures/ingest/jobs",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(ingest_job) as response:
                assert response.status == 200
                assert json.loads(response.read())["text_length"] == 1_100_000

            retry = Request(
                f"{base_url}/api/rulesets/dnd35-core/adventures/id/analyze-maps/jobs",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(retry) as response:
                assert response.status == 200
                assert json.loads(response.read())["text_length"] == 1_100_000

            connection = HTTPConnection("127.0.0.1", server.server_port)
            connection.putrequest("POST", "/api/drafts")
            connection.putheader("Content-Type", "application/json")
            connection.putheader("Content-Length", str(len(payload)))
            connection.endheaders()
            response = connection.getresponse()
            assert response.status == 413
            assert json.loads(response.read())["error"]["code"] == "request-too-large"
            connection.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


def test_webgl_portrait_image_route_returns_only_stored_image_bytes() -> None:
    class Generator:
        def configuration_payload(self) -> dict:
            return {
                "comfyui_configured": True,
                "comfyui_destination": "http://127.0.0.1:8188",
                "comfyui_workflow": "portrait.json",
                "comfyui_model": "",
                "ollama_enabled": False,
                "ollama_destination": "",
                "ollama_model": "",
            }

        def generate(self, workflow, description: str):
            return (
                GeneratedImage(
                    _png_image(),
                    "image/png",
                    "portrait.json",
                    None,
                ),
                {"source": "ComfyUI", "source_terms": "not supplied"},
            )

    with TemporaryDirectory() as directory:
        root = Path(directory)
        app = CharacterCreationApplication(Path.cwd(), root / "data", Generator())
        handler = partial(
            CharacterServiceWebGLHandler,
            directory=str(root),
            application=app,
        )
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base_url = f"http://127.0.0.1:{server.server_port}"
        try:
            create = Request(
                f"{base_url}/api/drafts",
                data=b'{"ruleset_id":"dnd35-core","name":"Binary portrait"}',
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(create) as response:
                draft_id = json.loads(response.read())["draft"]["id"]

            generate = Request(
                f"{base_url}/api/drafts/{draft_id}/portrait-candidates",
                data=b'{"description":""}',
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(generate) as response:
                generated = json.loads(response.read())
            candidate = generated["portrait_generation"]["candidate"]

            with urlopen(base_url + candidate["image_url"]) as response:
                image = response.read()
                assert response.status == 200
                assert response.headers["Content-Type"] == "image/png"
                assert response.headers["X-Content-Type-Options"] == "nosniff"
                assert image == _png_image()

            apply_candidate = Request(
                f"{base_url}/api/drafts/{draft_id}/portrait-candidates/"
                f"{candidate['candidate_id']}/apply",
                data=b"{}",
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(apply_candidate) as response:
                applied = json.loads(response.read())
            applied_portrait = applied["portrait_generation"]["applied"]
            with urlopen(base_url + applied_portrait["image_url"]) as response:
                assert response.status == 200
                assert response.headers["Content-Type"] == "image/png"
                assert response.read() == _png_image()

            unsafe = (
                f"{base_url}/api/drafts/{draft_id}/portrait-candidates/"
                "..%2F..%2Fetc%2Fpasswd/image"
            )
            try:
                urlopen(unsafe)
            except HTTPError as error:
                assert error.code in {400, 404}
            else:
                raise AssertionError("expected unsafe portrait reference to fail")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)
