"""Loopback-only Ollama adapter for PDF map analysis."""

from __future__ import annotations

import base64
import http.client
import ipaddress
import json
import math
import socket
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit


MAX_IMAGE_BYTES = 16 * 1024 * 1024
MAX_RESPONSE_BYTES = 4 * 1024 * 1024


class MapVisionError(RuntimeError):
    """Local map analysis failed."""


@dataclass(frozen=True)
class MapVisionResult:
    output: dict[str, Any]
    model: str
    provider: str = "ollama"


class OllamaMapVision:
    def __init__(
        self,
        endpoint: str,
        model: str,
        *,
        local_only_acknowledged: bool = False,
        timeout_seconds: float = 600.0,
    ) -> None:
        if local_only_acknowledged is not True:
            raise ValueError("Acknowledge that Ollama cloud features are disabled and the model is local")
        try:
            parsed = urlsplit(endpoint)
            host = parsed.hostname
            port = parsed.port
            address = ipaddress.ip_address("127.0.0.1" if host == "localhost" else host or "")
        except ValueError as error:
            raise ValueError("Map vision endpoint must use a loopback IP or localhost") from error
        if (
            parsed.scheme != "http"
            or not address.is_loopback
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Map vision endpoint must be a plain HTTP loopback origin")
        if not isinstance(model, str) or not model.strip():
            raise ValueError("Map vision model must not be empty")
        if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError("Map vision timeout must be positive and finite")
        self._host = str(address)
        self._port = port or 11434
        self.model = model.strip()
        self.timeout_seconds = timeout_seconds

    def analyze(self, image: bytes, prompt: str) -> MapVisionResult:
        if not isinstance(image, bytes) or not image or len(image) > MAX_IMAGE_BYTES:
            raise ValueError("Map image must be nonempty bytes within the image size limit")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("Map analysis prompt must not be empty")
        return self._generate({
            "model": self.model,
            "prompt": prompt,
            "images": [base64.b64encode(image).decode("ascii")],
            "format": "json",
            "stream": False,
        })

    def _generate(self, request: dict[str, Any]) -> MapVisionResult:
        payload = json.dumps(request).encode("utf-8")
        connection = http.client.HTTPConnection(self._host, self._port, timeout=self.timeout_seconds)
        try:
            connection.request(
                "POST", "/api/generate", body=payload,
                headers={"Content-Type": "application/json", "Accept": "application/json"},
            )
            response = connection.getresponse()
            if response.status != 200:
                raise MapVisionError(f"Local Ollama returned HTTP {response.status}")
            if request.get("stream") is True:
                fragments = []
                total = 0
                done = False
                while True:
                    line = response.readline(MAX_RESPONSE_BYTES + 1)
                    if not line:
                        break
                    total += len(line)
                    if total > MAX_RESPONSE_BYTES:
                        raise MapVisionError("Local Ollama response exceeds the size limit")
                    envelope = json.loads(line)
                    if not isinstance(envelope, dict):
                        raise MapVisionError("Local Ollama returned an invalid stream response")
                    if envelope.get("error"):
                        raise MapVisionError(f"Local Ollama returned an error: {envelope['error']}")
                    if not isinstance(envelope.get("response"), str):
                        raise MapVisionError("Local Ollama returned an invalid stream response")
                    fragments.append(envelope["response"])
                    if envelope.get("done") is True:
                        if envelope.get("done_reason") not in (None, "stop"):
                            raise MapVisionError(f"Local Ollama generation stopped: {envelope['done_reason']}")
                        done = True
                        break
                if not done:
                    raise MapVisionError("Local Ollama stream ended before generation completed")
                output = json.loads("".join(fragments))
            else:
                data = response.read(MAX_RESPONSE_BYTES + 1)
                if len(data) > MAX_RESPONSE_BYTES:
                    raise MapVisionError("Local Ollama response exceeds the size limit")
                envelope = json.loads(data)
                if not isinstance(envelope, dict) or not isinstance(envelope.get("response"), str):
                    raise MapVisionError("Local Ollama returned an invalid response")
                output = json.loads(envelope["response"])
            if not isinstance(output, dict):
                raise MapVisionError("Local Ollama output must be a JSON object")
            return MapVisionResult(output=output, model=request.get("model", self.model))
        except (socket.timeout, TimeoutError) as error:
            raise MapVisionError(
                f"Local Ollama request timed out after {self.timeout_seconds:g} seconds without a response"
            ) from error
        except (OSError, http.client.HTTPException, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise MapVisionError(f"Local Ollama request failed: {error}") from error
        finally:
            connection.close()
