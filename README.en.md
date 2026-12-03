[Version française](README.md)

# CUTREEL

Photo montage tool: « cut-out subject, then background reveal », with a local web interface and MP4 export.

## Features

- How the montage works: photo 1 is shown, the cut-out subject of photo 2 appears on top of it, stays for a moment, then the background of photo 2 is revealed. The subject of photo 3 is then placed over photo 2, and so on.
- Automatic background removal with BiRefNet lite (ONNX), with a GrabCut (OpenCV) fallback.
- Brush-based mask editor (Add / Erase, zoom, pan, undo).
- 6 entry effects and 7 background reveal effects.
- Durations adjustable globally and per photo (subject display, background reveal, photo pause).
- Global acceleration or deceleration ramp (progressive or linear) and a target duration that scales all durations.
- Loop option: the subject of photo 1 comes back at the end, so the last frame matches the first.
- Audio: MP3, WAV, M4A, AAC, OGG, FLAC, with start offset, fades and volume. Audio is cut at the end of the video.
- Formats: 9:16, 1:1, 4:5 and 16:9.
- Frame-exact preview at any time, and a quick video preview render.
- MP4 H.264 export.
- Local operation: the server listens on `127.0.0.1` and no photo is sent online. Only the background removal model is downloaded on first launch.
- Automatic project saving.

## Installation

No prior installation is needed. Python and dependencies are installed in the project's `_env` folder, nothing is written outside the project folder.

### Windows

1. Unzip `CUTREEL_vX.Y.Z.zip` wherever you want (the folder becomes the project folder).
2. Double-click `LANCER.bat`. On first launch, a portable Python 3.12 (NuGet package) and the dependencies are installed in `_env\`.
3. If SmartScreen shows a warning: More info, then Run anyway (once only).

### Mac

1. Unzip the archive.
2. Right-click then Open on `LANCER.command` (first time only, because of Gatekeeper).
3. If Python 3.12 or newer is missing, a portable Python is installed in `_env/uvpython` (via uv). If the download fails: https://www.python.org/downloads/macos/. The environment is created in `_env/venv`.
4. Optional Apple Silicon acceleration: launch with `CUTREEL_COREML=1` (to be tested, CPU by default).

On first launch, the background removal model (BiRefNet lite, 224 MB) is downloaded into `models/`. Allow 5 to 10 minutes for the whole setup.

### Updating

- Windows: drag the new zip onto `DEPOSER_LE_ZIP_ICI.bat`.
- Mac: put the zip in the project folder, then double-click `METTRE_A_JOUR.command`.
- The update never touches `DATA`, `models` or `_env`. Do not overwrite the folder by hand: this would delete `DATA`.

### Moving the folder

If you move the project folder, delete `_env`: it will be recreated on the next launch.

## Usage

1. Run `LANCER.bat` (Windows) or `LANCER.command` (Mac). The browser opens on `http://127.0.0.1:8765` (another port is chosen if it is busy).
2. Add photos with « + Photos » or by drag and drop. The list order is the montage order; drag items to reorder them.
3. Background removal starts automatically. The « Masque » button lets you touch up the mask with a brush (wheel: zoom, Alt + drag: pan, Ctrl+Z: undo, X: switch tool).
4. Set durations, global ramp, effects, outline and audio on the right.
5. Use the slider under the preview to see the exact frame at any time, or « Aperçu vidéo » for a quick preview render.
6. « Exporter MP4 »: the final file is written to `DATA/output`.

Command line (from `src/`): `python main.py [--port 8765] [--no-browser]`.

Another ONNX model (BEN2, full BiRefNet, etc.) can be copied into `models/`, then selected in « Détourage IA » after reloading the page. The model must take an ImageNet-normalized RGB image as input and output a mask (logits or probabilities).

Quick test: `python tools/selftest.py` with the `_env` Python generates synthetic photos and produces an MP4 preview in `_env/selftest`.

## Project structure

```
src/main.py            entry point (local server)
src/cutreel/           background removal, timeline, rendering, project, server
src/cutreel/web/       interface (index.html, app.js, style.css)
tools/                 launch, update and test scripts
LANCER.bat / .command  Windows / Mac launchers
DATA/                  project, exported videos, logs (created on use)
models/                ONNX background removal models
_env/                  Python and dependencies (created on first launch)
```

## License

MIT.

## Author

Yann PHILIPPE - FLOWIM
