"""Entropy and moving-face contrasts on independently verified material histories.

Compare scales at matched j/clock (j and 2j across the two clocks). Initial
labels, not final widths, define nested material groups across grids. The
two central layers therefore span different amounts of gas on each grid.
"""
from collections import Counter
import math
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
if (HERE.parent/"material.py").is_file():
    sys.path[:0] = [str(HERE.parent), str(HERE.parent/"collision")]
import material as m
import front


FOLD = .4
RETAIN = ("reason", "face", "x", "log_pressure_drop", "density_ok", "velocity_ok")


def layers(gas):
    """Use actual moving widths, conserved masses and linear-element means."""
    h = m.widths([u.x for u in gas])
    cells = []
    for i, (u, w) in enumerate(zip(gas, h)):
        m.require(all(map(math.isfinite, (u.x, u.q, u.m, w, u.p, u.rho, u.entropy)))
                  and min(w, u.m, u.p, u.rho, u.entropy) > 0,
                  "unordered gas or invalid profile")
        rho = u.m/w
        k = u.p/rho**m.GAMMA
        m.check((w,), (u.h,), "layer width")
        m.check((rho, k/m.K0), (u.rho, u.entropy/m.K0), "gas profile", 1e-10)
        cells.append(front.Cell(u.x, u.x+w, rho, u.p, k, (u.q+gas[(i+1) % len(gas)].q)/2))
    return cells


def statistics(cells, masses):
    mass = math.fsum(masses)
    ratios = [u.p/(m.K0*u.rho**m.GAMMA) for u in cells]
    terms = [v*math.log(r) for v, r in zip(masses, ratios)]
    integral = math.fsum(terms)
    mid = len(cells)//2
    central = ratios[mid-1:mid+1]
    pressure = math.fsum(u.p*(v/u.rho) for v, u in zip(masses, cells))
    floor = m.K0*math.fsum(v*u.rho**(m.GAMMA-1) for v, u in zip(masses, cells))
    return dict(log_k_integral=integral, mean_log_k=integral/mass,
                positive=math.fsum(t for t in terms if t > 0)/mass,
                negative=math.fsum(t for t in terms if t < 0)/mass,
                below_mass=math.fsum(v for v, r in zip(masses, ratios) if r < 1-1e-10)/mass,
                minimum_k=min(ratios), minimum_i=ratios.index(min(ratios)),
                central_ratios=central, central_k=math.fsum(central)/2,
                thermal_ratio=pressure/floor, peak=max(u.rho for u in cells)/m.GAS)


def timing(scales, gaps):
    """Signed separation of persistent DM labels N/2 ± 1, without sorting after a fold."""
    m.require(len(scales) == len(gaps) > 0 and scales[0] <= FOLD and gaps[0] > 0
              and all(math.isfinite(d) for d in gaps)
              and all(a < b for a, b in zip(scales, scales[1:])), "clock or initial DM order")
    pre = max(j for j, a in enumerate(scales) if a <= FOLD)
    for j, (x, y) in enumerate(zip(gaps, gaps[1:])):
        if x > 0 >= y:
            a, b = scales[j:j+2]
            return pre, a+(b-a)*x/(x-y), dict(step=j, next_step=j+1, a=a, next_a=b, gap=x, next_gap=y)
    return pre, None, None


def candidate(cells, sign):
    """Same stencil as front.candidate, without a prescribed position or wave speed."""
    mid = len(cells)//2
    half = cells[mid:] if sign > 0 else cells[mid-1::-1]
    drops = [math.log(a.p/b.p) for a, b in zip(half, half[1:])]
    k = drops.index(max(drops))+1
    if drops[k-1] <= 0:
        return dict(reason="no_drop", x=None, face=None, log_pressure_drop=None)
    face = mid+sign*k
    point = dict(face=face, x=cells[face].x, log_pressure_drop=drops[k-1])
    if k < 3 or len(half)-k < 3:
        return dict(point, reason="insufficient_cells")

    def outward(pair):
        return [(u.rho, u.p, u.k, sign*u.q) for u in pair]

    return dict(point, **front.jump(outward(half[k-3:k-1]), outward(half[k+1:k+3])))


def measure(states, n, clock, end):
    """Summarize every post-fold sample. An empty screen means no post-fold observations."""
    m.require(n in m.SIDES and clock in (192, 384) and end in (98, 128, 192)
              and len(states) == end*clock//192+1, "profile inventory")
    masses = [u.m for u in states[0].gas]
    m.check((math.fsum(masses),), (m.GAS,), "gas mass")
    scales, gaps, snapshots, track, both = [], [], [], [], []
    counts = {name: Counter() for name, _ in front.SIDES}
    last = None
    for j, state in enumerate(states):
        m.check((state.a,), (m.A0*2.5**(j/clock),), "profile epoch")
        m.require(len(state.gas) == len(state.dm) == n and [u.m for u in state.gas] == masses
                  and all(math.isfinite(p.x) for p in state.dm),
                  "material inventory")
        scales.append(state.a)
        gaps.append(state.dm[n//2+1].x-state.dm[n//2-1].x)
        gas = layers(state.gas)
        snapshots.append(dict(step=j, a=state.a, **statistics(gas, masses)))
        if state.a > FOLD:
            last = {name: candidate(gas, sign) for name, sign in front.SIDES}
            row = dict(step=j, a=state.a)
            for name, result in last.items():
                counts[name][result["reason"]] += 1
                row[name] = {k: result[k] for k in RETAIN if k in result}
            track.append(row)
            if all(result["reason"] == "possible" for result in last.values()):
                both.append(j)
    pre, reversal, bracket = timing(scales, gaps)
    low = min(snapshots, key=lambda s: s["minimum_k"])
    return dict(initial=snapshots[0], pre_fold=snapshots[pre], final=snapshots[-1],
                pre_reversal=snapshots[bracket["step"]] if bracket else None,
                reversal_a=reversal, reversal_bracket=bracket,
                worst=dict(step=low["step"], a=low["a"], i=low["minimum_i"], ratio=low["minimum_k"]),
                screen=dict(frames=len(track), counts={k: dict(v) for k, v in counts.items()},
                            track=track, simultaneous_steps=both, last=last))
