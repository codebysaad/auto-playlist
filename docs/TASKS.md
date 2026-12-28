# Task Breakdown & Checkpoint Plan — Playlist Gen's

Struktur ini terdiri dari **8 Fase (26 Task atomik)** dengan *Definition of Done (DoD)* yang dapat langsung diuji.
Setiap memulai sesi *vibe coding* baru setelah terkena limit, cukup instruksikan:
> *"Baca `SKILL.md`, `PROGRESS.md`, dan `docs/TASKS.md`, lalu kerjakan task berikutnya secara tuntas tanpa stub."*

---

## Fase 1: Foundation, Monorepo & Hardware Probe
- [x] **T1.1 — Inisialisasi Monorepo (`uv` backend + `npm` Vite/React/TS/Tailwind/Lucide)**
  - *Target:* `backend/pyproject.toml`, `frontend/package.json`, `frontend/vite.config.ts`, `frontend/tsconfig.json`
  - *DoD:* `uv run uvicorn app.main:app` dan `npm run dev` berjalan bersih; dev proxy `/api` terhubung.
- [x] **T1.2 — Setup SQLite WAL Mode, ORM Models & Auto-Migration**
  - *Target:* `backend/app/db/session.py`, `backend/app/db/models.py`
  - *DoD:* Tabel `projects`, `media_assets`, `playlist_variations`, `effect_presets`, `effect_stacks`, `render_jobs` terbuat otomatis di `workspace/playlist_gens.db` dengan `journal_mode=WAL`.
- [x] **T1.3 — Native Folder Picker Subprocess & System Hardware Probe**
  - *Target:* `backend/app/utils/folder_picker.py`, `backend/app/core/hardware.py`, `backend/app/api/system.py`
  - *DoD:* `POST /api/v1/system/pick-folder` membuka dialog folder Windows/Linux tanpa crash Uvicorn; `GET /api/v1/system/hardware` mengembalikan hasil uji 1-frame encoder GPU/CPU & jumlah core.
- [x] **CHECKPOINT 1:** Update `PROGRESS.md`. `uv run pytest` hijau 100%.

---

## Fase 2: Project Management & Mode-Filtered Media Scanner
- [x] **T2.1 — CRUD Project API + Pydantic Schemas**
  - *Target:* `backend/app/schemas/project.py`, `backend/app/api/projects.py`
  - *DoD:* Create, Read, Update konfigurasi, dan Delete project tersimpan persisten di SQLite.
- [x] **T2.2 — Media Scanner + FFprobe Wrapper + Mode Switcher Filter**
  - *Target:* `backend/app/utils/ffmpeg_runner.py`, `backend/app/api/projects.py`
  - *DoD:* Folder campuran MP4 + JPG hanya memindai tipe sesuai `visual_mode` (`video` atau `image`), melaporkan jumlah file diabaikan, serta membaca durasi/resolusi/FPS secara akurat.
- [x] **T2.3 — Frontend Layout Dasar, Project List & Folder Picker UI**
  - *Target:* `frontend/src/types/api.ts`, `frontend/src/services/apiClient.ts`, `frontend/src/pages/ProjectList.tsx`
  - *DoD:* User bisa membuat project, klik Browse untuk pilih folder lokal, memilih Mode Video/Gambar, dan melihat hasil scan audio & visual di browser.
- [x] **CHECKPOINT 2:** Update `PROGRESS.md`. `npm run typecheck` & manual scan folder sukses.

---

## Fase 3: Algoritma Generator Variasi Playlist Non-Duplikat
- [x] **T3.1 — Implementasi Dual-Mode Playlist Variation Generator**
  - *Target:* `backend/app/core/playlist_gen.py`, `backend/tests/test_playlist_gen.py`
  - *DoD:* Unit test membuktikan 0 duplikat dari 100+ variasi, error kapasitas akurat saat $E + M > P(N, K)$, dan mode *dense space* tidak pernah *infinite loop*.
- [x] **T3.2 — API Variasi Playlist & Penyimpanan Unik per Project**
  - *Target:* `backend/app/api/playlists.py`
  - *DoD:* Generate beberapa batch pada project sama tidak pernah menghasilkan hash kembar; project berbeda tetap boleh memiliki urutan sama.
- [x] **T3.3 — UI Panel Generator Variasi & Inspeksi Tracklist**
  - *Target:* `frontend/src/components/PlaylistPanel.tsx`
  - *DoD:* User mengisi jumlah lagu per playlist & jumlah variasi, melihat daftar variasi hasil generate, membuka detail urutan lagu, dan menghapus variasi.
- [x] **CHECKPOINT 3:** Update `PROGRESS.md`. `uv run pytest tests/test_playlist_gen.py` hijau.

---

## Fase 4: Audio Mastering Engine & Tracklist Timestamp Exporter
- [x] **T4.1 — Two-Pass EBU R128 LUFS Analyzer + Cache SQLite**
  - *Target:* `backend/app/core/audio_engine.py`
  - *DoD:* Pass-1 tersimpan per `file_hash`; pemanggilan ulang lagu yang sama mengambil dari cache tanpa re-scan FFmpeg.
- [x] **T4.2 — Crossfade Audio Builder & Export `.txt` + `.json`**
  - *Target:* `backend/app/core/audio_engine.py`, `backend/tests/test_audio_engine.py`
  - *DoD:* Menghasilkan `master_audio.wav` ternormalisasi dengan crossfade halus (ter-clamp aman) serta file `.txt` (format chapter) & `.json` dengan timestamp presisi.
- [x] **T4.3 — UI Pengaturan Audio (Target LUFS & Durasi Crossfade)**
  - *Target:* `frontend/src/components/AudioConfigPanel.tsx`
  - *DoD:* Perubahan target LUFS dan durasi crossfade langsung tersimpan ke konfigurasi project.
- [x] **CHECKPOINT 4:** Update `PROGRESS.md`. Unit test timestamp & hasil dengar WAV terverifikasi.

---

## Fase 5: Visual Planner (Video & Gambar) + Validasi Looping
- [x] **T5.1 — Visual Planner Mode Video (`single_loop`, `mix_all`, `hybrid`) + Mute Audio**
  - *Target:* `backend/app/core/visual_planner.py`
  - *DoD:* Rencana timeline video akurat; audio asli video selalu dibuang; 3 opsi rasio aspek (`Fill/Crop`, `Fit+Blur`, `Fit+Black`) menghasilkan filtergraph valid.
- [x] **T5.2 — Visual Planner Mode Gambar (`fixed_seconds`, `even_split`, Crossfade, Ken Burns)**
  - *Target:* `backend/app/core/visual_planner.py`
  - *DoD:* Menghasilkan timeline gambar berdurasi tepat, crossfade antar slide, dan gerak halus Ken Burns opsional.
- [x] **T5.3 — Validator Pra-Render Looping OFF & Fallback (`black_screen` / `freeze_frame`)**
  - *Target:* `backend/app/core/visual_planner.py`, `backend/app/api/render.py`
  - *DoD:* Saat Looping OFF dan visual lebih pendek dari audio, `/validate` mengembalikan kode error jelas; jika `force_continue=true`, ekor hitam/freeze frame terpasang presisi.
- [x] **T5.4 — UI Panel Konfigurasi Visual (Dimensi, Rasio, Looping, Mode Video/Gambar)**
  - *Target:* `frontend/src/components/VisualConfigPanel.tsx`
  - *DoD:* Seluruh opsi kondisional tampil rapi sesuai `visual_mode`, termasuk dialog konfirmasi Paksa Lanjutkan saat Looping OFF.
- [x] **CHECKPOINT 5:** Update `PROGRESS.md`. Uji render mini 10 detik mode video & mode gambar (Fast-Path) sukses.

---

## Fase 6: Audio-Reactive DSP, 10 Preset Efek, Stacking & Plugin System
- [x] **T6.1 — Offline Audio Feature Extractor (STFT/FFT + Attack/Release) & Timer LFO**
  - *Target:* `backend/app/core/audio_analyzer.py`, `backend/tests/test_audio_analyzer.py`
  - *DoD:* Mengekstrak 6 band + `onset_pulse` selaras FPS target; seluruh nilai ternormalisasi di `[0.0, 1.0]`.
- [x] **T6.2 — `BaseEffect`, Vectorized Frame Compositor & 10 Preset Efek Bawaan**
  - *Target:* `backend/app/effects/base.py`, `backend/app/effects/builtins/*.py`, `backend/app/core/compositor.py`
  - *DoD:* Kesepuluh preset (`dj_bass_bounce` s.d. `retro_scanline_pulse`) berjalan ter-vektorisasi pada mode `audio_reactive` & `timer`, mendukung `blend_mode` & `opacity`.
- [x] **T6.3 — Custom Presets, Composite Stacking, Overlay Assets & Dynamic Plugin Loader**
  - *Target:* `backend/app/effects/plugin_loader.py`, `backend/app/api/effects.py`, `plugins/README.md`
  - *DoD:* User dapat menyimpan preset parameter kustom, menyusun & menyimpan stack multi-efek, upload overlay `.mp4`/`.png`, dan memuat plugin `.py` dari folder `plugins/` secara aman.
- [x] **T6.4 — UI Studio Efek (Preset Library, Dynamic Form, Stack Builder & Plugin Reload)**
  - *Target:* `frontend/src/components/EffectStudio.tsx`, `frontend/src/pages/PresetLibrary.tsx`
  - *DoD:* User bisa menambah/hapus/mengatur urutan layer stack, toggle Audio-Reactive vs Timer per layer, dan menyimpan preset secara persisten.
- [x] **CHECKPOINT 6:** Update `PROGRESS.md`. `uv run pytest tests/test_effects.py` hijau 100%.

---

## Fase 7: Fast Test-Clip Preview & Parallel Render Engine (SSE + GPU Fallback)
- [x] **T7.1 — Fast Test-Clip Preview Endpoint & HTML5 Preview Player**
  - *Target:* `backend/app/api/preview.py`, `frontend/src/components/PreviewPlayer.tsx`
  - *DoD:* User memilih detik mulai & durasi 5–10 detik; klip 480p/720p selesai cepat dan langsung terputar dengan audio + efek sinkron di browser.
- [x] **T7.2 — Parallel Render Worker Pool, CPU Throttling & GPU Auto-Fallback**
  - *Target:* `backend/app/core/render_manager.py`, `backend/app/api/render.py`
  - *DoD:* Menjalankan 2+ render paralel sesuai `max_parallel_renders` & `threads_per_worker`; jika GPU gagal, otomatis fallback ke `libx264` dan selesai; tombol Cancel tidak meninggalkan zombie FFmpeg.
- [x] **T7.3 — SSE Broadcaster & UI Render Monitor (Multi-Worker Dashboard)**
  - *Target:* `backend/app/api/render.py`, `frontend/src/hooks/useRenderStream.ts`, `frontend/src/pages/RenderMonitor.tsx`
  - *DoD:* Progress %, FPS, ETA, encoder aktif, dan status tiap worker ter-update real-time via SSE; tersedia Cancel, Retry, dan akses path output video + `.txt`/`.json`.
- [x] **CHECKPOINT 7:** Update `PROGRESS.md`. Uji end-to-end 2 render paralel di Windows/Linux sukses tanpa freeze UI.

---

## Fase 8: Production Bundle, Single Launcher & Hardening
- [x] **T8.1 — Integrasi Static Build `frontend/dist` di FastAPI + Auto-Cleanup Temp**
  - *Target:* `backend/app/main.py`, `backend/app/core/cleanup.py`
  - *DoD:* Satu server FastAPI menyajikan SPA penuh di `http://127.0.0.1:8000` (DevTools Network: 0 request eksternal).
- [x] **T8.2 — Pembuatan Single Launcher `start.bat` (Windows) & `start.sh` (Linux)**
  - *Target:* `start.bat`, `start.sh`, `README.md`
  - *DoD:* Klik ganda `start.bat` (atau `./start.sh`) mengecek FFmpeg, menyalakan server, dan membuka browser lokal (dengan opsi `--app` mode).
- [x] **T8.3 — Final QA Audit (Edge Cases & Interrupted Job Recovery)**
  - *Target:* `backend/tests/test_e2e.py`
  - *DoD:* Restart saat render aktif menandai job sebagai `interrupted` dan dapat di-retry; validasi Looping OFF paksa lanjut bekerja di kedua mode fallback; folder temp bersih pasca-render.
- [x] **CHECKPOINT 8:** Update `PROGRESS.md`. Rilis v1.0 siap pakai offline di Windows & Linux.
