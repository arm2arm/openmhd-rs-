"""Exact source of K=P/rho^gamma along prescribed linear material drifts."""
from math import expm1, fsum, isfinite, log1p


ALPHA = 2/3
LIMIT = 1e-10


def require(good, label):
    if not good:
        raise ValueError(label)


def sources(m, h0, h1, drift):
    """Return the accepted and continuous-drift increments of the entropy proxy K."""
    require(all(isfinite(v) and v > 0 for v in (m, h0, h1, drift)), "invalid material path")
    if h1 >= h0:
        return 0., 0.
    z = -log1p((h1-h0)/h0) if h1 > .5*h0 else log1p((h0-h1)/h1)
    speed = (h0-h1)/drift
    exact = speed**2 * (h0/m)**ALPHA * -expm1(-ALPHA*z)
    # Evaluate the discrete heat source independently, before the final
    # conversion from internal energy to K. Keep the ratio bounded near h1=0.
    heat = 2*m*speed**2*((h0-h1)/(h0+h1))
    accepted = 2*ALPHA*(h1/m)**ALPHA*heat / (m*(1+(h1/h0)**ALPHA))
    require(isfinite(accepted) and isfinite(exact) and 0 <= accepted <= exact*(1+1e-12),
            "invalid compression source")
    return accepted, exact


def corrected(before, after, offset, drift, k0):
    """The offset is advected by material label. The observed trajectory is unchanged."""
    require(before.m == after.m and all(isfinite(x) and x > 0 for x in
            (before.entropy, after.entropy, k0)) and isfinite(offset), "changed label or entropy")
    accepted, exact = sources(before.m, before.h, after.h, drift)
    error = abs(fsum([after.entropy, -before.entropy, -accepted])) / max(k0, after.entropy)
    require(error <= LIMIT, "recorded K change disagrees with thermal update")
    offset = fsum((offset, exact, -accepted))
    new_k = after.entropy+offset
    require(isfinite(new_k) and new_k > 0, "invalid corrected K")
    return offset, accepted, exact, error


def four_way(masses, widths, drifts):
    """Measure two child layers over two consecutive drifts on the same path."""
    require(len(masses) == 2 and len(widths) == 3 and all(len(w) == 2 for w in widths)
            and len(drifts) == 2, "expected two children over two drifts")
    total = fsum(masses)

    def evaluate(m, triple):
        a, b, c = triple
        first = sources(m, a, b, drifts[0])[1]
        second = sources(m, b, c, drifts[1])[1]
        return fsum((first, second)), sources(m, a, c, fsum(drifts))[1]

    children = [evaluate(m, path) for m, path in zip(masses, zip(*widths))]
    fine, chord = [fsum(m*v for m, v in zip(masses, column))/total for column in zip(*children)]
    merged, both = evaluate(total, [fsum(w) for w in widths])
    return dict(children=fine, chord=chord, merged=merged, merged_chord=both,
                interaction=fsum((both, -chord, -merged, fine)))


def accounting(recorded, exact, table):
    """Separate changing the sampling of one path from changing the path itself."""
    require(set(recorded) == set(exact) == {"64-384", "128-384", "128-768"}, "path inventory")
    baseline = "128-768"
    scale = max(1., *(abs(x) for x in (*recorded.values(), *exact.values(), *table.values())))
    require(isfinite(scale) and abs(exact[baseline]-table["children"]) <= LIMIT*scale,
            "mismatched child source")
    out = {}
    for key in ("128-384", "64-384"):
        spatial = key == "64-384"
        terms = dict(time=table["chord"]-table["children"],
                     space=table["merged"]-table["children"] if spatial else 0.,
                     interaction=table["interaction"] if spatial else 0.,
                     path=exact[key]-table["merged_chord" if spatial else "chord"],
                     work=fsum([recorded[key], -exact[key], -recorded[baseline], exact[baseline]]))
        change = recorded[key]-recorded[baseline]
        error = abs(change-fsum(terms.values()))
        require(error <= LIMIT*scale, "material attribution does not close")
        out[key] = dict(recorded_change=change, terms=terms, absolute_error=error)
    return out
