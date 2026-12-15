"""Replay the three force and gas schedules at the original 8³ plane wave."""
import csv
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from moving import Wave, kick, plane_speed, require
from archive import compare, sha
from review import DATA as PREVIOUS, summary

SOURCE = "526debbfc16dd17f9c4b1ab9eb7e4428da96dd75"
GROUPS = tuple(f"{motion}-spectral-g8p16{dense}"
               for motion in ("drift", "fluid") for dense in ("", "d16"))
SCHEDULES = {"A": (1, 2), "B": (2, 1), "C": (2, 2)}


class SingleWindow(Wave):
    """Reuse the spectral replay and check motion over exactly one mixed window."""

    def __init__(self, group):
        require(group in GROUPS, "registered group")
        super().__init__(group + "-sub2", 2)
        self.case = group + "-sub1"
        self.windows = 1

    def initial(self, frame):
        # The analytic plane rates use the duration of a gas window.
        # Evaluate them on B's initial state with the same H/2 window as A.
        reference = Wave(self.case.removesuffix("-sub1") + "-sub2", 1)
        result = reference.initial(frame)
        self.errors.update(reference.errors)
        return result

    def sample(self, i, call):
        if not self.plane_posts or call == 0:
            return super().sample(i, call)
        frame = self.plane_sample(i, call)
        old = self.opening["site"][:self.n]
        new = frame["site"][:self.n]
        gas, _ = kick(self.opening, self.dt)
        speed = plane_speed(old[:, 0], gas, self.dt)
        self.check("selected plane speed", new[:, 3] - speed)
        self.check("single-window displacement", (new[:, 0] - old[:, 0]) / self.dt - speed)
        refresh = np.max(np.abs(speed - old[:, 3]))
        widths = frame["box"].volume * self.n**3
        require(refresh > 1e-10 and widths.min() < 1 < widths.max(), "missing deformation")
        self.motion.append(dict(min_width=widths.min(), max_width=widths.max(),
                                min_speed=speed.min(), max_speed=speed.max(), refresh=refresh))
        self.swept = (frame["box"].front - self.opening["box"].front) / self.n**2
        self.last = frame["site"]
        return frame


def previous(row, values):
    raw = (PREVIOUS / "measurements.csv").read_bytes()
    meta = json.loads((PREVIOUS / "checks.json").read_bytes())
    require(sha(raw) == meta["csv"], "previous measurement checksum")
    key = f'{row["case"]}-{row["level"]}'
    old, = [r for r in csv.DictReader(raw.decode().splitlines()) if r["case_level"] == key]
    old.pop("case_level")
    for field, value in old.items():
        compare(float(value), values[field], key + " " + field)


def measure(group, schedule, raw):
    require(group in GROUPS and schedule in SCHEDULES, "unregistered comparison")
    level, windows = SCHEDULES[schedule]
    wave = SingleWindow(group) if windows == 1 else Wave(group + "-sub2", level)
    row = wave.measure(raw)
    values = summary(row)
    require(len(row["intervals"]) == 2 * level and len(row["divergence"]) == 3, "intervals")
    require(len(row["motion"]) == (2 * level if wave.plane_posts else 0), "plane samples")
    require(values["min_entropy_change"] >= -1e-10 and values["max_error"] <= 1e-10
            and values["max_slab_error"] <= 1e-12 and values["max_divergence"] <= 1e-10, "gates")
    if schedule in ("A", "C"):
        previous(row, values)
    # Include the initial gas and particle states, force samples and (when
    # present) moving sites. The driver header contains the different clocks.
    initial = raw.split(b"\n", 1)[1].split(b"\nSAMPLE 0 1 ", 1)[0]
    return dict(row, opening=sha(initial), schedule=schedule, windows=windows * 2 * level)


def compare_group(rows):
    require(rows.keys() == SCHEDULES.keys(), "incomplete comparison")
    require(len({row["case"].rsplit("-", 1)[0] for row in rows.values()}) == 1, "mixed groups")
    require(len({row["opening"] for row in rows.values()}) == 1, "initial states differ")
    for name, (level, count) in SCHEDULES.items():
        row = rows[name]
        require(row["schedule"] == name and row["level"] == level
                and row["case"].endswith(f"-sub{count}") and row["windows"] == 2 * level * count, "incorrect schedule")
    a, b, c = (rows[s]["totals"] for s in "ABC")
    return {key: dict(A=a[key], B=b[key], C=c[key], gravity=b[key] - a[key],
                      gas_and_motion=c[key] - b[key]) for key in ("gd", "total")}
