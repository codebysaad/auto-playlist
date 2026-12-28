"""Dynamic loader and security validator for custom effect plugins in ``plugins/``."""

from __future__ import annotations

import importlib.util
import inspect
import logging
import threading
from dataclasses import dataclass
from pathlib import Path

from app.config import settings
from app.effects.base import BaseEffect
from app.effects.builtins import BUILTIN_EFFECT_MAP

logger = logging.getLogger(__name__)

_REGISTRY_LOCK = threading.Lock()
_LOADED_PLUGINS: dict[str, type[BaseEffect]] = {}
_LAST_ERRORS: list[dict[str, str]] = []


@dataclass(frozen=True, slots=True)
class PluginReloadResult:
    """Summary emitted after scanning the local ``plugins/`` directory."""

    loaded_plugin_ids: list[str]
    errors: list[dict[str, str]]
    total_available_effects: int


def _load_plugin_classes_from_file(file_path: Path) -> tuple[list[type[BaseEffect]], list[str]]:
    """Import one Python file and return validated BaseEffect subclasses."""
    module_name = f"playlist_gens_plugin_{file_path.stem}"
    spec = importlib.util.spec_from_file_location(module_name, str(file_path))
    if spec is None or spec.loader is None:
        return [], [f"Tidak dapat membuat module spec untuk '{file_path.name}'."]

    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as exc:
        return [], [f"Gagal memuat '{file_path.name}': {exc}"]

    valid: list[type[BaseEffect]] = []
    errs: list[str] = []
    for _, obj in inspect.getmembers(module, inspect.isclass):
        if obj is BaseEffect or not issubclass(obj, BaseEffect):
            continue
        if obj.__module__ != module.__name__:
            continue
        eff_id = str(getattr(obj, "effect_id", "")).strip()
        if not eff_id or eff_id in BUILTIN_EFFECT_MAP:
            errs.append(
                f"Kelas '{obj.__name__}' di '{file_path.name}' memiliki effect_id kosong atau bentrok dengan built-in."
            )
            continue
        valid.append(obj)
    return valid, errs


def reload_plugins(plugins_dir: Path | None = None) -> PluginReloadResult:
    """Rescan ``plugins/`` directory and atomically refresh loaded plugin classes."""
    target_dir = (plugins_dir if plugins_dir is not None else settings.plugins_dir).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)

    discovered: dict[str, type[BaseEffect]] = {}
    errors: list[dict[str, str]] = []

    for py_file in sorted(target_dir.glob("*.py"), key=lambda p: p.name.lower()):
        if py_file.name.startswith("_"):
            continue
        classes, file_errors = _load_plugin_classes_from_file(py_file)
        for msg in file_errors:
            errors.append({"file": py_file.name, "error": msg})
        for cls in classes:
            discovered[cls.effect_id] = cls

    with _REGISTRY_LOCK:
        _LOADED_PLUGINS.clear()
        _LOADED_PLUGINS.update(discovered)
        _LAST_ERRORS.clear()
        _LAST_ERRORS.extend(errors)

    return PluginReloadResult(
        loaded_plugin_ids=sorted(discovered.keys()),
        errors=errors,
        total_available_effects=len(BUILTIN_EFFECT_MAP) + len(discovered),
    )


def get_effect_class(effect_id: str) -> type[BaseEffect] | None:
    """Look up a built-in or loaded custom plugin effect class by ``effect_id``."""
    builtin = BUILTIN_EFFECT_MAP.get(effect_id)
    if builtin is not None:
        return builtin
    with _REGISTRY_LOCK:
        return _LOADED_PLUGINS.get(effect_id)


def list_all_effect_classes() -> list[type[BaseEffect]]:
    """Return every built-in effect class followed by validated custom plugins."""
    with _REGISTRY_LOCK:
        plugins = list(_LOADED_PLUGINS.values())
    return list(BUILTIN_EFFECT_MAP.values()) + plugins


def get_last_plugin_errors() -> list[dict[str, str]]:
    """Return errors recorded during the most recent plugin reload."""
    with _REGISTRY_LOCK:
        return list(_LAST_ERRORS)
