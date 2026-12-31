# WE Bridge v17 — gateway dan dokumentasi

**Landasan:** v16 yang dilaporkan pengguna telah bekerja secara keseluruhan.

- Menambahkan `bridge.sh` sebagai satu perintah masuk yang memeriksa posisi instalasi Wallpaper Engine, `steamapps`, prefix Proton, serta GE-Proton11-20, termasuk instalasi Steam Flatpak/natif dan library disk lain melalui `libraryfolders.vdf`.
- Perintah: `start`, `doctor`, `report`, `cleanup`. Host menerima path melalui parameter yang berlaku hanya selama proses tersebut, tanpa menyimpan `we_bridge` di Fish, mengubah file konfigurasi shell, atau menyuntikkan override Wine permanen.
- Mempertahankan `launch.sh` sebagai perintah **Steam Launch Options** agar `%command%` dan konteks Proton asli tetap diteruskan. DLL overrides hanya dipakai dalam proses WE, seperti pada v16.
- Menulis ulang README dalam bahasa Indonesia dengan instruksi GE-Proton11-20 yang dipatok, pemasangan melalui ProtonUp-Qt atau manual, langkah update, ekspor, batas fitur, troubleshooting, serta command gateway.
- **Tidak mengubah** `host.py`, `launch.sh`, `settings_auto.py`, `settings_sync.py`, `decoder.py`, `gui/properties.js`, seluruh source/biner media, encoder, audio, panel, dan writer. Tidak ada penambahan argumen `--no-sandbox`.
- Menambahkan tes gateway untuk penggunaan dari direktori mana pun, path dengan spasi, prefix, env yang tidak bocor ke parent, penolakan path salah, pelaporan dan cleanup.

**Batas uji:** Gateway diuji menggunakan struktur Steam tiruan; WE asli dan Proton tidak berjalan di lingkungan pengujian. Penggunaan nyata tetap harus dilakukan dari Steam dengan GE-Proton11-20 yang dipilih di Properties → Compatibility.
