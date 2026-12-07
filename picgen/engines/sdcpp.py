"""stable-diffusion.cpp engine adapter.

Talks to ``sd-server`` over its native API (not the web UI):

    POST /sdcpp/v1/img_gen
    GET  /sdcpp/v1/jobs/{id}
    POST /sdcpp/v1/jobs/{id}/cancel

The engine directory, server URL, recipe and model file ids all come from
the user config, so the app repo never contains the engine.
"""

from __future__ import annotations

import base64
import json
import os
import signal
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from .base import Engine, EngineError, EngineStatus, GenerateRequest, LogFn

POLL_INTERVAL = 0.4


class SDCppEngine(Engine):
    capabilities = frozenset({"txt2img", "img2img", "progress", "cancel", "seed"})

    def __init__(self, spec: dict):
        spec = spec or {}
        self.spec = spec
        self.base_url = str(spec.get("server_url", "http://127.0.0.1:1234")).rstrip("/")
        self.dir = Path(str(spec.get("dir", ""))).expanduser()
        self.recipe = str(spec.get("recipe", "z-image-turbo"))
        self.models = dict(spec.get("models") or {})
        self.autostart = bool(spec.get("autostart", True))
        self.startup_timeout = int(spec.get("startup_timeout", 180))
        self.startup_args = list(spec.get("startup_args") or [])
        self._job_id: str | None = None
        self._proc: subprocess.Popen | None = None

    # ------------------------------------------------------------------
    # Paths
    # ------------------------------------------------------------------
    @property
    def server_exe(self) -> Path:
        return self.dir / "bin" / "sd-server"

    @property
    def models_dir(self) -> Path:
        return self.dir / "models"

    def model_path(self, model_id: str) -> Path:
        """Resolve a model id.

        Relative ids are inside the engine's ``models`` folder (the normal
        case).  Absolute or ``~`` paths are used as-is, so a model can live
        anywhere on disk.
        """
        raw = str(model_id or "").strip()
        path = Path(raw).expanduser()
        if path.is_absolute():
            return path
        return self.models_dir / path

    def port(self) -> int:
        try:
            return urlparse(self.base_url).port or 1234
        except ValueError:
            return 1234

    # ------------------------------------------------------------------
    # HTTP
    # ------------------------------------------------------------------
    def _request(self, path: str, payload=None, method=None, timeout=30):
        data = None
        headers = {}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(
            self.base_url + path, data=data, headers=headers, method=method
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8", errors="replace")
            return json.loads(body) if body.strip() else {}

    def alive(self, timeout: float = 1.5) -> bool:
        try:
            self._request("/sdcpp/v1/capabilities", timeout=timeout)
            return True
        except Exception:
            return False

    def _error_text(self, exc: Exception) -> str:
        if isinstance(exc, urllib.error.HTTPError):
            try:
                body = exc.read().decode("utf-8", errors="replace")
                parsed = json.loads(body)
                error = parsed.get("error")
                message = error.get("message") if isinstance(error, dict) else error
                if message:
                    return f"HTTP {exc.code}: {message}"
            except Exception:
                pass
            return f"HTTP {exc.code}"
        if isinstance(exc, urllib.error.URLError):
            return f"Cannot reach the engine at {self.base_url}."
        return str(exc)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def status(self) -> EngineStatus:
        if not self.alive():
            return EngineStatus(False, "offline", f"engine not reachable at {self.base_url}")
        try:
            state = self._request("/sdcpp/v1/models/status", timeout=5)
            name = state.get("state") or "online"
            models = state.get("models") or {}
            detail = name
            if models:
                detail = f"{name} · " + ", ".join(sorted(models))
            return EngineStatus(True, "online", detail)
        except Exception as exc:
            return EngineStatus(True, "online", self._error_text(exc))

    def _start_command(self) -> list[str]:
        command = [str(self.server_exe), "--model-dir", str(self.models_dir)]
        if self.models.get("diffusion_model"):
            command += ["--diffusion-model", str(self.model_path(self.models["diffusion_model"]))]
        if self.models.get("model"):
            command += ["--model", str(self.model_path(self.models["model"]))]
        if self.models.get("vae"):
            command += ["--vae", str(self.model_path(self.models["vae"]))]
        if self.models.get("llm"):
            command += ["--llm", str(self.model_path(self.models["llm"]))]
        command += ["--listen-port", str(self.port())]
        command += [str(arg) for arg in self.startup_args]
        return command

    def ensure_ready(self, log: LogFn = print) -> None:
        if self.alive():
            return
        if not self.autostart:
            raise EngineError(f"Engine is not running at {self.base_url}.")
        if not self.server_exe.exists():
            raise EngineError(
                f"Engine binary not found: {self.server_exe}\n"
                "Set engines.sdcpp.dir in ~/.config/picgen/config.json"
            )

        missing = [
            model_id
            for model_id in self.models.values()
            if model_id and not self.model_path(model_id).exists()
        ]
        if missing:
            raise EngineError(
                "Model file(s) missing under "
                + str(self.models_dir)
                + ":\n  "
                + "\n  ".join(missing)
            )

        log_path = Path(
            self.spec.get("log_file")
            or (Path.home() / ".cache" / "picgen" / "engine.log")
        )
        log_path.parent.mkdir(parents=True, exist_ok=True)
        logfile = open(log_path, "ab")

        log("Starting the local engine…")
        try:
            self._proc = subprocess.Popen(
                self._start_command(),
                cwd=str(self.dir),
                stdout=logfile,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        except Exception as exc:
            raise EngineError(f"Could not start the engine: {exc}") from exc

        deadline = time.time() + self.startup_timeout
        while time.time() < deadline:
            if self.alive(timeout=1.0):
                log("Engine ready.")
                return
            time.sleep(0.5)

        raise EngineError(
            f"Engine did not become ready within {self.startup_timeout}s.\n"
            f"See {log_path}"
        )

    # ------------------------------------------------------------------
    # Discovery / model selection / restart
    # ------------------------------------------------------------------
    def list_recipes(self) -> list[dict]:
        data = self._request("/sdcpp/v1/recipes", timeout=10)
        return list(data.get("recipes") or [])

    def list_model_files(self) -> list[dict]:
        data = self._request("/sdcpp/v1/model-files", timeout=10)
        return list(data.get("files") or [])

    def refresh_models(self) -> list[str]:
        data = self._request(
            "/sdcpp/v1/models/refresh", payload={}, method="POST", timeout=60
        )
        return [str(error) for error in (data.get("errors") or [])]

    def _listen_pids(self) -> list[int]:
        try:
            result = subprocess.run(
                ["lsof", "-nP", "-ti", f"tcp:{self.port()}"],
                capture_output=True,
                text=True,
                timeout=5,
            )
        except (OSError, subprocess.SubprocessError):
            return []
        return [int(part) for part in result.stdout.split() if part.isdigit()]

    @staticmethod
    def _is_sd_server(pid: int) -> bool:
        try:
            result = subprocess.run(
                ["ps", "-p", str(pid), "-o", "command="],
                capture_output=True,
                text=True,
                timeout=5,
            )
        except (OSError, subprocess.SubprocessError):
            return False
        return "sd-server" in result.stdout

    def stop(self) -> None:
        """Stop the engine this app started, or an sd-server on our port."""
        proc, self._proc = self._proc, None
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)

        for pid in self._listen_pids():
            if self._is_sd_server(pid):
                try:
                    os.kill(pid, signal.SIGTERM)
                except OSError:
                    pass

        deadline = time.time() + 10
        while time.time() < deadline and self.alive(timeout=0.5):
            time.sleep(0.3)

        for pid in self._listen_pids():
            if self._is_sd_server(pid):
                try:
                    os.kill(pid, signal.SIGKILL)
                except OSError:
                    pass

    def restart(self, log: LogFn = print) -> None:
        """Stop and start again so settings/model changes take effect."""
        self.stop()
        deadline = time.time() + 10
        while time.time() < deadline and self.alive(timeout=0.5):
            time.sleep(0.3)
        self.ensure_ready(log=log)

    # ------------------------------------------------------------------
    # Generation
    # ------------------------------------------------------------------
    def build_payload(self, request: GenerateRequest) -> dict:
        payload = {
            "prompt": request.prompt,
            "negative_prompt": request.negative,
            "width": int(request.width),
            "height": int(request.height),
            "seed": int(request.seed),
            "batch_count": 1,
            "output_format": "png",
            "preview": "none",
            "sample_params": {
                "scheduler": "discrete",
                "sample_method": "euler",
                "sample_steps": int(request.steps),
                "flow_shift": 0.0,
                "guidance": {"txt_cfg": float(request.cfg)},
            },
            "model": {"recipe": self.recipe, "models": dict(self.models)},
        }
        if request.init_image:
            payload["init_image"] = base64.b64encode(request.init_image).decode("ascii")
            payload["strength"] = float(request.strength)
        return payload

    def generate(
        self,
        request: GenerateRequest,
        on_progress=None,
        should_cancel=None,
        log=None,
    ) -> bytes:
        self.ensure_ready(log=log or (lambda _message: None))
        self._job_id = None

        try:
            job = self._request(
                "/sdcpp/v1/img_gen",
                payload=self.build_payload(request),
                method="POST",
                timeout=30,
            )
        except Exception as exc:
            raise EngineError(self._error_text(exc)) from exc

        job_id = job.get("id")
        if not job_id:
            raise EngineError(f"Unexpected engine response: {job}")
        self._job_id = job_id

        try:
            while True:
                if should_cancel and should_cancel():
                    self.cancel()
                    raise EngineError("Cancelled.")

                try:
                    state = self._request(f"/sdcpp/v1/jobs/{job_id}", timeout=15)
                except Exception as exc:
                    raise EngineError(self._error_text(exc)) from exc

                status = state.get("status") or ""
                progress = state.get("progress") or {}
                stage = progress.get("stage") or status
                completed = int(progress.get("completed") or 0)
                total = int(progress.get("total") or 0)
                if on_progress:
                    on_progress(str(stage), completed, total)

                if status == "completed":
                    return self._extract_png(state)
                if status in ("failed", "cancelled"):
                    error = state.get("error") or {}
                    message = (
                        error.get("message") if isinstance(error, dict) else str(error)
                    )
                    raise EngineError(message or f"Job {status}")

                time.sleep(POLL_INTERVAL)
        finally:
            self._job_id = None

    def _extract_png(self, job: dict) -> bytes:
        result = job.get("result") or {}
        images = result.get("images") or []
        if not images:
            raise EngineError("The job finished but returned no image.")
        entry = images[0]

        if entry.get("b64_json"):
            try:
                return base64.b64decode(entry["b64_json"])
            except Exception as exc:
                raise EngineError(f"Could not decode the image: {exc}") from exc

        if entry.get("url"):
            url = str(entry["url"])
            if url.startswith("/"):
                url = self.base_url + url
            try:
                with urllib.request.urlopen(url, timeout=60) as response:
                    return response.read()
            except Exception as exc:
                raise EngineError(f"Could not download the image: {exc}") from exc

        raise EngineError("Unknown image entry in the engine response.")

    def cancel(self) -> None:
        if not self._job_id:
            return
        try:
            self._request(
                f"/sdcpp/v1/jobs/{self._job_id}/cancel",
                payload={},
                method="POST",
                timeout=5,
            )
        except Exception:
            pass
