"""One pressure policy and background on a retained C2 parent, inside REANA."""
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys

import mpi_runtime
from reference import MP, X, need
from response import independent
import volume


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def install(inputs):
    build = json.loads(Path("build.json").read_bytes())
    need(build["mpi"] and build["status"] == "finished" and
         all(c["status"] == c["warnings"] == 0 for c in build["commands"]) and
         build["solver"]["gz"] == inputs["solver.gz"], "build")
    solver = Path("solver")
    solver.write_bytes(gzip.decompress(Path("solver.gz").read_bytes()))
    solver.chmod(0o700)
    need(digest(solver) == build["solver"]["raw"], "binary")
    env = dict(os.environ, RAYON_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1",
               OPENBLAS_NUM_THREADS="1", UCX_TLS="self,sysv,tcp")
    env.pop("OPENMHD_FG20_FILE", None)
    root = Path("mpi").absolute()
    env = mpi_runtime.environment(root, env, wheels=build["wheels"])
    env["LD_LIBRARY_PATH"] = str(root/"lib/mpich")+":"+env["LD_LIBRARY_PATH"]
    return env


def run(plan, env):
    folder = Path("box")
    epochs = plan["pair"]["epochs"]
    rule = plan["rule"]
    args = volume.command(plan["case"])
    args[4] = "3"
    args += ["--source-stops", ",".join(map(str, epochs))]
    flags = [] if rule == "fixed" else ["--pressure-match", rule]
    logs, commands = [], []

    def launch(ranks, end, extra, error=None):
        argv = ["mpiexec", "-launcher", "fork", "-iface", "lo", "-n", str(ranks),
                "./solver"]+args[:3]+[str(end)]+args[4:]+extra
        p = sp.run(argv, env=env, stdout=sp.PIPE, stderr=sp.STDOUT, timeout=11000)
        with Path("progress").open("ab") as stream:
            stream.write(p.stdout)
        text = p.stdout.decode(errors="replace")
        print(text[-1100:], flush=True)
        commands.append(dict(argv=argv, status=p.returncode, rejection=error))
        need("panicked" not in text and "STOPPED" not in text, "run stopped")
        if error:
            need(p.returncode and error in text, error)
            return
        need(not p.returncode and "COMPLETE" in text, "incomplete evolution")
        ids = re.findall(rf"SOURCE rank=(\d+) size={ranks} pid=(\d+)", text)
        need(sorted(int(i) for i, _ in ids) == list(range(ranks)) and
             len({pid for _, pid in ids}) == ranks, "rank identities")
        logs.append(text)

    if plan["resume"]:
        bad = "select one pressure match with direct cooling"
        for extra, error in [(["--pressure-match", "wrong"], "unsupported pressure match"),
                             (flags*2, bad), (["--cooling-grid", "z4"]+flags, bad)]:
            launch(2, epochs[-1], extra, error)
            need(not folder.exists(), "rejected flags wrote output")
        launch(4, .202, flags)
        before = {p.name: digest(p) for p in folder.iterdir()}
        launch(8, epochs[-1], ["--pressure-match", "ionized"], "different distributed checkpoint settings")
        need(before == {p.name: digest(p) for p in folder.iterdir()}, "rejection changed prefix")
    launch(8, epochs[-1], flags)
    log = "\n".join(logs)
    policy = None if rule == "fixed" else rule
    out = volume.inspect(plan, folder, log, pressure=policy)
    need([v["a"] for v in out["history"]] == epochs and
         out["adaptive_updates"] == out["steps"] == len(epochs), "particle schedule")
    stops = (folder/"source-stops.txt").read_text().split()
    need(stops[0] == "C3STOPS1" and list(map(float, stops[1:])) == epochs, "schedule receipt")
    mode = "zero" if plan["case"].endswith("zero") else "synthetic"
    need(mode != "zero" or out["sources"]["heated"] == 0., "dark heat")
    need(max(out["baryon_error"], out["source_energy_residual"]) <= 1e-9, "ledger")
    matches = re.findall(r"^PRESSURE (\d+) (\S+) (\S+)$", log, re.M)
    check = []
    if policy:
        need(len(matches) == len(epochs), "pressure count")
        for i, (step, epoch, rho) in enumerate(matches):
            need(int(step) == i+1 and float(epoch) == epochs[i], "accepted pressure epoch")
            n = float(rho)*X/(MP*1e6)
            reference = independent(mode, rule, epochs[i])
            check.append(dict(a=epochs[i], hydrogen_cm3=n, reference=reference,
                              error=abs(n/reference-1)))
        need(float(matches[-1][2]) == out["threshold_kg_m3"] and
             max(r["error"] for r in check) <= 1e-8, "pressure agreement")
    else:
        need(not matches and all(out[k] == v for k, v in plan["fixed"].items()), "fixed replay")
    del out["rates"]["history"]
    del out["history"]
    return dict(commands=commands, progress=digest("progress"), volume=out, pressure=check)


if __name__ == "__main__":
    need(sys.platform == "linux" and digest("inputs.json") == sys.argv[1], "manifest")
    inputs = json.loads(Path("inputs.json").read_bytes())
    need(all(digest(k) == v for k, v in inputs.items()), "files")
    plan = json.loads(Path("parent.json").read_bytes())
    need(digest("parent.bin") == plan["sha256"], "parent")
    doc = dict(parent=plan, inputs=inputs, **run(plan, install(inputs)), passed=True)
    Path("result.json").write_text(json.dumps(doc, sort_keys=True, indent=2, allow_nan=False)+"\n")
    print("Verified", digest("result.json"))
