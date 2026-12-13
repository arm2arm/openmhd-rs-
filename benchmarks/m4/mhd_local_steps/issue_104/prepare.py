#!/usr/bin/env python3
"""Stage independent REANA diagnostics after the normal preflight."""

import argparse
from io import BytesIO
import gzip
import json
from pathlib import Path
import tarfile
from types import SimpleNamespace

from campaign import HERE, bits, local_intervals, replay_targets, wave_cases
from prepare_reana import encode, sha, stage


FAILING = {"standing-8-fixed", "standing-8-rigid", "standing-16-fixed",
           "travelling-8-rigid", "travelling-16-fixed"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("build", type=Path)
    parser.add_argument("revision")
    parser.add_argument("output", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--fallback", action="store_true", help="stage subdivided Heun replays")
    modes.add_argument("--trace-passing", action="store_true",
                       help="replay the original 12 passing-family cases with clock tracing")
    parser.add_argument("--family", action="append", choices=sorted(FAILING))
    args = parser.parse_args()
    build = json.loads((args.build / "build.json").read_bytes())
    if not build["passed"] or build["source"] != args.revision:
        raise ValueError("wrong or unsuccessful diagnostic preflight")
    native = build["programs"]["m2c-alfven"]
    packed = (args.build / "m2c-alfven.gz").read_bytes()
    if sha(packed) != native["packed_sha256"] or sha(gzip.decompress(packed)) != native["sha256"]:
        raise ValueError("preflight binary digest differs")
    cases = {case["name"]: case for case in wave_cases()}
    names = []

    def package(name, case, env=None, clock=None):
        source = args.archive / case["name"]
        original = json.loads((source / "outputs/case-results.json").read_bytes())
        catalog = (source / "catalog.txt").read_bytes()
        if sha(catalog) != original["case"]["catalog_sha256"]:
            raise ValueError(f"{name} archived catalog digest differs")
        spec = dict(case, name=name, source=build["source"], binary=native, threads=4,
                    catalog_sha256=sha(catalog), diagnostic_env=dict(env or {}, MHD104_TRACE="1"),
                    freeze_sha256=sha((HERE.parent / "FREEZE.md").read_bytes()))
        inputs = {"binary.gz": packed, "catalog.txt": catalog,
                  "reana_case.py": (HERE.parent / "reana_case.py").read_bytes(),
                  "reana_diagnostic.py": (HERE / "reana_diagnostic.py").read_bytes()}
        if clock:
            inputs["clock.txt"] = ("\n".join(clock) + "\n").encode()
            spec["diagnostic_clock_sha256"] = sha(inputs["clock.txt"])
        inputs["case.json"] = encode(spec)
        names.append(stage(args.output / name, inputs, "reana_diagnostic.py",
                           ["case-results.json", "traces.tar.gz"], 4, "8Gi", 1800,
                           "wave-clock-diagnostic"))

    committed = json.loads((HERE.parent / "evidence/reana-short-9770fd00.json").read_bytes())
    families = {case["pair"].removeprefix("wave-") for case in cases.values()}
    selected = families - FAILING if args.trace_passing else (args.family or FAILING)
    if args.trace_passing and args.family:
        raise ValueError("the trace-only replay uses all three passing families")
    for family in sorted(selected):
        pair = f"wave-{family}"
        original = {level: cases[f"{pair}-{level}"] for level in ("global", "0", "1", "2")}
        if args.trace_passing:
            for case in original.values():
                package(case["name"], case)
            continue

        def accepted_stdout(level):
            folder = args.archive / original[level]["name"] / "outputs"
            receipt = json.loads((folder / "case-results.json").read_bytes())
            expected = committed["records"][original[level]["name"]]
            if any(receipt[k] != expected[k] for k in ("case", "runs")):
                raise ValueError(f"{folder} differs from the committed receipt")
            with tarfile.open(folder / "traces.tar.gz") as archive:
                data = archive.extractfile("evolution.stdout").read()
            if sha(data) != receipt["runs"]["evolution"]["stdout"]:
                raise ValueError(f"{folder} has an unverified clock")
            return SimpleNamespace(open=lambda _: BytesIO(data))

        if not args.fallback:
            for case in original.values():
                package(case["name"], case)
            for denominator in (4096, 8192):
                package(f"fine-{family}-{denominator}", original["global"],
                        {"MHD104_GLOBAL_DENOM": str(denominator)})
            coarse, _ = local_intervals(accepted_stdout("0"))
            for level in ("0", "2"):
                package(f"macro-{family}-{level}", original[level],
                        {"MHD104_MACRO_REPLAY": "clock.txt"},
                        [bits(interval[-1]["time"]) for interval in coarse])
            if family == "travelling-8-rigid":
                for denominator in (2048, 4096):
                    for mode in ("mixed", "uniform"):
                        env = {"MHD104_LOCAL_DENOM": str(denominator)}
                        if mode == "uniform":
                            env["MHD104_UNIFORM_MIDPOINT"] = "1"
                        package(f"{mode}-{family}-{denominator}", original["0"], env)
        subdivision = 2 if args.fallback else 1
        for level in ("0", "2"):
            package(f"replay-{family}-{level}-{subdivision}", original["global"],
                    {"MHD104_REPLAY": "clock.txt"},
                    list(replay_targets(accepted_stdout(level), subdivision)))
    (args.output / "experiment.json").write_bytes(encode(dict(
        source=build["source"], baseline="9770fd0026f13a4cb0cd923393d84e96bdf275f3",
        threads=4, packages=names)))


if __name__ == "__main__":
    main()
