"""Read the inclined-transport stream independently, including its initial field."""
import argparse
import array
import hashlib
import json
import lzma
import math
from pathlib import Path
import resource
import shutil
import struct
import subprocess
import sys

SCALE = 1e-3
ROOT5 = math.sqrt(5)
CONTINUUM = SCALE**2 * math.pi * 0.3**2 * ROOT5 / 2
BASELINE = "2933819153e696b05a8dee94000af39a1e9723f600232290689d20d2936eaba5"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def checkpoints(n, motion, factor, stop):
    require(n in (16, 32, 64), "grid")
    if stop == "seed" and (motion, factor) == ("fixed", 1):
        return [0]
    if stop == "short" and ((factor == 1 and motion in ("fixed", "boost", "comoving"))
                            or (factor == 2 and motion == "fixed")):
        return [0, 4*n*factor]
    if stop == "full" and (motion, factor) == ("fixed", 1) and n <= 32:
        return [0, 4*n, 64*n]
    raise ValueError("unregistered endpoint")


def previous(i, n, shift):
    """Inverse owner permutation in the mesh chart, x fastest."""
    return ((i % n - shift) % n
            + n*((i//n - shift) % n)
            + n*n*((i//(n*n) - 2*shift) % (2*n)))


def frame(stream, step, count):
    require(stream.read(8) == struct.pack("<Q", step), "missing or wrong checkpoint")
    data = stream.read(count*72)
    require(len(data) == count*72, "incomplete frame")
    state = array.array("d")
    state.frombytes(data)
    if sys.byteorder != "little":
        state.byteswap()
    require(all(map(math.isfinite, state)), "nonfinite sample")
    return state, sha(data)


def check_seed(seed, n):
    # Evaluate Eqs. 109-110 using floor rather than the driver's round.
    # The half-period ambiguity is outside the tube.
    error = 0.
    aligned = 0.
    for i in range(2*n**3):
        x, y, z = ((j + 0.5)/n for j in (i % n, (i//n) % n, i//(n*n)))
        u = x + z/2
        xp = (u - math.floor(u + 0.5))*2/ROOT5
        yp = y - math.floor(y + 0.5)
        r = math.hypot(xp, yp)
        a = SCALE*max(0., 0.3-r)/ROOT5
        error = max(error, math.dist(seed[9*i:9*i+3], (-a, 0., 2*a))/SCALE)
        if 0 < r < 0.3:
            bx, by, bz = seed[9*i+3:9*i+6]
            aligned += (xp*by - yp*(2*bx + bz)/ROOT5)/r
    require(error <= 1e-12 and aligned > 0., "seed or curl orientation")
    return error


def norm2(state, start):
    return math.fsum(x*x for k in range(start, start+3) for x in state[k::9])


def measures(state, seed, n, shift, a2, b2):
    count = 2*n**3
    # Compare each sample with its own discrete initial field, including
    # the smoothing already present at t=0. A positive flow uses a negative
    # index shift to find that field's owner.
    da = array.array("d")
    db = array.array("d")
    for j in range(0, len(state), 9):
        k = 9*previous(j//9, n, shift)
        da.append(math.dist(state[j:j+3], seed[k:k+3]))
        db.append(math.dist(state[j+3:j+6], seed[k+3:k+6]))
    mean = math.hypot(*(math.fsum(state[j::9]) for j in (3, 4, 5)))/(count*SCALE)
    require(mean <= 1e-9, "mean field")
    return dict(energy_over_initial=norm2(state, 3)/b2,
                mean_abs_axial_over_initial_rms=math.fsum(
                    abs(2*z-x) for x, z in zip(state[3::9], state[5::9])
                )/math.sqrt(5*count*b2),
                mean_over_scale=mean,
                divergence_rms=[math.sqrt(math.fsum(x*x for x in state[k::9])/count)
                                for k in (6, 7, 8)],
                relative_rms_a=math.sqrt(math.fsum(x*x for x in da)/a2),
                relative_rms_b=math.sqrt(math.fsum(x*x for x in db)/b2),
                translated_initial_vector_l1_over_scale=math.fsum(db)/(count*SCALE))


def read(stream, n, motion, factor, stop, baseline):
    steps = checkpoints(n, motion, factor, stop)
    expected = f"TUBE_A1 {n} {motion} {factor} {stop}\n".encode()
    require(stream.readline(128) == expected, "header")
    count = 2*n**3
    history = []
    for step in steps:
        state, digest = frame(stream, step, count)
        if not step:
            seed = state
            error = check_seed(seed, n)
            a2, b2 = norm2(seed, 0), norm2(seed, 3)
            initial = b2/(count*CONTINUUM)
        if motion == "comoving":
            # Ignore the representation of zero under floating point addition.
            require(state == seed, "comoving change")
        shift, remainder = divmod(step, 64*factor)
        require(not remainder, "nonintegral translation")
        if motion == "comoving":
            shift = 0
        row = measures(state, seed, n, shift, a2, b2)
        row.update(step=step, time=step/(64*n*factor), frame_sha256=digest)
        history.append(row)
    require(not stream.read(1), "trailing data")
    require(sha(baseline) == BASELINE, "wrong coupled archive")
    if n < 64:
        old = json.loads(baseline)["cases"][f"seed-{n}"]
        require(not old["failed"], "failed coupled seed")
        require(abs(old["initial_energy_over_continuum"] - initial) <= 1e-11,
                "coupled energy")
        expected_div = old["history"][0]["divergence_rms"]
        require(len(expected_div) == 3 and all(abs(x-y) <= 1e-11 for x, y in
                zip(expected_div, history[0]["divergence_rms"])), "coupled divergence")
    return dict(n=n, motion=motion, factor=factor, stop=stop, max_seed_a_over_scale=error,
                initial_energy_over_continuum=initial, history=history)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stop", choices=["seed", "short", "full"])
    parser.add_argument("n", type=int)
    parser.add_argument("motion", choices=["fixed", "boost", "comoving"])
    parser.add_argument("factor", type=int)
    parser.add_argument("--baseline", type=Path, default=Path("through-32.json"))
    parser.add_argument("--replay", type=Path, help="read a downloaded states.bin.xz")
    args = parser.parse_args()
    checkpoints(args.n, args.motion, args.factor, args.stop)
    archive = args.replay or Path("states.bin.xz")
    if args.replay is None:
        raw = Path("states.bin")
        with raw.open("xb") as stream:
            subprocess.run(["./solver", args.stop, str(args.n), args.motion, str(args.factor),
                            "4"], stdout=stream, check=True)
        peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        with raw.open("rb") as src, lzma.open(archive, "xb", preset=1) as dst:
            shutil.copyfileobj(src, dst)
    with lzma.open(archive, "rb") as stream:
        result = read(stream, args.n, args.motion, args.factor, args.stop, args.baseline.read_bytes())
    result["archive_sha256"] = sha(archive.read_bytes())
    if not args.replay:
        result["solver_peak_kib_linux"] = peak
    print(json.dumps(result, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
