"""Run one preregistered case with the sealed executable."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import resource
import subprocess
import time

SOURCE = "2dee1ae9741b8bd6cb49fe8cf1bc0f18948ce3b5"
CASES = [("grid", mode, n) for n in (4, 8, 16) for mode in ("mixed", "plus", "minus")]
CASES += [("grid", mode, 8) for mode in ("equal", "fixed", "fast", "replus", "reminus", "refast")]
CASES += [("transport", mode, 8) for mode in ("mixed", "plus", "minus")]
KEYS = [f"{law}-{mode}-{side}" for law, mode, side in CASES]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run():
    config = json.loads(Path("case.json").read_bytes())
    law, mode, side = (config[k] for k in ("law", "mode", "side"))
    if ((law, mode, side) not in CASES or config["source"] != SOURCE or
            config["runner"] != sha(Path(__file__).read_bytes())):
        raise ValueError("unregistered grid case, source or runner")
    if Path("volume.gz").exists():
        data = gzip.decompress(Path("volume.gz").read_bytes())
        if sha(data) != config["binary"]:
            raise ValueError("compressed executable")
        with Path("volume").open("xb") as f:
            f.write(data)
        Path("volume").chmod(0o700)
    if sha(Path("volume").read_bytes()) != config["binary"]:
        raise ValueError("executable")
    env = dict(os.environ, RAYON_NUM_THREADS="4", OPENBLAS_NUM_THREADS="1",
               MKL_NUM_THREADS="1", OMP_NUM_THREADS="1")
    cmd = ["./volume", mode, str(side), law, "4"]
    start = time.monotonic()
    p = subprocess.run(cmd, env=env, capture_output=True, timeout=1200)
    elapsed = time.monotonic()-start
    packed = gzip.compress(p.stdout, compresslevel=5, mtime=0)
    Path("trace.gz").write_bytes(packed)
    Path("stderr.txt").write_bytes(p.stderr or b"no stderr\n")
    receipt = dict(case=config, command=cmd, status=p.returncode, elapsed=elapsed,
                   max_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                   trace=sha(p.stdout), compressed=sha(packed), size=len(p.stdout))
    Path("receipt.json").write_text(json.dumps(receipt, indent=2, allow_nan=False)+"\n")
    counts = {b"GRID ":9 if law == "grid" else 0, b"FRAME ":9, b"MODEL ":9,
              b"FACTORS ":9, b"HASH ":4, b"KDK ":4}
    if p.returncode or p.stderr or any(p.stdout.count(k) != n for k, n in counts.items()):
        raise RuntimeError("grid evolution incomplete")


if __name__ == "__main__":
    run()
