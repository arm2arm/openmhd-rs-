"""Package one reviewed reference workflow. No submission and no numerical evaluation."""

import argparse
import json
import re
import shutil
import sys
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify_files():
    files = []
    for line in (HERE/"SHA256SUMS").read_text().splitlines():
        checksum, name = line.split("  ", 1)
        require(digest(HERE/name) == checksum, "changed packet file " + name)
        files.append(name)
    return files + ["SHA256SUMS"]


def review(path, stage, packet_hash):
    require(path is not None, "missing independent " + stage + " review")
    decision = read(path)
    require(decision["stage"] == stage and decision["decision"] == "approved"
            and decision["packet_sha256"] == packet_hash and decision["reviewer"],
            "review does not approve this packet and stage")
    return digest(path)


def prepare(args):
    repo = HERE.parents[3]
    files = verify_files()
    spec = read(HERE/"v1/registration.json")
    plan = read(HERE/"v1/plan.json")
    for path, checksum in spec["sources"].items():
        require(digest(repo/path) == checksum, "changed source " + path)
    packet_hash = digest(HERE/"SHA256SUMS")
    image = re.search(r"^IMAGE = '([^']+)'", (repo/"scripts/reana_cases.py").read_text(), re.M)[1]
    require(image.endswith("@sha256:" + plan["environment_sha256"]), "image pin mismatch")
    provenance = dict(packet_sha256=packet_hash, environment_sha256=plan["environment_sha256"],
                      literal_review_sha256=review(args.review, "literal", packet_hash))
    if args.case != "preflight":
        preflight = read(args.preflight) if args.preflight else {}
        require(preflight.get("passed") is True and preflight == provenance | {"passed": True},
                "verified matching preflight required")
        provenance["preflight_sha256"] = digest(args.preflight)
    if args.case == "preflight":
        resources = plan["preflight"]["resources"]
        command = "python3 -B prepare.py --check-import"
        output = "preflight.json"
    elif args.case == "reducer-check":
        resources = plan["reducer-check"]["resources"]
        command = "python3 -B reducer_check.py > reducer-check.json"
        output = "reducer-check.json"
    else:
        jobs = [job for job in plan["jobs"] if job["case"] == args.case]
        require(len(jobs) == 1 and re.fullmatch("[a-z0-9-]+", args.case), "invalid case")
        job = jobs[0]
        receipt = read(args.reducer_check) if args.reducer_check else {}
        expected = provenance | {"passed": True, "checks": plan["reducer-check"]["checks"]}
        require(receipt.get("passed") is True and receipt == expected,
                "verified matching reducer check required")
        provenance["reducer_check_sha256"] = digest(args.reducer_check)
        if job["phase"] == "grid":
            provenance["kernel_review_sha256"] = review(args.kernel_review, "kernel", packet_hash)
        resources = job["resources"]
        command = "python3 -B oracle.py " + args.case + " > reference.json"
        output = "reference.json"

    dest = args.destination
    dest.mkdir(parents=True, exist_ok=False)
    for name in files:
        (dest/name).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(HERE/name, dest/name)
    (dest/"provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
    shell = f"""set -eu
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
date -u
uname -m
python3 -V
for f in /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max; do
    if test -r "$f"; then cat "$f"; fi
done
echo '{packet_hash}  SHA256SUMS' | sha256sum -c -
echo '{digest(dest/"provenance.json")}  provenance.json' | sha256sum -c -
sha256sum -c SHA256SUMS
{command}
sha256sum SHA256SUMS provenance.json execute.sh {output}
date -u
echo complete
"""
    (dest/"execute.sh").write_text(shell)
    step = dict(name="aux-reference", compute_backend="kubernetes", environment=image,
                kubernetes_cpu_request=str(resources["cpu_request"]),
                kubernetes_cpu_limit=str(resources["cpu_limit"]),
                kubernetes_memory_limit=resources["memory"],
                commands=[f"timeout {resources['seconds']} bash execute.sh > receipt 2>&1"])
    workflow = dict(version="0.9.0", inputs=dict(files=files+["execute.sh", "provenance.json"]),
                    workflow=dict(type="serial", specification=dict(steps=[step])),
                    outputs=dict(files=[output, "receipt", "provenance.json"]))
    (dest/"reana.yaml").write_text(json.dumps(workflow, indent=2) + "\n")


def preflight():
    """REANA only. Verify inventory and imports without evaluating any numeric case."""
    import compare
    import oracle
    import reducer_check

    verify_files()
    plan = read(HERE/"v1/plan.json")
    names = [j["case"] for j in plan["jobs"]]
    require(len(names) == len(set(names)), "duplicate jobs")
    for filename in ("cases.jsonl", "words.jsonl"):
        actual = [json.loads(r)["id"] for r in (HERE/"v1"/filename).read_bytes().splitlines()]
        expected = names if filename == "cases.jsonl" else [
            name for name in names if oracle.load(name)[1]["kind"] == "deposit"]
        require(actual == expected, filename + " inventory mismatch")
    for name in names:
        _, case = oracle.load(name)
        if "words_sha256" in case:
            require(oracle.row("words.jsonl", name)[1] == case["words_sha256"], "word hash")
    require(callable(compare.check) and callable(reducer_check.exercise), "missing reducer or check")
    receipt = read(HERE/"provenance.json")
    require(receipt["packet_sha256"] == digest(HERE/"SHA256SUMS"), "packet hash")
    (HERE/"preflight.json").write_text(json.dumps(receipt | {"passed": True}) + "\n")


if __name__ == "__main__":
    if sys.argv[1:] == ["--check-import"]:
        preflight()
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("case")
        parser.add_argument("destination", type=Path)
        parser.add_argument("--review", type=Path, required=True)
        parser.add_argument("--preflight", type=Path)
        parser.add_argument("--reducer-check", type=Path)
        parser.add_argument("--kernel-review", type=Path)
        prepare(parser.parse_args())
