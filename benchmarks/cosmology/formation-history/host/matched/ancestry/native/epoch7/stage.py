"""Stage one uncompressed REANA reduction. No analysis is run on the client."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import tarfile

HERE = Path(__file__).resolve().parent
NATIVE = HERE.parent
ANCESTRY = NATIVE.parent
ROOT = HERE.parents[7]


def encoded(item):
    return (json.dumps(item, sort_keys=True, indent=2)+"\n").encode()


def inputs(key, phase):
    paths = [HERE/"match.py", NATIVE/"pair.py", ANCESTRY/"measure.py",
             ANCESTRY/"lineage.py", ROOT/"scripts/cosmic_groups.py"]
    if key.startswith("response-"):
        side = key.split("-")[1]
        paths.extend([HERE/"work/response.py", HERE/"profiles.py", HERE/"evidence/profiles.json"])
        paths.extend(HERE/"work/evidence"/name for name in
                     ("build-work.json", f"budget-{side}.json", f"suppressed-{side}.json"))
        paths.extend(HERE/"evidence"/f"radial-{code}-{side}.json" for code in ("native", "ref"))
    if key == "profiles":
        paths.extend([HERE/"profiles.py", HERE/"evidence/gas-summary.json"])
        for side in (32, 64):
            paths.extend(HERE/"evidence"/f"radial-{code}-{side}.json" for code in ("native", "ref"))
    if key == "sensitivity":
        paths.extend([HERE/"sensitivity.py", HERE/"evidence/gas-summary.json"])
        for side in (32, 64):
            paths.extend(HERE/"evidence"/f"ap-{code}-{side}.json" for code in ("native", "ref"))
    if key in ("gas-test", "radial-check"):
        box = ROOT/"benchmarks/cosmology/gas-box"
        script = "gas.py" if key == "gas-test" else "radial.py"
        paths.extend([HERE/script, box/"judge.py", box/"arepo/compare.py"])
    if key == "gas-summary":
        paths.extend([HERE/"fractions.py", HERE/"evidence/joint.json"])
        for side in (32, 64):
            for code in ("native", "ref"):
                paths.extend(HERE/"evidence"/f"{prefix}{code}-{side}.json" for prefix in ("gas-", ""))
    if key in ("joint", "follow"):
        paths.extend(ANCESTRY/"evidence"/f"initial.{ext}" for ext in ("json", "gz"))
    if key == "joint":
        paths.append(NATIVE/"evidence/target-7.json")
    if key == "follow":
        paths.extend([HERE/"seed.py", ANCESTRY/"evidence/joined.json"])
    for side in (32, 64):
        if key == "follow":
            for ext in ("json", "gz"):
                paths.append(ANCESTRY/"evidence"/f"004-{side}.{ext}")
                paths.append(HERE/"evidence"/f"seed-{side}.{ext}")
        if key in ("joint", "follow", f"same-{side}"):
            for code in ("native", "ref"):
                for ext in ("json", "gz"):
                    paths.append(HERE/"evidence"/f"{code}-{side}.{ext}")
                if key.startswith("same-"):
                    paths.append(phase/f"{code}-7-{side}.phase.gz")
    return {p.name: p.read_bytes() for p in paths}


def write(key, out, phase):
    files = inputs(key, phase)
    hashes = {k: sha256(v).hexdigest() for k, v in files.items()}
    packet = io.BytesIO()
    with tarfile.open(fileobj=packet, mode="w") as archive:
        for name, blob in sorted(files.items()):
            item = tarfile.TarInfo(name)
            item.size = len(blob)
            archive.addfile(item, io.BytesIO(blob))
    payload = packet.getvalue()
    image = re.search("^IMAGE = '([^']+)'", (ROOT/"reana/remote.py").read_text(), re.M)[1]
    special = {"radial-check": "radial.py test", "profiles": "profiles.py", "follow": "seed.py",
               "gas-test": "gas.py test", "gas-summary": "fractions.py", "sensitivity": "sensitivity.py"}
    command = special.get(key, "match.py "+key.replace("-", " "))
    if key.startswith("response-"):
        command = "response.py "+key.split("-")[1]
    digest = sha256(payload).hexdigest()
    cmd = (f"cat in-* > input.tar && echo '{digest}  input.tar' | sha256sum -c - && "
           "python3 -m tarfile -e input.tar . && OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 "
           "MKL_NUM_THREADS=1 RAYON_NUM_THREADS=1 timeout 900 python3 -Bu "+command)
    step = dict(name="measure", environment=image, compute_backend="kubernetes",
                kubernetes_cpu_request="1", kubernetes_cpu_limit="1",
                kubernetes_memory_limit="4Gi", commands=[cmd])
    size = 1_500_000
    parts = {f"in-{i//size:03d}": payload[i:i+size] for i in range(0, len(payload), size)}
    spec = dict(version="0.9.0", inputs=dict(files=list(parts)), outputs=dict(files=["result.json"]),
                workflow=dict(type="serial", specification=dict(steps=[step])))
    if key == "profiles":
        spec["outputs"]["files"].append("profiles.svg")
    receipts = HERE/"evidence/receipts.json"
    if key.startswith("response-"):
        receipts = HERE/"work/evidence/receipts.json"
    if receipts.exists():
        record = json.loads(receipts.read_bytes()).get(key)
        if record and (record["inputs"] != hashes or
                       record["spec_sha256"] != sha256(encoded(spec)).hexdigest()):
            raise ValueError("input or workflow differs from recorded run")
    out.mkdir(parents=True)
    for name, part in parts.items():
        (out/name).write_bytes(part)
    (out/"inputs.json").write_bytes(encoded(hashes))
    (out/"reana.yaml").write_bytes(encoded(spec))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key", choices=("test", "joint", "follow", "same-32", "same-64",
                                        "gas-test", "gas-summary", "sensitivity",
                                        "radial-check", "profiles", "response-32", "response-64"))
    parser.add_argument("out", type=Path)
    parser.add_argument("--phase", type=Path, default=Path("."))
    args = parser.parse_args()
    write(args.key, args.out, args.phase)
