"""Resume the registered 64³ Drift preflight, sealing one segment at a time."""
import json
import math
import os
from pathlib import Path
import subprocess
import time

import natural
from case import digest, require, values

BINARY = "570447a69da7f1d38fa26217dbf524acb647fb1c50b5090b5d4e3956f9efa282"
MATH = "b5970fa979ca23d5ec0a8020b8e9dd28673e86efc0b8e7d1e3929dc28495a0fa"
SOURCE = "0de1662a253e1eb9ddb235d657f79f85f7836ca9"
SIZE = 512


def events(path, rows):
    """Stop reading before the potentially large terminal cell inventory."""
    with path.open("rb") as stream:
        for line in stream:
            words = line.split()
            if words[0] == b"C03_SNAPSHOT":
                require(int(words[1]) == len(rows) and values(words[4:]) == [1.0], "snapshot")
                return True
            if words[0] == b"LOCAL_EVENT":
                require(len(words) == 28 and int(words[1]) == len(rows) + 1, "event sequence")
                t, rho, p, injection, res, entropy, *budget = values(words[17:])
                previous = values(rows[-1][17:18])[0] if rows else 0.0
                require(previous < t <= 1 and rho > 0 and p > 0, "time or positivity")
                require(int(words[15]) == 0 and injection == entropy == 0, "retry or injection")
                require(abs(res) <= 1e-9 and max(map(abs, budget)) <= 1e-10, "stage residual")
                rows.append(words)
            else:
                require(not rows and words[0] in
                        (b"openmhd-c03-drift-local-steps-v1", b"LOCAL_MODEL"), "header")
    return False


def measure(rows, finished):
    count = max(i for i, row in enumerate(rows, 1) if int(row[4]))
    end = values(rows[count-1][17:18])[0]
    require(len(rows) - count < 16 and (not finished or (count == len(rows) and end == 1)),
            "incomplete terminal clock")
    data = natural.audit(rows[:count], 64**3, 1/384, end, values, require)
    minima, budget, projection, cells, posts, mixed, samples, solves, projections, info = data
    require(info["mixed_intervals"] >= 2 and info["pending_peak"] > 0, "mixed intervals")
    return dict(through_event=count, synchronized_time=end, min_density=minima[0],
                min_pressure=minima[1], budget=budget, projection=projection,
                cells=cells, posts=posts, mixed_posts=mixed, samples=samples, solves=solves,
                projections=projections, intervals=len(info["intervals"]),
                mixed_intervals=info["mixed_intervals"], pending_peak=info["pending_peak"])


def check_segment(path, first, parent, rows):
    log = path.with_suffix(".log")
    trace = path.with_suffix(".trace")
    finished = events(trace, rows)
    timer, marker = log.read_text().splitlines()
    label, seconds = timer.split()
    require(label == "M4_TIMING" and 0 < float(seconds) < math.inf, "timer")
    checkpoint = digest(path)
    require(marker.split() == ["LOCAL_CHECKPOINT", str(first), str(len(rows)), str(int(finished)),
                                str(path.stat().st_size), checkpoint, parent], "checkpoint ancestry")
    require(0 < len(rows) - first <= SIZE and (finished or len(rows) == first + SIZE), "count")
    return dict(name=path.name, first=first, last=len(rows), parent=parent, checkpoint=checkpoint,
                trace=digest(trace), log=digest(log), solver_seconds=float(seconds),
                time=values(rows[-1][17:18])[0], finished=finished, metrics=measure(rows, finished))


def main():
    report = json.loads(Path("result.json").read_bytes())
    config = report["config"]
    frame = config["frame"]
    require(frame in ("fixed", "rigid-rest") and config["source"] == SOURCE, "source or frame")
    require(digest("driver") == config["binary_sha256"] == BINARY
            and digest("lib/libm.so.6") == config["math_sha256"] == MATH, "release")
    lib = Path("lib").absolute()
    env = dict(os.environ, LD_LIBRARY_PATH=str(lib), RAYON_NUM_THREADS="32", OPENMHD_M4_TIMING="1")
    mapped = subprocess.check_output(["ldd", "./driver"], env=env, text=True)
    require(str(lib / "libm.so.6") in mapped and "not found" not in mapped
            and len(os.sched_getaffinity(0)) >= 32, "runtime")
    base = ["./driver", "--projected-initial-v1", "--cartesian-drift-hlld-v1", "--mhd-local-steps-v1"]
    fixture = ["periodic-orszag-tang-v1", "64", "32", frame, "1.0", "384"]
    direct, partial, resumed = report["commands"]
    require(report["restart_equal"] and report["pending_after_2"] > 0
            and direct["args"] == base + ["segment"] + fixture + ["16", "direct"]
            and direct["checkpoint"] == digest("direct") == digest("resumed") == resumed["checkpoint"]
            and partial["checkpoint"] == digest("partial")
            and Path("direct.trace").read_bytes() == (
                Path("partial.trace").read_bytes() + Path("resumed.trace").read_bytes()),
            "preflight restart")
    rows = []
    require(not events(Path("direct.trace"), rows) and len(rows) == 16, "preflight trace")
    measure(rows, False)
    parent, prior = direct["checkpoint"], "direct"
    progress = dict(config=config, preflight=digest("result.json"), segments=[])
    dest = Path("progress.json")
    require(not dest.exists(), "preserve existing run")
    while True:
        path = Path(f"checkpoint-{len(progress['segments']):04d}")
        require(not path.exists() and digest(prior) == parent, "checkpoint input")
        args = base + ["resume"] + fixture + [str(SIZE), prior, path.name]
        start = time.monotonic()
        with path.with_suffix(".trace").open("xb") as out, path.with_suffix(".log").open("xb") as log:
            subprocess.run(args, stdout=out, stderr=log, env=env, check=True)
        elapsed = time.monotonic() - start
        segment = check_segment(path, len(rows), parent, rows)
        segment.update(args=args, wall_seconds=elapsed)
        progress["segments"].append(segment)
        temp = dest.with_suffix(".tmp")
        temp.write_text(json.dumps(progress, indent=2, allow_nan=False) + "\n")
        temp.replace(dest)
        print(path.name, segment["last"], segment["time"], round(elapsed, 2), flush=True)
        if segment["finished"]:
            return
        parent, prior = segment["checkpoint"], path.name


if __name__ == "__main__":
    main()
