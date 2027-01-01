"""Manufactured controls, independent of any captured trajectory."""
from dataclasses import replace
import sys

from controls import D, U, P, mixture
from jump import COUNT, fit, mismatch, pressure, remap, transport
from piece import TOL, check


def exact(location, boost):
    return [mixture(min(1., max(0., location-i)), boost) for i in range(24)]


def path(boost):
    mass, dt = 1/64, 1/(8*64*16)
    initial = exact(8., boost)
    current = fit(initial)
    mapped = remap(initial, current, mass)
    count, losses, peak = 0, 0, 0.
    for step in range(1, 129):
        expected = 8+step/64
        ids = exact(expected, boost)
        moved = current.advance(dt/mass)
        fitted = fit(ids, moved)
        record = remap(ids, fitted, mass)
        values = mismatch(mapped, record, [boost]*(COUNT+1))
        peak = max(peak, transport(current, moved, mass, dt), fitted.residual, record["closure"],
                   values["power_error"], abs(fitted.location-expected), abs(fitted.flux-2),
                   abs(fitted.up.p-U.p), abs(fitted.down.p-D.p), abs(fitted.up.u-U.u-boost),
                   abs(fitted.down.u-boost))
        for i in current.indexes:
            a, b = current.layer(i), fitted.layer(i)
            peak = max(peak, abs(b.k-ids[i].k))
            p, why, heat = pressure(current, moved, i, a, b)
            peak = max(peak, abs(heat-b.e+a.e))
            if p is not None and heat > TOL:
                peak = max(peak, abs(p-P))
                count += 1
            if why == "reversible" and heat > TOL:
                losses += 1
        # Update the persistent boundary after each transition.
        current, mapped = fitted, record
    check(peak <= TOL and count+losses == 128 and losses > 0 and count > 0, "sharp control")
    return count, losses, peak


def run(tag):
    if tag == "sharp":
        print("PASS sharp", path(0.))
    elif tag == "translation":
        left, right = path(-3.), path(5.)
        check(left[:2] == right[:2], "translated entropy decisions")
        print("PASS translation", left, right)
    elif tag == "transfer":
        mass = 1/64
        values = exact(8.5, 0.)
        j = fit(values)
        before = remap(values, j, mass)
        a, b = j.lo+2, j.lo+3
        values[a] = replace(values[a], e=values[a].e+.125)
        values[b] = replace(values[b], e=values[b].e-.125)
        after = remap(values, j, mass)
        changes = mismatch(before, after, [0.]*(COUNT+1))
        check(abs(changes["power_error"]-.125*mass) <= TOL and changes["impulse"] <= TOL,
              "heat transport without pressure impulse")
        print("PASS transfer", changes)
    elif tag == "reject":
        for data in ([D]*24, [U]*24, exact(8., 0.)[::-1], [D]*9, [U]*12+[D]*12):
            try:
                fit(data)
            except ValueError:
                continue
            raise ValueError("false positive")
        print("PASS reject")
    else:
        raise ValueError(tag)


if __name__ == "__main__":
    run(sys.argv[1])
