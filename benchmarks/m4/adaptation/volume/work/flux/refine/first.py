"""Preserve both the accepted 4³ controls and the first, rejected 8³ gas schedules."""
import argparse
import json
from pathlib import Path
import tarfile

from archive import CASES, require, sha
from sampling import check_initial

SOURCE = "d3698ac43ee9398d698c67f56ac51c9bebfad82d"
DATA = Path(__file__).resolve().parents[7]/"tests/reference/m4_face_work"/SOURCE[:10]


def clocks(trace, gas, level):
    require(trace.count(b"\nRESUME\n") == 1, "joint restart")
    original, resumed = trace.split(b"\nRESUME\n")
    marker = f"SAMPLE {level} 0 ".encode()
    continuation = original[original.index(marker):original.index(f"ENDPOINT {2*level} ".encode())]
    require(resumed[:resumed.rindex(b"MATCH ")] == continuation, "continuation")
    lines = original.splitlines()
    sm = [s.split() for s in lines if s.startswith(b"SMOOTH ")]
    tf = [s.split() for s in lines if s.startswith(b"TRANSFERS ")]
    require(len(sm) == len(tf) == 2*level, "clock record count")
    for i, (q, f) in enumerate(zip(sm, tf, strict=True)):
        expect = (4, 128, 320) if gas == 4 else (5, 512, 4352)
        require((int(q[2]), int(q[3]), int(f[4])) == expect, "original counts")
        require(int(q[1]) == int(f[1]) == i and int(f[2]) == 0 and
                int(f[3]) == 3*gas**3 and 0 <= float(q[4]) <= 1e-10, "transfer record")


def load(replay=False):
    if replay:
        from replay import Replay
    meta = json.loads((DATA/"outcome.json").read_bytes())
    require(meta["source"] == SOURCE, "first release")
    raw = DATA/"first.tar.xz"
    require(sha(raw.read_bytes()) == meta["archive"], "first archive")
    rows = {}
    with tarfile.open(raw, "r|xz") as stream:
        def entry(name):
            item = stream.next()
            require(item and item.isfile() and item.name == name, "first record")
            return stream.extractfile(item).read()
        for tag in CASES:
            case = tag.removesuffix("-sub2")
            gas = int(case.split("-g")[1][0])
            for n in ((1, 2) if gas == 4 else (1,)):
                key = f"{case}-{n}"
                trace = entry(key+"/trace.txt")
                info = meta["cases"][key]
                require(sha(trace) == info["trace"] and
                        trace.startswith(f"WAVE {case} {n} ".encode()), "first trace")
                clocks(trace, gas, n)
                if gas == 4:
                    report = entry(key+"/report.json")
                    row = json.loads(report)
                    require(info["status"] == "passed" and sha(report) == info["report"]
                            and row["trace"] == info["trace"] and row["case"] == case
                            and row["level"] == n and row["entropy_decreases"] == 0
                            and max(row["errors"].values()) <= 1e-10, "first report")
                    check_initial(case, row["initial"])
                    rows[key] = row
                else:
                    require(info["status"] == "failed" and info["reason"] == "two gas clocks",
                            "failed clock requirement")
                if replay:
                    if gas == 4:
                        from archive import compare
                        compare(row, Replay(case, n).measure(trace), key)
                    else:
                        try:
                            Replay(case, n).measure(trace)
                        except ValueError as exc:
                            require(str(exc) == "two gas clocks", "different reason for rejection")
                        else:
                            raise ValueError("first 8³ gas clocks unexpectedly accepted")
        require(stream.next() is None, "additional record")
    require(len(meta["cases"]) == 36 and len(rows) == 24, "coverage")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", action="store_true", help="repeat both pass and failure checks")
    checked = load(parser.parse_args().replay)
    print(len(checked), "passed controls and 12 preserved schedule failures")
