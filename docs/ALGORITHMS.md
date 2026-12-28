# Spesifikasi Algoritma — Playlist Gen's

Seluruh algoritma di bawah ini bersifat **100% deterministik / offline tanpa AI**.

---

## 1. Algoritma Generator Variasi Playlist Non-Duplikat
Diberikan $N$ file audio unik pada sebuah project, jumlah lagu per playlist $K$ ($1 \le K \le N$), dan jumlah variasi baru yang diminta $M$:

1. **Pengecekan Kapasitas Permutasi:**
   Hitung kapasitas maksimum permutasi terurut:
   $$P(N, K) = \frac{N!}{(N - K)!}$$
   Ambil jumlah variasi yang sudah ada di SQLite untuk `(project_id, length = K)`, sebut saja $E$.
   - Jika $E + M > P(N, K)$, tolak permintaan dengan error kode `INSUFFICIENT_PERMUTATION_CAPACITY` dan jelaskan sisa kapasitas $P(N, K) - E$.

2. **Canonical Hash Signature:**
   Setiap urutan lagu direpresentasikan sebagai array terurut ID/path relatif lagu $[a_1, a_2, \dots, a_K]$:
   $$\text{sequence\_hash} = \text{SHA256}(\text{JSON}([a_1, a_2, \dots, a_K]))$$

3. **Dual-Mode Sampling (Bebas Infinite Loop):**
   Muat seluruh `existing_hashes` milik project aktif dari SQLite ke `set` di memori.
   - **Mode A (Sparse Space — kepadatan $(E + M) / P(N, K) < 0.5$):**
     Jalankan Fisher-Yates *partial shuffle* (`rng.sample(tracks, K)`). Cek `sequence_hash not in existing_hashes`. Jika unik, tambahkan ke batch hasil dan `existing_hashes`.
   - **Mode B (Dense Space — ruang permutasi sempit / mendekati batas penuh):**
     Gunakan enumerasi **Lehmer code / k-permutation unranking** atas indeks acak dari ruang permutasi yang belum terpakai. Ini menjamin terminasi $O(M \cdot K)$ yang pasti selesai walaupun mencari variasi terakhir dari seluruh kemungkinan.

4. **Atomic Persistence:**
   Simpan batch baru dalam satu transaksi SQLite dengan proteksi `UNIQUE(project_id, sequence_hash)`.

---

## 2. Algoritma Normalisasi Audio (Two-Pass LUFS), Crossfade & Timestamp Presisi

1. **Two-Pass EBU R128 Normalization (dengan Cache):**
   - *Pass 1 (Analisis):* Untuk setiap audio yang belum memiliki `lufs_json` di SQLite berdasarkan `file_hash`, jalankan FFmpeg `loudnorm=I={target_lufs}:TP=-1.0:LRA=11:print_format=json`. Simpan `measured_I`, `measured_TP`, `measured_LRA`, `measured_thresh`, dan `target_offset`.
   - *Pass 2 (Linear Apply):* Terapkan `loudnorm` dengan nilai terukur + `linear=true`, seragamkan ke `48000 Hz` stereo (`2 ch`). Cara ini menjaga dinamika musik tetap natural tanpa efek *pumping* seperti *one-pass dynamic loudnorm*.

2. **Crossfade & Clamping Aman:**
   Misalkan user meminta durasi crossfade $C$ detik. Untuk transisi antara lagu $i$ (durasi $D_i$) dan lagu $i+1$ (durasi $D_{i+1}$):
   $$C_i = \min\left(C,\; \max\left(0,\; \frac{\min(D_i, D_{i+1})}{2} - 0.1\right)\right)$$
   Penggabungan menggunakan rantai filter FFmpeg `acrossfade=d={C_i}:c1=tri:c2=tri`.

3. **Kalkulasi Timestamp Tracklist (`.txt` & `.json`):**
   - Track pertama ($i = 0$): $T_0 = 0.0$ detik.
   - Track ke-$i$ ($i \ge 1$):
     $$T_i = T_{i-1} + D_{i-1} - C_{i-1}$$
   - Total durasi master audio:
     $$D_{\text{total}} = \sum_{i=0}^{K-1} D_i - \sum_{i=0}^{K-2} C_i$$
   - **Format `.txt`:** Otomatis memakai `MM:SS - Judul` (jika $D_{\text{total}} < 3600$) atau `HH:MM:SS - Judul` (jika $D_{\text{total}} \ge 3600$).
   - **Format `.json`:** Menyimpan `variation_name`, `sequence_hash`, `total_duration_sec`, `target_lufs`, `crossfade_sec`, dan array `tracks` berisi `{ index, title, file_name, start_sec, end_sec, duration_sec, crossfade_in_sec, crossfade_out_sec }`.

---

## 3. Algoritma Perencanaan Timeline Visual & Rasio Aspek
Setiap segmen visual dihitung secara deterministik sebelum render (`VisualPlan`):

### 3.1 Penyesuaian Rasio Aspek ke Dimensi Terkunci ($W \times H$)
- **`Fill / Crop`:**
  `scale=W:H:force_original_aspect_ratio=increase,crop=W:H`
- **`Fit + Black Bars`:**
  `scale=W:H:force_original_aspect_ratio=decrease,pad=W:H:(ow-iw)/2:(oh-ih)/2:color=black`
- **`Fit + Blurred Background`:**
  Cabang latar: `scale=W:H:force_original_aspect_ratio=increase,crop=W:H,gblur=sigma=25`; cabang depan: `scale=W:H:force_original_aspect_ratio=decrease`; overlay tepat di `(W-w)/2:(H-h)/2`.

### 3.2 Mode Video (`visual_mode == 'video'`)
Audio bawaan seluruh file video sumber selalu dihilangkan (`-an`).
- **`single_loop`:** Menggunakan 1 video pilihan.
- **`mix_all`:** Menyusun seluruh video valid di folder (urutan alfabetis atau acak deterministik per variasi).
- **`hybrid`:** Mengambil subset video pilihan user (dengan urutan/mode acak pilihan) membentuk satu rangkaian komposit, lalu memperlakukan rangkaian tersebut sebagai satu siklus.
- **Looping & Fallback:**
  - Hitung $D_{\text{vis}}$ = total durasi 1 siklus segmen visual.
  - **Looping ON:** Ulangi siklus hingga total durasi $\ge D_{\text{total}}$, lalu potong tepat di $D_{\text{total}}$.
  - **Looping OFF & $D_{\text{vis}} < D_{\text{total}}$:**
    - Endpoint `/api/v1/render/validate` mengembalikan error `VISUAL_SHORTER_THAN_AUDIO` beserta selisih detik.
    - Jika user menekan **Paksa Lanjutkan**, tambahkan segmen ekor berdurasi $D_{\text{total}} - D_{\text{vis}}$ berupa frame hitam (`black_screen`) atau duplikasi frame terakhir visual (`freeze_frame`).

### 3.3 Mode Gambar Statis (`visual_mode == 'image'`)
- **Durasi Gambar:**
  - `even_split`: Dengan $G$ gambar dan crossfade antar gambar $C_{\text{img}}$, durasi tiap gambar adalah:
    $$D_{\text{img}} = \frac{D_{\text{total}} + (G - 1) \cdot C_{\text{img}}}{G}$$
  - `fixed_seconds`: User mengisi $D_{\text{img}}$. Total 1 siklus adalah $G \cdot D_{\text{img}} - (G - 1) \cdot C_{\text{img}}$. Aturan **Looping ON/OFF + Fallback** berlaku sama seperti Mode Video.
- **Gerak Halus Ken Burns (Opsional, di luar 10 preset efek):**
  Untuk setiap slide berdurasi $D_{\text{img}}$ pada FPS $F$ ($N_f = D_{\text{img}} \cdot F$ frame), interpolasikan skala *zoom* ($1.00 \to 1.08$, bergantian *zoom-in* dan *zoom-out*) serta *pan* lembut memakai kurva *smoothstep* $s(t) = 3t^2 - 2t^3$ ($t \in [0, 1]$).
- **Crossfade Antar Gambar:** Blender linear berbobot alpha $\alpha(t) \in [0, 1]$ selama $C_{\text{img}}$ detik pada perbatasan antar slide.

---

## 4. Algoritma Analisis Sinyal Audio Offline (Audio-Reactive vs Timer)
1. Baca `master_audio.wav` menjadi sinyal mono 22.050 Hz (`float32`).
2. Tetapkan *hop size* selaras FPS target: $\text{hop} = \text{round}(22050 / \text{fps})$, window FFT = `2048` sampel dengan jendela Hann.
3. Pada setiap frame $t \in [0, N_{\text{frames}} - 1]$, hitung magnitudo `numpy.fft.rfft` dan ekstrak 6 fitur ternormalisasi $[0.0, 1.0]$:
   - `sub_bass` (20–60 Hz)
   - `bass` (60–250 Hz)
   - `mid` (250–2000 Hz)
   - `high` (2000–10000 Hz)
   - `rms` (energi menyeluruh)
   - `onset_pulse` (*spectral flux* positif $\max(0, E_t - E_{t-1})$ dengan *adaptive moving average threshold* window 0.5 detik).
4. **Attack/Release Envelope Smoothing:**
   $$y_t = \begin{cases} \alpha_{\text{attack}} x_t + (1 - \alpha_{\text{attack}}) y_{t-1} & \text{jika } x_t \ge y_{t-1} \\ \alpha_{\text{release}} x_t + (1 - \alpha_{\text{release}}) y_{t-1} & \text{jika } x_t < y_{t-1} \end{cases}$$
5. **Mode Timer Statis:** Jika efek disetel ke `timer`, sinyal pemicu $s(t)$ dihasilkan oleh osilator deterministik LFO (parameter: frekuensi Hz / BPM virtual, bentuk gelombang `sine` / `triangle` / `square` / `sawtooth`, dan *phase offset*).

---

## 5. 10 Preset Efek Bawaan, Composite Stacking & Plugin

Seluruh 10 preset bawaan mendukung pemicu `audio_reactive` maupun `timer` dan wajib ter-vektorisasi dengan NumPy/OpenCV:

| No | ID Preset | Nama Efek | Deskripsi Visual & Parameter Utama |
| :--- | :--- | :--- | :--- |
| 1 | `dj_bass_bounce` | **DJ Bass Bounce (Naik-Turun)** | Zoom-in/out dinamis + dorongan vertikal mengikuti `bass` / LFO (`intensity`, `max_zoom`, `smoothing`). |
| 2 | `strobe_flash` | **Kelap-Kelip / Strobe Flash** | Kilatan kecerahan/warna ritmis pada puncak `onset_pulse` atau interval timer (`flash_color`, `threshold`, `decay_speed`, `max_opacity`). |
| 3 | `spectrum_bars` | **Equalizer Spectrum Bars** | Bar vertikal 16–64 band ala DJ di bawah/atas/tengah layar (`bar_count`, `color_start`, `color_end`, `position`, `mirror`, `bar_height`). |
| 4 | `radial_visualizer` | **Circular Audio Ring** | Cincin spektrum melingkar di pusat/koordinat pilihan (`radius`, `line_thickness`, `color`, `rotation_speed`, `sensitivity`). |
| 5 | `beat_shake` | **Camera Beat Shake** | Getaran kamera mikro horizontal/vertikal saat beat kuat (`amplitude_px`, `axis`, `threshold`, `edge_zoom_comp`). |
| 6 | `chromatic_glitch` | **Chromatic Aberration Pulse** | Pemisahan kanal RGB dinamis saat puncak beat/timer (`max_shift_px`, `direction`, `threshold`). |
| 7 | `neon_vignette` | **Neon Pulse Vignette** | Bingkai cahaya neon/vignette berpendar di tepi layar (`glow_color`, `spread`, `min_alpha`, `max_alpha`). |
| 8 | `floating_particles` | **Audio Bokeh / Particles** | Partikel cahaya melayang yang kecepatan & ukurannya berdenyut mengikuti energi musik (`particle_count`, `speed`, `size_range`, `color`, `seed`). |
| 9 | `color_shift_wave` | **Hue & Saturation Pulse** | Pergeseran *hue*, saturasi, atau kontras halus mengikuti `mid`/`high` atau timer (`hue_range`, `sat_boost`, `cycle_speed`). |
| 10 | `retro_scanline_pulse` | **Retro CRT & Scanline Glow** | Garis scanline + *bloom* lembut yang berdenyut ritmis (`line_spacing`, `scanline_opacity`, `bloom_strength`). |

### Algoritma Composite Stacking
Untuk daftar layer aktif $[L_1, L_2, \dots, L_m]$ pada frame dasar $F_0$:
1. Iterasi $k = 1 \dots m$.
2. Jalankan `layer_frame = effect_k.apply(current_frame, frame_ctx, resolved_params)`.
3. Padukan `current_frame` dan `layer_frame` menggunakan `blend_mode` (`normal`, `screen`, `add`, `multiply`, `overlay`) dengan bobot `opacity` $\in [0.0, 1.0]$.
4. Untuk **Aset Overlay Kustom** (`.mp4`/`.mov`/`.webm`/`.png`), stream overlay di-loop otomatis mengikuti durasi video utama, disesuaikan ke dimensi output, lalu dipadukan via alpha channel (RGBA) atau `blend_mode`.

---

## 6. Algoritma Parallel Render Scheduler & GPU Auto-Fallback
1. **Hardware Probe Real-Test (`hardware.py`):**
   Lakukan uji render mini 1 frame ke `null` muxer untuk mendeteksi encoder yang benar-benar bekerja di driver aktif:
   - Windows: `h264_nvenc` -> `h264_qsv` -> `h264_amf` -> `libx264`.
   - Linux: `h264_nvenc` -> `h264_vaapi` -> `h264_qsv` -> `libx264`.
2. **Parallel Worker Pool & Resource Guard:**
   - Jumlah proses paralel dikunci oleh `max_parallel_renders` (rekomendasi aman $1 \le W \le \max(1, \text{CPU\_CORES} // 2)$).
   - Setiap proses FFmpeg menggunakan `-threads {threads_per_worker}` dan prioritas proses rendah (`BELOW_NORMAL_PRIORITY_CLASS` di Windows, `nice +10` di Linux).
3. **Runtime Auto-Fallback ke CPU:**
   Jika GPU encoding aktif lalu gagal saat inisialisasi atau di tengah eksekusi (mis. *out of VRAM*, limit sesi NVENC paralel konsumen, atau driver error), worker mencatat peringatan pada log job, otomatis mengganti encoder job tersebut ke `libx264` (CPU), dan melanjutkan render hingga selesai tanpa menggagalkan variasi.
