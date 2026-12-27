"""Recover the opt-in frame tables and check them against the native runs."""

import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import tempfile

from reduce_flux import read_frame, reduce_window
from run_case import CASES, commands, digest


def require(ok, label):
    if not ok:
        raise ValueError(label)


def load(logs, meta, case):
    receipt = meta["runs"][case]
    binary = meta["binaries"]["disc"]
    packet = (logs / (case + ".txt")).read_bytes()
    require(receipt["inputs"] == {"solver": binary, "run_case.py": digest(Path(__file__).with_name("run_case.py"))}
            and receipt["args"] == ["timeout", "900", "python3", "-B", "run_case.py", case]
            and receipt["return_code"] == 0 and receipt["memory"] == "4Gi"
            and receipt["threads"] == receipt["cpu"] == 1
            and receipt["archived_sha256"] == hashlib.sha256(packet).hexdigest()
            and receipt["output_sha256"] == hashlib.sha256(packet + b"\n" * receipt["trailing_lfs_removed"]).hexdigest(),
            f"{case}: receipt")
    item = json.loads(packet)
    require(item["case"] == case and item["binary"] == binary
            and [run["args"] for run in item["runs"]] == commands(case)
            and all(run["output"].startswith(f"COMPLETE {float(run['args'][4]):.2f} in ")
                    for run in item["runs"]), f"{case}: execution")
    rows = list(csv.DictReader(io.StringIO(item["history"]), delimiter="\t"))
    require(len(rows) == 5, f"{case}: history")
    for step, row in enumerate(rows):
        del row["seconds"]
        require(float(row["time"]) == step / 10 and all(math.isfinite(float(x)) for x in row.values()),
                f"{case}: time or state")
    return item, rows


def review(logs):
    meta = json.loads((logs / "provenance.json").read_bytes())
    captures = {case: load(logs, meta, case) for case in CASES}
    results = {}
    for prefix in ("s006", "s016"):
        plain, rows = captures[prefix + "-plain"]
        observed, other = captures[prefix + "-observed"]
        resumed, continued = captures[prefix + "-resumed"]
        require(rows == other == continued, f"{prefix}: histories differ")
        require(len({x["runs"][-1]["restart"] for x in [plain, observed, resumed]}) == 1
                and len({x["picture"] for x in [plain, observed, resumed]}) == 1,
                f"{prefix}: native data changed")
        frames = observed["frames"]
        require(not plain["frames"] and frames == resumed["frames"]
                and set(frames) == {f"dust-{i:08d}.tsv" for i in range(5)}, f"{prefix}: frame coverage")
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            for filename, body in frames.items():
                (folder / filename).write_bytes(body.encode("ascii"))
            totals = []
            for step, row in enumerate(rows):
                v, gas, dust, vw, dw = map(math.fsum, zip(*read_frame(folder, step)))
                require(abs(v/96-1) < 1e-10 and min(gas, dust) > 0
                        and abs(gas/16-float(row["mass"])) < 1e-9
                        and abs(dust/16-float(row["dust"])) < 1e-9, f"{prefix}: moment totals")
                totals.append(dict(volume=v, gas=gas, dust=dust, volume_w=vw, dust_w=dw))
            errors = {k: max(abs(r[k]/totals[0][k]-1) for r in totals) for k in ("gas", "dust")}
            require(max(errors.values()) < 1e-9, f"{prefix}: mass drift")
            report = reduce_window(folder, 0, 4)
        results[prefix] = dict(native_identical=True, frames_identical=True,
                               restart=plain["runs"][-1]["restart"], picture=plain["picture"],
                               cells=int(rows[0]["cells"]), steps=int(rows[-1]["steps"]),
                               totals=totals, mass_drift=errors, reduction=report)
    return dict(passed=True, results=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", type=Path)
    print(json.dumps(review(parser.parse_args().logs), indent=2, allow_nan=False))
