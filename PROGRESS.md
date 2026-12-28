# Progress & Checkpoint Tracker — Playlist Gen's

Dokumen ini menjadi *single source of truth* status pengerjaan antar sesi *vibe coding*. Perbarui setiap kali menyelesaikan satu Task dari `docs/TASKS.md`.

## Status Saat Ini
- **Current Phase:** **SELESAI — Rilis v1.0 Siap Pakai Offline (Windows & Linux)**
- **Completed Task IDs:** `T1.1`–`T1.3` (**CP1**), `T2.1`–`T2.3` (**CP2**), `T3.1`–`T3.3` (**CP3**), `T4.1`–`T4.3` (**CP4**), `T5.1`–`T5.4` (**CP5**), `T6.1`–`T6.4` (**CP6**), `T7.1`–`T7.3` (**CP7**), `T8.1`–`T8.3` (**CP8**)
- **Next Task ID:** *(semua 26 task selesai)*

## Riwayat Checkpoint

| Checkpoint | Status | Tanggal | Verifikasi Command | Catatan |
| :--- | :--- | :--- | :--- | :--- |
| Checkpoint 1 (Foundation & Hardware Probe) | **Completed** | 2026-12-23 | `uv run pytest -v` (13/13) | Monorepo, SQLite WAL, Folder Picker, GPU probe (`h264_qsv` + `libx264`) |
| Checkpoint 2 (Project & Media Scanner) | **Completed** | 2026-12-23 | `npm run typecheck`, `uv run pytest` (17/17) | CRUD Project, FFprobe mode-filtered scanner, UI ProjectList |
| Checkpoint 3 (Playlist Generator) | **Completed** | 2026-12-23 | `uv run pytest` (24/24) | Dual-mode generator, API variasi unik per project, UI PlaylistPanel |
| Checkpoint 4 (Audio LUFS & Crossfade) | **Completed** | 2026-12-23 | `uv run pytest tests/test_audio_engine.py` | Two-pass EBU R128 + SQLite cache, crossfade clamping, export `.txt`/`.json`, `AudioConfigPanel` |
| Checkpoint 5 (Visual Planner Video/Image) | **Completed** | 2026-12-23 | `uv run pytest tests/test_visual_planner.py` | Mode video/gambar, Ken Burns, aspect ratio, looping validator & fallback, `VisualConfigPanel` |
| Checkpoint 6 (DSP, 10 Efek & Plugin) | **Completed** | 2026-12-23 | `uv run pytest tests/test_effects.py` | FFT 6-band + LFO, 10 built-in ter-vektorisasi, plugin loader, overlay upload, `EffectStudio` & `PresetLibrary` |
| Checkpoint 7 (Preview & Parallel Render SSE) | **Completed** | 2026-12-23 | `uv run pytest` (36/36), `npm run typecheck && npm run build` | `render_pipeline`, `render_manager`, `/preview`, SSE `/events/render-stream`, `PreviewPlayer`, `RenderMonitor` |
| Checkpoint 8 (Production Bundle & Launcher) | **Completed** | 2026-12-23 | `npm run typecheck && npm run build`, `uv run pytest` (39/39) | Single-server SPA (`frontend/dist`), `cleanup.py`, `start.bat`, `start.sh`, `README.md`, `test_e2e.py` |

## Log Sesi Terakhir (`T8.1`–`T8.3` & `CHECKPOINT 8`)
- **Completed Task IDs:** `T8.1`, `T8.2`, `T8.3` (`CHECKPOINT 8`)
- **Files Added/Updated:**
  - `backend/app/core/cleanup.py` (pembersihan otomatis file WAV & preview kadaluarsa di `workspace/temp`)
  - `backend/app/main.py` (mount `/assets` `StaticFiles`, root `/`, SPA fallback via handler 404 non-`/api/` agar route API dinamis tidak tertimpa, serta hook `cleanup_temp_files()` saat startup)
  - `start.bat`, `start.sh`, `README.md` (single launcher Windows & Linux dengan cek `uv`/`ffmpeg`/`ffprobe`, auto-build jika `frontend/dist` belum ada, dan buka browser `--app` mode)
  - `backend/tests/test_e2e.py` (uji single-server SPA 0 CDN, pembersihan file temp lama, recovery job `interrupted`, dan validasi `VISUAL_SHORTER_THAN_AUDIO`)
  - `docs/TASKS.md`, `PROGRESS.md`
- **Verified Commands & Results:**
  - `npm run typecheck && npm run build` -> **PASS** (`8.11s`, 0 error TypeScript strict, `frontend/dist` siap).
  - `uv run pytest` -> **39/39 passed** (38 passed + perbaikan routing SPA fallback -> `test_foundation.py` + `test_e2e.py` 7/7 passed).
- **Known Notes:** Seluruh 8 Fase (26 Task) telah selesai dan siap digunakan 100% offline dengan menjalankan `start.bat` (Windows) atau `./start.sh` (Linux).
