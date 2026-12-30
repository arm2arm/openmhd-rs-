"""Verify the second archive and compare each run to the original at fixed layout."""
from base64 import b64encode
import json
import lzma
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
RECORDS = HERE / "evidence"
sys.path.insert(0, str(HERE.parent))
import verify as v
from verify import require

VERSION = "a8af1d5e"


def controls():
    return v.control_set(RECORDS, "wb30", {VERSION: [
        ("match", "src/cosmic/stars/wind_mpi/tests.rs", "cosmic::stars::wind_mpi::tests::", 4),
        ("exact", "src/cosmic/stars/k08/divided.rs", "cosmic::stars::k08::divided::", 1),
        ("sweep", "src/cosmic/stars/wind_mpi/sweep.rs", "cosmic::stars::wind_mpi::sweep::", 2),
        ("credits", "tests/cosmic_source_restart/winds.rs", "winds::", 4),
        ("ledger", "tests/cosmic_source_restart/winds/ledger.rs", "winds::ledger::", 1),
    ]})


def recover(files, records=RECORDS):
    # Store only changed columns. Rebuild the precise input to the original
    # case.py packer. receipts() verifies the MPI job's output and raw-file
    # digests independently, including the two-rank pack used for resumption.
    wall = json.loads((records / "wall.json").read_bytes())
    require(set(wall) == set(files), "elapsed cases")
    packed = {}
    for key, before in files.items():
        data = before.copy()
        updated = []
        for line, elapsed in zip(before["history.tsv"].splitlines(), wall[key], strict=True):
            require(len(line.split(b"\t")) == 13 and re.fullmatch(r"[0-9]+\.[0-9]", elapsed),
                    "history schema")
            updated.append(line.rsplit(b"\t", 1)[0] + b"\t" + elapsed.encode() + b"\n")
        data["history.tsv"] = b"".join(updated)
        content = {name: b64encode(raw).decode() for name, raw in data.items()}
        packed[key] = lzma.compress(json.dumps(content, sort_keys=True).encode(), preset=3)
    return packed


def report():
    before, old_runs = v.receipts()
    baseline = v.analyze(v.controls(), before, old_runs, local_first=False)
    require(baseline == json.loads((HERE.parent / "results.json").read_bytes()), "baseline")
    files, runs = v.receipts(RECORDS, VERSION, "wbmpi30", recover(before))
    trial = v.analyze(controls(), files, runs, local_first=True)
    require(trial["clocks"] == baseline["clocks"] and trial["refused"] == baseline["refused"],
            "clock or restart decisions")
    comparisons = {}
    for key, state in trial["cases"].items():
        old = baseline["cases"][key]
        after = state["traffic"]
        prior = old["traffic"]
        require({**state, "traffic": prior} == old, "material or budget change " + key)
        if key in ("launch2", "launch4"):
            require(prior["rounds"] == 919 and prior["sent_bytes"] == int(key[-1]) * 7610368,
                    "registered reference " + key)
            require(after["rounds"] < prior["rounds"] and after["sent_bytes"] < prior["sent_bytes"],
                    "traffic reduction " + key)
        if key.endswith("1") or key.startswith("store"):
            require(after["rounds"] == 0, "unexpected offers " + key)
        comparisons[key] = dict(before=prior, after=after, files_checked=len(files[key]),
                                checkpoint_sha256=v.sha(files[key]["restart.bin"]),
                                events=state["wind"]["events"])
    return dict(controls=trial["controls"], comparisons=comparisons, refused=trial["refused"])


if __name__ == "__main__":
    print(json.dumps(report(), sort_keys=True, indent=2, allow_nan=False))
