"""Verify the archived instantaneous surface rates and their original REANA inputs."""

import argparse
import ast
import json
import math
import tarfile
from collections import Counter
from contextlib import ExitStack
from fractions import Fraction
from pathlib import Path

from review_area import check, digest, verification
from review_face_flux import NAMES, review
from review_mass import BASE_FILES, body

SOURCE_FILES = {
    "s20_reference.py",
    "s20_flux_interval.py",
    "s20_face_flux.py",
    "review_face_flux.py",
    "face_flux_job.py",
    "test_s20_face_flux.py",
}
ORIGINALS = ("literal.json", "certificate.json", "area.json")
SURFACE = {"surface.json", "comparison.json"}
FRACTIONS = (Fraction(1, 4), Fraction(1, 2), Fraction(3, 4))


def identity(raw):
    return {"bytes": len(raw), "sha256": digest(raw)}


def parse_interval(pair):
    lo, hi = map(Fraction, pair)
    check(lo <= hi, "ordered rational bounds")
    return lo, hi


def magnitude(bounds):
    lo, hi = bounds
    return (0 if lo <= 0 <= hi else min(abs(lo), abs(hi)), max(abs(lo), abs(hi)))


def metrics(surface, comparison, certificate):
    gap = {name: 0.0 for name in NAMES}
    widths = {name: Fraction(0) for name in NAMES}
    check(
        tuple(surface["channels"]) == NAMES
        and surface["decimal_digits"] == 80
        and surface["fractional_bits"] == 320
        and comparison["passed"] is True
        and len(surface["records"])
        == len(certificate["quantile_polygons"])
        == len(comparison["records"])
        == 3
        and set(comparison["maximum_outside_per_area"]) == set(NAMES),
        "three original flux snapshots",
    )
    max_allowance_fraction = 0.0
    for fraction, record, oriented, report in zip(
        FRACTIONS,
        surface["records"],
        certificate["quantile_polygons"],
        comparison["records"],
    ):
        check(
            fraction
            == Fraction(record["event_fraction"])
            == Fraction(oriented["fraction_of_event"])
            == Fraction(report["fraction"])
            and record["normalized_time"] == oriented["time_s"]
            and record["area"] == oriented["area"],
            "same original triangle and time",
        )
        area_lo, _ = parse_interval(oriented["area"])
        check(
            area_lo > 0
            and math.isfinite(report["measured_area"])
            and report["measured_area"] > 0,
            "positive oriented face area",
        )
        check(
            [v["order"] for v in record["levels"]]
            == [v["gauss_order"] for v in report["comparisons"]]
            == [8, 12, 16],
            "independent spatial refinements",
        )
        previous = {}
        for level, result in zip(record["levels"], report["comparisons"]):
            check(
                level["tiles"] == level["order"] ** 2
                and not result["failures"]
                and math.isfinite(result["roundoff_allowance"])
                and 0 < result["roundoff_allowance"]
                and 0
                <= result["maximum_outside_per_area"]
                <= result["roundoff_allowance"],
                "independent Gaussian comparison",
            )
            max_allowance_fraction = max(
                max_allowance_fraction,
                result["maximum_outside_per_area"] / result["roundoff_allowance"],
            )
            tables = {
                key: record[key] for key in ("centroid_rate", "absolute_centroid_rate")
            }
            tables.update(
                {
                    key: level[key]
                    for key in (
                        "signed_surface_rate",
                        "surface_absolute_rate",
                        "absolute_net_surface_rate",
                    )
                }
            )
            check(
                all(set(table) == set(NAMES) for table in tables.values()),
                "complete flux channels",
            )
            for name in NAMES:
                bounds = {
                    kind: parse_interval(table[name]) for kind, table in tables.items()
                }
                for signed, absolute in (
                    ("centroid_rate", "absolute_centroid_rate"),
                    ("signed_surface_rate", "absolute_net_surface_rate"),
                ):
                    a, b = magnitude(bounds[signed])
                    c, d = bounds[absolute]
                    check(
                        0 <= c <= b and d >= a, "absolute and signed bounds intersect"
                    )
                lo, hi = bounds["surface_absolute_rate"]
                check(
                    lo >= 0 and hi >= bounds["absolute_net_surface_rate"][0],
                    "surface cancellation order",
                )
                for kind in ("signed_surface_rate", "surface_absolute_rate"):
                    value = bounds[kind]
                    if (name, kind) in previous:
                        plo, phi = previous[name, kind]
                        check(
                            plo <= value[0] <= value[1] <= phi,
                            "intersected surface refinements",
                        )
                    previous[name, kind] = value
                if level["order"] == 16:
                    slo, shi = bounds["signed_surface_rate"]
                    widths[name] = max(widths[name], (shi - slo) / area_lo)
    for name, value in comparison["maximum_outside_per_area"].items():
        check(math.isfinite(value) and value >= 0, "finite component comparison")
        gap[name] = value
    return gap, widths, max_allowance_fraction


def verify(directory, area_dir, presence_dir, repeat_gaussian=False):
    def load(path):
        return json.loads(path.read_bytes())

    idx = load(directory / "index.json")
    areas = load(area_dir / "index.json")
    original = load(presence_dir / "index.json")
    family = (area_dir / "family.json").read_bytes()
    parent = load(area_dir / "reduction.json")
    check(
        verification(area_dir, presence_dir) == json.loads(family)
        and json.loads(family)["passed"] is True
        and parent["receipt"]["outputs"]["family.json"] == identity(family)
        and parent["receipt"]["uuid"]
        == parent["terminal"]["id"]
        == idx["area_family_uuid"]
        and parent["terminal"]["status"] == "finished"
        and digest(family) == idx["area_family_sha256"]
        and areas["source"] == idx["area_source"]
        and original["source"] == idx["presence_source"]
        and areas["sha256"] == idx["area_sha256"]
        and original["archive_sha256"] == idx["presence_sha256"],
        "original physical geometry and area acquisition",
    )
    cases = {k: r for k, r in areas["cases"].items() if r["case"]["periodic"]}
    check(
        set(idx["cases"]) == set(cases) and len(cases) == 54,
        "complete periodic factorial",
    )
    path = directory / "evidence.tar.gz"
    check(
        identity(path.read_bytes())
        == {"bytes": idx["bytes"], "sha256": idx["archive_sha256"]},
        "surface acquisition",
    )
    base = Path(__file__).resolve().parent
    sources = {n: (base / n).read_bytes() for n in SOURCE_FILES}
    check(
        idx["files"] == {n: digest(v) for n, v in sources.items()},
        "complete frozen sources",
    )
    tree = ast.parse(sources["test_s20_face_flux.py"])
    (cls,) = [
        c
        for c in tree.body
        if isinstance(c, ast.ClassDef) and c.name == "SurfaceFluxTests"
    ]
    selectors = sorted(
        m.name
        for m in cls.body
        if isinstance(m, ast.FunctionDef) and m.name.startswith("test_")
    )
    check(
        len(selectors) == len(set(selectors)) == 11
        and set(selectors) == set(idx["tests"]),
        "eleven distinct leaves",
    )
    controls = {f"test{i}": s for i, s in enumerate(selectors)}
    groups = {
        "import": "import",
        **dict.fromkeys(controls, "test"),
        **dict.fromkeys(cases, "surface"),
    }
    expected = {k + "/" + n for k in groups for n in BASE_FILES}
    expected.update(k + "/" + n for k in cases for n in SURFACE)
    ids = set()
    gap = dict.fromkeys(NAMES, 0.0)
    widths = dict.fromkeys(NAMES, Fraction(0))
    max_fraction = 0.0
    depths = Counter()
    with ExitStack() as stack:
        packet, prior, geometry = (
            stack.enter_context(tarfile.open(p))
            for p in (
                path,
                presence_dir / "evidence.tar.gz",
                area_dir / "evidence.tar.gz",
            )
        )
        check(
            set(packet.getnames()) == expected
            and len(expected) == len(packet.getmembers()) == idx["body_count"]
            and all(m.isfile() for m in packet),
            "closed original acquisition",
        )
        for key, role in groups.items():
            names = BASE_FILES | (SURFACE if role == "surface" else set())
            raw = {n: body(packet, key, n) for n in names}
            job, inputs, spec, result, terminal, witness = [
                json.loads(raw[n])
                for n in (
                    "job.json",
                    "inputs.json",
                    "reana.yaml",
                    "service.json",
                    "terminal.json",
                    "witness.json",
                )
            ]
            uid = terminal["id"]
            check(
                uid == inputs["uuid"] == result["uuid"]
                and uid not in ids
                and terminal["version"] == 1
                and terminal["status"] == "finished"
                and terminal["workflow"] == result["workflow"]
                and result["spec"] == digest(raw["reana.yaml"])
                and result["inputs"] == digest(raw["inputs.json"]),
                key + " original workflow and verified uploads",
            )
            ids.add(uid)
            check(
                job["schema"] == "openmhd-s20-instantaneous-surface-job-v1"
                and job["source"] == idx["source"]
                and job["selectors"] == selectors
                and job["sources"] == idx["files"]
                and job["role"] == role
                and job["area_family_sha256"] == digest(family)
                and job["area_family_workflow"] == idx["area_family_uuid"]
                and witness["job"] == job
                and witness["passed"] is True
                and witness["log_sha256"] == digest(raw["job.log"]),
                key + " original job",
            )
            material = {
                **sources,
                "job.json": raw["job.json"],
                "reana.yaml": raw["reana.yaml"],
            }
            outputs = {"witness.json", "job.log"}
            if role == "surface":
                material.update(
                    {
                        n: body(geometry if n == "area.json" else prior, key, n)
                        for n in ORIGINALS
                    }
                )
                outputs |= SURFACE
            (step,) = spec["workflow"]["specification"]["steps"]
            check(
                inputs["files"] == {n: identity(v) for n, v in material.items()}
                and set(spec["inputs"]["files"]) == set(material) - {"reana.yaml"}
                and set(spec["outputs"]["files"]) == outputs
                and result["outputs"] == {n: identity(raw[n]) for n in outputs}
                and step["kubernetes_cpu_request"]
                == step["kubernetes_cpu_limit"]
                == "1"
                and step["kubernetes_memory_limit"]
                == ("4Gi" if role == "surface" else "2Gi")
                and step["commands"]
                == [
                    "env OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 RAYON_NUM_THREADS=1 timeout 1800 python3 -B face_flux_job.py"
                ],
                key + " declared resources and original input and output bytes",
            )
            if role == "import":
                check(
                    uid == idx["preflight"]
                    and job["parent"] is None
                    and witness["methods_executed"] == 0
                    and witness["paths_compiled"] == len(sources),
                    "import-only prerequisite",
                )
                continue
            check(job["parent"] == idx["preflight"], key + " parent")
            if role == "test":
                selector = controls[key]
                check(
                    uid == idx["tests"][selector]
                    and job["selector"] == selector
                    and selector in raw["job.log"].decode()
                    and witness["methods_executed"] == 1
                    and all(
                        witness[n] == 0
                        for n in (
                            "failures",
                            "errors",
                            "skips",
                            "expected_failures",
                            "unexpected_successes",
                        )
                    ),
                    key + " exact leaf",
                )
                continue
            row = idx["cases"][key]
            ref = cases[key]
            literal, cert, area = (json.loads(material[n]) for n in ORIGINALS)
            surface, comparison = (
                json.loads(raw[n]) for n in ("surface.json", "comparison.json")
            )
            check(
                uid == row["uuid"]
                and row["area_uuid"] == job["area_uuid"] == ref["uuid"]
                and row["presence_uuid"] == job["presence_uuid"] == ref["original_uuid"]
                and job["case"] == row["case"] == ref["case"]
                and witness["methods_executed"] == 0
                and job["inputs"]
                == surface["original_inputs"]
                == {n: digest(material[n]) for n in ORIGINALS}
                and row["sha256"]
                == witness["surface_sha256"]
                == comparison["surface_sha256"]
                == digest(raw["surface.json"])
                and row["comparison_sha256"]
                == witness["comparison_sha256"]
                == digest(raw["comparison.json"])
                and row["maximum_outside_per_area"]
                == comparison["maximum_outside_per_area"]
                and surface["schema"] == "s20-instantaneous-surface-flux-v1"
                and surface["owner"] == "D-to-E"
                and comparison["schema"] == "s20-instantaneous-surface-comparison-v1"
                and surface["image"] == area["image"] == cert["image"]
                and surface["pair"] == area["pair"] == cert["pair"]
                and surface["literal_sha256"]
                == comparison["literal_sha256"]
                == job["inputs"]["literal.json"],
                key + " original geometry, orientation and both measured flux outputs",
            )
            if repeat_gaussian:
                measured = review(literal, cert, surface)
                measured["surface_sha256"] = digest(raw["surface.json"])
                check(measured == comparison, key + " independent Gaussian replay")
            local_gap, local_width, local_fraction = metrics(surface, comparison, cert)
            for name in NAMES:
                gap[name] = max(gap[name], local_gap[name])
                widths[name] = max(widths[name], local_width[name])
            max_fraction = max(max_fraction, local_fraction)
            depths[ref["case"]["epsilon_exponent"]] += 1
    parents = {r[k] for r in areas["cases"].values() for k in ("uuid", "original_uuid")}
    check(
        len(ids) == 66 and not ids & parents and depths == {9: 18, 16: 18, 28: 18},
        "independent full surface catalog",
    )
    return {
        "schema": "s20-instantaneous-surface-family-v1",
        "source": idx["source"],
        "cases": len(cases),
        "controls": len(controls),
        "original_workflows": len(ids),
        "interior_geometries": len(cases) * len(FRACTIONS),
        "comparisons_by_gauss_order": {
            str(n): len(cases) * len(FRACTIONS) for n in (8, 12, 16)
        },
        "channels": list(NAMES),
        "largest_gap_per_area": gap,
        "largest_signed_interval_width_per_area": {
            n: float(w) for n, w in widths.items()
        },
        "maximum_fraction_of_roundoff_allowance": max_fraction,
        "passed": True,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("directory", "area", "presence", "summary"):
        parser.add_argument(name, type=Path)
    parser.add_argument(
        "--repeat-gaussian",
        action="store_true",
        help="repeat all 486 independent Gaussian comparisons",
    )
    opts = parser.parse_args()
    result = verify(opts.directory, opts.area, opts.presence, opts.repeat_gaussian)
    opts.summary.write_text(
        json.dumps(result, allow_nan=False, indent=2, sort_keys=True) + "\n"
    )
