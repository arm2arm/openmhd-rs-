"""Recompute the #105 two-step integration check from the captured binary64 words."""
import gzip
import hashlib
import json
import math
import struct
from pathlib import Path


ARCHIVE = Path(__file__).resolve().parents[3] / "tests/reference/m2_hlld_control"
PREFIX = "openmhd-c03-projected-initial-"
END = 1 / 4096


def require(condition, label):
    if not condition:
        raise ValueError(label)


def numbers(words):
    values = [struct.unpack(">d", bytes.fromhex(word))[0] for word in words]
    require(all(map(math.isfinite, values)), "nonfinite state")
    return values


def review(data, fixture, motion, candidate):
    lines = data.decode("ascii").splitlines()
    schema = PREFIX + ("hlld-weight-one-" if candidate else "") + "evolution-v1"
    require(lines[0].split()[:6] == [schema, fixture, "8", "1", motion, "2"], "profile")
    require(numbers(lines[1].split()[1:4]) == [END, END/2, 5/3], "end, cap, gamma")
    stages = []
    for i, line in enumerate(lines[2:6]):
        row = line.split()
        require(row[:3] == ["STAGE", str(1 + i//2), ("predictor", "corrector")[i % 2]],
                "stage identity")
        v = numbers(row[6:])
        require(len(v) == 17 and v[:3] == [i//2 * END/2, (i//2+1) * END/2, END/2]
                and v[2] <= v[3] and min(v[7:9]) > 0, "CFL, time and positivity")
        stages.append(v)
    snap = lines[6].split()
    require(snap[:3] == ["C03_SNAPSHOT", "2", "512"] and numbers(snap[4:]) == [END]
            and lines[-1] == "END_SNAPSHOT 2", "terminal clock")
    cells = {}
    for line in lines[7:-1]:
        row = line.split()
        if row[0] == "POLYGON":
            require(len(row) == 9 + 3*int(row[8]), "polygon length")
            continue
        require(row[0] == "CELL" and row[1] not in cells and len(row) == 29, "cell layout")
        values = numbers(row[5:])
        require(values[6] == 1/512 and min(values[19:21]) > 0, "cell volume and positivity")
        cells[row[1]] = values
    require(len(cells) == 512 and len(lines) == 8 + 512 + 2*int(snap[3]), "snapshot coverage")
    return dict(min_density=min(v[7] for v in stages), min_pressure=min(v[8] for v in stages),
                max_projection_residual=max(v[4] for v in stages),
                max_absolute_integral_change=[
                    max(abs(v[j] - stages[0][j]) for v in stages) for j in range(9, 14)],
                divergence_rms={
                    name: math.sqrt(math.fsum(v[6] * v[j]**2 for v in cells.values()))
                    for j, name in enumerate(("cell_ls", "face_mean", "face_limited"), 21)})


def main():
    records = json.loads((ARCHIVE / "provenance.json").read_text())
    cases, builds = records["cases"], records["builds"]
    require(len(cases) == len({row["uuid"] for row in cases.values()}) == 17, "workflow count")

    def read(key):
        row = cases[key]
        build = builds[row["parent"]]
        data = gzip.decompress((ARCHIVE / row["file"]).read_bytes())
        require(build["passed"] and row["binary_sha256"] == build["binary_sha256"]
                and row["source"] == build["source"]
                and row["stdout"] == hashlib.sha256(data).hexdigest(), key + " provenance")
        return data

    report = {}
    for tag, fixture in (("vortex", "periodic-orszag-tang-v1"), ("blast", "periodic-blast-v1")):
        for motion in ("fixed", "rigid-rest"):
            key = "check-" + tag + "-" + motion
            base, old, full, literal = (read(key + "-" + name)
                                         for name in ("baseline", "old", "new", "literal"))
            require(base == old, "default regression")
            require(full.split(b" ", 1)[1] == literal.split(b" ", 1)[1], "weight-one comparison")
            report[key] = dict(baseline=review(base, fixture, motion, False),
                               full_hlld=review(full, fixture, motion, True),
                               changes_solution=base.split(b"\n", 1)[1] != full.split(b"\n", 1)[1])
    key = "check-vortex-fixed-restart"
    require(read(key) == read("check-vortex-fixed-new"), "restart trajectory")
    first, wrong, last = cases[key]["commands"]
    require(first["code"] == last["code"] == 0 and wrong["code"] != 0
            and "checkpoint belongs to a different C03 evolution case" in wrong["stderr"],
            "cross-profile resume")
    print(json.dumps(dict(passed=True, workflows=len(cases), measurements=report),
                     indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
