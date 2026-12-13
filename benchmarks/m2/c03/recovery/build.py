"""REANA preflight and release drivers with the reference math runtime."""
import gzip
import json
from pathlib import Path
import subprocess

from remote import environment, sha, verify_source, SOURCE, OUTPUT, WORK

LIBM = "b5970fa979ca23d5ec0a8020b8e9dd28673e86efc0b8e7d1e3929dc28495a0fa"


def build():
    meta = json.loads((WORK / "snapshot.json").read_bytes())
    verify_source(meta)
    path = Path("/tmp/c03-math")
    path.mkdir()
    lib = path / "libm.so.6"
    lib.write_bytes(gzip.decompress((WORK / "math.gz").read_bytes()))
    if sha(lib) != LIBM:
        raise ValueError("unrecognized math runtime")
    (path / "libm.so").symlink_to(lib)
    env = dict(environment(), CARGO_BUILD_JOBS="8", RUST_TEST_THREADS="8", CARGO_NET_RETRY="4",
               CARGO_HTTP_TIMEOUT="90", CARGO_TARGET_DIR="/tmp/artifacts", RUSTFLAGS=f"-Lnative={path}")
    report = dict(source=meta["source_revision"], snapshot=sha(WORK / "snapshot.json"),
                  runtime=sha(OUTPUT / "runtime.json"), math_sha256=LIBM, commands=[])

    def save():
        (OUTPUT / "build.json").write_text(json.dumps(report, indent=2) + "\n")

    def run(*cmd):
        log = OUTPUT / f"log{len(report['commands'])}.txt"
        with log.open("wb") as stream:
            result = subprocess.run(cmd, cwd=SOURCE, env=env, stdout=stream, stderr=subprocess.STDOUT)
        report["commands"].append(dict(cmd=cmd, status=result.returncode, sha=sha(log)))
        save()
        if result.returncode:
            print(log.read_text()[-4000:], flush=True)
            result.check_returncode()
        return log.read_text()

    run("cargo", "fmt", "--check")
    run("cargo", "clippy", "--workspace", "--all-targets", "--all-features", "--locked", "--", "-D", "warnings")
    common = ["--locked", "--release", "-p", "mhd-vector-pot", "--features", "moving-mesh/large-geometry-budget"]
    run("cargo", "build", *common, "--example", "m2c-alfven", "--example", "m2c-c03-initial")
    env.update(CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_RUNNER=f"env LD_LIBRARY_PATH={path}")
    filters = [
        (1, "--lib", "moving3::tests::quadratic_cell_average_faces_change_the_shared_flux_and_restart_exactly",
         "--", "--exact"),
        (10, "--lib", "moving3::cartesian::tests"),
        (1, "--example", "m2c-c03-initial", "mass_frame_matches_independent_box_integrals_in_each_chart"),
    ]
    for count, *args in filters:
        if f"test result: ok. {count} passed; 0 failed" not in run("cargo", "test", *common, *args):
            raise ValueError("test filter selected the wrong set")
    for key, name in [("wave", "m2c-alfven"), ("vortex", "m2c-c03-initial")]:
        exe = OUTPUT / key
        subprocess.run(["strip", "-o", exe, f"/tmp/artifacts/release/examples/{name}"], env=env, check=True)
        packed = OUTPUT / (key + ".gz")
        packed.write_bytes(gzip.compress(exe.read_bytes(), compresslevel=5, mtime=0))
        mapping = subprocess.check_output(["ldd", exe], env=dict(env, LD_LIBRARY_PATH=str(path)), text=True)
        symbols = run("objdump", "-T", str(exe))
        if str(lib) not in mapping or "not found" in mapping or "GLIBC_2.35" in symbols or "hypot" not in symbols:
            raise ValueError("incompatible math runtime linkage")
        report[key] = dict(binary_sha256=sha(exe), compressed=sha(packed), bytes=exe.stat().st_size, mapping=mapping)
    report.update(report["vortex"])
    verify_source(meta)
    report["passed"] = True
    save()


if __name__ == "__main__":
    build()
