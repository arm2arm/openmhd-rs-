"""Compare original Rust circuit times with the independent 69-site clipped-face certificates."""

import argparse
import gzip
import hashlib
import json
import struct
import tarfile
from collections import defaultdict
from fractions import Fraction as F
from itertools import permutations, product
from pathlib import Path


def need(ok, message):
    if not ok:
        raise ValueError(message)


def sha(body):
    return hashlib.sha256(body).hexdigest()


def exact(word):
    return F.from_float(struct.unpack(">d", bytes.fromhex(word))[0])


def expected_args(p):
    args = ["48", p["dt"], *p["width"]]
    for site in p["sites"][:5]:
        args.extend(
            [
                site["id"],
                *site["position"],
                *site["velocity"],
                *map(str, site["winding"]),
            ]
        )
    return args


def orientation(p):
    points = [tuple(map(exact, s["position"])) for s in p["sites"][:4]]
    need(all(s["winding"] == [0, 0, 0] for s in p["sites"][:5]), "original lifts")
    a, b, c = [tuple(x - y for x, y in zip(vec, points[0])) for vec in points[1:]]
    det = sum(
        a[i] * (b[(i + 1) % 3] * c[(i + 2) % 3] - b[(i + 2) % 3] * c[(i + 1) % 3])
        for i in range(3)
    )
    need(det != 0, "independent stationary base tetrahedron")
    return 1 if det > 0 else -1


def compare_case(raw, p, cert):
    lines = [r.split() for r in raw.decode("ascii").splitlines()]
    need(
        len(lines) == 3
        and len(lines[0]) == 7
        and lines[0][:3] == ["CLOCK", "2", "48"]
        and lines[0][-1] == "2",
        "degree, clock and two roots",
    )
    opposite = orientation(p)
    qa, qb, qc = map(F, cert["predicate_coefficients"])
    need(
        qa > 0 and qc > 0 and qa + qb + qc > 0,
        "independent outside-sphere endpoint signs",
    )
    need(
        list(map(int, lines[0][3:6])) == [opposite] * 3,
        "oriented endpoint and open-cell signs",
    )
    need(
        all(len(r) == 4 and r[0] == "ROOT" and r[3] == "1" for r in lines[1:]),
        "two simple roots",
    )
    den = 1 << 48
    brackets = tuple(tuple(map(int, r[1:3])) for r in lines[1:])
    previous = F(0)
    ref = [tuple(map(F, r)) for r in cert["root_s_bounds"]]
    need(
        len(ref) == 2 and all(len(r) == 2 for r in ref),
        "two original rational root enclosures",
    )
    contact_lower = ref[1][0] - ref[0][1]
    need(contact_lower > 0, "positive reference contact time")
    worst = F(0)
    for (l, h), (lo, hi) in zip(brackets, ref):
        a, b = F(l, den), F(h, den)
        need(
            0 <= h - l <= 1 and previous < a <= lo <= hi <= b < 1,
            "Rust coarse bracket contains entire independent interval",
        )
        if l == h:
            need(lo == hi == a, "exact dyadic point")
        worst = max(worst, (b - a) / contact_lower)
        previous = b
    need(worst < F(1, 10**8), "bracket width relative to the positive event")
    return brackets, worst, contact_lower


def verify(directory, originals):
    index = json.loads((directory / "index.json").read_bytes())
    old_bytes = (originals / "index.json").read_bytes()
    old = json.loads(old_bytes)
    packed = directory / "evidence.tar.gz"
    prior = originals / "evidence.tar.gz"
    need(
        sha(packed.read_bytes()) == index["sha256"]
        and sha(prior.read_bytes())
        == index["original_archive"]
        == old["archive_sha256"]
        and sha(old_bytes) == index["original_index"],
        "native and original packets",
    )
    controls = index["controls"]
    paths = index["paths"]
    parent = index["parent"]
    source = index["source"]
    need(
        index["schema"] == "m2c-kinetic-circuit-packet-v1"
        and len(controls) == 8
        and len(paths) == 108
        and set(paths) == set(old["cases"]) == set(index["input_links"])
        and set(controls) == set(index["test_ids"]),
        "complete inventories",
    )
    groups = defaultdict(list)
    records = []
    seen = {parent}
    old_ids = set()
    with tarfile.open(packed) as archive, tarfile.open(prior) as orig:
        files = set(index["members"])
        local = {
            "case.json",
            "reana.yaml",
            "inputs.json",
            "terminal.json",
            "service.json",
            "native.json",
            "stdout.gz",
            "stderr.txt",
        }
        build = {
            "snapshot.json",
            "runtime.json",
            "build.json",
            "terminal.json",
            "service.json",
            *(f"build-{i}.log" for i in range(4)),
        }
        keys = set(paths) | set(controls)
        expect = {"build/" + n for n in build} | {
            k + "/" + f for k in keys for f in local
        }
        need(
            set(archive.getnames()) == files == expect
            and len(files) == len(archive.getmembers())
            and all(m.isfile() for m in archive),
            "closed regular native archive",
        )

        def body(name):
            data = archive.extractfile(name).read()
            need(sha(data) == index["members"][name], name + " member")
            return data

        def doc(name):
            return json.loads(body(name))

        m = doc("build/build.json")
        snapshot = doc("build/snapshot.json")
        build_svc = doc("build/service.json")
        bt = doc("build/terminal.json")
        need(
            m["source"] == source == snapshot["source_revision"]
            and m["runtime"] == sha(body("build/runtime.json"))
            and bt["id"] == build_svc["uuid"] == parent
            and bt["version"] == 1
            and bt["status"] == "finished"
            and bt["workflow"] == build_svc["workflow"],
            "immutable build",
        )
        for i, c in enumerate(m["commands"]):
            need(
                c["returncode"] == 0
                and c["sha256"] == sha(body(f"build/build-{i}.log")),
                "build gates",
            )
        need(
            len(m["commands"]) == 4
            and set(m["programs"])
            == {"moving_mesh", "kinetic_circuit3", "kinetic-circuit3"},
            "build and discovery",
        )
        need(
            set(controls.values())
            == {sel for v in m["programs"].values() for sel in v["selectors"]},
            "all compiled native controls",
        )
        for k in sorted(keys):
            n = doc(k + "/native.json")
            svc = doc(k + "/service.json")
            term = doc(k + "/terminal.json")
            inputs = doc(k + "/inputs.json")
            case = doc(k + "/case.json")
            uid = term["id"]
            raw = gzip.decompress(body(k + "/stdout.gz"))
            z = body(k + "/stdout.gz")
            spec = body(k + "/reana.yaml")
            need(
                uid not in seen
                and uid == svc["uuid"] == inputs["uuid"]
                and term["version"] == 1
                and term["status"] == "finished"
                and term["workflow"] == svc["workflow"]
                and sha(spec) == svc["spec"]
                and sha(body(k + "/inputs.json")) == svc["inputs"],
                k + " terminal identity",
            )
            seen.add(uid)
            need(
                set(svc["outputs"]) == {"result.json", "stderr.txt", "stdout.part0000"}
                and svc["outputs"]["result.json"]["sha256"]
                == sha(body(k + "/native.json"))
                and svc["outputs"]["stdout.part0000"]
                == n["parts"]["stdout.part0000"]
                == {"bytes": len(z), "sha256": sha(z)}
                and sha(body(k + "/stderr.txt"))
                == n["stderr_sha256"]
                == svc["outputs"]["stderr.txt"]["sha256"],
                k + " original downloads",
            )
            prog = m["programs"][case["program"]]
            pins = inputs["files"]
            need(
                n["returncode"] == 0
                and n["timed_out"] is False
                and n["stdout_sha256"] == sha(raw)
                and n["native_stdout_bytes"] == len(raw)
                and n["case"] == case
                and case["key"] == k
                and case["source"] == case["protocol"] == source
                and case["build"] == parent
                and case["binary"] == prog["sha256"]
                and set(pins) == {"program.gz", "run.py", "reana.yaml", "case.json"}
                and pins["case.json"]["sha256"] == sha(body(k + "/case.json"))
                and pins["run.py"]["sha256"]
                == case["runner"]
                == snapshot["source_sha256"]["reana/m2c_spatial_case.py"]
                and pins["program.gz"]["sha256"] == prog["compressed_sha256"]
                and pins["reana.yaml"]["sha256"] == sha(spec),
                k + " source, binary and selector",
            )
            if k in controls:
                sel = controls[k]
                need(
                    uid == index["test_ids"][k]
                    and sel in prog["selectors"]
                    and case["args"]
                    == ["--exact", sel, "--nocapture", "--test-threads=1"]
                    and raw.count(b"running 1 test\n") == 1
                    and ("test " + sel + " ... ok\n").encode() in raw
                    and b"test result: ok. 1 passed; 0 failed; 0 ignored;" in raw,
                    k + " exact test",
                )
                continue

            def old_body(name, key=k):
                return orig.extractfile(key + "/" + name).read()

            a = old["cases"][k]["workflow"]
            ot = json.loads(old_body("terminal.json"))
            lit = old_body("literal.json")
            cer = old_body("certificate.json")
            p = json.loads(lit)
            cert = json.loads(cer)
            need(
                uid == paths[k]
                and case["program"] == "kinetic-circuit3"
                and case["args"] == expected_args(p),
                k + " independent inputs",
            )
            need(
                a == json.loads(old_body("result.json"))
                and a["uuid"] == ot["id"]
                and ot["status"] == "finished"
                and ot["version"] == 1
                and a["outputs"]["literal.json"]["sha256"]
                == cert["payload_sha256"]
                == sha(lit)
                and a["outputs"]["certificate.json"]["sha256"] == sha(cer)
                and index["input_links"][k]
                == {"literal_sha256": sha(lit), "original": ot["id"]}
                and len(p["sites"]) == 69
                and cert["pair"] == [site["id"] for site in p["sites"][3:5]]
                and cert["absent_outside"]
                and cert["competing_halfspaces_verified"] > 0,
                k + " independent 69-site reference",
            )
            old_ids.add(ot["id"])
            brackets, worst, width = compare_case(raw, p, cert)
            coord = (p["periodic"], p["epsilon_exponent"], p["centre_shift_1024"])
            groups[coord].append((tuple(p["permutation"]), brackets))
            records.append((worst, width))
    need(
        len(seen) == 117 and len(old_ids) == 108 and seen.isdisjoint(old_ids),
        "original workflow generations",
    )
    need(
        set(groups) == set(product([False, True], [9, 16, 28], [-1, 0, 1])),
        "mode, depth and shift",
    )
    for g in groups.values():
        need(
            {axis for axis, _ in g} == set(permutations(range(3)))
            and len({bounds for _, bounds in g}) == 1,
            "six matching spatial permutations",
        )
    return {
        "schema": "m2c-kinetic-circuit-results-v1",
        "source": source,
        "passed": True,
        "paths": len(records),
        "roots": 2 * len(records),
        "controls": len(controls),
        "parent_and_cases": len(seen),
        "permutation_groups": len(groups),
        "fractional_bits": 48,
        "max_bracket_width_over_contact": float(max(x for x, _ in records)),
        "contact_fraction_range": [
            float(min(x for _, x in records)),
            float(max(x for _, x in records)),
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native", type=Path)
    parser.add_argument("original", type=Path)
    parser.add_argument("summary", type=Path)
    args = parser.parse_args()
    args.summary.write_text(
        json.dumps(
            verify(args.native, args.original),
            indent=2,
            sort_keys=True,
            allow_nan=False,
        )
        + "\n"
    )
