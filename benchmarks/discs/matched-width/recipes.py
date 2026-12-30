"""Verify archived receipts. Optionally materialize the frozen REANA inputs, without submission."""

import argparse
import hashlib
import itertools
import json
import lzma
from pathlib import Path
import re
import shlex

HERE = Path(__file__).resolve().parent
SOURCES = [HERE, HERE/"guard", HERE.parent/"dust-flux"]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def command(recipe):
    """JSON keys were sorted on publication. Recover the exact original concatenation order."""
    for names in itertools.permutations(recipe["inputs"]):
        script = "set -eu\n"
        for name in names:
            if not re.fullmatch(r"[a-zA-Z0-9._-]+", name):
                raise ValueError(name)
            script += f"cat {name}.part* | xz -dc > {name}\n"
            script += f"echo '{recipe['inputs'][name]}  {name}' | sha256sum -c -\n"
        if "solver" in names:
            script += "chmod +x solver\n"
        script += (f"export RAYON_NUM_THREADS={recipe['threads']} OMP_NUM_THREADS=1 RUST_TEST_THREADS=1 "
                   "OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1\n"
                   "(date -u; uname -m; nproc; cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max "
                   f"2>/dev/null || true; sha256sum {' '.join(names)}) > receipt\n"
                   f"rc=0\n{shlex.join(recipe['args'])} > progress 2>&1 || rc=$?\n"
                   'date -u >> receipt\necho "status $rc" >>receipt\nsha256sum progress >>receipt\n'
                   'tail -3 progress\nexit "$rc"\n')
        if sha(script.encode()) == recipe["command_sha256"]:
            return script, names
    raise ValueError("unrecognized command")


def materialize(recipe, target, external, image):
    script, names = command(recipe)
    if target:
        target.mkdir(parents=True)
    inputs = []
    for name in names:
        wanted = recipe["inputs"][name]
        if name in ("solver", "saved"):
            if not target:
                continue
            path = external/wanted
            contents = path.read_bytes()
        elif name in ("parent", "rows"):
            matches = []
            for path in (HERE/"guard/logs").glob("*.txt"):
                if path.stem in ("conditional", "unconditional"):
                    continue
                contents = path.read_bytes()
                if name == "rows":
                    contents = json.loads(contents)["history"].encode()
                if sha(contents) == wanted:
                    matches.append(contents)
            if not matches:
                raise ValueError(f"{name}: missing parent")
            contents = matches[0]
        else:
            path, = [base/name for base in SOURCES if (base/name).is_file()]
            contents = path.read_bytes()
        if sha(contents) != wanted:
            raise ValueError(f"{path}: input hash")
        if target:
            packed = lzma.compress(contents, preset=2)
            for i, start in enumerate(range(0, len(packed), 3400000)):
                part = f"{name}.part{i:03d}"
                (target/part).write_bytes(packed[start:start+3400000])
                inputs.append(part)
    if target:
        (target/"execute.sh").write_text(script)
        step = dict(name="control", environment=image, compute_backend="kubernetes",
                    kubernetes_memory_limit=recipe["memory"], kubernetes_cpu_request=str(recipe["cpu"]),
                    kubernetes_cpu_limit=str(recipe["cpu"]), commands=["bash execute.sh"])
        spec = dict(version="0.9.0", inputs=dict(files=inputs+["execute.sh"]),
                    workflow=dict(type="serial", specification=dict(steps=[step])),
                    outputs=dict(files=["progress", "receipt"]))
        (target/"reana.yaml").write_text(json.dumps(spec))


def replay(destination, external):
    source = (HERE.parents[2]/"scripts/reana_cases.py").read_text()
    image = re.search("IMAGE = '([^']+)'", source).group(1)
    names = set()
    for folder in (HERE/"logs", HERE/"guard/logs"):
        for receipt in sorted(folder.glob("*.json")):
            for r in json.loads(receipt.read_bytes()):
                name = r["name"]
                if name in names or not image.endswith("@sha256:"+r["image_sha256"]):
                    raise ValueError(name)
                names.add(name)
                label = name.removeprefix(f"dct29r1-{receipt.stem}-").removesuffix(".1")
                if not receipt.stem.startswith(("run", "gr1")):
                    label = label.replace("-", "_")
                data = (folder/f"{label}.txt").read_bytes()
                if receipt.stem == "rust":
                    if sha(data) != r["archived_sha256"]:
                        raise ValueError(name)
                    data += b"\n"  # trailing blank line of the Rust harness
                if sha(data) != r["output_sha256"]:
                    raise ValueError(name)
                target = destination/receipt.stem/label if destination else None
                materialize(r, target, external, image)
    print(f"{len(names)} distinct workflow receipts verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", nargs=2, type=Path, metavar=("NEW_DIRECTORY", "HASHED_INPUTS"))
    args = parser.parse_args()
    replay(*(args.package or (None, None)))
