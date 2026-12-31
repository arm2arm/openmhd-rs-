"""Verify the synthetic controls and reduce measured histories from the original archives."""
from base64 import b64decode
from hashlib import sha256
import json
import lzma
from math import pi
from pathlib import Path
import re
import sys
import tempfile

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import cosmic_formation as c

COLD = HERE.parent / "source-catalogue/evidence"
DENSE = HERE.parent / "wind-mpi/owners/evidence"
H = .678
L = 50.
BARYONS = 3*.0482*100**2*L**3/(8*pi*43.0187083681447)
CATALOGUES = {
    "cold1": COLD/"receipts.json", "cold3": COLD/"receipts.json",
    "direct8": DENSE/"small.json", "large4": DENSE/"large.json", "large8": DENSE/"large.json",
    "resume8": DENSE.parent/"repeat/evidence/runs.json",
}


def sha(raw):
    return sha256(raw).hexdigest()


def authenticate(job):
    raw = job["progress"].encode()
    receipt = job["receipt"].splitlines()
    c.require(sha(raw) == job["output_sha256"] and
              receipt[-2:] == ["status 0", sha(raw)+"  progress"], "workflow output")
    for path, digest in job["inputs"].items():
        c.require(digest+"  "+path in receipt, path+" hash")
    return job["progress"]


def controls():
    doc = json.loads((HERE/"controls.json").read_bytes())
    reader = SCRIPTS / "cosmic_formation.py"
    tests = SCRIPTS / "test_cosmic_formation.py"
    names = re.findall(r"def test_(\w+)\(", tests.read_text())
    c.require(set(doc["runs"]) == set(names) and len(names) == 8, "method inventory")
    for key, job in doc["runs"].items():
        text = authenticate(job)
        name = "om26-c3rates30"+doc["revision"][:8]+"-"+key.replace("_", "-")+".1"
        c.require(job["name"] == name and job["threads"] == job["cpu"] == 1 and
                  job["memory"] == "1Gi" and "Ran 1 test" in text and text.rstrip().endswith("OK")
                  and job["args"] == ["python3", "-B", tests.name, "Rates.test_"+key, "-v"]
                  and job["inputs"] == {p.name: sha(p.read_bytes()) for p in (reader, tests)}, key)
    return len(names)


def native(key, path):
    job = json.loads(path.read_bytes())[key]
    text = authenticate(job)
    blob = (path.parent/(key+".xz")).read_bytes()
    c.require(f"OUTPUT {sha(blob)} {len(blob)}" in text, "output archive")
    rows = json.loads(lzma.decompress(blob))
    names = c.birth_files(rows)+["sources.tsv"]
    if "holes.tsv" in rows:
        names.append("holes.tsv")
    raw = {name: b64decode(rows[name], validate=True) for name in names}
    with tempfile.TemporaryDirectory() as temp:
        for name, value in raw.items():
            (Path(temp)/name).write_bytes(value)
        data = c.read(Path(temp), H, L, BARYONS)
    if key.startswith("cold"):
        c.require(all(v == 0 for v in data["mean_rates"].values()), "quiescent rates")
    else:
        c.require(data["history"][0]["seed_msun"] > 0 and
                  data["history"][0]["rates"]["bh_accreted"] == 0 and
                  data["history"][1]["rates"]["bh_accreted"] > 0, "seed versus accretion")
    return dict(job=job["name"], archive_sha256=sha(blob), **data)


def comparison(left, right):
    peak = 0.
    for a, b in zip(left["history"], right["history"], strict=True):
        for k in ("a", "dt_years", "birth_count", "step", "stars"):
            c.require(a[k] == b[k], "endpoint "+k)
        for k in ("seed_msun", "gas_msun", "stellar_msun", "bh_msun"):
            c.equal(a[k], b[k], k)
        for k in c.RATES:
            x, y = a["rates"][k], b["rates"][k]
            c.equal(x, y, "rate "+k)
            if x or y:
                peak = max(peak, abs(x-y)/max(x, y))
    for k in c.RATES:
        c.equal(left["mean_rates"][k], right["mean_rates"][k], "weighted rate "+k)
    return peak


def report():
    n = controls()
    cases = {k: native(k, p) for k, p in CATALOGUES.items()}
    pairs = [("cold1", "cold3"), ("large4", "large8"), ("large8", "resume8")]
    changes = {a+"-"+b: comparison(cases[a], cases[b]) for a, b in pairs}
    return dict(controls=n, cases=cases, max_relative_step_rate_difference=changes)


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True, allow_nan=False))
