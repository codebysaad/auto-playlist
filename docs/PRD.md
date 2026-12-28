# Product Requirements Document (PRD) — Playlist Gen's

## 1. Ringkasan Produk
**Playlist Gen's** adalah aplikasi *local web* (Monorepo: FastAPI + React/Vite/TypeScript) yang berjalan **100% offline tanpa AI**. Aplikasi ini mengotomatisasi pembuatan beragam variasi urutan playlist musik dari sekumpulan file audio lokal, menormalisasi volume audio (LUFS) dan menyambungnya dengan *crossfade*, menggabungkannya dengan aset visual (video atau gambar statis) lengkap dengan efek *audio-reactive* maupun berbasis *timer*, serta merendernya secara **single maupun paralel** dengan kontrol beban perangkat keras dan ekspor otomatis daftar *tracklist + timestamp*.

## 2. Batasan Sistem & Prinsip Desain
- **100% Offline:** Seluruh aset UI (Tailwind CSS, Lucide Icons, font sistem), pemrosesan audio/video, efek visual, dan database SQLite berjalan lokal tanpa panggilan API eksternal atau CDN.
- **Zero AI Dependency:** Seluruh variasi urutan, analisis *beat*/frekuensi, efek visual, dan komposisi video dijalankan oleh algoritma deterministik (matematika permutasi, pemrosesan sinyal digital/FFT, pengolahan frame).
- **Target OS:** Windows (fokus utama) dan Linux melalui antarmuka browser lokal satu port (dilengkapi *single launcher* `start.bat` / `start.sh`).

## 3. Alur Bisnis End-to-End
1. **Buat / Buka Project:** User membuat project baru, memilih folder sumber melalui **Native Folder Picker** (atau input path manual), lalu memilih **Mode Visual** (`Mode Video` atau `Mode Gambar`).
2. **Pemindaian Aset:** Sistem memindai seluruh file audio valid dan hanya file visual sesuai mode yang dipilih (mengabaikan tipe visual lain jika folder berisi campuran video dan gambar).
3. **Generasi Variasi Playlist:** User mengisi jumlah lagu per playlist (mis. 8–15+ lagu) dan jumlah variasi yang ingin dibuat. Sistem menghasilkan variasi unik non-duplikat di dalam project tersebut dan menyimpannya ke database SQLite lokal.
4. **Konfigurasi Audio & Visual:** User mengatur durasi *crossfade* audio, target normalisasi LUFS, dimensi & FPS output terkunci, strategi penyesuaian rasio aspek, aturan looping visual (atau durasi/crossfade/Ken Burns untuk mode gambar), serta opsi fallback jika looping dimatikan.
5. **Konfigurasi Efek & Preview:** User memilih satu atau menyusun beberapa efek (*stacking*) dari minimal 10 preset bawaan, preset kustom, atau plugin/aset overlay, memilih pemicu efek (*Audio-Reactive* atau *Timer Statis*), lalu menjalankan **Fast Test-Clip Preview** (5–10 detik) dari detik pilihan.
6. **Eksekusi Render (Single / Paralel) & Output:** User memilih 1 atau banyak variasi, mengatur batas render paralel (`max_parallel_renders`), batas CPU thread per worker, dan toggle akselerasi GPU (auto-fallback ke CPU). Sistem merender video output sekaligus mengekspor tracklist `.txt` dan `.json`.

## 4. Spesifikasi Fitur Fungsional

| Modul | ID | Kebutuhan Fungsional |
| :--- | :--- | :--- |
| **Project & Media** | `F-01` | CRUD Project tersimpan di SQLite lokal, dilengkapi tombol *Native Folder Picker* (Windows/Linux) dan input path manual. |
| | `F-02` | **Mode Switcher Visual (`video` / `image`):** Sistem hanya memindai file sesuai mode aktif (`video`: `.mp4`, `.mov`, `.mkv`, `.webm`, `.avi`; `image`: `.jpg`, `.jpeg`, `.png`, `.webp`) dan mengabaikan tipe lainnya (menampilkan informasi jumlah file yang diabaikan). Campuran video dan gambar dalam satu project tidak diizinkan. |
| **Playlist Generator** | `F-03` | Input `songs_per_playlist` (integer positif, maks. sejumlah file audio tersedia) dan `variation_count` (jumlah variasi yang di-generate). |
| | `F-04` | Jaminan anti-duplikat absolut **per project** berbasis *hash* urutan lagu di SQLite. User dapat meninjau urutan lagu tiap variasi, menghapus, atau menambah batch variasi baru tanpa mengulang urutan yang sudah ada di project tersebut. |
| **Audio Engine** | `F-05` | **Crossfade Audio:** Durasi dapat diatur user (mis. `0.0` hingga `10.0` detik) dengan pembatasan otomatis (*clamping*) agar tidak melebihi setengah durasi lagu terpendek. |
| | `F-06` | **Normalisasi Volume:** Target LUFS dapat diatur user (default `-14.0 LUFS`, True Peak `-1.0 dBTP`) sehingga seluruh lagu dalam playlist memiliki tingkat kekerasan seragam. |
| **Visual Engine (Video)** | `F-07` | Audio bawaan dari file video sumber **selalu di-mute / dibuang**. |
| | `F-08` | Jika folder memiliki lebih dari 1 file video, user memilih strategi: **Loop 1 Video Pilihan** (`single_loop`), **Campur Semua Video** (`mix_all`, berurutan atau acak), atau **Gabungan/Hybrid** (`hybrid`: pilih subset video tertentu dengan urutan/acak lalu loop rangkaian tersebut). |
| | `F-09` | **Checkbox Looping Visual:** Jika ON, visual diulang mulus hingga menyamai durasi total audio. Jika OFF dan durasi visual kurang dari durasi audio, sistem **wajib menampilkan Validasi Error sebelum render**. Jika user memilih **Paksa Lanjutkan**, sistem menerapkan fallback pilihan user: **Layar Hitam** (`black_screen`) atau **Freeze Frame Terakhir** (`freeze_frame`). |
| **Visual Engine (Gambar)** | `F-10` | **Mode Durasi Gambar:** User memilih **Input Durasi per Gambar** (`fixed_seconds`) atau **Bagi Rata** (`even_split`) menutupi total durasi playlist. (Jika `fixed_seconds` dikali jumlah gambar lebih pendek dari durasi audio saat Looping OFF, berlaku validasi error + fallback yang sama dengan `F-09`). |
| | `F-11` | **Crossfade antar Gambar** (durasi dapat diatur) dan toggle **Ken Burns** (gerak halus *zoom-pan* perlahan, terpisah di luar 10 preset efek visual). |
| **Output & Rasio** | `F-12` | User dapat mengunci **Dimensi Output** (preset `1920x1080`, `1080x1920`, `1280x720`, `3840x2160`, atau kustom `WxH`) dan FPS (`24`, `30`, `60`). |
| | `F-13` | Dropdown penyesuaian rasio aspek: **`Fill / Crop`**, **`Fit + Blurred Background`**, dan **`Fit + Black Bars`**. |
| **Efek Visual & Plugin** | `F-14` | Tersedia minimal **10 Preset Efek Bawaan** dengan pilihan mode pemicu per efek: **Audio-Reactive** (berbasis frekuensi/beat) atau **Timer Statis** (berbasis siklus waktu). |
| | `F-15` | **3 Tingkat Ekstensibilitas Tersimpan:** (1) Simpan modifikasi parameter sebagai *Custom Preset*, (2) Susun multi-efek berurutan (*Composite Stacking* dengan urutan layer, blend mode & opasitas) lalu simpan sebagai *Stack Preset*, (3) Impor aset overlay kustom (`.mp4`/`.mov`/`.webm`/`.png`) dan muat modul plugin efek Python dari folder `plugins/`. |
| **Preview** | `F-16` | **Fast Test-Clip Preview (Opsi A):** User memilih detik mulai (`start_sec`) dan durasi (`5–10 detik`). Backend merender cepat klip resolusi ringan (`480p`/`720p`) memakai *engine* render asli dan menampilkannya di pemutar video HTML5. |
| **Parallel Render & Export** | `F-17` | User dapat memilih 1 variasi atau banyak variasi sekaligus untuk **Render Paralel** dengan kontrol `max_parallel_renders` (default 2) dan `threads_per_worker`. |
| | `F-18` | Toggle **GPU Hardware Encoding** (auto-detect `NVIDIA NVENC`, `Intel QSV`, `AMD AMF`, `Linux VAAPI`) dengan **fallback otomatis ke CPU (`libx264`)** bila gagal atau tidak didukung. |
| | `F-19` | Pemantauan progress real-time per worker (%, FPS, ETA, encoder aktif, tombol Cancel/Retry) melalui **SSE (Server-Sent Events)**. |
| | `F-20` | Ekspor otomatis file tracklist + timestamp pasca-crossfade untuk setiap variasi yang selesai dalam format **`.txt`** (format chapter `HH:MM:SS - Judul`) dan **`.json`** (metadata lengkap). |

## 5. Non-Functional Requirements
- **Anti-Freeze UI:** Proses FFmpeg dan komposisi frame berjalan di *child process* terpisah dari event loop FastAPI sehingga UI React tetap responsif saat CPU/GPU bekerja penuh.
- **Resiliensi & Recovery:** Status antrean render tersimpan di SQLite; jika aplikasi ditutup paksa, job berstatus `running` otomatis diubah menjadi `interrupted` saat startup berikutnya agar dapat di-*retry* dengan satu klik.
- **Kebersihan Disk:** File sementara (master audio WAV, klip preview lama, cache sementara) dikelola di `workspace/temp/` dengan pembersihan otomatis pasca-render.
