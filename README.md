# WE Bridge — panduan instalasi dan penggunaan (v18)

**Versi acuan yang sudah diuji pengguna:** Wallpaper Engine **2.9.74 x64**, Steam **Flatpak**, **GE-Proton11-20**, NixOS, Fish, dan **Scene DX11 (HDR Support)**.

WE Bridge menjalankan *Wallpaper Engine Windows* di Proton untuk preview scene/video, menyimpan perubahan **Wallpaper Settings** secara otomatis, dan memungkinkan ekspor **Send to Mobile Device → Export `.mpkg`**. Ketika host mengirim MP4 kepada WE, salinannya dapat disimpan di `~/Videos/WE-Exports`. Program ini **tidak** menginstal Wallpaper Engine atau konten Workshop dan bukan integrasi wallpaper desktop Linux.

> **Penting:** v17 adalah perubahan **installer/dokumentasi + Bash gateway** di atas kode v16 yang dilaporkan pengguna sudah bekerja secara keseluruhan. **Tidak ada perubahan pada encoder, writer, pembaca stream, DLL video, audio, panelhost, GUI properties, atau proses auto-save.** Pembaruan paket dilakukan ketika Wallpaper Engine sudah keluar dari tray dan host lama dihentikan.

## Ringkas: setelah terpasang

Dari folder **`wallpaper_engine`** (terminal Fish ataupun Bash):

```bash
bash ./we-bridge/bridge.sh doctor    # cek path game, steamapps, prefix, GE-Proton11-20
bash ./we-bridge/bridge.sh start     # jalankan host, lalu tekan Play di Steam
bash ./we-bridge/bridge.sh report    # laporan tanpa membuka game baru
```

Steam → Wallpaper Engine → **Properties → Launch Options** (diatur **sekali**):

```text
bash ./we-bridge/launch.sh %command%
```

**Tidak diperlukan** `set -U we_bridge`, `export we_bridge`, `WINEDLLOVERRIDES` di shell, `WINEPREFIX` permanen, maupun edit `config.fish`/`.bashrc`. Semua path dikirim sebagai argumen oleh gateway; override untuk game disetel di `launch.sh` **hanya dalam proses Steam/Proton yang sedang dijalankan**. Menutup proses itu tidak mengubah environment terminal utama.

## 1. Prasyarat

- Linux x86-64; Steam, akun Steam dan **Wallpaper Engine** (AppID `431960`) yang kamu miliki.
- Python 3.10+, Bash, FFmpeg yang memiliki encoder `libx264`, `ffprobe`, `unzip`, dan `mpv` atau `ffplay` untuk audio.
- **Rekomendasi reproduksibilitas: GE-Proton11-20**, bukan otomatis Proton Experimental atau sembarang GE terbaru. Rilis resmi: [GE-Proton11-20](https://github.com/GloriousEggroll/proton-ge-custom/releases/tag/GE-Proton11-20).

Contoh paket di NixOS (gabungkan ke daftar paket yang sudah ada; **jangan menduplikasi** `environment.systemPackages`):

```nix
environment.systemPackages = with pkgs; [
  python3 bash coreutils unzip ffmpeg-full mpv
];
```

Lalu `sudo nixos-rebuild switch` jika konfigurasi diubah. Pada distro lain, pasang `python3`, `bash`, `unzip`, `ffmpeg`, dan `mpv` dari pengelola paket. Cek encoder:

```bash
ffmpeg -hide_banner -encoders | grep -w libx264
```

### Steam Flatpak

Bila belum memiliki Steam Flatpak:

```bash
flatpak install flathub com.valvesoftware.Steam
flatpak run com.valvesoftware.Steam
```

Di NixOS, Flatpak dapat diaktifkan dengan `services.flatpak.enable = true;`. Bila instalasi sudah tersedia, **jangan instal Steam kedua**. Jika Steam library berada pada SSD/HDD lain, berikan izin Flatpak hanya untuk lokasi library tersebut, misalnya `flatpak override --user --filesystem="/mnt/SteamLibrary" com.valvesoftware.Steam` dan restart Steam. Sesuaikan lokasi sebenarnya, jangan menyalin path contoh.

## 2. Pasang **GE-Proton11-20** (versi yang sama dengan lingkungan kerja)

### Pilihan A — ProtonUp-Qt (disarankan)

1. Tutup Steam **sepenuhnya** (Steam → Exit, bukan hanya menutup jendelanya).
2. Instal ProtonUp-Qt dari [Flathub](https://flathub.org/apps/net.davidotek.pupgui2):

   ```bash
   flatpak install flathub net.davidotek.pupgui2
   flatpak run net.davidotek.pupgui2
   ```

3. Pada ProtonUp-Qt, di **Install for** pilih **Steam (Flatpak)**, bukan Steam native atau Lutris.
4. Pilih **Add version** → Compatibility tool **GE-Proton** → versi **GE-Proton11-20** → Install.
5. Buka lagi Steam, pilih **Library → Wallpaper Engine → Properties → Compatibility**.
6. Aktifkan **Force the use of a specific Steam Play compatibility tool** dan pilih **GE-Proton11-20** (sebagian installer menampilkan sufiks arsitektur atau `Flatpak`).
7. Jalankan Wallpaper Engine **64-bit** sekali untuk membuat prefix; tutup game sepenuhnya melalui tray.

ProtonUp-Qt secara resmi mendukung Steam Flatpak maupun native. Jangan mengandalkan label *Latest* apabila ingin membandingkan hasil dengan konfigurasi ini: **pilih 11-20 secara eksplisit**.

### Pilihan B — instal manual, rilis yang dipatok

Unduh berkas resmi **`GE-Proton11-20-x86_64.tar.gz`** dari [halaman rilis](https://github.com/GloriousEggroll/proton-ge-custom/releases/tag/GE-Proton11-20). Sebelum ekstraksi, cocokkan checksum berikut dengan berkas yang diunduh:

```bash
cd "$HOME/Downloads"
printf '%s  %s\n' '7a5212a5ef8329daebd726afa45db6281f8e9d7d7b1f9da17db3020f8c22bff1' 'GE-Proton11-20-x86_64.tar.gz' | sha256sum -c -
```

Checksum ini berasal dari [manifes Flathub Proton-GE](https://github.com/flathub/com.valvesoftware.Steam.CompatibilityTool.Proton-GE/blob/master/com.valvesoftware.Steam.CompatibilityTool.Proton.yml) untuk artefak yang sama. **Jangan ekstrak jika verifikasi gagal.** Kemudian ekstrak ke folder kompatibilitas Steam Flatpak:

```bash
mkdir -p "$HOME/.var/app/com.valvesoftware.Steam/data/Steam/compatibilitytools.d"
tar -xf "$HOME/Downloads/GE-Proton11-20-x86_64.tar.gz" \
  -C "$HOME/.var/app/com.valvesoftware.Steam/data/Steam/compatibilitytools.d"
```

Setelah itu **restart Steam** dan pilih versinya di Compatibility. Untuk **Steam native**, gunakan `~/.steam/steam/compatibilitytools.d` sebagai tujuan, bukan folder Flatpak. Petunjuk resmi: [GE-Proton installation wiki](https://github.com/GloriousEggroll/proton-ge-custom/wiki/Installation).

## 3. Pasang / perbarui WE Bridge

1. Pastikan WE keluar **penuh** melalui system tray hingga Steam menampilkan tombol **Play**. Di terminal host versi sebelumnya tekan **Ctrl+C** dan tunggu cleanup selesai. Jangan menimpa DLL saat game hidup.
2. Di Steam pilih Wallpaper Engine → **Manage → Browse local files**. Buka terminal dalam folder yang memuat `launcher.exe` dan `bin/wallpaperui.exe`.
3. Simpan ZIP rilis v18 ke Downloads, lalu dari folder game jalankan:

   ```bash
   unzip -o "$HOME/Downloads/we-bridge-v18.zip" -d .
   bash ./we-bridge/bridge.sh doctor
   ```

   Arsip berisi `we-bridge/`, sehingga file lama yang memang bagian paket akan ditimpa **di folder bridge yang sama**. Berkas pengaturan pengguna (`settings-state`, backup, log) tidak dihapus oleh skrip. Jika perlu rollback, salin folder lama ke lokasi backup **sebelum** menjalankan `unzip -o`.

4. Di **Steam → Wallpaper Engine → Properties → Launch Options** gunakan tepat:

   ```text
   bash ./we-bridge/launch.sh %command%
   ```

   Ini diperlukan **sekali** agar ketika kamu klik Play, Steam menyalurkan perintah Proton ke pembungkus WE. Jangan menambahkan `--no-sandbox`, `WINEDLLOVERRIDES=...`, `WINEDEBUG=...`, atau `%command%` lain secara manual.

5. Untuk mulai:

   ```bash
   bash ./we-bridge/bridge.sh start
   ```

   Terminal host tetap terbuka. Klik **Play** di Steam, buka Wallpaper Settings seperti biasa, lalu ekspor scene jika diperlukan. Setelah selesai **keluar dari WE melalui tray terlebih dahulu**, baru Ctrl+C pada terminal host.

### Tidak ada variable environment yang perlu disimpan

Gateway `bridge.sh` mendeteksi `steamapps` dari lokasi folder game dan, jika tersedia, prefix `compatdata/431960/pfx`. Ia juga bisa menemukan library yang dicatat dalam `libraryfolders.vdf`. Semua path diberikan ke host dengan `--steamapps` dan `--prefix`; ia **tidak** membuat variable universal Fish, mengubah PATH, atau menyunting konfigurasi Steam. `WINEDLLOVERRIDES` tetap diatur **per proses game** oleh `launch.sh` sesuai DLL yang benar-benar terpasang dari host. Ini adalah bagian dari mekanisme yang sebelumnya sudah berfungsi.

Perintah dapat dijalankan dari **direktori mana pun** selama menunjuk skrip dalam instalasi WE, misalnya untuk lokasi Flatpak default:

```bash
bash "$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common/wallpaper_engine/we-bridge/bridge.sh" start
```

Untuk library SSD/HDD khusus, panggil `bridge.sh` dari path instalasi tersebut. Script tetap mendeteksi `steamapps` dan prefix tanpa perlu `set we=...`.

Jika sebelumnya pernah menyetel variabel Fish universal `we_bridge`, **opsional** hapus satu kali dalam Fish: `set -eU we_bridge`. Hal itu tidak diperlukan untuk menggunakan gateway.

## 4. Preview, Wallpaper Settings, dan ekspor

1. Jalankan host dengan `bash ./we-bridge/bridge.sh start`, kemudian jalankan WE 64-bit dari Steam.
2. Pilih Wallpaper, ubah checkbox/slider/warna di GUI. Bridge menyimpan perubahan yang berhasil diidentifikasi secara otomatis; tidak perlu Share JSON atau clipboard. Jika build GUI tidak dikenali, lihat pesan dan `auto-status.json`.
3. Pilih **Send to Mobile Device → Export `.mpkg` → High Performance → Keep original aspect ratio → Original → 30 FPS**. Izinkan proses ekspor selesai; salinan MP4 (jika diaktifkan) terdapat di `~/Videos/WE-Exports`.
4. **Preview sekarang bisa di-resize**: arahkan mouse ke tepi/sudut jendela **WE Video Preview**, lalu drag untuk memperbesar atau memperkecil. Tombol maximize serta double-click pada title bar juga tersedia. Jendela wallpaper yang ditanam di dalam preview mengikuti **client area** ketika di-resize, termasuk setelah ganti wallpaper. Pada Hyprland, pintasan resize dari window manager juga bisa digunakan bila dekorasi tidak mudah dijangkau.
5. **Ukuran jendela tidak sama dengan resolusi pemutaran**. Decoder preview tetap dibatasi sekitar **960×540 @ 20 FPS**; memperbesar jendela hanya menskalakan tampilan. Kualitas ekspor tetap mengikuti dialog WE; **tidak** perlu memulai host dengan `--lite` atau mengubah `WINEDLLOVERRIDES` secara manual.

Catatan warna: slider global WE (Brightness/Contrast/Saturation/Hue) ditangani oleh filter FFmpeg yang merupakan **perkiraan**, bukan emulasi renderer WE piksel-per-piksel. `schemecolor` hanya berpengaruh bila scene menggunakan key itu; LUT khusus belum ditiru.

## 5. Perintah gateway dan pemecahan masalah

| Perintah | Kegunaan |
| --- | --- |
| `bash ./we-bridge/bridge.sh start` | Mendeteksi lokasi Steam/WE, jalankan host dengan env sementara; klik Play di Steam. |
| `bash ./we-bridge/bridge.sh doctor` | Cek lokasi `steamapps`, prefix, GE-Proton11-20, Python, FFmpeg. Tidak mengubah file. |
| `bash ./we-bridge/bridge.sh report` | Diagnostik sesi terakhir tanpa memulai proses WE. |
| `bash ./we-bridge/bridge.sh report --full` | Laporan detail (bisa berisi path/log sensitif). |
| `bash ./we-bridge/bridge.sh cleanup` | Lepas file sementara yang dikelola bridge; **hanya setelah WE dan host berhenti penuh**. |
| `bash ./we-bridge/bridge.sh start --output "$HOME/Videos/WE-Exports"` | Mengubah folder salinan MP4 untuk sesi tersebut. |
| `bash ./we-bridge/bridge.sh start --no-copy` | Ekspor `.mpkg` tanpa menyimpan salinan MP4. |

Jika instalasi berada pada lokasi yang tidak biasa, `bridge.sh` juga menerima `--game-dir PATH`, `--steamapps PATH`, serta `--prefix PATH`; keduanya diperiksa konsistensinya dengan folder game agar tidak diam-diam memakai instalasi lain. Lihat `bridge.sh --help`.

- **`GUI crash` tetapi wallpaper tetap berjalan**: cek `report`, lalu gunakan `bash ./we-bridge/launch.sh --debug %command%` sementara dalam Launch Options untuk satu sesi diagnostik; kembalikan opsi normal setelahnya. Log dan dump bisa berisi data pribadi.
- **Ekspor `.mpkg` gagal**: pastikan host aktif sebelum game dimulai, pilih preset High Performance, periksa writer status pada report. Jangan mencampurkan host dua versi; keluar penuh sebelum menjalankan host baru.
- **Pengaturan tidak tersimpan**: lihat `we-bridge/auto-status.json` (khususnya `gui_saved`, `accepted`, `unmatched`, dan `pending`). Lihat `CHANGELOG-v16.md` untuk batas adaptasi `schemecolor`.
- **Ada DLL konflik / rollback gagal**: jangan menghapus `bin/.we-video-v1.json`, `we-bridge/.ui-state.json`, backup GUI, atau menghapus prefix Proton secara manual. Gateway `cleanup` menjalankan mekanisme pemulihan asli dan menolak file asing.

### Jika preview masih tidak dapat di-resize

Pastikan paket **v18** dipasang setelah keluar penuh dari Wallpaper Engine dan menghentikan host versi sebelumnya. File `we-bridge/panelhost.exe` pada v18 harus tertimpa oleh versi baru. Setelah host dijalankan dan Steam Play ditekan, seret **tepi jendela WE Video Preview**, bukan tepi jendela pemilih wallpaper `wallpaperui.exe`. Pesan `Preview client width` dan `Preview renderer windows resized` (jika anak renderer berubah ukuran) dicatat pada `we-bridge/session.log` untuk diagnosis. Jendela desktop ketika tidak memakai `--preview` sengaja tidak diubah.

## 6. Bangun dari source dan pengujian

Win64 helper dan DLL yang sudah dibangun ikut di dalam ZIP. Untuk membangun sendiri diperlukan toolchain GCC/MinGW yang mendukung target PE64, GNU binutils, Node.js untuk tes GUI, dan FFmpeg. Dari `we-bridge/`:

```bash
bash rebuild.sh
bash test.sh
python3 tests/verify_ui.py
```

**Jalankan tes ketika WE/host tidak aktif.** Tidak semua tes memulai Wallpaper Engine asli; beberapa memakai mock dan FFmpeg untuk memeriksa hasil media.

## Ruang lingkup keamanan dan rujukan

`launch.sh` menolak argumen penonaktifan sandbox CEF. Kompatibilitas Userenv bukan sandbox Windows penuh. Jangan menjalankan proyek dengan `sudo`, dan hanya jalankan wallpaper serta konten yang kamu percaya. Bridge tidak meminta port jaringan, memodifikasi file startup shell, atau membaca clipboard secara otomatis.

- [GE-Proton11-20 official release](https://github.com/GloriousEggroll/proton-ge-custom/releases/tag/GE-Proton11-20) dan [installation wiki](https://github.com/GloriousEggroll/proton-ge-custom/wiki/Installation).
- [ProtonUp-Qt](https://github.com/DavidoTek/ProtonUp-Qt) untuk memasang GE-Proton pada Steam Flatpak/native.
- [Steam Flatpak](https://github.com/flathub/com.valvesoftware.Steam) dan [Wallpaper Engine command-line documentation](https://help.wallpaperengine.io/en/functionality/cli.html).
- [FFmpeg filters](https://ffmpeg.org/ffmpeg-filters.html), [Wine Media Foundation IDL](https://github.com/wine-mirror/wine/blob/master/include/mfreadwrite.idl), dan [Microsoft IMFByteStream](https://learn.microsoft.com/en-us/windows/win32/api/mfobjects/nf-mfobjects-imfbytestream-getcurrentposition).

Proyek komunitas tidak resmi; tidak berafiliasi dengan Wallpaper Engine, Valve, GE-Proton, atau Wine.
