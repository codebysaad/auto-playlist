# Playlist Gen's

Aplikasi *local web* **100% offline tanpa AI** untuk mengotomatisasi pembuatan variasi urutan playlist musik, normalisasi volume **EBU R128 (LUFS)** + *crossfade* audio, penggabungan visual (Mode Video atau Mode Gambar), **10 preset efek visual ter-vektorisasi** (Audio-Reactive & Timer LFO + *Composite Stacking* + Plugin Python kustom), **Fast Test-Clip Preview**, serta **Render Paralel** dengan akselerasi GPU (`NVENC` / `QSV` / `AMF` / `VAAPI`, auto-fallback `libx264`) dan ekspor tracklist `.txt` + `.json`.

## Prasyarat
- **Python 3.12+** & [`uv`](https://astral.sh/uv/)
- **Node.js 22 LTS+** & `npm` (hanya untuk build frontend pertama kali)
- **FFmpeg & FFprobe** tersedia di `PATH` sistem

## Menjalankan Aplikasi (Single Launcher)
- **Windows:** klik ganda `start.bat` (membuka server di `http://127.0.0.1:8000` dan browser lokal otomatis).
- **Linux:**
  ```bash
  chmod +x start.sh
  ./start.sh
  ```

## Struktur Monorepo
- `backend/` — FastAPI, SQLAlchemy 2.0 (SQLite WAL), FFmpeg/FFprobe, NumPy/SciPy/OpenCV, DSP FFT, dan worker pool paralel.
- `frontend/` — React 18 + Vite + TypeScript (`strict: true`) + Tailwind CSS v4 + Lucide Icons (100% lokal tanpa CDN).
- `plugins/` — Folder plugin efek Python kustom (lihat `plugins/README.md`).
- `workspace/` — Database lokal SQLite (`playlist_gens.db`), cache LUFS, aset overlay, file sementara, dan output render default.
- `docs/` — Dokumentasi PRD, TRD, Algoritma, dan rencana Task.

## Pengujian & Verifikasi
```bash
# Backend
cd backend && uv run pytest -v

# Frontend
cd frontend && npm run typecheck && npm run build
```
