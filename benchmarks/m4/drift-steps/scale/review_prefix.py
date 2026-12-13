"""Cross-check event records and restart receipts without the large binary checkpoints."""
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from case import require
from continue_local import BINARY, MATH, SOURCE, events, measure

ROOT = HERE.parents[3]
ARCHIVE = ROOT / "tests/reference/m4_drift/0de1662a25/vortex-64-prefix.json.gz"
RECOVERY = ROOT / "tests/reference/m2_c03_recovery/bdeda42e1f"


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def review(frame, record):
    pre = record["preflight"]
    config, logs = pre["config"], record["logs"]
    require(config["frame"] == frame and config["binary_sha256"] == BINARY
            and config["math_sha256"] == MATH and config["source"] == SOURCE, "local method")
    segment = record["segment"]
    require(logs["direct.trace"] == logs["partial.trace"] + logs["resumed.trace"], "restart bytes")
    direct, partial, resumed = pre["commands"]
    require(direct["checkpoint"] == resumed["checkpoint"] == segment["parent"], "restart identity")
    for run, name, first, last, parent in [
        (direct, "direct", 0, 16, "-"), (partial, "partial", 0, 2, "-"),
        (resumed, "resumed", 2, 16, partial["checkpoint"]),
        (segment, "checkpoint-0000", 16, 528, direct["checkpoint"]),
    ]:
        require(run["trace"] == sha(logs[name + ".trace"]), "trace hash")
        marker = logs[name + ".log"].splitlines()[-1].split()
        require(len(marker) == 7 and marker[:4] == ["LOCAL_CHECKPOINT", str(first), str(last), "0"]
                and int(marker[4]) > 0 and marker[5:] == [run["checkpoint"], parent],
                "checkpoint receipt")
    require(sha(logs["checkpoint-0000.log"]) == segment["log"] and not segment["finished"],
            "first segment")
    header = logs["direct.trace"].splitlines()[0]
    require(header == "openmhd-c03-drift-local-steps-v1 periodic-orszag-tang-v1 64 32 "
            + frame + " 384 - 0", "local chart")
    rows = []
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "trace"
        for name, count in (("direct.trace", 16), ("checkpoint-0000.trace", 528)):
            path.write_bytes(logs[name].encode())
            require(not events(path, rows) and len(rows) == count, "prefix count")
    require(int(rows[1][16]) == pre["pending_after_2"] > 0, "pending register")
    metrics = measure(rows, False)
    require(metrics == segment["metrics"] and segment["time"] == metrics["synchronized_time"],
            "archived segment differs")
    comparison = record["reference"]
    require(comparison["frame"] == frame and not comparison["local_evaluated"], "global only")
    label = "fixed" if frame == "fixed" else "rigid"
    path = RECOVERY / ("vortex-n64-" + label + ".json.gz")
    saved = json.loads(gzip.decompress(path.read_bytes()))["measurement"]
    scores = comparison["global_ct"]
    gate = json.loads((ROOT / "benchmarks/m2/c03/freeze_v1.json").read_bytes())["limits"]
    reference = gate["accuracy"]["periodic-orszag-tang-v1"]
    limits = dict(reference["field_limits"], spectrum=reference["magnetic_spectrum_limit"])
    errors = dict(saved["voronoi_to_finest_ct_l1"],
                  spectrum=saved["reference_accuracy"]["spectrum"]["error"])
    require(comparison["global_coverage"]["snapshot_sha256"] == saved["coverage"]["snapshot_sha256"]
            and scores.keys() == errors.keys() == limits.keys(), "shared endpoint")
    for key, result in scores.items():
        require(math.isclose(result["value"], errors[key], rel_tol=1e-12, abs_tol=1e-15)
                and 0 <= result["value"] <= result["limit"] == limits[key]
                and result["passed"], "global " + key)
    return metrics


def main():
    data = json.loads(gzip.decompress(ARCHIVE.read_bytes()))
    require(data.keys() == {"fixed", "rigid-rest"}, "two charts")
    for frame, record in data.items():
        m = review(frame, record)
        print(frame, m["through_event"], m["synchronized_time"], m["mixed_intervals"],
              "mixed, global CT128 13/13, local endpoint pending")


if __name__ == "__main__":
    main()
