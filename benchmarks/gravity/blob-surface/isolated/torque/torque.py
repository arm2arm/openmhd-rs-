#!/usr/bin/env python3
"""Read the native momentum split in lockstep with the independent gas and work audit."""
import argparse
from collections import Counter
import json
from math import fsum, isfinite
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
if (HERE.parent/"isolated.py").is_file():
    sys.path.insert(0, str(HERE.parent))
import isolated
from isolated import EPS, LIMIT, ZERO, numbers, require, surface
import specific


TERMS = ("advection", "gas_pressure", "magnetic_pressure", "tension", "diffusion")
PARTS = ("polar", "side", "arm")
STAGES = ("old", "predictor")
FAN = {"star_l", "star_r", "double_l", "double_r"}
PURE = FAN | {"upwind_l", "upwind_r"}
BLEND = {"blend_"+k for k in FAN}
RATE_LIMIT = 1e-12


def experiment(seed, spin, n, steps):
    require(seed in isolated.SEEDS and spin in isolated.SPINS
            and n in (8, 16) and steps in (32, 64), "unregistered torque history")
    return surface.Grid(n, steps, 1/(8*steps), cube=True)


def geometry(grid, key):
    """Normal in the recorded chart and signed arms multiplying each outgoing flux."""
    lo, hi, *image = key
    a, b = grid.arms[lo], grid.arms[hi]
    delta = tuple(grid.n*(y+lift-x) for x, y, lift in zip(a, b, image))
    require(sum(v*v for v in delta) == 1, "wrong periodic image")
    axis = next(k for k, v in enumerate(delta) if v)
    left, right = lo in grid.regions["core"], hi in grid.regions["core"]
    arms = {}
    if left or right:
        require(not any(image), "seam at the core")
        centre = surface.mul(.5, surface.add(a, b))
        if left != right:
            arms["polar" if axis == 2 else "side"] = surface.mul(1 if right else -1, centre)
        # Each owner contributes −(dx/2)n times its sign −1, or +(dx/2)n times +1.
        arms["arm"] = surface.mul((int(left)+int(right))/(2*grid.n), delta)
    return axis, delta[axis], arms


def sample(words, expected, axis, sign, guide):
    """Check all three momentum components, including faces far outside the cube."""
    require(len(words) == 17 and len(expected) == 3, "stage width")
    branch = words[0]
    weight, *values = map(float, words[1:])
    require(0 <= weight <= 1 and all(map(isfinite, values)) and all(map(isfinite, expected)),
            "nonfinite or invalid stage")
    require((branch in FAN and weight == 1) or (branch in BLEND and 0 < weight < 1)
            or (branch == "hll" and weight == 0) or (branch == "fallback" and weight > 0)
            or branch in ("upwind_l", "upwind_r"), "inconsistent HLLD weight or branch")
    vectors = tuple(zip(*[iter(values)]*3))
    _, gas, pressure, tension, jump = vectors
    require(branch not in PURE or jump == ZERO, "spurious HLL jump")
    require(all(abs(gas[k]) <= RATE_LIMIT and abs(pressure[k]) <= RATE_LIMIT
                for k in range(3) if k != axis), "transverse pressure")
    if not guide:
        require(pressure == tension == ZERO and "double_" not in branch, "zero-field stress or wave")
    # Both HLL samples and all fan states have the same normal field.
    # Mixing preserves |T|² <= -2 (Pmag·n) (T·n), with equality for one state.
    p, t = sign*pressure[axis], sign*tension[axis]
    norm, bound = fsum(x*x for x in tension), -2*p*t
    tol = 1e-12*max(p*p, norm, bound)
    require(p >= 0 and t <= 0 and isfinite(norm) and isfinite(bound)
            and norm-bound <= tol and (branch not in PURE or abs(norm-bound) <= tol),
            "magnetic stress inconsistent with field")
    error = max(abs(fsum(v)-q) for v, q in zip(zip(*vectors), expected))
    require(error <= RATE_LIMIT, "stage momentum discrepancy")
    return branch, weight, vectors, error


class Stage:
    def __init__(self):
        self.counts = Counter()
        self.bounds = {}
        self.max_error = 0.
        self.sums = {part: {term: [] for term in TERMS} for part in PARTS}

    def face(self, words, expected, geom, guide, dt):
        axis, sign, arms = geom
        branch, weight, vectors, error = sample(words, expected, axis, sign, guide)
        self.counts[branch] += 1
        low, high = self.bounds.get(branch, (weight, weight))
        self.bounds[branch] = (min(low, weight), max(high, weight))
        self.max_error = max(self.max_error, error)
        for part, (x, y, _) in arms.items():
            for term, (u, v, _) in zip(TERMS, vectors):
                self.sums[part][term].append(.5*dt*(x*v-y*u))

    def result(self, grid):
        require(sum(self.counts.values()) == len(grid.faces)*grid.steps, "missing stage samples")
        totals = {part: {term: fsum(values) for term, values in row.items()}
                  for part, row in self.sums.items()}
        return dict(branches=dict(self.counts), omega=self.bounds,
                    max_rate_error=self.max_error, integrated=totals)


def reconcile(stages, kicks, core):
    """Keep angular increments and the signed changes of specific spin distinct."""
    original = specific.decompose(core)
    scale = core["final"]["mass"]*original["j0"]
    integrated = {part: {term: fsum(stages[k]["integrated"][part][term] for k in STAGES)
                         for term in TERMS} for part in PARTS}
    face = fsum(v for part in ("polar", "side") for v in integrated[part].values())
    arm = fsum(integrated["arm"].values())
    body = fsum(kicks.values())
    actual = core["final"]["lz"]-core["initial"]["lz"]
    errors = {k: abs(v-core[k+"_torque"][2]) for k, v in
              (("face", face), ("arm", arm), ("body", body))}
    errors["total"] = abs(fsum((face, arm, body))-actual)
    require(max(errors.values()) < LIMIT*abs(scale), "integrated torque discrepancy")
    terms = {term: fsum(integrated[part][term] for part in PARTS)/scale for term in TERMS}
    terms.update(body=body/scale, mass=original["terms"]["mass"])
    residual = abs(fsum(terms.values())-original["measured"])
    require(residual < LIMIT, "specific spin discrepancy")
    return dict(scale=scale, stages=stages, kicks=kicks, integrated=integrated, absolute_error=errors,
                terms=terms, residual=residual, measured=original["measured"])


def check_weights(faces, weights, cells):
    """For w_ij=min(a_i,a_j), the maximum incident w gives a feasible a."""
    require(len(weights) == len(faces), "weight inventory")
    incident = [0.]*cells
    for (lo, hi, *_), w in zip(faces, weights):
        incident[lo] = max(incident[lo], w)
        incident[hi] = max(incident[hi], w)
    require(all(min(incident[f[0]], incident[f[1]]) == w for f, w in zip(faces, weights)),
            "weights cannot arise from the cell stencil")


class Coupled(isolated.Native):
    """The existing isolated reader still validates every surface record and cell."""
    def __init__(self, faces, momentum, seed, spin, grid):
        super().__init__(faces)
        self.momentum = isolated.Native(momentum)
        self.guide = seed == "guide"
        self.grid = grid
        prefix = ["TORQUE_V1", "kinetic", seed, spin, str(grid.n), str(grid.steps)]
        require(numbers(self.momentum, prefix, 2) == (grid.dt, EPS), "torque clock or softening")
        self.geometry = {key: geometry(grid, key) for key in grid.faces}
        self.stages = [Stage(), Stage()]
        self.kicks = {"opening": [], "closing": []}
        self.weights = [[], []]
        self.frame = None
        self.step = 0
        self.complete = False

    def readline(self):
        line = super().readline()
        # The underlying surface parser splits on arbitrary whitespace. A
        # noncanonical marker must never bypass the paired momentum check.
        tag = line.split(maxsplit=1)
        require(not self.complete and tag and line.startswith(tag[0]+" "), "surface marker")
        if line.startswith("C "):
            parts = line.split()
            i = int(parts[1])
            if i in self.grid.regions["core"]:
                m, gx, gy = map(float, (parts[6], parts[14], parts[15]))
                x, y, _ = self.grid.arms[i]
                kick = .5*self.grid.dt*m*(x*gy-y*gx)
                if self.frame < self.grid.steps:
                    self.kicks["opening"].append(kick)
                if self.frame > 0:
                    self.kicks["closing"].append(kick)
        elif line.startswith("FRAME "):
            self.frame = int(line.split()[1])
            if self.frame:
                for weights in self.weights:
                    check_weights(self.grid.faces, weights, self.grid.n**3)
                    weights.clear()
        elif line.startswith("STEP "):
            self.step += 1
            numbers(self.momentum, ["STEP", str(self.step)], 0)
        elif line.startswith("F "):
            parts = line.split()
            key = tuple(map(int, parts[1:6]))
            dual = self.momentum.readline().split()
            require(len(dual) == 40 and dual[:6] == parts[:6], "momentum face key or width")
            geom = self.geometry[key]
            for i, stage in enumerate(self.stages):
                start, q = 6+17*i, 7+5*i
                words = dual[start:start+17]
                expected = tuple(map(float, parts[q:q+3]))
                stage.face(words, expected, geom, self.guide, self.grid.dt)
                self.weights[i].append(float(words[1]))
        elif line.startswith("END "):
            numbers(self.momentum, ["END", str(self.grid.steps)], 0)
            require(self.step == self.grid.steps and not self.momentum.read(1), "torque trailer")
            self.complete = True
        return line

    def result(self, core):
        require(self.complete, "unverified torque trailer")
        stages = {name: stage.result(self.grid) for name, stage in zip(STAGES, self.stages)}
        require(all(len(v) == self.grid.steps*len(self.grid.regions["core"])
                    for v in self.kicks.values()), "kick inventory")
        return reconcile(stages, {k: fsum(v) for k, v in self.kicks.items()}, core)


def reduce_case(seed, spin, n, steps, log, faces, work, momentum):
    grid = experiment(seed, spin, n, steps)
    name = f"kinetic-{seed}-{spin}"
    with faces.open("rb") as a, work.open("rb") as b, momentum.open("rb") as c:
        left, right = Coupled(a, c, seed, spin, grid), isolated.Native(b)
        row = isolated.ledgers("kinetic", seed, spin, grid, left, right)
        torque = left.result(row["regions"]["core"])
    lines = surface.link_stdout(log, name, row, prefix="isolated")
    failed = isolated.diagnostics(row, lines, grid, "kinetic", seed, spin)
    row.update(schema="blob-torque-v1", name=name, rule="kinetic", spin=spin, side=n, steps=steps,
               dt=grid.dt, time=steps*grid.dt, cells=n**3, faces_per_step=len(grid.faces),
               sha256=left.digest.hexdigest(), work_sha256=right.digest.hexdigest(),
               momentum_sha256=left.momentum.digest.hexdigest(), torque=torque,
               limit=LIMIT, rate_limit=RATE_LIMIT, passed=not failed, failed=failed)
    return row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("seed", choices=isolated.SEEDS)
    parser.add_argument("spin", choices=isolated.SPINS)
    parser.add_argument("n", type=int, choices=(8, 16))
    parser.add_argument("steps", type=int, choices=(32, 64))
    for arg in ("log", "faces", "work", "momentum"):
        parser.add_argument(arg, type=Path)
    try:
        row = reduce_case(**vars(parser.parse_args()))
        print(json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False))
    except (ValueError, KeyError, TypeError, IndexError, OSError, ArithmeticError) as exc:
        parser.exit(2, f"invalid torque history: {exc}\n")
    sys.exit(0 if row["passed"] else 1)
