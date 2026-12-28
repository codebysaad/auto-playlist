"""Unit tests for Task T6.2 & T6.3 (10 Built-in Effects, Blending, Stacking, Plugin Loader)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from app.core.compositor import (
    CompiledEffectLayer,
    FrameCompositor,
    apply_ken_burns_frame,
    blend_frames,
)
from app.effects.base import FrameContext
from app.effects.builtins import BUILTIN_EFFECT_CLASSES
from app.effects.plugin_loader import get_effect_class, reload_plugins
from app.main import create_app


def test_all_10_builtin_effects_vectorized_audio_and_timer() -> None:
    assert len(BUILTIN_EFFECT_CLASSES) == 10
    frame = np.full((180, 320, 3), (45, 70, 110), dtype=np.uint8)
    bands = np.linspace(0.2, 0.9, 32, dtype=np.float32)

    for cls in BUILTIN_EFFECT_CLASSES:
        effect = cls()
        params = cls.get_default_params()
        for trigger in ("audio_reactive", "timer"):
            ctx = FrameContext(
                frame_index=12,
                time_sec=0.4,
                fps=30.0,
                width=320,
                height=180,
                trigger_mode=trigger,  # type: ignore[arg-type]
                signal=0.8,
                sub_bass=0.7,
                bass=0.8,
                mid=0.5,
                high=0.4,
                rms=0.65,
                onset_pulse=0.9,
                spectrum_bands=bands,
            )
            out = effect.apply(frame, ctx, params)
            assert isinstance(out, np.ndarray)
            assert out.shape == frame.shape
            assert out.dtype == np.uint8


def test_compositor_blend_modes_and_ken_burns() -> None:
    base = np.full((120, 160, 3), 80, dtype=np.uint8)
    top = np.full((120, 160, 3), 160, dtype=np.uint8)
    for mode in ("normal", "screen", "add", "multiply", "overlay"):
        blended = blend_frames(base, top, blend_mode=mode, opacity=0.5)  # type: ignore[arg-type]
        assert blended.shape == base.shape
        assert blended.dtype == np.uint8

    kb_start = apply_ken_burns_frame(base, 0.0, 160, 120, zoom_in=True)
    kb_end = apply_ken_burns_frame(base, 1.0, 160, 120, zoom_in=True)
    assert kb_start.shape == (120, 160, 3)
    assert kb_end.shape == (120, 160, 3)


def test_dynamic_plugin_loader_and_fault_isolation(tmp_path: Path) -> None:
    plugin_file = tmp_path / "custom_test_fx.py"
    plugin_file.write_text(
        "import numpy as np\n"
        "from app.effects.base import BaseEffect, FrameContext\n"
        "class CustomTestGain(BaseEffect):\n"
        "    effect_id = 'custom_test_gain'\n"
        "    display_name = 'Custom Test Gain'\n"
        "    def apply(self, frame, ctx, params):\n"
        "        return np.clip(frame.astype(np.float32) * 1.1, 0, 255).astype(np.uint8)\n",
        encoding="utf-8",
    )
    bad_file = tmp_path / "custom_broken_fx.py"
    bad_file.write_text("raise RuntimeError('Broken plugin')\n", encoding="utf-8")

    res = reload_plugins(tmp_path)
    assert "custom_test_gain" in res.loaded_plugin_ids
    assert len(res.errors) == 1
    assert get_effect_class("custom_test_gain") is not None

    # Compositor must survive a runtime exception thrown by a faulty effect.
    class BoomEffect(get_effect_class("custom_test_gain")):  # type: ignore[misc]
        def apply(self, frame: np.ndarray, ctx: FrameContext, params: dict) -> np.ndarray:
            raise ZeroDivisionError("boom")

    comp = FrameCompositor([CompiledEffectLayer(effect_id="boom", effect=BoomEffect())])
    frame = np.full((64, 64, 3), 100, dtype=np.uint8)
    out = comp.process_frame(frame, frame_index=0, fps=30.0)
    assert np.array_equal(out, frame)


def test_effects_api_seeds_10_builtins_and_stack_crud() -> None:
    app = create_app()
    with TestClient(app) as client:
        presets_resp = client.get("/api/v1/effects/presets")
        assert presets_resp.status_code == 200
        presets = presets_resp.json()
        builtins = [p for p in presets if p["is_builtin"]]
        assert len(builtins) == 10

        stack_resp = client.post(
            "/api/v1/effects/stacks",
            json={
                "name": "Test Stack",
                "layers": [
                    {
                        "preset_id": builtins[0]["id"],
                        "enabled": True,
                        "opacity": 0.85,
                        "blend_mode": "screen",
                    }
                ],
            },
        )
        assert stack_resp.status_code == 201
        stack_id = stack_resp.json()["id"]

        del_resp = client.delete(f"/api/v1/effects/stacks/{stack_id}")
        assert del_resp.status_code == 200
