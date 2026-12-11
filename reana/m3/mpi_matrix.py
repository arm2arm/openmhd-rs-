"""Predeclared MPI/Rayon comparisons. Each entry is one independent REANA workflow."""
LAYOUTS = [(1, 1), (1, 4), (2, 1), (2, 2), (4, 1)]
DEFAULTS = dict(n=4, repeats=1, timeout=420, times=["0.125"], reference=False)
FAMILIES = {
    "rigid-mesh": dict(family="mesh", problem="rigid", repeats=3, times=["0.125","0.25"]),
    "jitter-mesh": dict(family="mesh", problem="jitter", n=3, times=["0.03125"]),
    "flip-mesh": dict(family="mesh", problem="flip", n=5, times=["0.5","0.5"]),
    "periodic-self": dict(family="mesh", problem="rigid", n=1, empty_owner=True, times=["8"]),
    "swept-flip": dict(family="mesh", problem="flip", n=5, times=["0.5","0.5"], sweeps=True),
    "swept-jitter": dict(family="mesh", problem="jitter", n=3, times=["0.03125"], sweeps=True),
    "lloyd": dict(family="lloyd", problem="jitter", n=3, times=["0.0625"]),
    "moving-curl3": dict(family="field3", problem="deformation", n=3, tangent=True),
    "point-curl3": dict(family="field3", problem="deformation", n=3, tangent=True, points=True),
    "curl-flux3": dict(family="field3", problem="jitter", n=4),
    "kdk": dict(family="gravity", problem="counterstream", n=256, steps=8, stride=4, repeats=3),
    "alfven": dict(family="mhd2", problem="alfven", n=8, ny=8, jitter=0., times=["0.0078125","0.015625"], boost=["0","0","0"]),
    "boosted-loop": dict(family="mhd2", problem="loop", n=8, ny=8, jitter=0.125, times=["0.0078125","0.015625"], boost=["0.5","-0.25","0.125"]),
    "deforming-alfven": dict(family="mhd2",problem="alfven",deform=True,n=8,ny=8,jitter=0.125,times=["0.0005","0.001"],boost=["0","0","0"]),
    **{problem:dict(family="compare2",problem=problem,n=8,jitter=0.125,times=["0.015625"])
       for problem in ("ct","ct-limited","planar","passive","prescribed")},
    "vortex": dict(family="mhd2", problem="vortex", n=8, ny=8, jitter=0.125, times=["0.01"], boost=["0","0","0"]),
    "brio": dict(family="mhd2", problem="brio", n=16, ny=4, jitter=0., times=["0.001"], boost=["0","0","0"]),
}

def fixed(label, ranks, threads, reference=False, **overrides):
    c = {**DEFAULTS, **FAMILIES[label], **overrides}
    c.update(label=label, ranks=ranks, threads=threads, reference=reference)
    return c

def strong():
    out=[]
    for name in FAMILIES:
        out.append(fixed(name,1,1,True))
        for r,t in LAYOUTS:
            out.append(fixed(name,r,t))
    out.extend(fixed(name,2,2,reverse=True) for name in ("jitter-mesh","lloyd","curl-flux3","kdk","point-curl3"))
    return out

def indexed_mesh():
    cases = {}
    for side in (6, 9):
        common = dict(family="mesh", problem="deform", indexed=True, n=side,
                      times=["0.75"], expect_periodic_crossing=True,
                      repeats=2, timeout=600)
        cases[f"n{side}-reference"] = dict(common, reference=True, ranks=1, threads=1)
        for ranks, threads in ((1, 4), (2, 2), (4, 1)):
            cases[f"n{side}-{ranks}x{threads}"] = dict(common, reference=False, ranks=ranks, threads=threads)
        if side == 6:
            cases["n6-2x2-reverse"] = dict(cases["n6-2x2"], reverse=True)
    single = dict(family="mesh", problem="rigid", indexed=True, n=1, times=["8"],
                  expect_periodic_crossing=True, repeats=1, timeout=180)
    cases["self-reference"] = dict(single, reference=True, ranks=1, threads=1)
    cases["self-empty-ranks"] = dict(single, reference=False, ranks=4, threads=1, empty_owner=True)
    for reference in (True, False):
        key = "legacy-reference" if reference else "legacy-2x1"
        cases[key] = fixed("jitter-mesh", 1 if reference else 2, 1, reference)
    return cases

def weak():
    out=[]
    for r in (1,2,4):
        out.append(fixed("alfven",r,1,ny=8*r,repeats=3,scaling="weak"))
        out.append(fixed("rigid-mesh",r,1,n=3,nz=3*r,repeats=3,scaling="weak"))
        # Direct gravity work is N(N-1)/2. Choose the nearest N giving constant pairs/rank.
        n=round((1+(1+4*r*128*127)**0.5)/2)
        out.append(fixed("kdk",r,1,n=n,steps=4,stride=4,scaling="weak"))
    return out


def curve_cases():
    """Short ownership and rank-invariance controls, one workflow per entry."""
    cases = {}
    for family in ("jitter-mesh", "periodic-self", "swept-flip", "curl-flux3", "alfven", "kdk"):
        base = fixed(family, 1, 1, True, repeats=1)
        cases[family + "-serial"] = base
        for curve in ("morton", "peano-hilbert"):
            cases[family + "-" + curve] = dict(base, reference=False, ranks=4, curve=curve)
    cases["jitter-mesh-reverse"] = dict(cases["jitter-mesh-peano-hilbert"], reverse=True)
    cases["curl-flux3-full"] = dict(cases["curl-flux3-peano-hilbert"], halo="full")
    cases["alfven-hybrid"] = dict(cases["alfven-peano-hilbert"], ranks=2, threads=2)
    cases["kdk-hybrid"] = dict(cases["kdk-peano-hilbert"], ranks=2, threads=2, reverse=True)
    return cases


def time_bin_cases():
    """Single-epoch field operators with a deliberately clustered short-step region."""
    cases = {}
    base = fixed("curl-flux3", 1, 1, True, clustered_dt=True)
    cases["bin-serial"] = base
    for curve in ("morton", "peano-hilbert"):
        c = dict(base, reference=False, ranks=4, curve=curve)
        cases["bin-" + curve] = c
        cases["bin-weighted-" + curve] = dict(c, interval="0.0078125")
    cases["bin-reverse"] = dict(cases["bin-weighted-peano-hilbert"], reverse=True)
    return cases
