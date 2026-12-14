# PicGen help

PicGen is a small macOS app for local, offline image generation. It talks to
a stable-diffusion.cpp server that lives **outside** this app/repo, so the app
stays a few MB and the repo can be shared without models.

## Quick start

1. Double-click `PicGen.app`.
2. Type a prompt. `Ctrl/Cmd+Enter` generates.
3. The result is saved automatically in `~/Pictures/PicGen` (PNG + JSON).

If the engine is not running, PicGen starts it automatically using the paths
in `~/.config/picgen/config.json`.

## Main window

- **Reference image** — drop, click or choose an image to switch to
  image-to-image. *Original* restores the first reference; *Clear* goes back
  to text-to-image.
- **Prompt** — the large box. Multi-line, so describe as much as you like.
- **Negative prompt** — what to avoid. Your last used negative prompt is
  saved, and recent ones are available from the small dropdown next to it.
- **Prompt skill** — a small JSON preset that adds style/quality wording.
  **Apply skill** is the switch: off means your prompt is sent exactly as
  typed. The **Final prompt** line shows what will actually be sent.
- **Settings** — steps, CFG, size, seed and reference strength.
- **Attempts** — click a thumbnail to bring an earlier result back.
- **Activity** — engine messages and the full prompt used for the run.
- **Progress** — live sampling progress.

### The fast retry loop

1. Generate.
2. Not happy? **Retry · new seed** reruns the same prompt with a fresh seed.
3. Want a change? **Edit this as reference** turns the shown result into the
   next reference; change the prompt and generate again.
4. Repeat. Each attempt stays in the strip; *Original* goes back to your
   first reference.

## Reference images and strength

Any image switches to image-to-image. The reference is fitted to at most
1024 px on the long side, keeping the aspect ratio and aligning to 16 px.

**Reference strength** controls how far the result moves away from it:

- `0.2` — subtle touch-up / keep composition and colours
- `0.6` — clear restyle (default)
- `0.9` — almost a new image, guided by the reference

Z-Image-Turbo does a **global** restyle. It is not instruction editing like
"make the jacket red"; that needs an edit model such as Qwen-Image-Edit.
Masked inpainting is supported by the engine but is not exposed here yet.

## Upscaler

The **Upscale** button in the actions row has three choices:

- **×2 fast (Lanczos)** — instant client-side resize. No engine, no extra
  memory. Best for getting a usable 2048 or 4096 px file for a project.
- **×4 fast (Lanczos)** — same, up to 4096 px on the long side.
- **×2 + detail (slow engine pass)** — enlarges with Lanczos, then runs a
  low-strength img2img pass at up to 1024 px to add real detail. Only useful
  when the current image is below 1024 px; a 1024 px image cannot gain
  detail this way on a 16 GB machine.

Fast upscales are saved as `picgen_upscaled_*.png`; the engine pass is saved
the same way with `method: img2img-detail` in its JSON sidecar. Pillow gives
true Lanczos; without it the fast modes fall back to Qt smooth scaling. A
model-backed ESRGAN upscaler is not included; `sd-cli -M upscale
--upscale-model ...` is available in the engine if you add an ESRGAN file
later.

## Settings

The gear icon in the top-right corner (also `Cmd+,`) opens settings:

- **Engine folder** — the folder containing `bin/sd-server` and `models/`.
- **Server URL** — default `http://127.0.0.1:1234`.
- **Start automatically** — let PicGen launch the engine.
- **Recipe** — the engine recipe id, normally `z-image-turbo`.
- **Startup arguments** — extra flags such as `--cfg-scale 1.0`.
- **Local models** — diffusion model, text encoder and VAE. Pick a file the
  engine discovered, or **Browse…** to an absolute path anywhere on disk.
  Empty means the component is not passed to the engine.
- **Load config JSON…** — import model paths/engine settings from a PicGen
  JSON file (for example a file containing a `local_models` section). Review
  the imported values, then click **Save settings**.
- **Rescan model folder** — asks the running engine to rescan `models/`.
- **Folders** — image outputs and an extra prompt-skills folder.

Saving writes `~/.config/picgen/config.json`. Model, recipe or path changes
need a restart; the checkbox at the bottom does it for you. *Start / test*
starts the engine with the **saved** settings.

## Menus

- **File** — choose/clear reference, save as, open outputs folder, quit.
- **Edit** — undo/redo/cut/copy/paste/select all in the focused text box.
- **View** — show/hide the Activity log, reset the window size, full screen.
- **Window** — minimise, zoom, bring all to front.
- **Help** — this help, the help file on disk, config folder, engine log,
  about PicGen.

## Where everything lives

```
PicGen/                         app source only (safe to publish)
├─ picgen/                      UI, engine adapter, prompt skills
├─ skills/                      built-in prompt presets (JSON)
├─ docs/HELP.md                 this text
├─ assets/                      logo and generated icon
├─ tools/                       build app, icon, DMG, install
└─ tests/                       payload + skill tests

~/.config/picgen/config.json    machine paths (never committed)
~/.config/picgen/skills/        optional extra skills
~/Pictures/PicGen/              PNGs + JSON metadata
~/.cache/picgen/engine.log      engine stdout/stderr
~/path/to/sd.cpp                engine + models (outside the repo)
```

Each saved image has a sidecar JSON with the prompt, negative prompt, skill,
mode, size, steps, CFG, seed, reference name, strength and recipe.

## engine API (stable-diffusion.cpp)

PicGen uses the native async API, not the web UI:

- `GET /sdcpp/v1/capabilities` — features, upscalers, samplers.
- `POST /sdcpp/v1/img_gen` — queue a job; returns an id.
- `GET /sdcpp/v1/jobs/{id}` — poll status/progress/result.
- `POST /sdcpp/v1/jobs/{id}/cancel` — cancel.
- `GET /sdcpp/v1/recipes`, `GET /sdcpp/v1/model-files` — settings pickers.
- `POST /sdcpp/v1/models/refresh` — rescan models.
- `GET /sdcpp/v1/models/status` — active configuration.

Images come back as base64 PNG. For img2img, `init_image` (base64) and
`strength` are added to the request. The app builds the request in
`picgen/engines/sdcpp.py`; the UI only knows the `Engine` interface.

## Add a prompt skill

Drop a JSON file in `skills/` (or `~/.config/picgen/skills/`):

```json
{
  "id": "watercolor",
  "name": "Watercolour",
  "description": "Soft washes, paper texture",
  "suffix": "watercolour painting, soft washes, paper texture",
  "negative": "photo, 3d render, sharp digital"
}
```

No code changes are needed. `id` must be unique. `suffix` is appended to the
prompt and `negative` to the negative prompt; **Apply skill** can turn it off.
See `skills/README.md`.

## Add a model

1. Put the file under the engine's `models/` folder, or anywhere on disk.
2. Open **Settings → Local models → Browse…** and choose it.
3. Choose the matching **Recipe** (for example `z-image-turbo`, `flux1-dev`,
   `qwen-image-edit`), then save and let PicGen restart the engine.
4. For a multi-component model, set the diffusion model, text encoder and VAE
   separately. The engine's recipe requires specific slots; check its README.

You can also add local model paths to `~/.config/picgen/config.json` under
`local_models` so PicGen can show them in Settings even when the engine is
offline:

```json
"local_models": {
  "diffusion_models": ["diffusion_models/z_image_turbo-Q4_K.gguf"],
  "text_encoders": ["text_encoders/Qwen3-4B-Instruct-2507-Q4_K_M.gguf"],
  "vae": ["vae/ae.safetensors"]
}
```

Or use **Settings → Load config JSON…** to import these values from a JSON file.

For this machine the verified set is Z-Image-Turbo Q4_K + Qwen3-4B text
encoder + `ae.safetensors` VAE.

## Add another engine

The window depends only on `picgen/engines/base.py`:

```python
class MyEngine(Engine):
    capabilities = frozenset({"txt2img", "img2img"})
    def status(self): ...
    def ensure_ready(self, log=print): ...
    def generate(self, request, on_progress=None, should_cancel=None, log=None): ...
    def cancel(self): ...
```

Register it in `picgen/engines/__init__.py`, or point config at it:

```json
{"type": "custom", "class": "my_package.engine:MyEngine"}
```

Each engine is a separate entry under `engines`; switch with `"engine": "name"`.

## Troubleshooting

**Engine offline / will not start**
Check the engine folder contains `bin/sd-server`. Read
`~/.cache/picgen/engine.log`. Try **Settings → Start / test**. The default
server command is shown in `config.example.json`.

**Model is not listed**
The picker only shows files under the engine's `models/` folder. Use
**Browse…** for any other location. **Rescan model folder** after adding files.

**Model changed but results did not**
The server keeps the old weights loaded. Save settings and let PicGen restart
the engine, or use **Settings → Start / test** after saving.

**Slow or out of memory**
512×512 is comfortable on 16 GB; 1024×1024 takes minutes. Do not use
`--offload-to-cpu` and do not use the INT8 safetensors on Metal — both fall
back to CPU. Keep the Q4_K GGUF set.

**Menu bar says Python**
Only when running `python -m picgen` from source. The built `.app` uses a
native `PicGen` launcher, so the app menu says PicGen.

**PyQt6 missing**
The app expects Python with PyQt6 outside the bundle. Run
`tools/install.sh` once, or set `PICGEN_PYTHON` when building. The built app
embeds the interpreter path it was built with.

## Performance (M5, 16 GB, Z-Image-Turbo Q4_K)

| Size | Text-to-image | Image-to-image |
| --- | --- | --- |
| 512×512 | ~56 s | ~32–36 s |
| 1024×1024 | ~4.5 min | similar |

Reference strength also reduces the number of sampling steps: strength 0.55
on 9 requested steps used 5.

## Building the app and DMG

```sh
# once, from the repo
tools/install.sh

# or just rebuild
PICGEN_PYTHON=/path/to/python-with-PyQt6 python tools/build_app.py
open dist/PicGen.app
```

`tools/build_app.py` compiles a tiny native launcher, copies the icon and
writes `dist/PicGen.app`; Python, PyQt6, the engine and models stay outside.
`tools/make_dmg.sh` packages the built app into a DMG when you are ready.
No DMG is created automatically.

## Privacy and cost

Everything runs on this Mac. No API keys, no accounts, no network requests
during generation. The prompt-skill system is local JSON, not an LLM, so it
cannot invent details but also cannot leak anything.
