# Universal RPG Board

Universal RPG Board is a multi-ruleset tabletop RPG platform. It combines Python domain and service code, ruleset content packages, and a Unity WebGL client to support character creation and local tabletop play.

## What it does

- Builds character workflows from ruleset package metadata, including choices, validation, equipment, and appearance.
- Keeps characters, ruleset packages, campaigns, sessions, and presentation assets in separate domain areas.
- Renders the client through Unity WebGL, with 2D tactical and 3D immersive projection components.
- Imports journeys from text or text-bearing PDFs, reviews map candidates and linked locations, and launches a local solo journey with an assembled party.
- Currently includes D&D 3.5 and Dark Heresy (1st edition) creation packages.

## Architecture

- `content/` contains ruleset packages and authored game data.
- `rules/`, `character/`, `campaign/`, `quest/`, and `session/` contain Python domain, adventure ingestion, and rules logic.
- `clients/` and `tools/serve_webgl.py` expose the local character-creation service and serve the WebGL build.
- `UnityClient/` contains the browser client and its tactical and immersive renderers.

The local service is authoritative for character creation, saved drafts, and active journey sessions; the Unity client presents the workflow and communicates with the service over HTTP.

## Dependencies

### Runtime

- Python 3.10 or newer. Install the runtime dependencies with `python3 -m pip install -r requirements.txt`:
  - `pypdf>=5.0` extracts text from uploaded adventure PDFs.
  - `pypdfium2>=4.30,<6` renders PDF pages for map analysis.
  - `Pillow>=10` processes map images and detects grid lines.
- Scanned PDF pages require the locally installed Tesseract OCR executable and
  English (`eng`) language data. For example, on macOS install with
  `brew install tesseract`, then check `tesseract --list-langs`. Tesseract must
  be on the service's `PATH`; missing language data or an unavailable engine
  is reported as a retryable extraction error. Pages with empty or visibly
  garbled native text are sent to OCR; this heuristic cannot detect every
  incomplete text layer, and OCR output can be inaccurate.
- Optional portrait generation requires a separately installed ComfyUI server,
  an API-export workflow, and a compatible checkpoint. The service calls
  ComfyUI's HTTP API; it does not bundle ComfyUI, PyTorch, or model weights.
  The local Intel macOS CPU setup was tested with ComfyUI 0.3.0, PyTorch 2.2.2,
  and torchvision 0.17.2. Use versions compatible with your operating system
  and hardware, and follow the checkpoint's license.
- Optional Ollama can refine portrait prompts or analyze PDF map images. Portrait
  image generation still requires ComfyUI. Map analysis additionally requires a
  local multimodal model and the local-only setup described below.
- Unity 6000.6.2f1 with WebGL Build Support to build the client. The Unity
  project declares ImageConversion, JSON serialization, UnityWebRequest, and
  uGUI modules in `UnityClient/Packages/manifest.json`.

### Development and optional tools

- Install Python test dependencies with `python3 -m pip install -r requirements-dev.txt`.
- `rsvg-convert` is only needed to regenerate the bundled portrait PNGs from their SVG sources with `python3 tools/generate_portraits.py`; it is not needed to run the service or client.

## Current scope

The play paths are the configured starter session and locally imported solo journeys. Online multiplayer and in-app ruleset authoring are not currently provided. Active journey sessions are held in service memory and do not survive a service restart; saved characters, imported adventures, map reviews, and campaign NPC records remain on disk. Character presentation settings remain separate from mechanical character choices.

## Licensing

Original application code is licensed under MIT; see [`LICENSE`](LICENSE). This grant does not relicense third-party software, fonts, artwork, or ruleset material with separate or unresolved terms. See [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) for the repository's current license declarations and content provenance.

## Build and run locally

Run the complete local platform from the repository root:

```sh
python3 tools/run_platform.py
```

The runner builds the WebGL client first, starts Ollama with cloud features
disabled when it is not already running, downloads any missing local models
for PDF vision, text analysis and asset proposals, then starts the configured
Python service. It prints the local URL when the client and API are ready.
Press Ctrl-C to stop the Python service and only an Ollama process started by
the runner. An already-running Ollama process is reused and is not stopped;
ensure its cloud features are disabled and its models are local, since the
runner cannot verify the configuration of an independently started server.
Install the runtime dependencies first with
`python3 -m pip install -r requirements.txt`. Unity and Ollama must also be
installed. The runner does not start ComfyUI, which is only needed for optional
portrait image generation.

```sh
python3 -m pip install -r requirements.txt
python3 tools/run_platform.py --skip-build --skip-model-pull
```

Use `--skip-build` to reuse the existing WebGL build or `--skip-model-pull`
to fail if any configured model is missing. `--port` and `--data-directory`
override the defaults (`8000` and `~/.universal-rpg-board/data`). Open
[http://127.0.0.1:8000](http://127.0.0.1:8000) in a browser. The service binds
to loopback.

Install the development dependencies and run the Python tests from the repository root with:

```sh
python3 -m pip install -r requirements-dev.txt
python3 -m pytest -q
```

## Import and play a journey

1. Select a ruleset, choose **Choose the journey**, and add a journey from text or a PDF. PDFs must contain extractable text; encrypted or textless PDFs are not supported. The upload limit is 8 MiB.
2. Select **Review journey maps** and use **Analyze images/maps** to find PDF map candidates. For each candidate, review the source image and proposed grid, correct grid bounds, dimensions and tile kinds as needed, and explicitly accept or reject it. Detected geometry is never accepted automatically.
3. Set a walkable entry tile and starting location, and add any transitions with walkable source and destination tiles. The shared narrative fallback can also be the starting location or a transition source or destination. Save the review.
4. Choose the journey, create or select a character, and assemble the party. Start the session, use the movement controls to reach a reviewed transition, and switch between tactical and immersive views.

When a PDF is uploaded, the service saves the source and extracts text using pypdf or Tesseract OCR. No model analyzes the text, PDF images, or blueprint automatically. In journey review, use **Generate 2D blueprint from text** to have Qwen3 analyze the saved text and create the initial overview; this also works for journeys entered as text without a PDF. For PDFs, use **Analyze images/maps** to inspect visuals independently; image analysis is available before a text blueprint exists. After text blueprint generation, image analysis can update it with visual evidence while retaining text-only claims and showing source conflicts. Narrative extraction is staged into metadata, locations, entities, location evidence, and relationships; a failed stage keeps its result/error and blocks only dependent stages. Review exposes a retry action for the failed stage, so unrelated completed work is retained. Each stage reports its status, warnings, errors, and model provenance. Unsupported metadata is omitted instead of becoming an invented title, and ambiguous entity locations remain visible for review with their original placement text and source-grounded NPC interactions.

Text analysis combines the adventure in document order rather than analyzing each page separately. Longer adventures are processed in overlapping sections to fit the model's context, with verified evidence linked back to its source page. Qwen3 responses stream as they are generated, so the text timeout applies to inactivity rather than total generation time. Unsupported quotations are reported and excluded; a model failure stops further sections and may leave a partial blueprint for review. Each rejected text observation is retained with its validation reason, source passage, and source revision for manual review. In journey review, operators can discard unsupported claims or provide an exact replacement quote from the source text to revalidate and rebuild the blueprint. Unrelated analysis errors remain distinct and are preserved. Historical imports with only a rejection count require retrying text analysis to populate reviewable evidence. The Qwen3 overview prompt applies the source-grounded constraints of the `generate2dmap` skill; Ollama does not load Copilot skills directly.

Choose **Inspect blueprint** to view the augmented 2D overview: spaces are shown as squares, with source evidence and uncertainty kept separate from object assets. The overview remains inspectable when individual location scene drafts are incomplete; each location reports its own not-started, running, failed, pending-review, or accepted status. Select a blueprint location to see which visual assets are available or missing. When a blueprint is complete, missing items can be generated as local mesh proposals using bounded declarative part recipes. Proposals open in an inspection popup featuring an interactive 3D turntable preview on the left, component metadata on the right, and sequential carousel navigation across all proposals in the location. Preview render textures and scene objects are disposed on modal close to bound WebGL memory. Each proposal requires explicit acceptance or rejection; generation errors on individual components are reported with retry actions without losing successful drafts. Once analysis and asset readiness pass, request a 3D scene draft for the selected location only, inspect its grid and component placements, then explicitly accept or reject it. Scene layout receives one bounded repair attempt; if both model responses fail validation, a connected deterministic room draft is persisted with fallback provenance and a warning, still pending review. Accepted scenes are additive: existing reviewed maps and links remain available. Background asset and scene jobs refresh their status once per minute until they finish.

The journey list shows a short extract, not a generated summary. Choose **Read journey text** in the list or map review to view the complete imported text. Older imports without a saved source PDF retain only their previous description; re-import them for the full text.

The narrative fallback uses the adventure's parsed areas as one shared board; it is not split into floors. It needs a valid walkable entry and enough connected tiles for the party. Imported adventures, their source text and PDFs, and map assets are stored under the selected data directory and removed when the journey is deleted. When map analysis is disabled or fails, the service reports the limitation and the narrative path remains available. Use **Retry map analysis** in map review to try again; older imports require selecting the original PDF once. Existing map reviews are preserved, and new candidates require review.

### Optional local PDF map analysis

Install Ollama separately and download the local models used by each task. Start the independently managed Ollama server with cloud features disabled and use local models. For example, when starting a new server:

```sh
OLLAMA_NO_CLOUD=1 OLLAMA_HOST=127.0.0.1:11434 ollama serve
```

In another terminal, pull the model if needed and start the application service:

```sh
ollama pull qwen2.5vl:7b
ollama pull qwen3:14b
ollama pull llama3.1:8b-instruct-q4_K_M
python3 tools/serve_webgl.py --directory UnityClient/Build/WebGL --port 8000 \
  --data-directory ~/.universal-rpg-board/data \
  --map-ollama-model qwen2.5vl:7b --acknowledge-map-ollama-local-only
```

The map endpoint defaults to `http://127.0.0.1:11434` and can be changed with `--map-ollama-url`, but must remain a plain HTTP loopback origin. Each model request can take up to 600 seconds by default; adjust this with `--map-ollama-timeout` (in seconds). The default task roles are:

- `qwen3:14b` for narrative extraction, relationships, evidence, scene drafts, and blueprint/layout analysis.
- `qwen2.5vl:7b` for PDF and map image analysis.
- `llama3.1:8b-instruct-q4_K_M` for bounded procedural asset proposals.

Use `--text-ollama-model`, `--blueprint-ollama-model`, and
`--asset-ollama-model` to override those roles independently, with their
corresponding local-only acknowledgments. The platform runner verifies or
downloads all required default models before starting the service. `qwen3:14b`
provides stronger context handling but can be considerably slower on CPU; the
existing background-job and timeout flow is retained for long analyses. Both
endpoints must be loopback and neither model path uses proxies or follows
redirects. The acknowledgments confirm that the operator has disabled Ollama
cloud features and selected local models; the application **cannot verify**
whether the independently managed server forwards requests. See [Ollama's
local-only configuration](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features).

To enable missing-item procedural mesh proposals, pass
`--acknowledge-asset-ollama-local-only`; this enables the separate local asset
model `llama3.1:8b-instruct-q4_K_M`. Override it with
`--asset-ollama-model <local-model>` and configure
`--asset-ollama-url` / `--asset-ollama-timeout` if needed. The endpoint must
remain a plain HTTP loopback origin. Mesh output is bounded and validated as
data, never executed; proposals remain unavailable to map generation until a
user explicitly accepts them.

Explicitly accepted proposals publish immutable revisioned asset records into a
durable shared local library, storing mesh geometry, material, style, and
renderer metadata alongside generation provenance. Other journeys can
automatically reuse these shared assets only when exact asset type, material,
and style attributes match and both renderers are supported; ambiguous or
conflicting candidates remain unresolved for generation rather than guessing.
Existing journey-owned meshes and reviewed scenes remain pinned and are never
silently overwritten or modified.

Use **Regenerate** beside a narrative stage, scene draft, or asset proposal
when the local model produces an unsuitable draft. **Regenerate all ... drafts**
processes eligible targets in dependency order and reports each target
independently. Revision checks run before commit; stale requests, invalid
output, and local-model failures leave the previous draft available for retry.
Accepted asset revisions and reviewed scenes are never replaced in place:
regeneration creates a new draft that must be reviewed and accepted. Background
regeneration jobs retain status and errors across service restarts.

Rendering is bounded to 100 pages and two million pixels per page. Analysis can be slow on CPU and model output may be incomplete or inaccurate: inspect and correct every candidate before accepting it. Model weights are not included; check their terms separately.

## Character creation UI

The character-creation UI includes a step summary header above the navigation bar. Its configuration is in `UnityClient/Assets/Data/StepSummaryData.asset`, and the header switches to a vertical layout on screens narrower than 600 pixels.

See [`UnityClient/README.md`](UnityClient/README.md) for detailed character-creation behavior and client setup.
