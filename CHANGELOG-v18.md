# WE Bridge v18 — Resizable Preview

## Fokus

Memperbaiki **WE Video Preview tidak bisa diubah ukurannya**. Lanjut langsung dari **v17 yang sudah dikonfirmasi bekerja**. Tidak mengubah settings GUI, decoding, reader, writer, audio, export pipeline, environment gateway, atau Steam launcher.

## Perubahan pada panel Win64

- `src/panel.c`: gaya preview dari fixed caption (`0x00ca0000`) ke `WS_OVERLAPPEDWINDOW` (`0x00cf0000`), yang mencakup `WS_THICKFRAME` dan `WS_MAXIMIZEBOX`, tetap dengan clip styles. Jendela dapat di-drag dari tepi/sudut atau dimaksimalkan.
- `WM_SIZE` membaca ukuran **client area** lewat `GetClientRect` dan menyesuaikan ukuran **child renderer wallpaper** menggunakan `SetWindowPos` tanpa mengubah z-order atau mengambil fokus.
- Filter ketat: hanya child **langsung** di bawah preview (`GetAncestor(...,GA_PARENT)`), milik proses eksternal, dengan class berawalan `WPE` kecuali `WPEUI`. Tidak menyentuh icon host, nested Chromium controls, GUI picker, atau WorkerW desktop mode.
- Timer sinkronisasi 750 ms yang sudah ada menangani child renderer yang baru dibuat setelah ganti wallpaper, hanya saat ukuran memang belum cocok. Ukuran 0 x 0 saat minimize diabaikan.
- `src/user32.txt`: menambahkan impor Win32 `GetClientRect` dan `GetAncestor`.
- `tests/mock.c`: menguji drag-resize via WM_SIZE, minimized state, re-attach, menjaga nested controls dan GUI tidak di-resize, serta perbedaan mode preview dan desktop.
- `panelhost.exe` dibangun ulang dari source. Berkas media asli tetap sama dengan v17.

## Penggunaan

Jalankan `bash ./we-bridge/bridge.sh start` dan klik Play di Steam. Arahkan pointer ke tepi atau sudut jendela **WE Video Preview**, lalu drag. Maximize juga tersedia. **Resolusi decoder preview 960x540 @ 20 FPS tidak berubah**; memperbesar jendela tidak mengubah kualitas/parameter `.mpkg` atau MP4 ekspor.

## Hasil QA di lingkungan build

- Build `src/build.sh`: OK (Win64 PE executable).
- Panel + launcher `tests/test.sh`: OK untuk 20 kombinasi, GUI process tracking, PID reuse, command/override; mock secara eksplisit menguji resizing, reattach, minimize, dan anti-resize terhadap nested GUI.
- Aktivasi COM `tests/activation.sh`: OK.
- Reader `reader/test.sh`: OK.
- Python unit tests: settings auto/sync, GUI installer, export settings, reporting mini-dump, launcher, color, GUI containment: OK secara terpisah.
- `tests/combined.py` sebagai pengguna non-root: OK, 900 frame @ 30 FPS H.264, salinan MP4 byte-identik, cleanup setelah host terputus.
- Writer standalone `tests/export/tests.sh`: belum lulus di lingkungan build ini (gagal pada BeginWriting stage 1), sementara writer dan host encode tidak berubah dari v17 dan tes combined 900 frame lolos. Tes runtime asli tetap diperlukan.
- **Belum diuji secara visual pada Wine/Proton + Hyprland milik pengguna**. Hasil mock membuktikan gaya jendela serta propagasi ukuran, bukan pengalaman pengguna pada window manager tersebut.

## Update

Keluar dari WE lewat tray dan tutup host dahulu. Dari folder game:

```bash
unzip -o "$HOME/Downloads/we-bridge-v18.zip" -d .
bash ./we-bridge/bridge.sh start
```

Steam Launch Options tidak berubah:

```text
bash ./we-bridge/launch.sh %command%
```
