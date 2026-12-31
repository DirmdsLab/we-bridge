set -eu
cd "$(dirname "$0")"
root=$PWD
mkdir -p build
gcc -mabi=ms -mno-red-zone -fno-asynchronous-unwind-tables -fno-ident -fno-stack-protector -fshort-wchar -ffreestanding -fpie -fno-jump-tables -Os -c ../../writer.c -o build/shim.o
gcc -Wall -O1 mock.c build/shim.o -o build/mock
tmp=$(mktemp -d)
base="$tmp/steamapps"
bin="$base/common/wallpaper_engine/bin"
prefix="$base/compatdata/431960/pfx/drive_c/windows/system32"
mkdir -p "$bin" "$prefix"
touch "$bin/wallpaperui.exe"
cp ../../mfreadwrite.dll "$prefix/"
python3 ../../host.py --steamapps "$base" --output "$tmp/MP4 hasil" &
pid=$!
trap 'kill -TERM $pid || :; wait $pid || :; rm -rf "$tmp"' EXIT
sleep .45
cd "$bin"
for size in '320 180 30' '3840 2160 30';do
 "$root/build/mock" $size || { cat we-export.log; exit 1; }
 ffprobe -v error -show_entries stream=width,height,nb_frames,r_frame_rate,codec_name -of csv test.mp4
 ffmpeg -loglevel error -i test.mp4 -f null -
 saved=$(find "$tmp/MP4 hasil" -name "*_${size%% *}x*.mp4" | head -1)
 cmp test.mp4 "$saved" || exit 2
 cp test.mp4 "$root/build/test${size%% *}.mp4"
 rm test.mp4
done
cat we-export.log
kill -TERM $pid; wait $pid
test ! -e mfmediaengine.dll && test ! -e ../mfmediaengine.dll && test ! -e mfreadwrite.dll && test ! -e we_mfbase.dll && echo 'CLEANUP OK'
trap - EXIT; rm -rf "$tmp"
