"""Stage immutable inputs as raw chunks for independent REANA replay. No analysis here."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import shlex

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
COUPLED = HERE.parents[2]/"cooling-tables/coupled"
RECEIPTS = {"checks": "controls.json", "snapshots": "observers.json",
            "comparison": "comparison-receipt.json", "figure": "figure-receipt.json"}
CHUNK = 1_600_000


def sources(key, boxes):
    fields = [HERE/"evidence"/f"{when}-{n}.json" for when in ("end", "start") for n in (32, 64)]
    if key == "figure":
        files = [HERE/"plot.py", HERE/"evidence/comparison.json", *fields]
        return {p.name: p for p in files}
    files = [HERE/"records.py", HERE/"observe.py"]
    observer = key.startswith(("start-", "end-"))
    if not observer:
        files.append(HERE/"compare.py")
    files.append(ROOT/"scripts/cosmic_groups.py")
    if observer:
        if boxes is None:
            raise ValueError("supply --boxes for full observer replay")
        sample = "lower" if key.endswith("-32") else "higher"
        files += [COUPLED/sample/"cases.json", COUPLED/"parents/nearest.json",
                  HERE.parent/"dense/evidence/z4.json"]
    elif key == "joined":
        files += fields
    else:
        files.append(HERE/"test_observer.py")
    rows = {path.name: path for path in files}
    if observer:
        rows["box.bin"] = boxes/f"{key}.bin"
    return rows


def stage(job, files, dest, outputs=None):
    driver = (ROOT/"reana/remote.py").read_text()
    image = re.search("^IMAGE = '([^']+)'", driver, re.MULTILINE).group(1)
    if not image.endswith("@sha256:"+job["image_sha256"]) or set(files) != set(job["inputs"]):
        raise ValueError("changed image or input list")
    dest.mkdir(parents=True, exist_ok=False)
    parts = []
    cmd = "set -eu\n"
    for name, path in files.items():
        digest = sha256()
        with path.open("rb") as stream:
            i = 0
            while chunk := stream.read(CHUNK):
                digest.update(chunk)
                part = f"{name}.part{i:03d}"
                (dest/part).write_bytes(chunk)
                parts.append(part)
                i += 1
        if digest.hexdigest() != job["inputs"][name]:
            raise ValueError(f"changed input {path}")
        cmd += f"cat {name}.part* > {name}\necho '{digest.hexdigest()}  {name}' | sha256sum -c -\n"
    threads = job.get("threads", 1)
    if type(threads) is not int or not 1 <= threads <= job["cpu"]:
        raise ValueError("invalid Rayon thread count")
    cmd += (f"export RAYON_NUM_THREADS={threads} OMP_NUM_THREADS=1 RUST_TEST_THREADS=1 "
            "OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1\n"
            "(date -u; uname -m; nproc; cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max "
            "2>/dev/null || true; sha256sum "+" ".join(files)+") > receipt\n"
            "rc=0\n"+shlex.join(job["args"])+" > progress 2>&1 || rc=$?\n"
            'date -u >> receipt\necho "status $rc" >>receipt\nsha256sum progress >>receipt\n'
            'tail -3 progress\nexit "$rc"\n')
    if sha256(cmd.encode()).hexdigest() != job["command_sha256"]:
        raise ValueError("changed command")
    (dest/"execute.sh").write_bytes(cmd.encode())
    step = dict(name="control", environment=image, compute_backend="kubernetes",
                kubernetes_memory_limit=job["memory"], kubernetes_cpu_request=str(job["cpu"]),
                kubernetes_cpu_limit=str(job["cpu"]), commands=["bash execute.sh"])
    extra = (["hosts.png"] if "plot.py" in files else []) if outputs is None else outputs
    spec = dict(version="0.9.0", inputs=dict(files=parts+["execute.sh"]),
                workflow=dict(type="serial", specification=dict(steps=[step])),
                outputs=dict(files=["progress", "receipt", *extra]))
    (dest/"reana.yaml").write_text(json.dumps(spec))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=RECEIPTS)
    cli.add_argument("dest", type=Path)
    cli.add_argument("--boxes", type=Path)
    args = cli.parse_args()
    prior = json.loads((HERE/"evidence"/RECEIPTS[args.phase]).read_bytes())
    for key, job in prior["jobs"].items():
        stage(job, sources(key, args.boxes), args.dest/key)
