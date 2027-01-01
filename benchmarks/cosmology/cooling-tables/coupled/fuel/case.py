"""One REANA job for a matched hot-gas measurement. Independent checks use SI units."""
import gzip
from hashlib import sha256
import json
from math import isfinite, pi
import os
from pathlib import Path
import subprocess
import sys


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def need(ok, what):
    if not ok:
        raise ValueError(what)


def audit(data):
    first, gas, final = (data[key] for key in ("FIRST", "GAS", "FINAL"))
    mass, seconds = data["UNITS"]
    host, radius, rho, sound, bondi, edd = data["SAMPLE"]
    seeded, gained, heat, swallowed, scaled = data["TRANSFER"]
    hole, metals, kinetic = data["SINK"]
    duration, cooling, heating, radiative = data["CHANNELS"]
    low, high, cold, hot = data["LIMITS"]
    need(all(isfinite(v) for row in data.values() for v in row), "finite state")
    need(host == 1.2 and seeded == .002 and seconds == 31557600e6 and duration > 0
         and cooling > heating >= 0 and radius > 0 and rho > 0 and sound > 0
         and 0 < low <= high and 4.1e7 <= cold <= hot <= 4.9e7, "domain")
    g, c = 6.67430e-11, 299792458.
    m = mass*seeded
    bondi_ref = 1200*pi*g*g*m*m*rho/(sound**3)
    edd_ref = 40*pi*g*m*1.67262192595e-27/(6.6524587051e-29*c)
    accreted = min(bondi_ref, edd_ref)*seconds/mass
    feedback = accreted*.005*(c/1000)**2
    checks = dict(bondi=bondi/bondi_ref-1, eddington=edd/edd_ref-1,
                  accretion=gained/accreted-1, heat=heat/feedback-1)
    balances = dict(gas=gas[0]/first[0]-1, carbon=gas[1]/first[1]-1,
                    radiation=(gas[2]-first[2]-radiative)/first[2],
                    seeded=(hole-seeded-gained)/seeded,
                    mass=(final[0]+hole-gas[0])/gas[0],
                    metals=(final[1]+metals-gas[1])/gas[1],
                    transfer=(scaled-.252**2*(heat-swallowed))/gas[2],
                    energy=(final[2]+kinetic-gas[2]-scaled)/gas[2])
    return dict(relative=checks, balances=balances,
                passed=max(map(abs, checks.values())) <= 1e-10
                and max(map(abs, balances.values())) <= 1e-9)


def run(plan):
    import mpi_runtime
    need(len(os.sched_getaffinity(0)) >= plan["ranks"], "resources")
    build = json.loads(Path("build.json").read_bytes())
    need(build["mpi"] and build["status"] == "finished" and
         all(c["status"] == 0 for c in build["commands"]) and
         build["revision"] == plan["source"] and
         digest(Path("solver.gz")) == build["solver"]["gz"], "build")
    exe = Path("hot-fuel-mpi")
    exe.write_bytes(gzip.decompress(Path("solver.gz").read_bytes()))
    exe.chmod(0o700)
    need(digest(exe) == build["solver"]["raw"], "binary")
    env = dict(os.environ, RAYON_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
               OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", UCX_TLS="self,sysv,tcp")
    root = Path("mpi").absolute()
    env = mpi_runtime.environment(root, env, wheels=build["wheels"])
    env["LD_LIBRARY_PATH"] = str(root/"lib/mpich")+":"+env["LD_LIBRARY_PATH"]
    args = [str(plan[k]) for k in ("mode", "side", "steps")]
    ranks = plan["ranks"]
    cmd = ["mpiexec", "-launcher", "fork", "-iface", "lo", "-n", str(ranks),
           "./hot-fuel-mpi", *args]
    proc = subprocess.run(cmd, capture_output=True, timeout=800, env=env)
    Path("log").write_bytes(proc.stdout+proc.stderr)
    if proc.returncode:
        print(proc.stderr[-1600:].decode(errors="replace"))
        raise RuntimeError("MPI failed")
    lines = proc.stdout.decode().splitlines()
    need(lines.count("CASE "+" ".join(args+[str(ranks)])) == 1 and
         sorted(s for s in lines if s.startswith("PASSED ")) ==
         [f"PASSED {i}" for i in range(ranks)], "rank coverage")
    values = {}
    for key in "IDENTITY UNITS FIRST GAS LIMITS CHANNELS SAMPLE TRANSFER SINK FINAL".split():
        row, = [line for line in lines if line.startswith(key+" ")]
        values[key] = json.loads(row.split(" ", 1)[1])
    need(len(values["IDENTITY"]) == 32 and
         (not any(values["IDENTITY"])) == (plan["mode"] == "direct"), "table")
    return dict(plan=plan, log=digest(Path("log")), binary=digest(exe),
                values=values, audit=audit(values))


if __name__ == "__main__":
    path = Path("plan.json")
    need(digest(path) == sys.argv[1], "plan")
    plan = json.loads(path.read_bytes())
    need(all(digest(Path(f)) == h for f, h in plan["inputs"].items()), "staging")
    report = run(plan)
    out = Path("result.json")
    out.write_text(json.dumps(report, allow_nan=False, sort_keys=True, indent=2)+"\n")
    print("Verified", digest(out))
