"""Verify the baseline and compare every available warm endpoint at two softenings."""
from hashlib import sha256
import json
import lzma
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
MOTION = HERE.parent
GROWTH = MOTION.parent
sys.path.insert(0, str(MOTION))
sys.path.insert(0, str(MOTION/"flux"))
import motion as m
from motion import require
import transfer
import reduce as material

CONTROL = "planes-product-warm-guide-8-32"


def digest(raw):
    return sha256(raw).hexdigest()


def read(path):
    return json.loads(path.read_bytes(), object_pairs_hook=m.j.unique)


def identity(original, current):
    """Keep the original failed byte comparison and check both sets of sealed records."""
    rows = []
    for data in (original, current):
        require(m.history(data, "planes-product", "warm-guide", 8, 32)["passed"], "guide control")
        lines = data.splitlines(keepends=True)
        restarts = [line.split() for line in lines if line.startswith(b"RESTART ")]
        require([int(r[1]) for r in restarts] == list(range(16, 33))
                and all(len(r) == 4 and r[2] == r[3] for r in restarts), "same-build restart")
        physical = [line for line in lines if not line.startswith(b"RESTART ")]
        require(len(physical) == 2281, "physical record count")
        rows.append((physical, restarts))
    require(rows[0][0] == rows[1][0], "cross-build physical history")
    require(all(a[2] != b[2] for a, b in zip(rows[0][1], rows[1][1], strict=True)),
            "expected unique writer-bound digests")
    return dict(cross_build_output_equal=original == current, physical_rows=len(rows[0][0]),
                physical_sha256=digest(b"".join(rows[0][0])), writer_bound_pairs=len(rows[0][1]),
                earlier=digest(original), current=digest(current))


def controls():
    meta = read(HERE/"controls/provenance.json")
    physical = read(HERE/"rows/provenance.json")
    for key in ("solver", "revision", "unit_solver", "reader", "profile"):
        require(physical[key] == meta[key], key)
    require(meta["profile"] == "half" and meta["revision"].startswith("4db0a0c1b")
            and meta["reader"].startswith("1a76ce551"), "release revision")
    tests = HERE.parents[5]/"crates/cosmology/examples/expanding_guide/tests.rs"
    rust = re.findall(r"#\[test\]\s*fn (\w+)\(", tests.read_text())
    motion = [MOTION/"motion.py", MOTION/"test_motion.py", GROWTH/"growth.py",
              GROWTH.parent/"joint/joint.py", GROWTH/"test_growth.py"]
    kernel = [HERE/"transfer.py", HERE/"test_transfer.py", MOTION.parents[2]/"coupled-box/softening.py",
              GROWTH/"growth.py", GROWTH.parent/"joint/joint.py"]
    expected = {}
    for key in rust:
        expected[key] = ("unit", ["./solver", "--exact", "tests::"+key, "--nocapture"],
                         {"solver": meta["unit_solver"]})
    for phase, files, suite in (("py", motion, "Motion"), ("pyw", kernel, "Transfer")):
        inputs = {p.name: digest(p.read_bytes()) for p in files}
        for key in re.findall(r"def test_(\w+)\(", files[1].read_text()):
            expected[key] = (phase, ["python3", "-B", files[1].name, suite+".test_"+key, "-v"], inputs)
    old_solver = read(MOTION/"product/rows/provenance.json")["solver"]
    prior = lzma.decompress((MOTION/"product/rows"/(CONTROL+".xz")).read_bytes())
    active = lzma.decompress((HERE/"controls/baseline.xz").read_bytes())
    for key, phase in (("baseline", "base"), ("original", "original"), ("repeat", "repeat")):
        expected[key] = (phase, ["./solver", "--planes-product", "warm-guide", "8", "32"],
                         {"solver": old_solver if phase == "original" else meta["solver"]})
    require(len(rust) == 18 and len(expected) == 34 and expected.keys() == meta["runs"].keys(), "suite")
    for key, (phase, args, inputs) in expected.items():
        row = meta["runs"][key]
        name = "om26-cmps30"+meta["revision"][:8]+phase+"-"+key.replace("_", "-")+".1"
        require(row["name"] == name and row["args"] == args and row["inputs"] == inputs, key)
        require(row["threads"] == row["cpu"] == 1 and
                row["memory"] == ("1Gi" if phase.startswith("py") else "2Gi"), "resources")
        if phase in ("base", "repeat", "original"):
            raw = prior if phase == "original" else active
        else:
            text = row["output"]
            if phase == "unit":
                require("test "+args[2]+" ... ok" in text and "1 passed; 0 failed" in text, key)
            else:
                require("Ran 1 test" in text and text.rstrip().endswith("OK"), key)
            raw = text.encode()
        receipt = row["receipt"].splitlines()
        require(row["output_sha256"] == digest(raw) and
                receipt[-2:] == ["status 0", digest(raw)+"  progress"] and
                all(value+"  "+p in receipt for p, value in inputs.items()), key+" proof")
    return len(expected), identity(prior, active)


def measured(path):
    report = m.summary(m.review(path/"rows"))
    data = json.dumps(report, indent=2, sort_keys=True, allow_nan=False)+"\n"
    require(data.encode() == (path/"results.json").read_bytes(), "physical replay")
    return report


def sensitivities():
    count, replay = controls()
    original = measured(MOTION/"product")
    trial = measured(HERE)
    require(original["passed"], "original comparison")
    support = read(HERE/"rows/provenance.json")["through"]
    fields = {"zero": 0., "guide": m.GUIDE}
    targets = {field: {den: transfer.reference(guide, 1/int(den)) for den in ("16", "32")}
               for field, guide in fields.items()}
    difference = {}
    for key, (grid, name, n, steps) in m.inventory(support, "half").items():
        if not name.startswith("warm-"):
            continue
        a, b = original["cases"][key.replace("-e32-", "-")], trial["cases"][key]
        row = {}
        ref = targets[name.removeprefix("warm-")]
        for species in ("gas", "dm"):
            first, second = [record["growth"][species] for record in (a, b)]
            change = second["amplitude"]-first["amplitude"]
            predicted = ref["32"][species]-ref["16"][species]
            require(first["target"] == second["target"], "changed decision reference")
            row[species] = dict(initial_error=first["relative_error"], new_error=second["relative_error"],
                                improved=second["relative_error"] < first["relative_error"],
                                change=change, predicted=predicted, residual=change-predicted)
        difference[key] = row
    fine = [value["dm"]["improved"] for key, value in difference.items() if "-16-" in key]
    result = dict(controls_including_baseline=count, replay=replay,
                  targets=targets, physical_passed=trial["passed"],
                  improved_all_dark_16=len(fine) == 8 and all(fine), contrasts=difference)
    if support == "n16":
        material.preflight()
        cases = material.report("half")["cases"]
        result["material"] = {k: dict(valid=v["valid"], consistency=v["consistency"],
                                      rms=v["end"]["rms"], relative=v["end"]["relative_rms"])
                              for k, v in cases.items()}
    return result


if __name__ == "__main__":
    print(json.dumps(sensitivities(), sort_keys=True, indent=2, allow_nan=False))
