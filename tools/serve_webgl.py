"""Serve the Unity WebGL build with the headers required by compressed assets."""

from __future__ import annotations

import argparse
import json
import mimetypes
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
from typing import Any
from urllib.parse import urlsplit

PROJECT_ROOT = Path(__file__).resolve().parent.parent
_MAX_API_REQUEST_BYTES = 1_048_576
_MAX_ADVENTURE_INGEST_REQUEST_BYTES = 12 * 1024 * 1024
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from clients.creation_service import CharacterCreationApplication
from clients.portrait_generation import (
    ComfyUIWorkflowClient,
    OllamaPromptRefiner,
    PortraitGenerationService,
)
from quest.map_vision import OllamaMapVision
from quest.pdf_text_analysis import DEFAULT_BLUEPRINT_LAYOUT_MODEL, OllamaTextAnalysis
from quest.procedural_assets import DEFAULT_ASSET_MODEL, OllamaAssetGenerator


class UnityWebGLHandler(SimpleHTTPRequestHandler):
    def send_head(self):
        if "If-Modified-Since" in self.headers:
            del self.headers["If-Modified-Since"]
        return super().send_head()

    def guess_type(self, path: str) -> str:
        if path.endswith(".wasm.gz"):
            return "application/wasm"
        if path.endswith(".js.gz"):
            return "application/javascript"
        if path.endswith(".gz"):
            return "application/octet-stream"
        if path.endswith(".wasm"):
            return "application/wasm"
        return super().guess_type(path)

    def end_headers(self) -> None:
        path = self.translate_path(self.path)
        if path.endswith(".gz"):
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Embedder-Policy", "require-corp")
        super().end_headers()


class CharacterServiceWebGLHandler(UnityWebGLHandler):
    def __init__(
        self,
        *args: Any,
        application: CharacterCreationApplication,
        **kwargs: Any,
    ) -> None:
        self.application = application
        super().__init__(*args, **kwargs)

    def do_GET(self) -> None:
        if self.path.startswith("/api/"):
            api_path = urlsplit(self.path).path
            if api_path.endswith("/image") and (
                api_path.startswith("/api/drafts/")
                or api_path.startswith("/api/portraits/generated/")
                or api_path.startswith("/api/rulesets/")
            ):
                self._handle_image()
                return
            self._handle_api("GET")
            return
        super().do_GET()

    def do_POST(self) -> None:
        self._handle_api("POST")

    def do_PUT(self) -> None:
        self._handle_api("PUT")

    def do_DELETE(self) -> None:
        self._handle_api("DELETE")

    def _handle_api(self, method: str) -> None:
        if not self.path.startswith("/api/"):
            self.send_error(404)
            return
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._write_json(400, {"error": {"code": "invalid-content-length"}})
            return
        if content_length < 0:
            self._write_json(400, {"error": {"code": "invalid-content-length"}})
            return
        api_path = urlsplit(self.path).path
        path_parts = api_path.split("/")
        is_adventure_ingest = (
            method == "POST"
            and len(path_parts) in (6, 7)
            and path_parts[1:3] == ["api", "rulesets"]
            and path_parts[4:6] == ["adventures", "ingest"]
            and (len(path_parts) == 6 or path_parts[6] == "jobs")
        )
        is_adventure_review = (
            method == "PUT"
            and len(path_parts) == 7
            and path_parts[1:3] == ["api", "rulesets"]
            and path_parts[4] == "adventures"
            and path_parts[6] == "review"
        )
        is_adventure_retry = (
            method == "POST"
            and len(path_parts) in (7, 8)
            and path_parts[1:3] == ["api", "rulesets"]
            and path_parts[4] == "adventures"
            and path_parts[6] == "analyze-maps"
            and (len(path_parts) == 7 or path_parts[7] == "jobs")
        )
        max_request_bytes = (
            32 * 1024 * 1024 if is_adventure_review else
            _MAX_ADVENTURE_INGEST_REQUEST_BYTES if is_adventure_ingest or is_adventure_retry else _MAX_API_REQUEST_BYTES
        )
        if content_length > max_request_bytes:
            self._write_json(413, {"error": {"code": "request-too-large"}})
            return

        payload: dict[str, Any] | None = None
        if content_length:
            try:
                decoded = json.loads(self.rfile.read(content_length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._write_json(400, {"error": {"code": "invalid-json"}})
                return
            if not isinstance(decoded, dict):
                self._write_json(400, {"error": {"code": "json-object-required"}})
                return
            payload = decoded
        status, response = self.application.handle(method, self.path, payload)
        self._write_json(status, response)

    def _handle_image(self) -> None:
        status, content, content_type = self.application.handle_image(
            "GET",
            self.path,
        )
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if content:
            self.wfile.write(content)

    def _write_json(self, status: int, response: dict[str, Any]) -> None:
        encoded = json.dumps(response, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(encoded)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", default="UnityClient/Build/WebGL")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--data-directory",
        default=str(Path.home() / ".universal-rpg-board" / "data"),
    )
    parser.add_argument(
        "--comfyui-url",
        default="http://127.0.0.1:8188",
        help="ComfyUI server URL (default: http://127.0.0.1:8188)",
    )
    parser.add_argument(
        "--comfyui-workflow",
        type=Path,
        help="Path to a ComfyUI API-export workflow containing the prompt placeholder",
    )
    parser.add_argument(
        "--comfyui-model",
        help="Optional provenance label for the image model/checkpoint",
    )
    parser.add_argument(
        "--comfyui-terms",
        help="Optional source or usage terms supplied for the ComfyUI model/workflow",
    )
    parser.add_argument(
        "--comfyui-timeout",
        type=float,
        default=600.0,
        help="Maximum seconds to wait for ComfyUI output",
    )
    parser.add_argument(
        "--ollama-url",
        default="http://127.0.0.1:11434",
        help="Optional Ollama server URL",
    )
    parser.add_argument(
        "--ollama-model",
        help="Optional Ollama model used to refine the visual prompt",
    )
    parser.add_argument(
        "--ollama-terms",
        help="Optional source or usage terms supplied for the Ollama model",
    )
    parser.add_argument(
        "--map-ollama-url",
        default="http://127.0.0.1:11434",
        help="Loopback URL of the independently managed Ollama map vision server",
    )
    parser.add_argument(
        "--map-ollama-model",
        help="Local multimodal model for PDF map analysis",
    )
    parser.add_argument(
        "--map-ollama-timeout",
        type=float,
        default=600.0,
        help="Maximum seconds per Ollama map inference request (default: 600)",
    )
    parser.add_argument(
        "--acknowledge-map-ollama-local-only",
        action="store_true",
        help="Acknowledge that Ollama cloud features are disabled and the map model is local",
    )
    parser.add_argument(
        "--text-ollama-url", default="http://127.0.0.1:11434",
        help="Loopback URL of the independently managed Ollama text server",
    )
    parser.add_argument("--text-ollama-model", help="Local model for PDF text analysis")
    parser.add_argument(
        "--blueprint-ollama-model", default=DEFAULT_BLUEPRINT_LAYOUT_MODEL,
        help=f"Local model for 2D text-derived blueprint layout (default: {DEFAULT_BLUEPRINT_LAYOUT_MODEL})",
    )
    parser.add_argument(
        "--text-ollama-timeout", type=float, default=600.0,
        help="Maximum seconds without Ollama text response data (default: 600)",
    )
    parser.add_argument(
        "--acknowledge-text-ollama-local-only", action="store_true",
        help="Acknowledge that Ollama cloud features are disabled and the text model is local",
    )
    parser.add_argument(
        "--asset-ollama-url", default="http://127.0.0.1:11434",
        help="Loopback URL of the independently managed Ollama procedural-asset server",
    )
    parser.add_argument(
        "--asset-ollama-model",
        help=f"Local procedural-asset model (default when enabled: {DEFAULT_ASSET_MODEL})",
    )
    parser.add_argument(
        "--asset-ollama-timeout", type=float, default=600.0,
        help="Maximum seconds per asset inference request (default: 600)",
    )
    parser.add_argument(
        "--acknowledge-asset-ollama-local-only", action="store_true",
        help="Acknowledge that Ollama cloud features are disabled and the asset model is local",
    )
    args = parser.parse_args()

    if args.map_ollama_model and not args.acknowledge_map_ollama_local_only:
        parser.error("--map-ollama-model requires --acknowledge-map-ollama-local-only")
    if args.acknowledge_map_ollama_local_only and not args.map_ollama_model:
        parser.error("--acknowledge-map-ollama-local-only requires --map-ollama-model")
    if args.text_ollama_model and not args.acknowledge_text_ollama_local_only:
        parser.error("--text-ollama-model requires --acknowledge-text-ollama-local-only")
    if args.acknowledge_text_ollama_local_only and not args.text_ollama_model:
        parser.error("--acknowledge-text-ollama-local-only requires --text-ollama-model")
    if args.asset_ollama_model and not args.acknowledge_asset_ollama_local_only:
        parser.error("--asset-ollama-model requires --acknowledge-asset-ollama-local-only")
    asset_model = args.asset_ollama_model or (
        DEFAULT_ASSET_MODEL if args.acknowledge_asset_ollama_local_only else None
    )
    map_vision = (
        OllamaMapVision(
            args.map_ollama_url,
            args.map_ollama_model,
            local_only_acknowledged=True,
            timeout_seconds=args.map_ollama_timeout,
        )
        if args.map_ollama_model
        else None
    )
    text_analysis = (
        OllamaTextAnalysis(
            args.text_ollama_url, args.text_ollama_model,
            blueprint_layout_model=args.blueprint_ollama_model,
            local_only_acknowledged=True, timeout_seconds=args.text_ollama_timeout,
        )
        if args.text_ollama_model else None
    )
    asset_generator = (
        OllamaAssetGenerator(
            args.asset_ollama_url, asset_model,
            local_only_acknowledged=True, timeout_seconds=args.asset_ollama_timeout,
        )
        if asset_model else None
    )
    portrait_generation = PortraitGenerationService(
        ComfyUIWorkflowClient(
            args.comfyui_url,
            args.comfyui_workflow,
            model_name=args.comfyui_model,
            timeout_seconds=args.comfyui_timeout,
        ),
        (
            OllamaPromptRefiner(args.ollama_url, args.ollama_model)
            if args.ollama_model
            else None
        ),
        comfyui_terms=args.comfyui_terms,
        ollama_terms=args.ollama_terms,
    )
    application = CharacterCreationApplication(
        PROJECT_ROOT,
        Path(args.data_directory).expanduser(),
        portrait_generation,
        map_vision,
        text_analysis,
        asset_generator,
    )
    handler = partial(
        CharacterServiceWebGLHandler,
        directory=args.directory,
        application=application,
    )
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    print(
        f"Serving {args.directory} and character service at "
        f"http://127.0.0.1:{args.port}",
        flush=True,
    )
    server.serve_forever()


if __name__ == "__main__":
    main()
