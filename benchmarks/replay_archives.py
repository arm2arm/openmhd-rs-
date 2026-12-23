#!/usr/bin/env python3
"""Replay committed evidence that needs NumPy and SciPy.

Each entry runs a documented command of a results page without compiled
programs or network access, in its own process. An entry with a file compares
the printed output with it byte for byte.

Without names it runs all but the BITWISE entries. Those compare single bits
with the original measurement. They need its versions, Python 3.9.25, NumPy
1.26.4 and SciPy 1.11.3, and an x86-64 processor with AVX-512, and are skipped
on other processors. The remaining entries need Python 3.10 or later.

usage: replay_archives.py [--list | --bitwise | NAME...]
"""

import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
M2, M4 = "benchmarks/m2", "benchmarks/m4"
TRACE, WITNESS = f"{M2}/irregular-joint-trace", f"{M2}/irregular-feasibility"
NONLINEAR, SCREENED = f"{M2}/irregular-nonlinear", f"{M2}/irregular-screened"
AXIAL, QUINTIC = f"{M2}/irregular-components", f"{M2}/quintic-direction"
QUARTIC, VOLUME = f"{M2}/irregular-quartic", f"{M4}/adaptation/volume"
PATHS = ("reana", TRACE, WITNESS, NONLINEAR, SCREENED)
CONTACT = "tests/reference/m4_contact_gravity/6f7901a721"

# Page, extra module folders, command, expected output.
CASES = {
    "moving-modes-test": ("m2/alfven/moving_modes/README.md", (), [f"{M2}/alfven/moving_modes/test_measure.py"], None),
    "moving-modes": ("m2/alfven/moving_modes/README.md", (), [f"{M2}/alfven/moving_modes/measure.py"], None),
    "divergence-consistency": (
        "m2/divergence-consistency/README.md",
        ("reana", QUARTIC, f"{M2}/irregular-quartic-fields", f"{M2}/alfven", f"{M2}/quintic-stokes"),
        [f"{M2}/divergence-consistency/test_criterion.py"], None),
    "irregular-bound": ("m2/irregular-bound/README.md", ("reana",), [f"{M2}/irregular-bound/test_dual.py"], None),
    "irregular-moments": ("m2/irregular-quartic/README.md", ("reana",), [f"{QUARTIC}/test_moments.py"], None),
    "irregular-evidence": ("m2/irregular-quartic/README.md", (), [f"{QUARTIC}/check_evidence.py"], None),
    **{
        Path(test).stem.replace("_", "-"): (page, PATHS, [f"{test}.py"], None)
        for page, test in (
            ("m2/irregular-feasibility/README.md", f"{TRACE}/test_joint"),
            ("m2/irregular-feasibility/README.md", f"{TRACE}/test_review"),
            ("m2/irregular-feasibility/README.md", f"{WITNESS}/test_feasibility"),
            ("m2/irregular-nonlinear/README.md", f"{NONLINEAR}/test_nonlinear"),
            ("m2/irregular-screened/README.md", f"{SCREENED}/test_screen"),
            ("m2/irregular-screened/PREDICTION.md", f"{SCREENED}/test_prediction"),
            ("m2/irregular-components/README.md", f"{AXIAL}/test_audit"),
            ("m2/irregular-components/AXIAL.md", f"{AXIAL}/test_axial"),
            ("m2/quintic-direction/README.md", f"{QUINTIC}/test_direction"),
        )
    },
    "witness": ("m2/irregular-feasibility/README.md", PATHS, [f"{WITNESS}/verify_witness.py", WITNESS], f"{WITNESS}/review.json"),
    "nonlinear": ("m2/irregular-nonlinear/README.md", PATHS, [f"{NONLINEAR}/verify_nonlinear.py", NONLINEAR], f"{NONLINEAR}/review.json"),
    "screened": ("m2/irregular-screened/README.md", PATHS, [f"{SCREENED}/attribute.py"], f"{SCREENED}/attribution.json"),
    "prediction": ("m2/irregular-screened/PREDICTION.md", PATHS, [f"{SCREENED}/score_prediction.py", f"{SCREENED}/predictions.tar.gz"], None),
    "axial": ("m2/irregular-components/AXIAL.md", PATHS, [f"{AXIAL}/axial.py", "--replay", f"{AXIAL}/axial"], f"{AXIAL}/axial/audit.json"),
    "planar-motion": ("m2/planar-motion/README.md", (), [f"{M2}/planar-motion/replay.py", "tests/reference/m2_planar_motion/184ffe86d0"], None),
    "volume-contact": ("m4/adaptation/volume/CONTACT.md", (), [f"{VOLUME}/verify_contact.py"], None),
    "volume-grid": ("m4/adaptation/volume/grid/README.md", (), [f"{VOLUME}/grid/check_grid.py", "--workers", "4"], None),
    "volume-continuity": ("m4/adaptation/volume/grid/README.md", (), [f"{VOLUME}/grid/continuity.py", "--workers", "4"], None),
    "volume-work": ("m4/adaptation/volume/work/README.md", (), [f"{VOLUME}/work/replay.py", "--workers", "4"], None),
    "pair-work": ("m4/adaptation/volume/work/PAIR_RESULTS.md", (), [f"{VOLUME}/work/pair_work.py"], None),
    "pair-phase": ("m4/adaptation/volume/work/PAIR_RESULTS.md", (), [f"{VOLUME}/work/phase.py"], None),
    "moving-bins-test": ("m4/moving-bins/RESULTS.md", (), [f"{M4}/moving-bins/test_mean.py"], None),
    "moving-bins": ("m4/moving-bins/RESULTS.md", (), [f"{M4}/moving-bins/replay.py"], None),
    "topology-clocks": ("m4/topology-clocks/RESULTS.md", (), [f"{M4}/topology-clocks/verify_archive.py"], None),
    "contact-gravity": ("m4/topology-clocks/GRAVITY.md", (), [f"{M4}/topology-clocks/verify_gravity.py", CONTACT], None),
    "contact-work": ("m4/topology-clocks/GRAVITY.md", (), [f"{M4}/topology-clocks/pm_work.py", f"{CONTACT}/traces.json.gz"], None),
}

BITWISE = ("witness", "nonlinear", "screened", "prediction", "axial")

# Some replays start workers and rely on fork, which newer Pythons no longer
# choose. Everything else runs as with `python3 SCRIPT`.
START = """
import multiprocessing, os, runpy, sys
multiprocessing.set_start_method("fork")
sys.argv = sys.argv[1:]
sys.path[0] = os.path.dirname(os.path.abspath(sys.argv[0]))
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def replay(paths, command, expected, bitwise):
    """What went wrong, or None."""
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(str(ROOT / p) for p in paths))
    env.update({f"{name}_NUM_THREADS": "1" for name in ("OMP", "MKL", "OPENBLAS", "RAYON")})
    if bitwise:
        # This OpenBLAS falls back to other loops on processors it does not know.
        env["OPENBLAS_CORETYPE"] = "SkylakeX"
    done = subprocess.run([sys.executable, "-B", "-c", START, *command], cwd=ROOT, env=env, capture_output=True)
    if done.returncode:
        lines = done.stderr.decode(errors="replace").strip().splitlines() or ["no message"]
        return f"exit {done.returncode}: {lines[-1]}"
    if expected and done.stdout != (ROOT / expected).read_bytes():
        return f"output differs from {expected}"
    return None


def avx512():
    """NumPy chooses its loops by processor, and the last bits differ."""
    info = Path("/proc/cpuinfo")
    return info.exists() and "avx512f" in info.read_text()


def main(names):
    if names == ["--list"]:
        for name, (page, _, command, _) in CASES.items():
            print(f"{name:24} {page:44} {' '.join(command)}")
        return 0
    if names == ["--bitwise"]:
        names = BITWISE
    names = names or [name for name in CASES if name not in BITWISE]
    failed, skipped = [], [] if avx512() else [name for name in names if name in BITWISE]
    for name in skipped:
        print(f"SKIP {name}  ({CASES[name][0]}) processor without AVX-512")
    for name in [name for name in names if name not in skipped]:
        start = time.monotonic()
        page, *case = CASES[name]
        wrong = replay(*case, name in BITWISE)
        failed += [name] if wrong else []
        print(f"{'FAIL' if wrong else 'pass'} {time.monotonic() - start:6.1f} s  {name}  ({page})", wrong or "", flush=True)
    print(f"{len(names)} replays, {len(failed)} failed, {len(skipped)} skipped")
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
