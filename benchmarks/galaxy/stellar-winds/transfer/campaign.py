"""Submit separate REANA cases. Use a fresh prefix, a configured client and private scratch."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import lzma
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[3]
IMAGE = re.search("IMAGE = '([^']+)'", (PROJECT/"scripts/reana_cases.py").read_text())[1]
FIXTURES = ("clear", "absorb", "scatter", "thermal")
CASES = ("kinetic", "thermal")
LEVELS = {"pilot": (300000, 38191), "main": (2400000, 93241)}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def call(args, folder, *command):
    cli = [sys.executable, "-B", str(args.helper.resolve())] if args.helper else ["reana-client"]
    proc = subprocess.run(cli + list(command), cwd=folder, capture_output=True, text=True)
    (folder/(command[0]+".log")).write_text(proc.stdout+proc.stderr)
    if proc.returncode:
        raise RuntimeError(f"{folder.name} failed, see {command[0]}.log")
    return proc.stdout


def submit(args, label):
    folder = args.root / args.prefix / label
    folder.mkdir(parents=True, exist_ok=False)
    name = f"{args.prefix}-{label}"
    files = ["transport.c", "checks.c"] if label in FIXTURES else ["transport.c"]
    for fn in files:
        (folder/fn).write_bytes((HERE/fn).read_bytes())
    outputs = ["receipt", "progress"]
    commands = [
        "set -eu", "exec >progress 2>&1",
        "export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1",
        "(date -u; uname -m; cc --version | head -1; cat /sys/fs/cgroup/cpu.max "
        "/sys/fs/cgroup/memory.max 2>/dev/null || true) > receipt",
        "CFLAGS='-std=c11 -O3 -Wall -Wextra -Werror'",
        "cc $CFLAGS transport.c -lm -o transport",
        "sha256sum transport.c transport >> receipt",
    ]
    if label in FIXTURES:
        commands += ["cc $CFLAGS checks.c -lm -o checks",
                     "sha256sum checks.c checks >> receipt", f"./checks {label}"]
    else:
        case, level = label.split("-")
        count, seed = LEVELS[level]
        scene = args.root / case / "scene.bin"
        packed = lzma.compress(scene.read_bytes(), preset=1)
        for i in range(0, len(packed), 3500000):
            files.append(f"chunk{len(files):03d}")
            (folder/files[-1]).write_bytes(packed[i:i+3500000])
        commands += ["cat chunk* | xz -dc > scene.bin",
                     f"echo '{digest(scene)}  scene.bin' | sha256sum -c -",
                     "sha256sum scene.bin >> receipt",
                     f"./transport scene.bin result.bin {count} {seed}",
                     "sha256sum result.bin >> receipt"]
        outputs.append("result.bin")
    commands += ["date -u >> receipt", "echo success >> receipt"]
    (folder/"execute.sh").write_text("\n".join(commands)+"\n")
    step = dict(name="dust-transfer", environment=IMAGE, compute_backend="kubernetes",
                kubernetes_memory_limit="2Gi", kubernetes_cpu_request="1",
                kubernetes_cpu_limit="1", commands=["bash execute.sh"])
    spec = dict(version="0.9.0", inputs=dict(files=files+["execute.sh"]),
                workflow=dict(type="serial", specification=dict(steps=[step])),
                outputs=dict(files=outputs))
    (folder/"reana.yaml").write_text(json.dumps(spec))
    (folder/"intent").write_text(name+"\n")
    call(args, folder, "run", "-w", name, "-o", "CACHE=off")
    print(name, "submitted", flush=True)


def fetch(args, label):
    folder = args.root / args.prefix / label
    name = (folder/"intent").read_text().strip()+".1"
    status = json.loads(call(args, folder, "status", "-w", name, "--json"))[0]["status"]
    print(name, status, flush=True)
    out = folder/"out"
    if status in ("finished", "failed", "stopped") and not (out/"verified.json").exists():
        out.mkdir(exist_ok=True)
        files = ["progress","receipt"]
        if label not in FIXTURES and status == "finished":
            files.append("result.bin")
        call(args, folder, "download", "-w", name, "-o", str(out.resolve()), *files)
        if status != "finished":
            return
        lines = (out/"receipt").read_text().splitlines()
        hashes = {line[66:]: line[:64] for line in lines if re.match(r"[0-9a-f]{64}  ",line)}
        if not lines or lines[-1] != "success":
            raise ValueError(f"{name} incomplete receipt")
        for fn, checksum in hashes.items():
            if fn in ("transport", "checks"):
                continue
            path = folder / fn
            if fn == "result.bin":
                path = out / fn
            if fn == "scene.bin":
                path = args.root / label.split("-")[0] / fn
            if digest(path) != checksum:
                raise ValueError(f"{name} {fn} mismatch")
        if "transport.c" not in hashes or (label not in FIXTURES and "result.bin" not in hashes):
            raise ValueError("missing source or result hash")
        report = dict(workflow=name, image=IMAGE.split("@")[-1], sha256=hashes,
                      receipt=lines, progress=(out/"progress").read_text().splitlines(),
                      execute_sha256=digest(folder/"execute.sh"))
        (out/"verified.json").write_text(json.dumps(report,indent=2)+"\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("checks", "run", "fetch"))
    parser.add_argument("root",type=Path)
    parser.add_argument("prefix")
    parser.add_argument("--helper", type=Path, help="optional private Python client wrapper")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,32}",args.prefix):
        parser.error("use a unique lowercase REANA prefix")
    group = args.root/args.prefix
    if args.action == "fetch":
        labels = [p.parent.name for p in group.glob("*/intent")]
        if not labels:
            parser.error("no submitted workflows")
    elif args.action == "checks":
        labels = FIXTURES
    else:
        for label in FIXTURES:
            receipt = json.loads((group/label/"out/verified.json").read_text())
            for fn in ("transport.c","checks.c"):
                if receipt["sha256"][fn] != digest(HERE/fn):
                    raise ValueError("repeat the checks with the current source")
        labels = [f"{c}-{level}" for c in CASES for level in LEVELS]
    action = fetch if args.action == "fetch" else submit
    with ThreadPoolExecutor(len(labels)) as pool:
        list(pool.map(lambda label: action(args,label), labels))


if __name__ == "__main__":
    main()
