"""Build the independently sourced GADGET-4 reference on REANA."""

import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from mpi_runtime import environment


def pin(data):
    return dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def verify_inputs(inputs, plan):
    for name, expected in plan["files"].items():
        if pin((inputs / name).read_bytes()) != expected:
            raise ValueError(f"GADGET-4 build input differs for {name}")


def runtime(inputs, workspace):
    deps = workspace / "packages"
    deps.mkdir()
    package_manifest = json.loads((inputs / "packages.json").read_bytes())
    for package in package_manifest["files"].values():
        filename = Path(package["filename"]).name
        data = (inputs / filename).read_bytes()
        if pin(data) != dict(bytes=int(package["size"]), sha256=package["sha256"]):
            raise ValueError(f"wrong Ubuntu package {filename}")
        subprocess.run(["dpkg-deb", "-x", str(inputs / filename), str(deps)], check=True)
    conda = Path(sys.prefix).resolve()
    lib = deps / "usr/lib/x86_64-linux-gnu"
    env = environment(workspace / "mpi", os.environ)
    env["LD_LIBRARY_PATH"] = os.pathsep.join(map(str, (lib, conda / "lib", env["LD_LIBRARY_PATH"])))
    return env, deps / "usr/include", lib, conda


def build(inputs):
    plan = json.loads((inputs / "build-input.json").read_bytes())
    verify_inputs(inputs, plan)
    commit, tree = plan["commit"], plan["tree"]
    if not all(re.fullmatch(r"[0-9a-f]{40}", value) for value in (commit, tree)):
        raise ValueError("invalid frozen GADGET-4 Git identity")
    workspace = Path("gadget-build").resolve()
    workspace.mkdir()
    source = workspace / "source"
    subprocess.run(["git", "init", "-q", str(source)], check=True)
    metadata = source / ".git"
    for name in plan["git_objects"]:
        if not re.fullmatch(r"pack-[0-9a-f]{40}\.(idx|pack)", name):
            raise ValueError("invalid frozen Git pack member name")
        shutil.copyfile(inputs / name, metadata / "objects/pack" / name)
    (metadata / "shallow").write_text(commit + "\n", encoding="ascii")
    subprocess.run(["git", "-C", str(source), "checkout", "--quiet", "--detach", commit], check=True)
    actual = subprocess.check_output(["git", "rev-parse", "HEAD", "HEAD^{tree}"], cwd=source, text=True).splitlines()
    clean = not subprocess.check_output(["git", "status", "--porcelain"], cwd=source)
    if actual != [commit, tree] or not clean:
        raise ValueError("unexpected GADGET-4 Git checkout")

    env, include, lib, conda = runtime(inputs, workspace)
    env["SYSTYPE"] = "Generic-gcc"
    nthreads = plan["threads"]
    command = ["make", f"-j{nthreads}", f"CONFIG={inputs / 'Gadget4Config.sh'}", "PYTHON=python3",
               "OPTIMIZE=-O2 -Wall -march=x86-64",
               "GSL_INCL=-I" + str(include), "GSL_LIBS=-L" + str(lib) + " -lgsl -lgslcblas",
               "FFTW_INCL=-I" + str(include), "FFTW_LIBS=-L" + str(lib) + " -lfftw3",
               "HDF5_INCL=-I" + str(conda / "include"), "HDF5_LIBS=-L" + str(conda / "lib") + " -lhdf5 -lz"]
    with Path("build.log").open("xb") as stream:
        ran = subprocess.run(command, cwd=source, env=env, stdout=stream, stderr=subprocess.STDOUT)
    commands = [{"argv": command, "returncode": ran.returncode, "log": pin(Path("build.log").read_bytes())}]
    if ran.returncode:
        return {"input": plan, "commands": commands, "binary": None}
    if commit not in (source / "build/version.cc").read_text():
        raise ValueError("native version does not identify the source commit")
    with Path("link.log").open("xb") as stream:
        linked = subprocess.run(["ldd", "Gadget4"], cwd=source, env=env, stdout=stream, stderr=subprocess.STDOUT)
    link_log = Path("link.log").read_bytes()
    commands.append({"argv": ["ldd", "Gadget4"], "returncode": linked.returncode, "log": pin(link_log)})
    if linked.returncode or b"not found" in link_log:
        return {"input": plan, "commands": commands, "binary": None}
    binary = (source / "Gadget4").read_bytes()
    compressed = gzip.compress(binary, compresslevel=6, mtime=0)
    with Path("Gadget4.gz").open("xb") as stream:
        stream.write(compressed)
    return {"input": plan, "commands": commands, "binary": pin(binary), "compressed": pin(compressed)}


if __name__ == "__main__":
    result = build(Path(sys.argv[1]).resolve())
    with Path("build.json").open("x", encoding="utf-8") as stream:
        json.dump(result, stream, sort_keys=True, indent=2)
        stream.write("\n")
    raise SystemExit(result["binary"] is None)
