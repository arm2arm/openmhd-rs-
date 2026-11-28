"""Replay the original area and 54 periodic mass-exchange packets and summarize their intervals."""

import argparse
import json
import tarfile
from collections import Counter
from contextlib import ExitStack
from fractions import Fraction
from pathlib import Path

from review_area import check, digest, verification

COMPONENTS = {"I_cent", "I_surface", "Jcent", "Jface", "Jsurf"}
BASE_FILES = {
    "job.json",
    "inputs.json",
    "reana.yaml",
    "terminal.json",
    "service.json",
    "witness.json",
    "job.log",
}


def check_integrals(data):
    table = {
        name: tuple(map(Fraction, pair))
        for name, pair in data["physical_mass_exchange"].items()
    }
    levels = data["levels"]
    counts = [r["bins"] for r in levels]
    check(
        set(table) == set(data["root_neighborhood_bounds"]) == COMPONENTS
        and len(levels) >= 2
        and counts == [32, 128, 512, 2048][: len(levels)],
        "registered mass levels and components",
    )
    roots = {k: Fraction(v) for k, v in data["root_neighborhood_bounds"].items()}
    check(all(v >= 0 for v in roots.values()), "nonnegative root contribution")
    for k, (lo, hi) in table.items():
        brackets = [tuple(map(Fraction, r["integrals"][k])) for r in levels]
        check(
            all(a <= b for a, b in brackets)
            and (lo, hi) == (max(a for a, _ in brackets), min(b for _, b in brackets))
            and lo <= hi,
            "intersection of the independently reported quadrature levels",
        )
        if k in ("Jcent", "Jsurf"):
            check(
                lo > 0 and hi - lo <= lo / 1000 and roots[k] <= lo / 10000,
                "mass/root uncertainty " + k,
            )
    for name, signed in [("Jcent", "I_cent"), ("Jface", "I_surface")]:
        lo, hi = table[signed]
        floor = 0 if lo <= 0 <= hi else min(abs(lo), abs(hi))
        check(
            table[name][0] >= 0 and table[name][1] >= floor,
            "absolute and net mass compatibility",
        )
    check(
        table["Jsurf"][1] >= table["Jface"][0],
        "surface absolute exposure bounds face net exposure",
    )
    return table, roots, counts[-1]


def body(archive, key, filename):
    return archive.extractfile(key + "/" + filename).read()


def verify(mass_dir, area_dir, original_dir):
    parent = verification(area_dir, original_dir)
    raw_family = (area_dir / "family.json").read_bytes()
    parent_receipt = json.loads((area_dir / "reduction.json").read_bytes())
    area_index = json.loads((area_dir / "index.json").read_bytes())
    origin = json.loads((original_dir / "index.json").read_bytes())
    index = json.loads((mass_dir / "index.json").read_bytes())
    published = (mass_dir / "evidence.tar.gz").read_bytes()
    core = {key for key, r in area_index["cases"].items() if r["case"]["periodic"]}
    check(
        parent == json.loads(raw_family)
        and parent["passed"]
        and digest(raw_family)
        == index["area_family_sha256"]
        == parent_receipt["receipt"]["outputs"]["family.json"]["sha256"]
        and index["area_family_uuid"]
        == parent_receipt["terminal"]["id"]
        == parent_receipt["receipt"]["uuid"]
        and parent_receipt["terminal"]["status"] == "finished",
        "original REANA area reduction",
    )
    check(
        index["area_source"] == area_index["source"]
        and index["presence_source"] == origin["source"]
        and index["area_sha256"] == area_index["sha256"]
        and index["presence_sha256"] == origin["archive_sha256"]
        and set(index["cases"]) == core
        and len(core) == 54,
        "complete original periodic input family",
    )
    check(
        index["bytes"] == len(published)
        and digest(published) == index["archive_sha256"],
        "mass archive",
    )
    sources = index["files"]
    check(
        set(sources)
        == {
            "s20_reference.py",
            "s20_area.py",
            "s20_mass.py",
            "mass_job.py",
            "test_s20_mass.py",
        },
        "five frozen job source files",
    )
    base = Path(__file__).resolve().parent
    check(
        all(digest((base / name).read_bytes()) == h for name, h in sources.items()),
        "retained job source bytes",
    )
    tests = sorted(index["tests"])
    check(len(tests) == 7, "direct controls")
    controls = {f"test{i}": selector for i, selector in enumerate(tests)}
    roles = {
        "import": "import",
        **dict.fromkeys(controls, "test"),
        **dict.fromkeys(core, "mass"),
    }
    seen = set()
    widths = []
    roots = []
    signed = Counter()
    bins = Counter()
    extremes = []
    phases = {}
    with ExitStack() as opened:
        mass = opened.enter_context(tarfile.open(mass_dir / "evidence.tar.gz"))
        areas = opened.enter_context(tarfile.open(area_dir / "evidence.tar.gz"))
        originals = opened.enter_context(tarfile.open(original_dir / "evidence.tar.gz"))
        expected = {f"{k}/{name}" for k in roles for name in BASE_FILES} | {
            k + "/mass.json" for k in core
        }
        check(
            set(mass.getnames()) == expected
            and len(mass.getmembers()) == len(expected) == index["body_count"]
            and all(m.isfile() for m in mass.getmembers()),
            "closed mass inventory",
        )
        for key, role in sorted(roles.items()):
            blobs = {f: body(mass, key, f) for f in BASE_FILES}
            job, inputs, spec, svc, terminal, witness = (
                json.loads(blobs[n])
                for n in (
                    "job.json",
                    "inputs.json",
                    "reana.yaml",
                    "service.json",
                    "terminal.json",
                    "witness.json",
                )
            )
            uid = terminal["id"]
            check(
                uid == inputs["uuid"] == svc["uuid"]
                and uid not in seen
                and terminal["status"] == "finished"
                and terminal["version"] == 1
                and terminal["workflow"] == svc["workflow"]
                and digest(blobs["inputs.json"]) == svc["inputs"]
                and digest(blobs["reana.yaml"]) == svc["spec"],
                "unique original workflow and uploaded input receipt " + key,
            )
            seen.add(uid)
            check(
                job["source"] == index["source"]
                and job["sources"] == sources
                and job["selectors"] == tests
                and job["role"] == role
                and job["area_family_sha256"] == digest(raw_family)
                and job["area_family_workflow"] == index["area_family_uuid"]
                and witness["job"] == job
                and witness["passed"] is True
                and witness["log_sha256"] == digest(blobs["job.log"]),
                key + " source",
            )
            materials = {n: (base / n).read_bytes() for n in sources}
            materials.update({n: blobs[n] for n in ("job.json", "reana.yaml")})
            outputs = {"witness.json", "job.log"}
            if role == "mass":
                materials.update(
                    {
                        n: body(originals, key, n)
                        for n in ("literal.json", "certificate.json")
                    }
                )
                materials["area.json"] = body(areas, key, "area.json")
                blobs["mass.json"] = body(mass, key, "mass.json")
                outputs.add("mass.json")
            check(
                inputs["files"]
                == {
                    n: {"bytes": len(v), "sha256": digest(v)}
                    for n, v in materials.items()
                }
                and set(spec["inputs"]["files"]) == set(materials) - {"reana.yaml"}
                and set(spec["outputs"]["files"]) == outputs
                and svc["outputs"]
                == {
                    n: {"bytes": len(blobs[n]), "sha256": digest(blobs[n])}
                    for n in outputs
                },
                key + " exact input/output bytes",
            )
            if role == "import":
                check(
                    uid == index["preflight"]
                    and job["parent"] is None
                    and witness["paths_compiled"] == 5
                    and witness["methods_executed"] == 0,
                    "import only",
                )
                continue
            check(job["parent"] == index["preflight"], key + " preflight")
            if role == "test":
                sel = controls[key]
                check(
                    uid == index["tests"][sel]
                    and witness["methods_executed"] == 1
                    and job["selector"] == sel
                    and sel in blobs["job.log"].decode()
                    and all(
                        witness[n] == 0
                        for n in (
                            "errors",
                            "failures",
                            "skips",
                            "unexpected_successes",
                            "expected_failures",
                        )
                    ),
                    key + " selected test",
                )
                continue
            data = json.loads(blobs["mass.json"])
            row = index["cases"][key]
            history = area_index["cases"][key]
            a = json.loads(materials["area.json"])
            c = json.loads(materials["certificate.json"])
            check(
                uid == row["uuid"]
                and row["area_uuid"] == job["area_uuid"] == history["uuid"]
                and row["presence_uuid"]
                == job["presence_uuid"]
                == history["original_uuid"]
                and row["case"] == job["case"] == history["case"]
                and job["inputs"]
                == {
                    k: digest(materials[k])
                    for k in ("literal.json", "area.json", "certificate.json")
                },
                key + " original scientific cases",
            )
            check(
                witness["methods_executed"] == 0
                and witness["mass_sha256"]
                == row["sha256"]
                == digest(blobs["mass.json"])
                and data["schema"] == "s20-de-analytic-mass-exchange-v1"
                and data["orientation"] == "outward from D to E"
                and data["pair"] == a["pair"] == c["pair"]
                and data["image"] == a["image"] == c["image"]
                and data["original_area_sha256"] == job["inputs"]["area.json"]
                and data["payload_sha256"] == job["inputs"]["literal.json"]
                and data["physical_mass_exchange"] == row["mass"],
                key + " oriented mass result",
            )
            table, root, level = check_integrals(data)
            bins[level] += 1
            for name in ("Jcent", "Jsurf"):
                lo, hi = table[name]
                widths.append((hi - lo) / lo)
                roots.append(root[name] / lo)
            lo, hi = table["I_surface"]
            signed[
                "positive" if lo > 0 else "negative" if hi < 0 else "unresolved"
            ] += 1
            extremes.append(table["Jsurf"])
            par = job["case"]
            if par["permutation"] == [0, 1, 2] and par["centre_shift_1024"] == 0:
                phases[par["epsilon_exponent"]] = {
                    k: float((lo + hi) / 2) for k, (lo, hi) in table.items()
                }
    previous_ids = {r["uuid"] for r in area_index["cases"].values()} | {
        r["original_uuid"] for r in area_index["cases"].values()
    }
    check(
        len(seen) == 62 and not seen & previous_ids and set(phases) == {9, 16, 28},
        "complete independent family",
    )
    return {
        "schema": "s20-transient-mass-family-v1",
        "source": index["source"],
        "cases": len(core),
        "controls": len(controls),
        "unique_workflows": len(seen),
        "physical_mass_signs": dict(signed),
        "final_bins": dict(bins),
        "maximum_relative_width": float(max(widths)),
        "maximum_relative_root_contribution": float(max(roots)),
        "bounds_across_surface_absolute_mass": [
            float(min(l for l, h in extremes)),
            float(max(h for l, h in extremes)),
        ],
        "unshifted_identity_axis_midpoints": phases,
        "passed": True,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mass", type=Path)
    parser.add_argument("area", type=Path)
    parser.add_argument("presence", type=Path)
    parser.add_argument("summary", type=Path)
    args = parser.parse_args()
    result = verify(args.mass, args.area, args.presence)
    args.summary.write_text(
        json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + "\n"
    )
