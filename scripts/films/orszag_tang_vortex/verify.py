from pathlib import Path
import sys,json,hashlib
from PIL import Image
out=Path(sys.argv[1])
root=Path("results/film")
files={}
for name,w,h in [("4K",3840,2160),("preview",1920,1080)]:
    path=out/f"Orszag-Tang-{name}.mp4"
    raw=path.read_bytes()
    info=json.loads((root/f"{name}.json").read_text())
    stream,=info["streams"]
    assert stream["codec_name"]=="h264" and stream["pix_fmt"]=="yuv420p"
    assert (stream["width"],stream["height"])==(w,h)
    assert int(stream["nb_frames"])==480 and stream["avg_frame_rate"]=="24/1"
    assert float(stream["duration"])==20 and stream["start_time"]=="0.000000"
    assert 0<raw.index(b"moov")<raw.index(b"mdat")
    if name=="preview":assert len(raw)<50_000_000
    files[path.name]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),
                          size=[w,h],frames=480,seconds=20,faststart=True)
path=out/"Orszag-Tang-poster.png"
with Image.open(path) as im:
    assert im.size==(3840,2160)
    im.verify()
files[path.name]=dict(bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest())
print(json.dumps(files,indent=2))
(root/"verified.json").write_text(json.dumps(files,indent=2)+"\n")
