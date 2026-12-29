"""Verify the four matched TreePM opening sweeps and their REANA receipts."""
import argparse
import csv
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import re
import shlex

EPOCHS = {
    "initial": (1/64, "64f32d501533103653e1f7a5e3faa00b6315d86aae81e889f27d714e9a61224d"),
    "epoch1": (.3535533905932738, "bbb32961bcafe6774c52c75621b1be705dcdf221f2d98d462b873f43e6e32108"),
    "epoch2": (.5946035575013605, "82969c49e9f331847f6540ebc8717d0778d3863dedf3d064663d3da6c0dbef15"),
    "epoch3": (1., "01031636248e545b2330f3f7577eba82bfafeb94d5177d6a84e64066587cad5c"),
}
TESTS = ("registered_arguments", "native_catalogues", "periodic_pair_census", "tiny_opening_ladder")
REVISION = "78a1be6f03cf14e6248f3c9a7c2423d1a9595716"
SOURCE = "068d28389585b4bdf5c65d645c0c21444fbf3e24ee17ff86e47c9e6195e22585"
IMAGE = "aebd7911df9e1e97ad67d15f4c32ab23996000282183fad3bf7a480756522bd7"
BINARIES = {
    "matched-opening": "a1050344bd7603378b0e70896bfe3b64facb3ac7bc47208b4dbd0b7560d254ff",
    "matched-opening-tests": "494689b9757ccf099449ff9cc6df5d2503563a1da52de4cc66e1754e9135c94e",
}
N = 64**3
LIMIT = 1e-11
ANGLES = (.7, .5, .3, .15)
ORDERS = ("Monopole", "Quadrupole")
LADDER = [("Quadrupole", 0.)] + [(order, theta) for order in ORDERS for theta in ANGLES]
COLUMNS = ("epoch a sha256 particles pm_side census_pairs direct_net order theta nodes accepted_groups "
           "exact_pairs covered_pairs short_l2_open total_l2_open total_l2_direct short_net total_net "
           "short_energy energy_error_open energy_closure short_seconds passed").split()
COUNTS = {"particles", "pm_side", "census_pairs", "nodes", "accepted_groups", "exact_pairs", "covered_pairs"}
ERRORS = ("short_l2_open", "total_l2_open", "total_l2_direct", "energy_error_open")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def parse(raw, key):
    """Use native numbers to recompute the decisions independently of passed."""
    a, digest = EPOCHS[key]
    reader = csv.DictReader(io.StringIO(raw.decode("ascii")), strict=True)
    require(reader.fieldnames == COLUMNS and raw.count(b"\n") == 10, "wrong header or row count")
    rows = list(reader)
    require(len(rows) == len(LADDER), "missing opening or order")
    for row, (order, theta) in zip(rows, LADDER):
        require(None not in row and None not in row.values(), "incomplete CSV")
        for name in COUNTS:
            require(row[name].isdecimal(), "invalid count")
            row[name] = int(row[name])
        for name in set(COLUMNS) - COUNTS - {"epoch", "sha256", "order", "passed"}:
            x = float(row[name])
            require(math.isfinite(x) and (name == "short_energy" or x >= 0), "invalid measurement")
            row[name] = x
        require((row["epoch"], row["a"], row["sha256"], row["particles"], row["pm_side"])
                == (key, a, digest, N, 512) and (row["order"], row["theta"]) == (order, theta),
                "wrong catalogue, grid or opening sequence")
        opened = rows[0]
        require(all(row[k] == opened[k] for k in ("nodes", "direct_net", "census_pairs"))
                and row["nodes"] > 0 and 0 < row["census_pairs"] <= N*(N-1)//2, "wrong reference")
        groups, exact = row["accepted_groups"], row["exact_pairs"]
        represented = row["covered_pairs"] - exact
        require(row["covered_pairs"] == row["census_pairs"] and 0 <= groups <= represented
                and (groups == 0) == (represented == 0), "wrong pair coverage")
        require(all(row[k] < LIMIT for k in ("short_net", "total_net", "direct_net", "energy_closure")),
                "failed momentum or energy closure")
        require(row["short_energy"] != 0
                and row["energy_error_open"] == abs(row["short_energy"]/opened["short_energy"] - 1.),
                "wrong short energy difference")
        if theta == 0:
            require(groups == 0 and row["total_l2_direct"] < LIMIT, "full opening mismatch")
        if not groups:
            require(row["short_l2_open"] == row["total_l2_open"] == row["energy_error_open"] == 0
                    and row["total_l2_direct"] == opened["total_l2_direct"], "inconsistent exact walk")
        require(row.pop("passed") == "true", "native decision disagrees")
        row.update(grouped_pairs=represented, grouped_fraction=represented/row["covered_pairs"])
    return rows


def direction(a, b):
    return "decrease" if b < a else "increase" if b > a else "tie"


def summarize(rows):
    by_order = {}
    for order in ORDERS:
        series = [r for r in rows if r["order"] == order and r["theta"] > 0]
        active = [r for r in series if r["accepted_groups"]]
        trends = {}
        for metric in ERRORS:
            changes = [direction(a[metric], b[metric]) for a, b in zip(series, series[1:])]
            strict = None if len(active) < 2 else all(a[metric] > b[metric] for a, b in zip(active, active[1:]))
            trends[metric] = dict(successive_changes=changes, strictly_decreasing_active=strict)
        by_order[order] = dict(exact_only=[r["theta"] for r in series if not r["accepted_groups"]],
                               active_angles=[r["theta"] for r in active], trends=trends)
    comparison = []
    for mono, quad in zip(rows[1:5], rows[5:]):
        require(all(mono[k] == quad[k] for k in ("theta", "exact_pairs", "accepted_groups")),
                "unexpected change in geometry-only acceptance with multipole order")
        active = mono["accepted_groups"] > 0
        changes = {k: direction(mono[k], quad[k]) if active else None for k in ERRORS}
        ratios = {k: quad[k]/mono[k] if active and mono[k] else None for k in ERRORS}
        comparison.append(dict(theta=mono["theta"], active=active,
                               change_to_quadrupole=changes, quadrupole_over_monopole=ratios))
    return dict(rows=rows, by_order=by_order, order_comparison=comparison)


def sha(body):
    return sha256(body).hexdigest()


def command_digest(args, inputs, threads):
    """Reconstruct execute.sh as bytes for verification only. No shell is run."""
    lines = ["set -eu"]
    for name, digest in inputs.items():
        lines.extend([f"cat {name}.part* | xz -dc > {name}", f"echo '{digest}  {name}' | sha256sum -c -"])
    lines += [
        "chmod +x solver",
        f"export RAYON_NUM_THREADS={threads} OMP_NUM_THREADS=1 RUST_TEST_THREADS=1 "
        "OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1",
        "(date -u; uname -m; nproc; cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max "
        "2>/dev/null || true; sha256sum " + " ".join(inputs) + ") > receipt",
        "rc=0", shlex.join(args) + " > progress 2>&1 || rc=$?", "date -u >> receipt",
        'echo "status $rc" >>receipt', "sha256sum progress >>receipt", "tail -3 progress", 'exit "$rc"',
    ]
    return sha(("\n".join(lines)+"\n").encode())


def receipt(key, job, raw):
    test = key in TESTS
    if test:
        args = ["./solver", "tests::" + key, "--exact", "--nocapture"]
        inputs = {"solver": BINARIES["matched-opening-tests"]}
        require(job["threads"] == 1 and job["cpu"] == 4 and job["memory"] == "6Gi",
                "wrong preflight resources")
        require(re.fullmatch(
            rb"\nrunning 1 test\ntest tests::" + key.encode() +
            rb" \.\.\. ok\n\ntest result: ok\. 1 passed; 0 failed; 0 ignored; 0 measured; "
            rb"3 filtered out; finished in [0-9]+\.[0-9]+s\n", raw), "wrong test result")
    else:
        args = ["timeout", "1800", "./solver", "--threads", "8", key, "initial.csv"]
        inputs = {"solver": BINARIES["matched-opening"], "initial.csv": EPOCHS[key][1]}
        require(job["threads"] == job["cpu"] == 8 and job["memory"] == "20Gi",
                "wrong measurement resources")
    removed = job["trailing_lfs_removed"]
    require(type(removed) is int and removed == int(test) and raw.endswith(b"\n")
            and job["archived_sha256"] == sha(raw) and job["output_sha256"] == sha(raw + b"\n"*removed),
            "changed archive or raw output")
    require(job["return_code"] == 0 and job["image_sha256"] == IMAGE and job["args"] == args
            and job["inputs"] == inputs and job["command_sha256"] == command_digest(args, inputs, job["threads"]),
            "wrong execution, release, input or command")


def review(folder):
    meta = json.loads((folder/"provenance.json").read_bytes())
    require(meta["revision"] == REVISION and meta["source_tgz_sha256"] == SOURCE
            and meta["build_job"] == "612846" and meta["profile"] == "release"
            and meta["codegen_units"] == 16 and meta["lto"] == "off"
            and meta["rustc"] == "rustc 1.101.0 (4fe83d837 2026-12-22)"
            and meta["binaries"] == BINARIES, "wrong build")
    jobs = meta["runs"]
    require(set(jobs) == set(EPOCHS) | set(TESTS)
            and len({j["name"] for j in jobs.values()}) == len(jobs), "wrong workflow inventory")
    epochs = {}
    for key in (*TESTS, *EPOCHS):
        group = "opu78a1" if key in TESTS else "opw78a1" + key
        expected = "om26-" + group + "-" + key.replace("_", "-") + ".1"
        require(jobs[key]["group"] == group and jobs[key]["name"] == expected, "wrong workflow identity")
        raw = (folder/(key + ".txt")).read_bytes()
        receipt(key, jobs[key], raw)
        if key in EPOCHS:
            epochs[key] = summarize(parse(raw, key))
    return dict(schema="openmhd-c1-matched-opening-review-v1", revision=REVISION,
                provenance_sha256=sha((folder/"provenance.json").read_bytes()),
                angles=ANGLES, engineering_checks_passed=True, epochs=epochs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    print(json.dumps(review(parser.parse_args().rows), indent=2, sort_keys=True, allow_nan=False))
