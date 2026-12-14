"""Configuration loading, defaults and path helpers.

The real config lives outside the repo (``~/.config/picgen/config.json``)
and is never committed.  This is how the engine stays outside the app and
the repo stays small enough to share.
"""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path

APP_NAME = "PicGen"
REPO_ROOT = Path(os.environ.get("PICGEN_ROOT") or (Path(__file__).resolve().parent.parent))

CONFIG_PATH = Path(
    os.environ.get(
        "PICGEN_CONFIG",
        str(Path.home() / ".config" / "picgen" / "config.json"),
    )
).expanduser()

DEFAULT_MODELS = {
    "diffusion_model": "diffusion_models/z_image_turbo-Q4_K.gguf",
    "llm": "text_encoders/Qwen3-4B-Instruct-2507-Q4_K_M.gguf",
    "vae": "vae/ae.safetensors",
}


def _usable_engine_dir(path: Path) -> bool:
    return (path / "bin" / "sd-server").exists()


def _detect_engine_dir() -> str:
    env = os.environ.get("PICGEN_ENGINE_DIR")
    if env:
        return str(Path(env).expanduser())
    candidates = [
        Path.home() / "AI-Workspace/01-AI-Projects/Image-Generation/sd.cpp",
        Path.home() / "AI-Projects/Image-Generation/sd.cpp",
        Path.home() / "AI-Workspace/01-AI-Projects/PicGen/engine/sd.cpp",
    ]
    for candidate in candidates:
        if _usable_engine_dir(candidate):
            return str(candidate)
    return "~/path/to/stable-diffusion.cpp"


DEFAULT_CONFIG = {
    "engine": "sdcpp",
    "engines": {
        "sdcpp": {
            "type": "sdcpp",
            "label": "stable-diffusion.cpp",
            "dir": _detect_engine_dir(),
            "server_url": "http://127.0.0.1:1234",
            "autostart": True,
            "startup_timeout": 180,
            "recipe": "z-image-turbo",
            "models": dict(DEFAULT_MODELS),
            "startup_args": ["--cfg-scale", "1.0"],
        }
    },
    # Local model catalog. PicGen reads this so model dropdowns work even when
    # the engine is offline. Add absolute paths or paths relative to the
    # engine models/ folder. "Load config JSON..." can import this from a file.
    "local_models": {
        "diffusion_models": [
            "diffusion_models/z_image_turbo-Q4_K.gguf",
        ],
        "text_encoders": [
            "text_encoders/Qwen3-4B-Instruct-2507-Q4_K_M.gguf",
        ],
        "vae": [
            "vae/ae.safetensors",
        ],
    },
    "ui": {
        "skill": "realistic",
        "apply_skill": True,
        "size": [512, 512],
        "steps": 9,
        "cfg": 1.0,
        "seed": -1,
        "strength": 0.6,
    },
    "paths": {
        "outputs": "~/Pictures/PicGen",
        "user_skills": "~/.config/picgen/skills",
    },
}


def _deep_merge(base: dict, override: dict) -> dict:
    merged = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def load_config() -> dict:
    user_config: dict = {}
    if CONFIG_PATH.exists():
        try:
            user_config = json.loads(CONFIG_PATH.read_text())
        except (OSError, ValueError):
            user_config = {}

    config = _deep_merge(DEFAULT_CONFIG, user_config)

    if not CONFIG_PATH.exists():
        save_config(config)
    return config


def save_config(config: dict) -> None:
    try:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(json.dumps(config, indent=2) + "\n")
    except OSError:
        pass


def save_ui_prefs(updates: dict) -> None:
    config = load_config()
    config.setdefault("ui", {}).update(updates)
    save_config(config)


def outputs_dir(config: dict) -> Path:
    raw = config.get("paths", {}).get("outputs", "~/Pictures/PicGen")
    path = Path(raw).expanduser()
    path.mkdir(parents=True, exist_ok=True)
    return path


def skills_dirs(config: dict) -> list[Path]:
    dirs = [REPO_ROOT / "skills"]
    extra = config.get("paths", {}).get("user_skills")
    if extra:
        dirs.append(Path(extra).expanduser())
    return [path for path in dirs if path.exists()]


def assets_dir() -> Path:
    return REPO_ROOT / "assets"
