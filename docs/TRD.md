# Technical Requirements & System Architecture (TRD) — Playlist Gen's

## 1. Tech Stack Final

| Lapisan | Teknologi | Alasan Teknis |
| :--- | :--- | :--- |
| **Backend Runtime** | Python 3.12 + `uv` | Deterministik lintas Windows/Linux (`uv.lock`), manajemen venv otomatis tanpa konflik path OS. |
| **API & Streaming** | FastAPI + Uvicorn + Pydantic v2 | Validasi skema ketat, dukungan native SSE (`StreamingResponse`), dan static file serving. |
| **Database Lokal** | SQLite 3 (WAL Mode) + SQLAlchemy 2.0 + `aiosqlite` | Zero-setup, single-file lokal, aman untuk baca-tulis paralel via `PRAGMA journal_mode=WAL`. |
| **Audio & Video Core** | FFmpeg & FFprobe (CLI subprocess), NumPy, SciPy, OpenCV (`opencv-python-headless`) | Menghindari kebocoran memori MoviePy; frame ter-vektorisasi NumPy/OpenCV langsung dialirkan via *pipe* ke FFmpeg. |
| **Folder Picker** | Subprocess `tkinter.filedialog` terisolasi | Menghindari *crash* main-thread GUI pada server Uvicorn di Windows dan Linux. |
| **Frontend SPA** | React 18+ + Vite + TypeScript (`strict: true`) + `npm` (Node.js 22 LTS) | Antarmuka reaktif untuk manajemen *effect stack*, preview, dan multi-worker render monitor. |
| **Styling & Ikon** | Tailwind CSS v4 + `lucide-react` | Seluruh CSS dan ikon SVG dibundel ke `frontend/dist` (100% offline tanpa CDN). |

## 2. Arsitektur Sistem & Aliran Data
Sistem menggunakan arsitektur **Monorepo Decoupled SPA** yang disajikan dalam satu server lokal saat penggunaan harian:

1. **Presentation Layer (React SPA):** Berkomunikasi via REST JSON (`/api/v1/...`) untuk konfigurasi/aksi, dan mendengarkan `EventSource` pada `/api/v1/events/render-stream` (SSE) untuk pembaruan progress seluruh *worker* secara real-time.
2. **API & Orchestration Layer (FastAPI):** Menangani validasi bisnis, query SQLite, *Native Folder Picker*, generator variasi playlist, dan menjadwalkan job ke **Parallel Render Worker Pool**.
3. **Media & DSP Engine (Subprocess Pool):**
   - **Tahap A — Audio Mastering:** FFmpeg menjalankan analisis *two-pass* EBU R128 (`loudnorm`) per lagu (di-cache berdasarkan `file_hash`), lalu menyambung urutan lagu dengan `acrossfade` menjadi `master_audio.wav` sekaligus menghitung timestamp presisi untuk `.txt` dan `.json`.
   - **Tahap B — Audio Feature Extraction (jika ada efek Audio-Reactive):** Membaca `master_audio.wav` (mono 22.05 kHz) dan mengekstrak fitur spektrum per frame video menggunakan FFT/STFT menjadi array NumPy.
   - **Tahap C — Visual Timeline & Effect Pipeline:**
     - *Fast-Path (tanpa efek pixel Python):* FFmpeg langsung merender visual (looping/mixing/Ken Burns/aspect ratio) + mux `master_audio.wav` ke encoder GPU/CPU.
     - *Effects-Path (dengan efek/stack/plugin/overlay):* FFmpeg Decoder mem-pipe frame `BGR24` ter-normalisasi resolusi -> Python Vectorized Effect Compositor mengaplikasikan stack efek berurutan memakai data FFT/timer -> mem-pipe frame hasil langsung ke FFmpeg Encoder (`nvenc`/`qsv`/`amf`/`vaapi` atau fallback `libx264`) bersama `master_audio.wav`.
4. **Static Serving & Single Launcher:** Saat produksi lokal, FastAPI menyajikan `frontend/dist` pada `/`. Skrip `start.bat` (Windows) dan `start.sh` (Linux) otomatis mengecek FFmpeg, menjalankan Uvicorn di `127.0.0.1:8000`, dan membuka browser lokal (opsional `--app` mode di Edge/Chrome).

## 3. Struktur Direktori Monorepo

```text
playlist-gens/
├── docs/
│   ├── PRD.md
│   ├── TRD.md
│   ├── ALGORITHMS.md
│   └── TASKS.md
├── SKILL.md                        # Aturan coding anti-AI slop
├── PROGRESS.md                     # State checkpoint antar sesi vibe coding
├── start.bat                       # Single launcher Windows (server + app mode)
├── start.sh                        # Single launcher Linux
├── backend/
│   ├── pyproject.toml              # Dikelola oleh uv
│   ├── uv.lock
│   ├── app/
│   │   ├── main.py                 # Entrypoint FastAPI + static mount frontend/dist
│   │   ├── config.py               # Path workspace, limit default, deteksi OS
│   │   ├── db/
│   │   │   ├── session.py          # SQLite engine + PRAGMA WAL/busy_timeout
│   │   │   └── models.py           # ORM tables
│   │   ├── schemas/                # Pydantic v2 request/response DTOs
│   │   ├── api/
│   │   │   ├── system.py           # Hardware probe, folder picker, health
│   │   │   ├── projects.py         # CRUD project, scan folder
│   │   │   ├── playlists.py        # Generate variasi, list, delete
│   │   │   ├── effects.py          # Presets, stacks, plugin reload, overlay upload
│   │   │   ├── preview.py          # Fast Test-Clip generator & media serving
│   │   │   └── render.py           # Validate, queue, parallel execution, SSE stream
│   │   ├── core/
│   │   │   ├── playlist_gen.py     # Algoritma variasi non-duplikat
│   │   │   ├── audio_engine.py     # Two-pass LUFS + crossfade + timestamp exporter
│   │   │   ├── audio_analyzer.py   # Offline FFT/STFT & beat envelope extractor
│   │   │   ├── visual_planner.py   # Timeline video/image, aspect ratio, looping, Ken Burns
│   │   │   ├── compositor.py       # Vectorized frame pipe + effect stack runner
│   │   │   ├── hardware.py         # Probe GPU encoders + CPU fallback
│   │   │   ├── render_manager.py   # Multiprocessing worker pool + SSE broadcaster
│   │   │   └── cleanup.py          # Pembersihan temp & recovery interrupted jobs
│   │   ├── effects/
│   │   │   ├── base.py             # Abstract BaseEffect & PluginContract
│   │   │   ├── builtins/           # 10 preset efek bawaan (ter-vektorisasi)
│   │   │   └── plugin_loader.py    # Dynamic loader untuk folder plugins/
│   │   └── utils/
│   │       ├── ffmpeg_runner.py    # Wrapper subprocess FFmpeg/FFprobe + progress parser
│   │       └── folder_picker.py    # Skrip CLI kecil tkinter.filedialog lintas OS
│   └── tests/                      # Unit & integration tests (pytest)
├── plugins/                        # Folder plugin Python kustom milik user
│   └── README.md                   # Template & dokumentasi kontrak plugin efek
├── workspace/                      # Data runtime lokal (di-gitignore)
│   ├── playlist_gens.db            # Database SQLite
│   ├── assets/overlays/            # Aset overlay kustom user
│   ├── cache/lufs/                 # Cache pengukuran LUFS
│   ├── temp/                       # File sementara & preview clips
│   └── outputs/                    # Direktori output render default
└── frontend/
    ├── package.json
    ├── package-lock.json
    ├── vite.config.ts              # Dev proxy /api -> 127.0.0.1:8000
    ├── tsconfig.json               # strict: true
    └── src/
        ├── main.tsx
        ├── App.tsx
        ├── types/api.ts            # Kontrak TypeScript sinkron dengan Pydantic
        ├── services/apiClient.ts   # Typed fetch client
        ├── hooks/useRenderStream.ts# Hook SSE dengan cleanup & reconnect
        ├── components/             # Komponen UI modular
        └── pages/                  # ProjectList, WorkspaceStudio, PresetLibrary, RenderMonitor
```

## 4. Skema Database Lokal (SQLite — WAL Mode)
Setiap koneksi database wajib menjalankan:
```sql
PRAGMA journal_mode=WAL;
PRAGMA synchronous=NORMAL;
PRAGMA busy_timeout=5000;
PRAGMA foreign_keys=ON;
```

| Tabel | Kolom Utama | Catatan & Constraint |
| :--- | :--- | :--- |
| **`projects`** | `id` (UUID PK), `name`, `source_dir`, `output_dir`, `visual_mode` (`'video'` \| `'image'`), `audio_config_json`, `visual_config_json`, `active_stack_id`, `created_at`, `updated_at` | Menyimpan seluruh state konfigurasi project agar dapat dilanjutkan kapan saja. |
| **`media_assets`** | `id` (UUID PK), `project_id` (FK), `media_type` (`'audio'` \| `'video'` \| `'image'`), `file_path`, `file_name`, `file_hash`, `duration_sec`, `width`, `height`, `fps`, `lufs_json`, `scanned_at` | `lufs_json` menyimpan hasil pass-1 EBU R128 per `file_hash` untuk menghindari analisis berulang. |
| **`playlist_variations`** | `id` (UUID PK), `project_id` (FK), `variation_index` (INT), `name`, `track_ids_json`, `sequence_hash` (TEXT), `estimated_duration_sec`, `created_at` | **`UNIQUE(project_id, sequence_hash)`** menjamin anti-duplikat absolut per project di level database. |
| **`effect_presets`** | `id` (UUID PK), `name`, `effect_type`, `is_builtin` (BOOL), `trigger_mode` (`'audio_reactive'` \| `'timer'`), `params_json`, `created_at` | Menyimpan 10 preset bawaan (`is_builtin=1`), preset parameter kustom user, dan konfigurasi overlay kustom. |
| **`effect_stacks`** | `id` (UUID PK), `name`, `layers_json` (ordered list `{preset_id, enabled, opacity, blend_mode, trigger_mode_override, params_override}`), `created_at` | Menyimpan susunan komposit multi-efek yang dapat dipakai ulang lintas project. |
| **`render_jobs`** | `id` (UUID PK), `project_id` (FK), `variation_id` (FK), `status` (`'queued'` \| `'preparing'` \| `'rendering'` \| `'completed'` \| `'failed'` \| `'cancelled'` \| `'interrupted'`), `progress_pct`, `current_fps`, `eta_sec`, `encoder_used`, `force_fallback_mode`, `output_video_path`, `output_txt_path`, `output_json_path`, `error_message`, `started_at`, `finished_at` | Menyimpan riwayat eksekusi paralel dan status pemulihan (*retry*). |

## 5. Kontrak REST API & SSE Utama

| Kategori | Method & Endpoint | Fungsi |
| :--- | :--- | :--- |
| **System** | `GET /api/v1/system/hardware` | Deteksi FFmpeg, jumlah CPU core, serta daftar encoder GPU yang lolos uji 1-frame (`nvenc`, `qsv`, `amf`, `vaapi`, `libx264`). |
| | `POST /api/v1/system/pick-folder` | Menjalankan subprocess `tkinter.filedialog` dan mengembalikan `{ "path": "..." }`. |
| **Projects** | `GET / POST /api/v1/projects` | Daftar & buat project baru. |
| | `GET / PATCH / DELETE /api/v1/projects/{id}` | Ambil detail, simpan perubahan konfigurasi audio/visual, hapus project. |
| | `POST /api/v1/projects/{id}/scan` | Memindai folder project sesuai `visual_mode` aktif, menjalankan FFprobe, mengembalikan daftar audio, visual valid, serta jumlah file yang diabaikan. |
| **Playlists** | `POST /api/v1/projects/{id}/variations/generate` | Input: `{ songs_per_playlist, variation_count, seed? }`. Mengembalikan daftar variasi unik baru atau error kapasitas terstruktur. |
| | `GET / DELETE /api/v1/projects/{id}/variations` | Daftar semua variasi tersimpan atau hapus variasi tertentu. |
| **Effects** | `GET / POST / PATCH / DELETE /api/v1/effects/presets` | CRUD preset bawaan (read-only/clone) & preset kustom user. |
| | `GET / POST / PATCH / DELETE /api/v1/effects/stacks` | CRUD *effect stack* komposit. |
| | `POST /api/v1/effects/plugins/reload` | Memindai ulang folder `plugins/` dan memvalidasi kontrak `BaseEffect`. |
| | `POST /api/v1/effects/overlays/upload` | Mengimpor aset overlay kustom (`.mp4`/`.mov`/`.webm`/`.png`) ke `workspace/assets/overlays/`. |
| **Preview** | `POST /api/v1/projects/{id}/preview` | Input: `{ variation_id, start_sec, duration_sec, resolution, stack_id }`. Merender *Fast Test-Clip* dan mengembalikan URL lokal `/api/v1/preview/file/{clip_id}.mp4`. |
| **Render & SSE** | `POST /api/v1/render/validate` | Validasi pra-render (durasi visual vs audio saat Looping OFF, kecukupan disk, eksistensi file). Mengembalikan `ok` atau `VISUAL_SHORTER_THAN_AUDIO`. |
| | `POST /api/v1/render/start` | Memasukkan 1 atau banyak `variation_ids` ke antrean paralel dengan `{ max_parallel_renders, threads_per_worker, use_gpu, preferred_encoder, force_continue, fallback_mode }`. |
| | `POST /api/v1/render/jobs/{job_id}/cancel` & `/retry` | Menghentikan proses FFmpeg/worker secara bersih atau mengulang job gagal/terhenti. |
| | `GET /api/v1/events/render-stream` | **SSE Stream** mengirim event `job_update`, `worker_telemetry`, `job_completed`, `job_failed` dalam format JSON. |
