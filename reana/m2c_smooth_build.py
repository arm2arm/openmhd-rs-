"""Build an M2c executable from frozen inputs and discover its regression controls."""
import gzip
import json
from pathlib import Path
import subprocess
from remote import OUTPUT, RUNTIME, SOURCE, WORK, environment, extract, sha, verify_source


def main(package="mhd-vector-pot", example="m2c-smooth-step", integration="m2c_coupled",
         unit_prefix="moving3::", output_dir="smooth", related_packages=(), additional_suites=(), features=(),
         example_tests=False):
    snapshot = json.loads((WORK / "snapshot.json").read_bytes())
    verify_source(snapshot)
    vendor = RUNTIME / "vendor"
    vendor.mkdir()
    extract(WORK / "vendor.tar.gz", vendor, regular_only=True)
    cargo = RUNTIME / "cargo"
    cargo.mkdir(exist_ok=True)
    (cargo / "config.toml").write_text('[source.crates-io]\nreplace-with="vendored"\n'
        '[source.vendored]\ndirectory=' + json.dumps(str(vendor)) + '\n')
    env = dict(environment(), CARGO_NET_OFFLINE="true", CARGO_BUILD_JOBS="4")
    out = OUTPUT / output_dir
    out.mkdir()
    report = dict(source=snapshot["source_revision"], lock=sha(SOURCE / "Cargo.lock"),
                  vendor=sha(WORK / "vendor.tar.gz"), runtime=sha(OUTPUT / "runtime.json"),
                  commands=[], programs={})
    packages = (package, *related_packages)
    suites = (integration, *additional_suites)
    feature_args = ["--features", ",".join(features)] if features else []
    example_test_args = ["--example", example] if example_tests else []
    commands = [
        ["cargo", "fmt", "--all", "--", "--check"],
        ["cargo", "clippy", "--workspace", "--all-targets", "--all-features", "--locked",
         "--offline", "--", "-D", "warnings"],
        ["cargo", "build", "--release", "--locked", "--offline", "-p", package,
         *feature_args, "--example", example, "--message-format=json"],
        ["cargo", "test", "--release", "--locked", "--offline",
         *[arg for name in packages for arg in ("-p", name)], "--lib",
         *[arg for suite in suites for arg in ("--test", suite)], *example_test_args, *feature_args,
         "--no-run", "--message-format=json"],
    ]
    expected = {example, *suites, *(name.replace("-", "_") for name in packages)}
    example_test_program = example + "-tests"
    if example_tests:
        expected.add(example_test_program)
    def save():
        (out / "build.json").write_text(json.dumps(report, indent=2) + "\n")
    for i, cmd in enumerate(commands):
        log = out / f"build-{i}.log"
        with log.open("xb") as f:
            rc = subprocess.run(cmd, cwd=SOURCE, env=env, stdout=f, stderr=subprocess.STDOUT).returncode
        report["commands"].append(dict(argv=cmd, returncode=rc, sha256=sha(log)))
        save()
        if rc:
            raise SystemExit(rc)
        if i >= 2:
            for line in log.read_text().splitlines():
                if not line.startswith("{"):
                    continue
                msg = json.loads(line)
                if msg.get("reason") != "compiler-artifact" or not msg.get("executable"):
                    continue
                program = msg["target"]["name"]
                if i == 3 and program == example and example_tests:
                    if msg["profile"]["test"] is not True:
                        continue
                    program = example_test_program
                if program not in expected:
                    continue
                binary = Path(msg["executable"])
                selectors = []
                if i == 3:
                    listing = subprocess.check_output([binary, "--list", "--format", "terse"], text=True)
                    selectors = [s[:-6] for s in listing.splitlines() if s.endswith(": test")
                                 and (program in suites or program == example_test_program or s.startswith(unit_prefix))]
                    if not selectors:
                        raise ValueError("missing test selectors")
                stripped = out / program
                subprocess.run(["strip", "-o", stripped, binary], check=True)
                data = stripped.read_bytes()
                zipped = out / (program + ".gz")
                zipped.write_bytes(gzip.compress(data, compresslevel=6, mtime=0))
                report["programs"][program] = dict(sha256=sha(stripped), bytes=len(data),
                    compressed_sha256=sha(zipped), selectors=selectors)
    if set(report["programs"]) != expected:
        raise ValueError("incomplete program catalog")
    verify_source(snapshot)
    save()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    kind = parser.add_mutually_exclusive_group()
    kind.add_argument("--one-box-transport", action="store_true")
    kind.add_argument("--curl-profiles", action="store_true")
    kind.add_argument("--compact-curl-profiles", action="store_true")
    kind.add_argument("--cubic-curl-profiles", action="store_true")
    kind.add_argument("--characteristic-transport", action="store_true")
    kind.add_argument("--c01-smooth", action="store_true")
    kind.add_argument("--c01-smooth-cfl", action="store_true")
    kind.add_argument("--kinetic-circuit", action="store_true")
    kind.add_argument("--kinetic-planes", action="store_true")
    kind.add_argument("--kinetic-vertex", action="store_true")
    kind.add_argument("--kinetic-exchange", action="store_true")
    kind.add_argument("--event-initial", action="store_true")
    kind.add_argument("--event-face-moments", action="store_true")
    kind.add_argument("--oblique-wave", action="store_true")
    kind.add_argument("--oblique-wave-large-geometry", action="store_true")
    kind.add_argument("--oblique-wave-indexed-geometry", action="store_true")
    kind.add_argument("--kinetic-contact", action="store_true")
    kind.add_argument("--prescribed-motion", action="store_true")
    args = parser.parse_args()
    if args.one_box_transport:
        main(example="m2c-one-box")
    elif args.curl_profiles:
        main(example="m2c-curl-profiles", integration="m2c_shared_motion")
    elif args.compact_curl_profiles:
        main(example="m2c-curl-profiles", integration="m2c_shared_motion",
             related_packages=("moving-mesh",), unit_prefix=("moving3::", "three_d::operator_mesh::metric::"))
    elif args.cubic_curl_profiles:
        main(example="m2c-curl-profiles", integration="m2c_shared_motion", related_packages=("moving-mesh",),
             unit_prefix=("moving3::", "operators3::cubic_face::", "three_d::operator_mesh::metric::",
                          "three_d::fit::rate::"))
    elif args.characteristic_transport:
        main(example="m2c-characteristic-box",
             unit_prefix=("moving3::characteristic::", "operators3::cubic_face_curl::"))
    elif args.c01_smooth:
        main(example="m2c-c01-smooth")
    elif args.c01_smooth_cfl:
        main(example="m2c-c01-smooth", example_tests=True)
    elif args.oblique_wave_indexed_geometry:
        main(example="m2c-alfven", features=("moving-mesh/large-geometry-budget",),
             related_packages=("moving-mesh",), unit_prefix=("moving3::", "three_d::"),
             additional_suites=("geometry3_analytic", "geometry3_controls", "parallel_geometry3",
                               "centroid_rates3", "dynamic_tessellation3", "shared_sweeps3"))
    elif args.oblique_wave_large_geometry:
        main(example="m2c-alfven", features=("moving-mesh/large-geometry-budget",))
    elif args.oblique_wave:
        main(example="m2c-alfven")
    elif args.prescribed_motion:
        main(example="m2-motion-gcl", integration="shared_sweeps3", related_packages=("moving-mesh",),
             unit_prefix=("three_d::", "moving3::"))
    elif args.event_face_moments:
        main(example="m2c-event-initial", related_packages=("moving-mesh",),
             unit_prefix=("moving3::", "operators3::", "three_d::"),
             additional_suites=("geometry3_analytic", "geometry3_controls", "parallel_geometry3",
                               "centroid_rates3", "persistent_vertex3", "shared_sweeps3",
                               "dynamic_tessellation3", "kinetic_exchange3", "m2b_operators",
                               "m2c_motion", "m2c_shared_motion"))
    elif args.event_initial:
        main(example="m2c-event-initial")
    elif args.kinetic_exchange:
        main("moving-mesh", "kinetic-exchange3", "kinetic_exchange3", "three_d::kinetic::", "kinetic")
    elif args.kinetic_vertex:
        main("moving-mesh", "kinetic-vertex3", "kinetic_vertex3", "three_d::kinetic::", "kinetic")
    elif args.kinetic_contact:
        main("moving-mesh", "kinetic-contact3", "kinetic_contact3", "three_d::kinetic::", "kinetic")
    elif args.kinetic_planes:
        main("moving-mesh", "kinetic-planes3", "kinetic_planes3", "three_d::kinetic::", "kinetic")
    elif args.kinetic_circuit:
        main("moving-mesh", "kinetic-circuit3", "kinetic_circuit3", "three_d::kinetic::", "kinetic")
    else:
        main()
