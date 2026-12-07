"""Engine registry.

To support a new backend:

1. Implement ``picgen.engines.base.Engine``.
2. Register it below, or point config at it with
   ``{"type": "my-engine", "class": "my_package.module:MyEngine"}``.

The rest of the app never imports a concrete engine.
"""

from __future__ import annotations

import importlib

from .sdcpp import SDCppEngine

ENGINE_TYPES = {
    "sdcpp": SDCppEngine,
}


def create_engine(spec: dict) -> object:
    spec = dict(spec or {})
    kind = str(spec.get("type", "sdcpp"))
    engine_class = ENGINE_TYPES.get(kind)

    if engine_class is None and spec.get("class"):
        module_name, _, class_name = str(spec["class"]).partition(":")
        if not module_name or not class_name:
            raise ValueError("Engine 'class' must look like 'module:ClassName'")
        engine_class = getattr(importlib.import_module(module_name), class_name)

    if engine_class is None:
        known = ", ".join(sorted(ENGINE_TYPES))
        raise ValueError(f"Unknown engine type {kind!r} (known: {known})")

    return engine_class(spec)
