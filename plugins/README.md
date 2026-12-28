# Custom Effect Plugins — Playlist Gen's

Taruh file Python (`.py`) di dalam folder `plugins/` ini untuk menambahkan efek visual kustom tanpa mengubah kode inti aplikasi. Klik tombol **Reload Plugins** di antarmuka aplikasi agar plugin langsung terdeteksi dan dapat dipakai di *Effect Stack*.

## Kontrak Plugin (`BaseEffect`)
1. Kelas plugin wajib mewarisi `BaseEffect` dari `app.effects.base`.
2. Definisikan atribut unik `effect_id` (snake_case, awali dengan `custom_`) dan `display_name`.
3. Deklarasikan schema parameter di `get_param_schema()` agar UI otomatis membuat slider/input parameter dan menyimpannya ke database.
4. Metode `apply(self, frame, ctx, params)` wajib menggunakan operasi **NumPy/OpenCV ter-vektorisasi** (tanpa per-pixel Python loop) dan mengembalikan `np.ndarray` (`BGR`, `uint8`) dengan dimensi `(H, W, 3)` yang sama seperti `frame` input.

## Contoh Template Plugin (`plugins/example_vignette.py`)

```python
import cv2
import numpy as np
from app.effects.base import BaseEffect, EffectParamSpec, FrameContext


class CustomPulseDimmer(BaseEffect):
    effect_id = "custom_pulse_dimmer"
    display_name = "Custom Pulse Dimmer"
    supports_audio_reactive = True
    supports_timer = True

    @classmethod
    def get_param_schema(cls) -> list[EffectParamSpec]:
        return [
            EffectParamSpec(
                name="strength",
                label="Pulse Strength",
                type="float",
                default=0.35,
                min=0.0,
                max=1.0,
                step=0.05,
            )
        ]

    def apply(self, frame: np.ndarray, ctx: FrameContext, params: dict) -> np.ndarray:
        strength = float(params.get("strength", 0.35))
        # ctx.signal bernilai [0.0, 1.0] dari audio_reactive atau timer LFO
        gain = 1.0 + (ctx.signal * strength)
        out = np.clip(frame.astype(np.float32) * gain, 0, 255).astype(np.uint8)
        return out
```
