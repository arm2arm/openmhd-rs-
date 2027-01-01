set -eu
out="$1"
mkdir -p "$out"
python scripts/films/orszag_tang_vortex/movie.py 372 "$out/Orszag-Tang-poster.png"
python scripts/films/orszag_tang_vortex/movie.py 0 480 "$out/Orszag-Tang-4K.mp4"
ffmpeg -v error -y -i "$out/Orszag-Tang-4K.mp4" -vf scale=1920:1080:flags=lanczos -an -c:v libx264 -threads 8 -crf 18 -preset fast -pix_fmt yuv420p -movflags +faststart "$out/Orszag-Tang-preview.mp4"
for name in 4K preview; do
    file="$out/Orszag-Tang-$name.mp4"
    ffmpeg -v error -xerror -threads 6 -i "$file" -f null -
    ffprobe -v error -show_format -show_streams -of json "$file" > "results/film/$name.json"
done
python scripts/films/orszag_tang_vortex/verify.py "$out"
