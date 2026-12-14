"""Replay B01 constant-gauge checkpoints and the mean of both Heun stages."""
from fractions import Fraction
import gzip
import hashlib
import json
import math
from pathlib import Path
import struct
import tarfile


ROOT = Path(__file__).resolve().parents[1] / "tests/reference/m2c_oblique_wave"
PREVIOUS = ROOT / "c02-b01-rounded-gauge-incremental-w15-20261207"
PACKET = ROOT / "b01-gauge-20261214"
GUIDE = [k / math.sqrt(14) for k in (1, 2, 3)]
BOOSTS = [(0., 0., 0.), (2., -1., .5), (10., 7., -3.)]
WIDTH = 1 / math.sqrt(14) / 128
TICKS = 1 << 20
LAST = {"standing": 31, "travelling": 32}
LABELS = [f"{wave}-{i}" for wave in LAST for i in range(3)]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(raw):
    return dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())


def words(values):
    return struct.pack("<3d", *values)


def load():
    previous = json.loads((PREVIOUS / "verification.json").read_bytes())
    summary = json.loads((PACKET / "verification.json").read_bytes())
    require(previous["passed"] is True and previous["full_period"] is False
            and summary["prefix"] == digest((PREVIOUS / "verification.json").read_bytes())
            and set(summary["frames"]) == set(LABELS), "prefix or frame inventory")
    path = PREVIOUS / "verified-gauge-audits.tar.gz"
    require(digest(path.read_bytes()) == previous["archive"], "prefix archive")
    frames = {}
    with tarfile.open(path, "r:gz") as archive:
        for label in LABELS:
            prior = archive.extractfile(label + "/review.json").read()
            pin = previous["records"][label]["report"]
            raw = (PACKET / (label + ".json.gz")).read_bytes()
            require(digest(prior) == pin and digest(raw) == summary["frames"][label]["packet"],
                    "changed archive")
            data = frames[label] = json.loads(gzip.decompress(raw))
            saved = json.loads(prior)
            require(data["reviewed_prefix"]["report"] == pin and len(saved["windows"]) == 15
                    and all(data[k] == saved[k] for k in ("wave", "boost", "family", "rounded_family",
                                                           "reference_velocity", "guide", "rounded_rate"))
                    and saved["windows"] == [{k:v for k,v in row.items() if k not in ("clock","intervals")}
                                             for row in data["windows"][:15]], "earlier accepted windows")
    return frames, summary


def replay(label, data):
    wave, number = label.split("-")
    velocity = [x + (g if wave == "standing" else 0.) for x,g in zip(BOOSTS[int(number)], GUIDE)]
    require(data["wave"] == wave and data["boost"] == int(number)
            and data["passed"] is True and data["full_period"] is False
            and data["guide"] == GUIDE and data["reference_velocity"] == velocity
            and len(data["windows"]) == LAST[wave] and data["reviewed_prefix"]["windows"] == 15
            and len(data["comparisons"]) == LAST[wave]-15, "wave, frame and coverage")
    # Use separate binary64 operations as in the actual integrator. Also
    # retain the exact rate from the binary64 inputs for a roundoff check.
    rates, exact = [], []
    for j,k in ((1,2), (2,0), (0,1)):
        rates.append(velocity[j]*GUIDE[k] - velocity[k]*GUIDE[j])
        exact.append(Fraction(velocity[j])*Fraction(GUIDE[k])
                     - Fraction(velocity[k])*Fraction(GUIDE[j]))
    require(words(rates) == words(data["rounded_rate"]), "cross product")
    offset, elapsed, time = [0.]*3, Fraction(0), 0.
    stages = added = 0
    worst = new_worst = roundoff = 0.
    for index,row in enumerate(data["windows"], 1):
        steps = row["intervals"]
        require(row["window"] == index and row["clock"] == dict(start=time, duration=WIDTH, ticks=TICKS)
                and row["end"] == time + WIDTH and 256 <= len(steps) == row["accepted_steps"]
                and words(offset) == words(row["entering_offset"]), "disconnected restart or clock")
        if index > 15:
            compared = data["comparisons"][index-16]
            require((compared["window"],compared["end"]) == (index,row["end"]), "comparison endpoint")
        peak, tick = 0., 0
        for first,last,predictor,corrector in steps:
            require(type(first) is int and type(last) is int and tick == first < last <= TICKS,
                    "accepted clock boundary")
            dt = WIDTH * (last-first) / TICKS
            elapsed += Fraction(dt)
            offset = [q + dt*s for q,s in zip(offset,rates)]
            for mean in (predictor, corrector):
                require(len(mean) == 3 and all(map(math.isfinite,mean)), "invalid magnetic mean")
                peak = max(peak, math.dist(mean, GUIDE)/math.hypot(1.,.1))
            tick = last
        require(tick == TICKS and words(offset) == words(row["accepted_offset"]),
                "incomplete clock or gauge word mismatch")
        error = float(max(abs(Fraction(q)-elapsed*s) for q,s in zip(offset,exact)))
        require(error == row["absolute_offset_roundoff"], "gauge accumulation error")
        require(peak <= 1e-9 and math.isclose(peak, row["max_stage_normalized_mean_drift"],
                                           rel_tol=4e-15), "mean field changed")
        worst = max(worst,peak)
        stages += 2*len(steps)
        if index > 15:
            added += 2*len(steps)
            new_worst = max(new_worst,peak)
            roundoff = max(roundoff,error)
        time = row["end"]
    return dict(windows=len(data["windows"]), stages=stages, added=added, maximum=worst,
                added_maximum=new_worst, added_roundoff=roundoff, end=time)


def check(frames, evidence):
    require(set(frames) == set(LABELS) and evidence["full_period"] is False
            and evidence["passed"] is True, "scope")
    jobs = set()
    for label in LABELS:
        frame = frames[label]
        wave = label.split("-")[0]
        require(frame["comparisons"] == frames[wave+"-0"]["comparisons"], "cross-frame comparisons")
        for row in frame["windows"]:
            require(row["job"].isdigit() and row["job"] not in jobs, "duplicate native record")
            jobs.add(row["job"])
        actual = replay(label, frame)
        expected = evidence["frames"][label]["metrics"]
        for key,value in actual.items():
            require(math.isclose(expected[key],value,rel_tol=4e-15) if key in ("maximum","added_maximum")
                    else expected[key] == value, f"{label} {key}")
    require(len(jobs) == sum(LAST.values())*3, "missing window")
    return len(jobs)


if __name__ == "__main__":
    reports, record = load()
    count = check(reports, record)
    print(f"Verified {count} wave windows and all checkpoint offsets. Full period remains open.")
