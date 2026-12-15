"""Audit one strict W1–9 predictor record and its independently lifted S9 origin."""
import argparse
import gzip
import json
from pathlib import Path

from archive import reduce_rows, reduce_start
from initial import arguments, compare
from origin import audit, strict_checkpoint
from replay import require, sha


def read_packet(file):
    return json.loads(gzip.decompress(file.read_bytes()))


def data_file(file, payload):
    raw = json.dumps(payload, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
    with file.open("xb") as f:
        f.write(gzip.compress(raw, mtime=0))


def opening(directory, case, label):
    n = case["window"]
    if n == 1:
        require(case["parent"] is None, "unexpected W1 link")
        return 0.0, (0.0, 0.0, 0.0, 0, 0, 0)
    return strict_checkpoint((directory/"original.bin").read_bytes(), label, n-1, case["parent"])


def audit_stage(directory, cases, label, mode, output):
    from review import fit_divergence, intervals, snapshot
    from scalar import PHI

    case = json.loads(cases.read_bytes())[label]
    arguments(case, label)
    n = case["window"]
    receipt = json.loads((directory/"receipt.json").read_bytes())
    hashes = compare(directory, case, label)
    require(receipt["matched"] is True and receipt["name"] == label and hashes == receipt["hashes"],
            "disconnected replay")
    with (directory/"native.raw").open("rb") as native, (directory/"predictors.txt").open("rb") as pred:
        if n == 1:
            native.readline()
            native.readline()
            _, _, _, state, _, t = snapshot(native, 0)
            require(t == 0.0 and (state[:, PHI] == 0.0).all(), "nonzero initial cleaning scalar")
            native.seek(0)
        if mode != "origin":
            fit = fit_divergence
            if mode == "ordered":
                from ordered import fit_ordered
                fit = fit_ordered
            rows = list(intervals(native, pred, case["intervals"], fit))
            (reduce_start if n == 1 else reduce_rows)(rows, case["intervals"])
            result = dict(record=receipt, intervals=rows)
            if mode == "ordered":
                result["fit"] = "fixed-order-normal-equations"
            data_file(output/(label+"-"+mode+".json.gz"), result)
            return
        from origin_trace import extract
        packet = read_packet(output/(label+"-svd.json.gz"))
        require(packet["record"] == receipt, "different scalar receipt")
        ticks = [[row["first"], row["last"]] for row in packet["intervals"]]
        require(len(ticks) == case["intervals"], "interval count")
        rows, clock = extract(native, pred, ticks)
    a = opening(directory, case, label)
    terminal = (directory/"terminal.bin").read_bytes()
    b = strict_checkpoint(terminal, label, n, case["checkpoint"])
    result = audit(a, b, rows, clock, ticks)
    data_file(output/(label+"-origin.json.gz"), dict(window=n, label=label, case=case, recorder=hashes,
                                                    clock=clock, rows=rows, result=result))
    with (output/(label+".bin.gz")).open("xb") as f:
        f.write(gzip.compress(terminal, mtime=0))


def verify_frame(output, label, n, case, frame, parent):
    from chain import require_sensitive

    decision, terminal = measure_frame(output, label, n, case, frame, parent)
    for method in ("svd", "ordered"):
        require_sensitive(decision["scalar"][method])
    return decision, terminal


def measure_frame(output, label, n, case, frame, parent):
    """Repeat the two scalar reductions and the lifted-origin calculation from the compact files."""
    from chain import compare as standard, measure_start
    from early import STRICT, check_state
    from prefix import recorder_signature

    require(case["window"] == n and 1 <= n <= 9 and (parent is None) == (n == 1), "strict coverage")
    arguments(case, label)
    files = [output/(label+part) for part in ("-svd.json.gz", "-ordered.json.gz", "-origin.json.gz", ".bin.gz")]
    svd, ordered, record = map(read_packet, files[:3])
    original = frame["windows"][n-1]
    require(original["window"] == n and original["checkpoint"]["sha256"] == case["checkpoint"]
            and original["native_sha256"] == case["native"], "registered native history")
    ticks = original["intervals"]
    scalar = (measure_start if n == 1 else standard)(case, label, [svd, ordered], ticks)
    hashes = svd["record"]["hashes"]
    require(record["case"] == case and record["label"] == label and record["window"] == n
            and record["recorder"] == hashes and record["clock"] == original["clock"], "origin identity")
    terminal = gzip.decompress(files[3].read_bytes())
    if n == 1:
        a = opening(output, case, label)
    else:
        a = strict_checkpoint(parent, label, n-1, case["parent"])
    b = strict_checkpoint(terminal, label, n, case["checkpoint"])
    for key, raw in (("parent", parent), ("checkpoint", terminal)):
        if raw is None:
            require(hashes[key] is None, "fabricated observer parent")
            continue
        check_state(raw, case[key], STRICT)
        require(recorder_signature(raw) == hashes[key], "different observer state")
    positions = audit(a, b, record["rows"], original["clock"], ticks)
    require(record["result"] == positions, "different displacement")
    decision = dict(scalar=scalar, origin=positions, native_job=case["job"], recorder=hashes,
                    files={file.name: sha(file.read_bytes()) for file in files})
    return decision, terminal


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("cases", type=Path)
    cli.add_argument("label")
    cli.add_argument("mode", choices=["svd", "ordered", "origin"])
    cli.add_argument("output", type=Path)
    audit_stage(**vars(cli.parse_args()))
