"""Build and run the local WebGL app, Ollama models, and Python service in order."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]
BUILD_DIR = ROOT / "UnityClient" / "Build" / "WebGL"
OLLAMA_URL = "http://127.0.0.1:11434"
OLLAMA_MODELS = (
    "qwen2.5vl:7b",
    "qwen3:14b",
    "llama3.1:8b",
    "llama3.1:8b-instruct-q4_K_M",
)


def get_json(url: str, timeout: float = 2.0) -> dict:
    with urlopen(url, timeout=timeout) as response:
        return json.load(response)


def wait_for_json(url: str, timeout: float, description: str) -> dict:
    deadline = time.monotonic() + timeout
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        try:
            return get_json(url)
        except (OSError, URLError, ValueError) as error:
            last_error = error
            time.sleep(1)
    raise RuntimeError(f"{description} did not become ready: {last_error}")


def ensure_ollama(models: tuple[str, ...], pull_models: bool) -> subprocess.Popen | None:
    owned_process = None
    try:
        get_json(f"{OLLAMA_URL}/api/tags")
        print("Reusing Ollama at 127.0.0.1:11434.")
        print(
            "Ensure this independently started Ollama has cloud features disabled "
            "and uses local models; its configuration cannot be verified here.",
            flush=True,
        )
    except (OSError, URLError, ValueError):
        executable = shutil.which("ollama")
        if executable is None:
            raise RuntimeError("Ollama is required but `ollama` is not on PATH.")
        env = os.environ.copy()
        env["OLLAMA_NO_CLOUD"] = "1"
        env["OLLAMA_HOST"] = "127.0.0.1:11434"
        owned_process = subprocess.Popen([executable, "serve"], cwd=ROOT, env=env)
        wait_for_json(f"{OLLAMA_URL}/api/tags", 90, "Ollama")

    tags = get_json(f"{OLLAMA_URL}/api/tags")
    installed = {item.get("name") for item in tags.get("models", [])}
    missing = [model for model in models if model not in installed]
    if missing and not pull_models:
        raise RuntimeError(
            "Required local Ollama models are missing: " + ", ".join(missing)
            + ". Rerun without --skip-model-pull."
        )
    executable = shutil.which("ollama")
    if missing and executable is None:
        raise RuntimeError("Cannot download missing models because `ollama` is not on PATH.")
    for model in missing:
        print(f"Downloading required local model: {model}", flush=True)
        subprocess.run([executable, "pull", model], cwd=ROOT, check=True)
    return owned_process


def start_application(port: int, data_directory: Path) -> subprocess.Popen:
    command = [
        sys.executable,
        str(ROOT / "tools" / "serve_webgl.py"),
        "--directory",
        str(BUILD_DIR),
        "--port",
        str(port),
        "--data-directory",
        str(data_directory.expanduser()),
        "--map-ollama-model",
        "qwen2.5vl:7b",
        "--acknowledge-map-ollama-local-only",
        "--text-ollama-model",
        "qwen3:14b",
        "--blueprint-ollama-model",
        "qwen3:14b",
        "--acknowledge-text-ollama-local-only",
        "--asset-ollama-model",
        "llama3.1:8b-instruct-q4_K_M",
        "--acknowledge-asset-ollama-local-only",
    ]
    return subprocess.Popen(command, cwd=ROOT)


def ensure_port_available(port: int) -> None:
    with socket.socket() as connection:
        if connection.connect_ex(("127.0.0.1", port)) == 0:
            raise RuntimeError(
                f"Port {port} is already in use. Stop its service or choose another --port."
            )


def stop_owned_process(process: subprocess.Popen | None) -> None:
    if process is None or process.poll() is not None:
        return
    process.send_signal(signal.SIGTERM)
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--data-directory",
        type=Path,
        default=Path.home() / ".universal-rpg-board" / "data",
    )
    parser.add_argument("--skip-build", action="store_true", help="Use the existing WebGL build")
    parser.add_argument(
        "--skip-model-pull",
        action="store_true",
        help="Fail rather than download any missing Ollama models",
    )
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")

    owned_ollama = None
    application = None
    try:
        if not args.skip_build:
            unity = shutil.which("unity")
            if unity is None:
                raise RuntimeError("Unity CLI is required to build the WebGL client.")
            subprocess.run(
                [
                    unity,
                    "build",
                    str(ROOT / "UnityClient"),
                    "--target",
                    "WebGL",
                    "--execute-method",
                    "WebGLBuild.Build",
                    "--output-path",
                    str(BUILD_DIR),
                ],
                cwd=ROOT,
                check=True,
            )
        if not (BUILD_DIR / "index.html").is_file():
            raise RuntimeError(f"WebGL build is missing: {BUILD_DIR / 'index.html'}")

        ensure_port_available(args.port)
        owned_ollama = ensure_ollama(OLLAMA_MODELS, not args.skip_model_pull)
        application = start_application(args.port, args.data_directory)
        base_url = f"http://127.0.0.1:{args.port}"
        wait_for_json(f"{base_url}/api/rulesets", 30, "Python service")
        if application.poll() is not None:
            raise RuntimeError(f"Python service exited with status {application.returncode}.")
        print(f"Platform ready at {base_url}", flush=True)
        print("Press Ctrl-C to stop the Python service and any Ollama process started by this runner.")
        while True:
            if application.poll() is not None:
                raise RuntimeError(f"Python service exited with status {application.returncode}.")
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping platform services...", flush=True)
    except (OSError, subprocess.CalledProcessError, RuntimeError) as error:
        print(f"Platform startup failed: {error}", file=sys.stderr)
        return 1
    finally:
        stop_owned_process(application)
        stop_owned_process(owned_ollama)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
