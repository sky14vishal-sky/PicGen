"""Engine interface.

An engine is anything that can turn a GenerateRequest into PNG bytes.
The UI only depends on this interface, so a new backend (another
stable-diffusion.cpp build, ComfyUI, Draw Things, a remote server, ...)
can be added without touching the window.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

ProgressFn = Callable[[str, int, int], None]
LogFn = Callable[[str], None]
CancelFn = Callable[[], bool]


@dataclass
class GenerateRequest:
    prompt: str
    negative: str = ""
    width: int = 512
    height: int = 512
    steps: int = 9
    cfg: float = 1.0
    seed: int = -1
    init_image: Optional[bytes] = None
    strength: float = 0.6


@dataclass
class EngineStatus:
    ready: bool
    state: str
    detail: str = ""


class EngineError(RuntimeError):
    """A failure that should be shown to the user as-is."""


class Engine:
    """Minimal interface every backend implements."""

    #: e.g. {"txt2img", "img2img", "mask", "cancel", "seed"}
    capabilities: frozenset[str] = frozenset()

    def status(self) -> EngineStatus:
        raise NotImplementedError

    def ensure_ready(self, log: LogFn = print) -> None:
        raise NotImplementedError

    def generate(
        self,
        request: GenerateRequest,
        on_progress: Optional[ProgressFn] = None,
        should_cancel: Optional[CancelFn] = None,
        log: Optional[LogFn] = None,
    ) -> bytes:
        """Return PNG bytes or raise EngineError."""
        raise NotImplementedError

    def cancel(self) -> None:
        """Best-effort cancellation of the current job."""
