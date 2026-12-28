# Playlist Gen's — Engineering & Anti-AI Slop Rules (SKILL.md)

## 1. Golden Rules (WAJIB DIPATUHI SETIAP SESI)
1. **100% Offline, Zero External CDN, Zero AI Calls:**
   - DILARANG memasukkan link CDN (`fonts.googleapis.com`, `unpkg.com`, `cdn.jsdelivr.net`) di HTML/CSS/TS.
   - DILARANG mengimpor SDK LLM/AI apa pun ke dalam kode aplikasi.
2. **DILARANG Menggunakan MoviePy:**
   - Seluruh pemrosesan audio/video wajib memakai subprocess `ffmpeg`/`ffprobe`, `numpy`, `scipy`, dan `opencv-python-headless`.
3. **Zero Per-Pixel Python Loops:**
   - Semua manipulasi gambar/efek wajib menggunakan operasi NumPy/OpenCV ter-vektorisasi. Dilarang menulis nested `for y in range(h): for x in range(w):`.
4. **Cross-Platform Path Hygiene (Windows & Linux):**
   - WAJIB menggunakan `pathlib.Path`. DILARANG hardcode separator `\\` atau `/`.
   - Saat menulis path ke FFmpeg filtergraph di Windows, selalu escape colon dan backslash melalui helper terpusat `escape_ffmpeg_path()`.
5. **No Blocking Async Event Loop:**
   - Endpoint FastAPI `async def` DILARANG menjalankan FFmpeg, FFT, OpenCV, atau `tkinter` secara sinkron. Gunakan worker subprocess / `asyncio.to_thread()` / `ProcessPoolExecutor`.
   - Native Folder Picker WAJIB dijalankan melalui isolated subprocess (`app/utils/folder_picker.py`), bukan memanggil `tkinter` di thread Uvicorn.

## 2. Anti-AI Slop Discipline
- **No Fake Implementations / Stubs:** Dilarang menulis `# TODO: implement logic later`, `pass`, atau data dummy pada fitur yang sudah ditugaskan di task aktif.
- **No God Files:** Maksimal ~300 baris per file Python atau komponen React. Pecah modul jika melebihi batas.
- **Strict Type Safety:**
  - Backend: Semua request/response menggunakan Pydantic v2 models dengan type hints lengkap.
  - Frontend: `tsconfig.json` wajib `"strict": true`. DILARANG menggunakan `any` atau `@ts-ignore`. Setiap perubahan schema Pydantic wajib langsung disinkronkan ke `frontend/src/types/api.ts`.
- **Single Source of Truth untuk State:**
  - Jangan duplikasi kalkulasi durasi/timestamp di frontend; kalkulasi presisi selalu dilakukan di backend dan dikembalikan lewat API.
- **Minimal Dependencies:** Jangan menambah library baru ke `pyproject.toml` atau `package.json` tanpa alasan teknis kuat dan persetujuan eksplisit.

## 3. Backend Engineering Standards
- **Package Manager:** Gunakan `uv` (`uv add`, `uv run pytest`, `uv run uvicorn`).
- **SQLite Concurrency:** Setiap koneksi wajib mengaktifkan `WAL`, `busy_timeout=5000`, dan `foreign_keys=ON`.
- **Subprocess Safety:**
  - Selalu jalankan FFmpeg dengan list argumen (`subprocess.Popen(["ffmpeg", ...], shell=False)`), DILARANG `shell=True`.
  - Selalu tutup `stdin`/`stdout`/`stderr` dan tangani `terminate()` -> timeout -> `kill()` saat user menekan Cancel agar tidak ada proses FFmpeg zombie di Windows/Linux.
- **Error Handling:** Kembalikan error HTTP terstruktur `{ "error_code": "...", "message": "...", "details": {} }` agar UI bisa bereaksi deterministik (mis. `VISUAL_SHORTER_THAN_AUDIO`).
- **Plugin Security:** Validasi setiap plugin dari `plugins/` menggunakan `issubclass(cls, BaseEffect)` dan bungkus eksekusi `apply()` dalam `try/except` agar plugin error tidak menjatuhkan worker lain.

## 4. Frontend Engineering Standards (React + Vite + TS)
- **Package Manager:** Gunakan `npm` (Node.js 22 LTS).
- **Styling:** Hanya gunakan Tailwind CSS lokal + `lucide-react`. Tidak perlu library UI berat tambahan.
- **SSE Handling:** Buat satu custom hook terpusat `useRenderStream()` dengan cleanup `eventSource.close()` pada unmount dan auto-reconnect aman.
- **Preview Media Cache Busting:** Selalu tambahkan query `?t=<timestamp>` atau unique `clip_id` pada URL `<video src>` agar browser tidak memutar cache preview lama.

## 5. Testing & Checkpoint Protocol (Anti-Limit Vibe Coding)
Setiap kali menyelesaikan 1 Task dari `docs/TASKS.md`:
1. Jalankan verifikasi:
   - Backend: `uv run pytest`
   - Frontend: `npm run typecheck && npm run build`
2. Perbarui `PROGRESS.md` dengan format ringkas:
   - **Completed Task IDs**
   - **Current Files Modified**
   - **Verified Commands & Results**
   - **Next Task ID & Known Notes**
3. Berhenti sejenak setelah 1–2 task selesai jika konteks mulai panjang, sehingga sesi baru cukup membaca `SKILL.md` + `PROGRESS.md` + `docs/TASKS.md` tanpa kehilangan arah.
