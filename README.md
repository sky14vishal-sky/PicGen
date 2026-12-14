# PicGen

Local, offline image generation with a small native desktop app.

- Stable-diffusion.cpp engine (Metal on Apple Silicon)
- Text-to-image **and** reference-image editing (img2img)
- Fast retry/edit loop: results become the next reference in one click
- Toggleable prompt skills (realistic, cinematic, anime, product)
- Upscaler for project-ready files (instant ×2/×4, optional detail pass)
- In-app settings with a gear icon: local model files, engine folder, folders
- File / Edit / View / Window / Help menus and a searchable help file
- The engine, models and Python environment stay **outside** this repo

## Requirements

- macOS on Apple Silicon (tested on an M5 / 16 GB)
- Python 3.10+ with PyQt6
- Pillow for true Lanczos upscaling (optional; Qt smooth scaling is the fallback)
- A stable-diffusion.cpp build with `sd-server`
- Z-Image-Turbo GGUF model set (or any recipe your engine supports)

The app itself is a few megabytes. There is no bundled engine, model or venv.

## Quick start (this machine)

The engine already lives at
`~/AI-Workspace/01-AI-Projects/Image-Generation/sd.cpp` and PicGen detects it
automatically. Run from the repo:

```sh
/Users/sky14/AI-Workspace/01-AI-Projects/mirage-vlm/.venv/bin/python -m picgen
```

Or build the macOS app once:

```sh
# use an existing Python that has PyQt6
PICGEN_PYTHON=/Users/sky14/AI-Workspace/01-AI-Projects/mirage-vlm/.venv/bin/python \
  /Users/sky14/AI-Workspace/01-AI-Projects/mirage-vlm/.venv/bin/python tools/build_app.py

open dist/PicGen.app
```

`tools/install.sh` creates a dedicated venv at
`~/.local/share/picgen/venv`, builds the app and links it into
`~/Applications` — useful for a clean setup or another Mac.

## Where things live

```
PicGen/                  app source only (safe to push to GitHub)
├─ picgen/               UI + engine abstraction + prompt skills
├─ skills/               editable prompt presets
├─ docs/HELP.md          in-app help text (edit this to update Help)
├─ assets/               logo + generated icon
├─ tools/                app bundle / icon / installer / DMG
├─ tests/                payload, skill and upscale tests
└─ config.example.json   documentation; real config is external

~/.config/picgen/config.json    your machine paths (not committed)
~/Pictures/PicGen/              generated + upscaled PNGs with JSON sidecars
~/.cache/picgen/engine.log      engine stdout/stderr
~/AI-Workspace/.../sd.cpp       engine + models (outside repo)
```

## Configuration

On first run PicGen writes `~/.config/picgen/config.json`, detecting the
engine. The important parts:

```json
{
  "engine": "sdcpp",
  "engines": {
    "sdcpp": {
      "type": "sdcpp",
      "dir": "~/AI-Workspace/01-AI-Projects/Image-Generation/sd.cpp",
      "server_url": "http://127.0.0.1:1234",
      "autostart": true,
      "recipe": "z-image-turbo",
      "models": {
        "diffusion_model": "diffusion_models/z_image_turbo-Q4_K.gguf",
        "llm": "text_encoders/Qwen3-4B-Instruct-2507-Q4_K_M.gguf",
        "vae": "vae/ae.safetensors"
      },
      "startup_args": ["--cfg-scale", "1.0"]
    }
  }
}
```

Paths support `~`. `server_url` controls the port. If `autostart` is true and
the engine is not running, PicGen starts `bin/sd-server` with the configured
model components.

Environment overrides:

- `PICGEN_CONFIG` — use a different config file
- `PICGEN_ENGINE_DIR` — override the engine directory when no config exists
- `PICGEN_PYTHON` — Python used by the built `.app` launcher

## Iterating quickly (the main workflow)

1. Type a prompt, press **Generate** (`Ctrl/Cmd+Enter`).
2. Don't like it? **Retry · new seed** reruns the same prompt with a new seed.
3. Want to change it? Click **Edit this as reference**, then edit the prompt
   and generate again. The shown result becomes the new reference.
4. Keep clicking results in **Attempts** to review earlier outputs.
5. **Original** restores the reference image you first chose.
6. **Reference strength** controls how far the result moves from the
   reference: `0.2` = subtle, `0.6` = clear restyle, `0.9` = almost new image.

Every generation is saved to `~/Pictures/PicGen` with a `.json` sidecar
(prompt, skill, seed, size, strength, reference, recipe).

## Upscaler

The **Upscale** button in the actions row (or the menu on it) offers:

- **×2 / ×4 fast** — client-side Lanczos, capped at 4096 px on the long side.
  Instant, no engine, no extra memory. Uses Pillow when installed and Qt's
  smooth scaling otherwise.
- **×2 + detail** — only for images below 1024 px: Lanczos to at most 1024 px,
  then a low-strength img2img pass for real detail, then Lanczos to the final
  size. This one runs the engine and is slower.

Upscaled files are named `picgen_upscaled_*.png` and carry
`"kind": "upscale"` plus source size and method in the JSON sidecar. A
model-backed ESRGAN upscaler is not required or bundled; the engine's
`sd-cli -M upscale --upscale-model ...` path is available if you add one.

## Settings and menus

The gear in the top-right corner (or `Cmd+,`) opens settings:

- engine folder, server URL, autostart, recipe and startup arguments
- diffusion model / text encoder / VAE pickers populated from the running
  engine's `/sdcpp/v1/model-files`, each with **Browse…** for an absolute path
  anywhere on disk
- rescan the engine's `models/` folder
- image output folder and an extra prompt-skills folder

Saving writes `~/.config/picgen/config.json`. Model, recipe and path changes
need an engine restart; the checkbox at the bottom does it. The engine menu
also exposes **File**, **Edit**, **View**, **Window** and **Help**; Help shows
`docs/HELP.md` and links to the config folder and engine log.

The built `.app` contains a small native launcher named `PicGen`, so the macOS
application menu says **PicGen** (not "Python"). Running `python -m picgen`
from source still uses Python's process name.

## Prompt skills

`skills/*.json` presets add style/quality wording so the prompt does not have
to be perfect. The **Apply skill** checkbox is the safety switch:

- ON — append the skill's style text and its negative additions.
- OFF — send your prompt exactly as typed.

The **Final prompt** line always shows what will actually be sent. Drop new
JSON files in `skills/` or `~/.config/picgen/skills/`; see `skills/README.md`.

These are deterministic templates, not an LLM. Offline and free, but they
cannot reason about your subject.

## Reference image behaviour

- Any dropped/chosen image switches the app to image-to-image.
- The reference is automatically fitted to at most 1024 px on the long side,
  rounded to a 16-pixel multiple, keeping the aspect ratio.
- With Z-Image-Turbo, img2img is a **global** edit: it keeps composition and
  restyles/redraws. It is not instruction editing like "make the jacket red".
- Masked inpainting is supported by the engine API (`mask_image`) but is not
  exposed in this version yet. It needs verification with this model first.

Measured on the M5 / 16 GB with Z-Image-Turbo Q4_K:

| Size | Text-to-image | Image-to-image |
| --- | --- | --- |
| 512×512 | ~56 s | ~36 s |
| 1024×1024 | ~4.5 min | similar |

## Adding another engine

The window only knows the `Engine` interface in
`picgen/engines/base.py`. To add a backend:

1. Implement `status()`, `ensure_ready()`, `generate()`, `cancel()` and a
   `capabilities` set.
2. Register it in `picgen/engines/__init__.py`:

```python
ENGINE_TYPES = {"sdcpp": SDCppEngine, "comfyui": ComfyUIEngine}
```

or point config at an external class without editing the app:

```json
{"type": "custom", "class": "my_package.engine:MyEngine"}
```

Each engine is a separate entry under `engines`, so multiple engine builds can
be kept side by side and switched with `"engine": "<name>"`.

## Development

```sh
python -m unittest discover -s tests
python -m compileall -q picgen
QT_QPA_PLATFORM=offscreen python -c "from PyQt6.QtWidgets import QApplication; \
  import sys; app=QApplication(sys.argv); from picgen.ui.main_window import MainWindow; \
  from picgen.config import load_config; w=MainWindow(load_config()); print(w.windowTitle())"
```

The upscaler uses Pillow's Lanczos filter when available and falls back to
Qt's smooth scaling, so Pillow is recommended but optional. The bundle builder
compiles `tools/launcher.c` with the local Xcode command-line tools; without
clang it falls back to a shell launcher (working app, but the menu says
Python).

When the app has been reviewed and you want a DMG:

```sh
tools/make_dmg.sh
```

It packages the built app only — no engine, models, venv or repo sources.
It is never run automatically.

## Uploading to GitHub later

The repo deliberately contains no engine, models, outputs, venv or built app.
`.gitignore` already covers them. When you are ready:

```sh
cd /Users/sky14/AI-Workspace/01-AI-Projects/PicGen/PicGen
git init
git add .
git commit -m "PicGen: local image generation with reference editing"
# then add your remote and push
```

No git commands have been run for you.

## Notes and limits

- 16 GB unified memory: 512×512 is comfortable, 1024×1024 works but is slow.
- The INT8 Z-Image safetensors falls back to CPU on Metal; use the Q4_K GGUF.
- Do not use `--offload-to-cpu`; it pushes the diffusion compute to the CPU.
- Generation is fully local; no API keys or network calls are needed.
