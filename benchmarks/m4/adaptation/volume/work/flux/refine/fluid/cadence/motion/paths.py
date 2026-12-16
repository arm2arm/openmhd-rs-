"""Distinguish gas substeps from plane selection at the same gravity cadence."""
import json
import lzma
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from cadence import Wave, kick, plane_speed, require, sha, summary
from check_cadence import DATA as PREVIOUS, checked
from moving import Boxes, coordinate, slab_terms
from replay import Replay

SOURCE = "b9922fcf18fca846c30695a22bd057193377540d"
BINARY = "ca9c92ed792f18726ae38dfcd68f9dd945aa3466ac082f6aaaa1c891fb9e35ff"
GROUPS = tuple(f"{motion}-spectral-g8p16{sample}" for motion in ("drift", "advect", "fluid")
               for sample in ("", "d16"))
# Method, number of four-tick gas cycles and number of paths per H/2.
CLOCKS = {"B": ("sub1", 1, 1), "D": ("hold2", 2, 1), "C": ("sub2", 2, 2)}
REPORTS = "431410a3d9399059f96a5a9421363de52ac07e4cded59f5811dca6e94e6ec2d2"


def velocity(x, gas, h, corrected):
    if corrected:
        return plane_speed(x, gas, h)
    # Columns 1 and 0 are extensive. Weight primitive velocity by volume.
    v = gas[:, 8].reshape(-1, len(x))
    return (v * (gas[:, 1] / gas[:, 0]).reshape(v.shape)).sum(axis=0) / v.sum(axis=0)


class Motion(Wave):
    def __init__(self, group, label):
        require(group in GROUPS and label in CLOCKS, "registered schedule")
        super().__init__(group.replace("advect-", "fluid-") + "-sub2", 2)
        method, self.windows, self.paths = CLOCKS[label]
        self.case = group + "-" + method
        self.corrected = group.startswith("fluid-")

    def initial(self, frame):
        if not self.plane_posts:
            return super().initial(frame)
        values = Replay.initial(self, dict(frame, box=Boxes(self.n, self.m, 0.)))
        box = frame["box"]
        u = velocity(frame["site"][:self.n, 0], frame["gas"], self.dt/self.paths, self.corrected)
        q = .5*(u+np.roll(u, -1))/self.n**2
        rho = frame["gas"][:, 0].reshape(self.shape)/box.volume

        def rate(pd):
            return slab_terms(q, box.slab(pd, box.front), rho, box.gather(pd))[1]
        ideal = -.25/np.pi*np.cos(2*np.pi*coordinate(self.m)[:, 0])
        values.update(sampled_rate=rate(frame["pd"]), analytic_rate=rate(ideal.reshape((self.m,)*3)))
        return values

    def sample(self, i, call):
        if not self.plane_posts or call == 0:
            return super().sample(i, call)
        frame = self.plane_sample(i, call)
        old = self.opening["site"][:self.n]
        new = frame["site"][:self.n]
        h = self.dt/self.paths
        speed = velocity(old[:, 0], kick(self.opening, self.dt)[0], h, self.corrected)
        final = new[:, 3]
        # With one path the final rate must still be the one selected at
        # opening. With two, remove the displacement of the second path.
        measured = (new[:, 0]-old[:, 0])/h - (self.paths-1)*final
        self.check("first path displacement", measured-speed)
        if self.paths == 1:
            self.check("held plane speed", final-speed)
        refresh = np.max(np.abs(final-(old[:, 3] if self.paths == 1 else speed)))
        width = frame["box"].volume*self.n**3
        require(refresh > 1e-10 and width.min() < 1 < width.max(), "missing deformation")
        self.motion.append(dict(min_width=width.min(), max_width=width.max(),
                                min_speed=final.min(), max_speed=final.max(), refresh=refresh,
                                first=(final if self.paths == 1 else measured).tolist()))
        self.swept = (frame["box"].front-self.opening["box"].front)/self.n**2
        self.last = frame["site"]
        return frame


def previous(group, label, raw):
    # Both builds stamp their own joint checkpoint hash after MATCH.
    reports = json.loads(lzma.decompress(checked(PREVIOUS / "reports.json.xz", REPORTS)))
    old = reports[group + "-" + label]
    before, marker, _ = raw.rpartition(b"\nMATCH ")
    require(marker and sha(before + marker + old["digest"].encode() + b"\n") == old["trace"],
            "changed physical history")


def measure(group, label, raw):
    wave = Motion(group, label)
    row = wave.measure(raw)
    values = summary(row)
    require(len(row["intervals"]) == 4 and len(row["divergence"]) == 3, "intervals")
    require(len(row["motion"]) == (4 if wave.plane_posts else 0), "plane samples")
    require(values["min_entropy_change"] >= -1e-10 and values["max_error"] <= 1e-10
            and values["max_slab_error"] <= 1e-12 and values["max_divergence"] <= 1e-10, "gates")
    if label in ("B", "C") and not group.startswith("advect-"):
        previous(group, label, raw)
    start = raw.split(b"\n", 1)[1].split(b"\nSAMPLE 0 1 ", 1)[0]
    return dict(row, opening=sha(start), schedule=label, cycles=4*wave.windows, paths=4*wave.paths)


def compare_group(group, rows):
    require(group in GROUPS and rows.keys() == CLOCKS.keys(), "incomplete comparison")
    require(len({row["opening"] for row in rows.values()}) == 1, "initial states differ")
    for label, (suffix, cycles, paths) in CLOCKS.items():
        row = rows[label]
        require(row["schedule"] == label and row["case"] == group+"-"+suffix and row["level"] == 2
                and row["cycles"] == 4*cycles and row["paths"] == 4*paths, "schedule")
        require(len(row["motion"]) == (0 if group.startswith("drift-") else 4), "missing paths")
    if not group.startswith("drift-"):
        first = rows["B"]["motion"][0]["first"]
        require(len(first) == 8 and first == rows["D"]["motion"][0]["first"], "first velocities")
    b, d, c = (rows[s]["totals"] for s in "BDC")
    return {k: dict(B=b[k], D=d[k], C=c[k], gas=d[k]-b[k], restage=c[k]-d[k])
            for k in ("gd", "total")}
