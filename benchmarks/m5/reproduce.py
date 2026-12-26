"""Run the M5 matrix offline in a source distribution, without Git or simulators."""

from pathlib import Path
import subprocess
import sys

from report import M1, REF, ROOT, require

HERE = Path(__file__).resolve().parent
BENCH = ROOT / "benchmarks"
PLANAR = REF / "m2_planar_motion/d81879a434"
sys.path.insert(0, str(BENCH / "m2/planar-motion"))
from compare import END, exact_average, load  # noqa: E402
from replay import diagnostic  # noqa: E402


def run(program, *args, cwd=ROOT):
    print(f"Checking {program}", flush=True)
    return subprocess.check_output([sys.executable, "-B", program, *args], cwd=cwd, text=True)


def failed_as_recorded(folder, command, marker, count):
    result = subprocess.run([sys.executable, "-B", *command], cwd=BENCH / "m2" / folder,
                            capture_output=True, text=True)
    require(result.returncode == 1 and not result.stderr and result.stdout.count(marker) == count,
            f"{folder} failure changed")


def planar():
    data = diagnostic(PLANAR)
    require(data["complete"] == 12 and not data["rejected"], "planar matrix")
    yield "| Flow | N | Density L1 | Density L2 | Mass drift | Momentum drift | Energy drift |"
    yield "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"
    for case in ("wave", "sod"):
        for n in (16, 32, 64):
            name = f"p-{case}-centroid-{n}"
            row = data["outcomes"][name]
            frames, _ = load(PLANAR / (name + ".gz"), case, n)
            x, width, rho = frames[-1, :, 4:7].T
            error = rho - exact_average(case, END[case], x, width)
            l2 = sum(width * error**2)**0.5
            yield (f"| {case} | {n} | {row['l1']:.4g} | {l2:.4g} | {row['mass_drift']:.3e} | "
                   f"{row['momentum_drift']:.3e} | {row['energy_drift']:.3e} |")


def main():
    run("scripts/check_m0_spec.py")
    run("scripts/check_reference_packet.py")
    run("evidence/verify_final_review_evidence.py", "--outer", ".", cwd=M1)
    run("benchmarks/m2/c03/check_freeze.py")
    run("benchmarks/m2/advection/record_f01_qualification.py", "--check")
    run("benchmarks/m2/advection/replay_characteristic.py")
    run(".github/scripts/test_geometry_release.py")
    run(".github/scripts/test_cargo_inventory.py")
    page = (HERE / "README.md").read_text()
    for block in (run("benchmarks/m5/report.py").strip(), "\n".join(planar())):
        require(block in page, "different release table:\n" + block)
    restart = run("benchmarks/m3/restart/replay.py").strip()
    require(restart in (BENCH / "m3/restart/README.md").read_text(), "different restart tables")
    run("benchmarks/m4/moving-bins/owners/scaling/replay_scaling.py")
    run("benchmarks/m4/moving-bins/replay.py")
    # Require successful scientific verdicts for these matrices as well as a
    # match to the printed lines. Expected failures below are separate.
    for family in ("jeans-wave", "jeans-refinement", "wave-clocks", "orbital-wave", "magnetic-collapse"):
        args = ["rows"]
        if family == "wave-clocks":
            args.append("../jeans-refinement/rows")
        run("summary.py", *args, cwd=BENCH / "m4" / family)
    wave = run("benchmarks/m2/deforming-ladder/c4/check.py")
    require("C02: PASS" in wave and "in 8/12 families." in wave, "wave decision or raw failures")
    failed_as_recorded("gauge-moving", ["table.py", "--equal", "rows/equal.txt"], "**fail**", 4)
    failed_as_recorded("flow-mesh", ["../paired-divergence/verdict.py", "--flow", "rows/divergence.txt"],
                       "FAIL face_mean largest", 2)
    # The table replayer checks printed results even for historical failed verdicts.
    pages = ["m2/deforming-ladder/c4", "m2/flow-mesh", "m2/gauge-moving", "m2/shared-solve",
             "m3/node-scaling", "m4/jeans-wave", "m4/jeans-refinement", "m4/wave-clocks",
             "m4/orbital-wave", "m4/magnetic-collapse"]
    run("benchmarks/replay_tables.py", *(BENCH / p / "README.md" for p in pages),
        BENCH / "m2/deforming-ladder/c4/DIVERGENCE.md")
    print("M5 reports reproduced, including the recorded failures.")


if __name__ == "__main__":
    main()
