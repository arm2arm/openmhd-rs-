"""Reapply the untouched time square and compare all histories to GADGET-force."""
import argparse
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

import h5py
import numpy as np

from archive import (CASES, GADGET, HERE, RUST, archive, common, control_receipts,
                     digest, full, load_reference, load_rust)
from haloes import require
from adaptive_comparison import CONTROLS, MODES, catalogue, signed, summarize
from review_matched_box import compare_power, compare_halo_bins
from structure import membership


def gadget_settings(folder, key, plan):
    """Read the actual type-1 softening, PM grid and integration controls."""
    data = gzip.decompress((folder/(key+".gz")).read_bytes())
    with h5py.File(BytesIO(data), "r") as f:
        p = f["Parameters"].attrs
        expected = plan["selections"][key]["parameters"]
        values = {k: float(p[k]) for k in expected}
        require(values == expected and p["SofteningClassOfPartType1"] == 0
                and p["SofteningComovingClass0"] == p["SofteningMaxPhysClass0"] == 0.01,
                key+" softening or integrator changed")
        return dict(softening=float(p["SofteningComovingClass0"]),
                    mesh=int(f["Config"].attrs["PMGRID"]), **values)


def bindings(native):
    tags, jobs = full.release.launch()
    require(tuple(tags) == full.response.OUTER, "unreleased softenings")
    rows = full.short.inventory("full", jobs)
    workflows = {k: r["name"] for k, r in jobs.items()}
    for key, (workflow, r) in full.adaptive_packets.receipts(False).items():
        if key in RUST:
            rows[key], workflows[key] = r, workflow
    sources = {}
    for key, record in rows.items():
        folder = native/("middle" if key in full.response.CLOCKS else "full")/key
        require(json.loads((folder/"receipt.json").read_bytes()) == record, key+" changed receipt")
        sources[key] = (folder, record)
    require(set(sources) == set(RUST), "history inventory")
    return sources, workflows


def epoch(index, sources, cache, folder, report, plan, matched, original):
    expected = common(folder, index, plan, report)
    ids, masses = expected
    snapshot = f"particles-{index:04}.csv"
    labels, spectra, particles, catalogs, raw = {}, {}, {}, {}, {}
    checks = json.loads((cache/f"{index}.json").read_bytes())
    require(set(checks) == set(CASES), "extraction inventory")
    for key in CASES:
        if key in GADGET:
            x = load_reference(folder, key, index, plan, report, expected)
            raw[key] = report["receipts"][key]["raw"]["sha256"]
        else:
            path, r = sources[key]
            p = particles[key] = load_rust(path, r, index, plan)
            x = np.column_stack([p[k] for k in "xyz"])
            raw[key] = r["files"][snapshot]
        path = cache/f"{index}-{key}.npz"
        require(digest(path) == checks[key], key+" damaged cache")
        with np.load(path, allow_pickle=False) as data:
            require(str(data["raw"]) == raw[key] and np.array_equal(data["positions"], x),
                    key+" wrong snapshot")
            labels[key], spectra[key] = data["labels"], data["spectrum"]
        require(spectra[key].shape == (sum(MODES),) and np.isfinite(spectra[key]).all(),
                key+" Fourier inventory")
        old = report["haloes"][key] if key in GADGET else None
        catalogs[key] = catalogue(labels[key], ids, masses, plan, old)

    def rust_only(rows):
        return {key: rows[key] for key in RUST}

    old = full.response.compare_epoch(plan, index, particles, rust_only(labels), rust_only(spectra))
    old["snapshot_sha256"] = rust_only(raw)
    require(old == original, "full history replay differs from archive")

    def compare(candidate, reference, policy):
        power = plan["power"]
        bands, start = [], 0
        for n in MODES:
            part = slice(start, start+n)
            b = compare_power(spectra[candidate][part], spectra[reference][part],
                              plan["box_length_mpc_over_h"], report["poisson_power"],
                              power, power["comparisons"][policy])
            bands.append(signed(b))
            start += n
        haloes = (compare_halo_bins(catalogs[candidate], catalogs[reference], plan)
                  if index == 3 and policy != "gadget_force" else None)
        groups = membership(labels[candidate], labels[reference], plan["haloes"]["count_edges"])
        return dict(candidate=candidate, reference=reference, power=bands,
                    policy=policy, membership=groups, haloes=haloes)

    controls = {}
    for name, binding in CONTROLS.items():
        row, previous = compare(*binding), matched["archived_controls"][name]
        require(row["haloes"] == previous["haloes"] and
                all(all(a[k] == b[k] for k in ("resolved", "modes", "passed"))
                    for a, b in zip(row["power"], previous["power"], strict=True)),
                "GADGET decision changed "+name)
        # Native reductions on different math libraries may differ at roundoff.
        row["max_change_from_archived_ratio"] = max(
            abs(a["signed_difference"]-b["signed_difference"])
            for a, b in zip(row["power"], previous["power"], strict=True))
        controls[name] = row
    external = {k: compare(k, "gadget-force", "matched") for k in RUST}
    require(external["joint"] == matched["pairs"]["matched"], "changed registered matched result")
    return old, dict(a=report["scale_factor"], inputs=raw, controls=controls, against_gadget=external,
                     parameters={k: gadget_settings(folder, k, plan) for k in GADGET})


def review(native, matched, cache):
    tests = control_receipts()
    sources, workflows = bindings(native)
    plan, reports, provenance = archive()
    prior = full.adaptive_packets.STORE/"full"/"results.json"
    baseline = json.loads(prior.read_bytes())
    require(baseline["source"] == provenance and baseline["passed"]
            and summarize(baseline["epochs"])["passed"], "matched reference")
    packet = gzip.decompress((HERE.parent/"full.json.gz").read_bytes())
    earlier = json.loads(packet)
    require(earlier["matched_protocol"] == full.PROTOCOL == provenance["protocol"]["sha256"]
            and earlier["binary"] == full.h.base.SOLVER, "source identity")
    native_epochs, diagnostics = [], []
    for i, report in enumerate(reports, 1):
        a, b = epoch(i, sources, cache, matched/str(i), report, plan,
                     baseline["epochs"][i-1], earlier["epochs"][i-1])
        native_epochs.append(a)
        diagnostics.append(b)
    timing = full.response.summarize(native_epochs)
    failed = [[tag, edge, key] for tag, edges in native_epochs[-1]["timing"].items()
              for edge, row in edges.items() for key, h in row["haloes"].items() if not h["passed"]]
    require(not timing["passed"] and timing == earlier["summary"] and sum(
        edge["passing_bands"] for group in timing["timing"].values() for edge in group.values()
    ) == 144 and failed == [["eps020", "coarse_local", "256"]], "changed registered decision")
    result = {}
    for key, (_, r) in sources.items():
        rows = [e["against_gadget"][key] for e in diagnostics]
        power = [b for row in rows for b in row["power"]]
        result[key] = dict(workflow=workflows[key], registered=key == "joint",
                           passed_bands=sum(b["passed"] and b["resolved"] for b in power),
                           max_difference=max(b["relative_difference"] for b in power),
                           min_coherence=min(b["coherence"] for b in power),
                           haloes=rows[-1]["haloes"], mixed=r["clock"]["mixed_steps"],
                           steps=r["clock"]["steps"], pair_kicks=r["clock"]["total_pair_kicks"],
                           max_drift=max(r["momentum_error"]))
    return dict(schema="openmhd-c1-clock-objects-v1", failed_time_counts=failed, timing=timing,
                summary=result, data=diagnostics, provenance=provenance, tests=tests,
                matched=digest(prior), original=sha256(packet).hexdigest(),
                gadget={k: reports[-1]["receipts"][k]["uuid"] for k in GADGET})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("native", "matched", "cache"):
        cli.add_argument(name, type=Path)
    opt = cli.parse_args()
    print(json.dumps(review(opt.native, opt.matched, opt.cache), indent=2, sort_keys=True, allow_nan=False))
