"""Linux worker for one UV control or one expanding-volume history."""
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import time


def require(good, label):
    if not good:
        raise ValueError(label)


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def unpack(plan, name):
    with open(name, "xb") as out:
        for part in plan[name]["parts"]:
            out.write(Path(part).read_bytes())
    require(digest(name) == plan[name]["sha256"], name)


def main(checksum):
    require(sys.platform == "linux" and digest("plan.json") == checksum, "REANA input")
    plan = json.loads(Path("plan.json").read_bytes())
    require(all(digest(k) == v for k, v in plan["inputs"].items()), "inputs")
    case, n, method = plan["case"], plan["ranks"], plan["test"]
    result = dict(plan=plan, plan_sha256=checksum, passed=False, commands=[])
    unpack(plan, "program.gz")
    binary = Path("solver")
    binary.write_bytes(gzip.decompress(Path("program.gz").read_bytes()))
    require(digest(binary) == plan["binary"]["raw"], "solver digest")
    binary.chmod(0o700)
    env = dict(os.environ, RAYON_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1",
               OPENBLAS_NUM_THREADS="1", RUST_TEST_THREADS="1", UCX_TLS="self,sysv,tcp")
    env.pop("OPENMHD_FG20_FILE", None)
    if not method:
        import mpi_runtime
        lib = Path("runtime").resolve()
        env = mpi_runtime.environment(lib, env, wheels=plan["wheels"])
        env["LD_LIBRARY_PATH"] = str(lib/"lib/mpich")+":"+env["LD_LIBRARY_PATH"]
    launch = ["mpiexec", "-launcher", "fork", "-iface", "lo", "-n"]

    def invoke(args, error=None):
        print("Running", *args, flush=True)
        started = time.monotonic()
        proc = sp.run(args, stdout=sp.PIPE, stderr=sp.STDOUT, env=env, timeout=3000)
        text = proc.stdout.decode(errors="replace")
        with open("progress", "ab") as out:
            out.write(proc.stdout)
        result["commands"].append(dict(args=args, status=proc.returncode, rejection=error,
                                       seconds=time.monotonic()-started))
        if "pair" not in plan or proc.returncode:
            print(text[-1300:], flush=True)
        if error:
            require(proc.returncode != 0 and error in text and "panicked" not in text, error)
        elif method:
            require(proc.returncode == 0 and "running 1 test\n" in text
                    and f"test {method} ... " in text
                    and "test result: ok. 1 passed; 0 failed;" in text, "one named method")
        else:
            ranks = re.findall(rf"SOURCE rank=(\d+) size={n} pid=(\d+)", text)
            require(proc.returncode == 0 and "STOPPED" not in text
                    and sorted(int(i) for i, _ in ranks) == list(range(n))
                    and len({pid for _, pid in ranks}) == n, "complete MPI history")
        return text

    folder = Path("box")
    if method:
        invoke(["./solver", "--exact", method, "--nocapture"])
    elif "parent.bin" not in plan:
        args = ["./solver", "stars-test-uv", "--dense", "4", "0.0100001",
                "0.2", "box", "0.678", "0.1", "17"]
        single = launch+[str(n)]+args
        if case == "rank":
            invoke(launch+["1"]+args+[":", "-n", "1"]+args+["--uv-dex", "0.025"],
                   "different cosmic-box arguments across ranks")
            require(not folder.exists(), "rank failure before initialization")
        elif case == "missing":
            single[single.index("stars-test-uv")] = "stars-fg20-dark"
            invoke(single, "PrivateUvInputUnavailable")
            require(not folder.exists(), "missing input before initialization")
        else:
            invoke(single)
            if case == "receipt":
                (folder/"radiation.txt").write_text("wrong history\n")
            before = {p.name: digest(p) for p in folder.iterdir()}
            if case == "changed":
                invoke(single+["--uv-dex", "0.025"], "different distributed checkpoint settings")
            else:
                require(case == "receipt", "unknown case")
                invoke(single, "radiation receipt mismatch")
            require(before == {p.name: digest(p) for p in folder.iterdir()}, "rejected restart mutated output")
    else:
        import volume
        unpack(plan, "parent.bin")
        if case.removeprefix("low-") == "resume":
            unpack(plan, "state.zip")
            volume.restore(folder)
        prefix = launch+[str(n), "./solver", "--mpi-profile-single-pass"]
        if "pair" in plan:
            from paired_clock import replay
            result["volume"] = replay(plan, prefix, invoke)
        else:
            command = volume.command(case)
            if "magnetic_seed" in plan:
                command.extend(["--magnetic-seed", str(plan["magnetic_seed"])])
            log = invoke(prefix+command)
            result["volume"] = volume.inspect(plan, folder, log)
        if case.removeprefix("low-") == "prefix":
            volume.archive(folder)
            result["state_zip"] = digest("state.zip")
    result.update(passed=True, progress=digest("progress"))
    Path("result.json").write_text(json.dumps(result, indent=2, sort_keys=True, allow_nan=False)+"\n")
    print("Verified", digest("result.json"), flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
