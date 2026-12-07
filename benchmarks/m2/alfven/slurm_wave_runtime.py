"""Launch the pinned original C02 executable in its archived glibc runtime."""

import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

from evolution_inputs import require


def executable(case, runtime_directory=Path(".")):
    runtime = json.loads((runtime_directory / "runtime-proof.json").read_bytes())["result"]
    library_path = "/lib/x86_64-linux-gnu"
    loader = "/lib64/ld-linux-x86-64.so.2"
    libraries = {"ld-linux-x86-64.so.2", "libc.so.6", "libgcc_s.so.1", "libm.so.6"}
    require(runtime["glibc"] == "glibc 2.35" and set(runtime["files"]) == libraries,
            "original sandbox runtime inventory")
    for name in sorted(libraries):
        library = (runtime_directory / "runtime" / name).read_bytes()
        require(dict(bytes=len(library), sha256=hashlib.sha256(library).hexdigest())
                == runtime["files"][name], "original runtime library " + name)
    rootfs = Path("sandbox")
    rootfs.mkdir()
    for folder in ("lib64", library_path[1:], "work", "dev", "proc", "sys", "tmp",
                   "etc", "run", "root", "home", "var/tmp"):
        (rootfs / folder).mkdir(parents=True, exist_ok=True)
    for name in sorted(libraries):
        shutil.copy2(runtime_directory / "runtime" / name, rootfs / library_path[1:] / name)
    (rootfs / library_path[1:] / "ld-linux-x86-64.so.2").chmod(0o755)
    (rootfs / loader[1:]).symlink_to(library_path + "/ld-linux-x86-64.so.2")
    program = Path("program")
    binary = gzip.decompress(Path("program.gz").read_bytes())
    require(hashlib.sha256(binary).hexdigest() == case["binary"], "checkpoint-compatible original executable")
    with program.open("xb") as stream:
        stream.write(binary)
    program.chmod(0o700)
    env = (f"LC_ALL=C,OMP_NUM_THREADS=1,OPENBLAS_NUM_THREADS=1,"
           f"RAYON_NUM_THREADS={case['threads']},LD_LIBRARY_PATH={library_path}")
    command = ["apptainer", "exec", "--cleanenv", "--containall", "--no-eval", "--env", env,
               "--bind", f"{Path.cwd()}:/work", "--pwd", "/work", str(rootfs.resolve())]
    linked = subprocess.run([*command, loader, "--list", "/work/program"], capture_output=True,
                            timeout=30, text=True)
    with Path("linked.txt").open("x") as stream:
        stream.write(linked.stdout + linked.stderr)
    linked.check_returncode()
    for name in sorted(libraries - {"ld-linux-x86-64.so.2"}):
        require(f"{name} => {library_path}/{name} " in linked.stdout, "original-image library resolution")
    return [*command, "/work/program"]
