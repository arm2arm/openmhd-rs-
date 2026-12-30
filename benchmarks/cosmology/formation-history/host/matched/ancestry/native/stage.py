"""Stage exact raw chunks for REANA. This does not execute the benchmarks."""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
DATA = HERE/"evidence"
PREVIOUS = HERE.parent/"evidence"
COSMOLOGY = HERE.parents[4]
ROOT = HERE.parents[6]
sys.path.insert(0, str(HERE.parents[1]))
from prepare import stage

PHASES = {
    "opening": ["origin"],
    "checks": ["test-components", "test-fields"],
    "boxes": ["native-32", "native-64",
              *(f"ref-{k}-{n}" for k in (0, 1) for n in (32, 64))],
    "resolution": [*(f"resolution-{code}-{k}" for k in (0, 1) for code in ("native", "ref")),
                   "cost-32", "cost-64"],
    "same": [f"same-{k}-{n}" for k in (0, 1) for n in (32, 64)],
    "source": ["source-32", "source-64"],
    "views": [f"view-{k}-{n}" for k in (5, 6, 7) for n in (32, 64)],
    "targets": ["target-5", "target-6", "target-7"],
}


def sources(key, archive):
    kind, *args = key.split("-")
    if kind not in ("resolution", "cost", "test", "target") and archive is None:
        raise ValueError(f"{key} requires --archive")
    first = ("opening" if kind in ("origin", "native", "ref") else
             "transfer" if kind == "source" else
             "target" if kind in ("view", "target") else "pair")
    if first == "target" and args[0] == "7":
        first = "next_output"
    common = [HERE/f"{first}.py", HERE.parent/"lineage.py",
              HERE.parent/"measure.py", ROOT/"scripts/cosmic_groups.py"]
    files = {f.name: f for f in common}
    outputs = []
    if kind == "origin":
        for name in ("a-0.0156.bin.gz", "a-0.0156.bin.ids.gz"):
            files[name] = archive/name
    elif kind == "test":
        files["test_pair.py"] = HERE/"test_pair.py"
    elif kind in ("native", "ref"):
        files["trajectory.py"] = HERE/"trajectory.py"
        side = args[-1]
        if kind == "native":
            files["opening.bin"] = archive/f"start{side}.bin"
            files["solver.gz"] = archive/"solver.gz"
            files["build.json"] = DATA/"build.json"
            indices = ["0", "1"]
        else:
            files["state.hdf5"] = archive/f"{key}.hdf5"
            indices = [args[0]]
        outputs += [f"{item}-{k}.gz" for k in indices for item in ("groups", "phase")]
        if kind == "native":
            outputs += ["restore.json", "driver.json", "box/history.tsv"]
            outputs += [f"box/{name}.bin{ext}" for name in ("restart", "a-0.0476", "a-0.0909")
                        for ext in ("", ".ids")]
    elif kind == "view":
        files["state.hdf5"] = archive/f"{key}.hdf5"
        outputs.append("payload.gz")
    elif kind == "target":
        k, = args
        stems = ["initial"] if k == "7" else ["initial", "011-32", "011-64"]
        for stem in stems:
            for ext in (".json", ".gz"):
                files[stem+ext] = PREVIOUS/(stem+ext)
        for side in ("32", "64"):
            for ext in (".json", ".gz"):
                files[f"{int(k):03d}-{side}{ext}"] = DATA/f"view-{k}-{side}{ext}"
        if k == "7":
            for n in ("32", "64"):
                files[f"cost-{n}.json"] = DATA/f"cost-{n}.json"
                files[f"historical-{n}.tsv"] = COSMOLOGY/f"gas-box/motion/rows/collapsing-{n}-history.tsv"
    elif kind == "source":
        side, = args
        files["mpi_runtime.py"] = ROOT/"reana/m3/mpi_runtime.py"
        files["solver.gz"] = archive/"mpi-solver.gz"
        files["mpi-build.json"] = DATA/"mpi-build.json"
        files["native.json"] = DATA/f"native-{side}.json"
        files["parent.bin"] = archive/f"z10-{side}.bin"
        files["parent.ids"] = archive/f"z10-{side}.bin.ids"
        outputs += ["box/c2-origin.txt", "box/a-0.09090909090909091.bin"]
    elif kind == "cost":
        side, = args
        name = f"native-{side}.json"
        files[name] = DATA/name
        files["historical.tsv"] = COSMOLOGY/f"gas-box/motion/rows/collapsing-{side}-history.tsv"
    elif kind in ("same", "resolution"):
        if kind == "same":
            k, side = args
            if side == "32":
                files["original.bin"] = archive/f"old-{k}-32.bin"
            pairs = [("native", side), ("ref", side)]
        else:
            code, k = args
            for name in ("initial.json", "initial.gz"):
                files[name] = PREVIOUS/name
            pairs = [(code, "32"), (code, "64")]
        for code, n in pairs:
            stem = f"{code}-{k}-{n}"
            files[stem+".json"] = DATA/(f"native-{n}.json" if code == "native" else stem+".json")
            files[stem+".gz"] = DATA/(stem+".gz")
            if kind == "same":
                files[stem+".phase.gz"] = archive/(stem+".phase.gz")
    else:
        raise ValueError(kind)
    return files, outputs


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=PHASES)
    cli.add_argument("destination", type=Path)
    cli.add_argument("--archive", type=Path)
    cli.add_argument("--only", help="stage a single case in this phase")
    args = cli.parse_args()
    cases = PHASES[args.phase]
    if args.only:
        if args.only not in cases:
            cli.error(f"unknown case {args.only!r} in {args.phase}")
        cases = [args.only]
    for key in cases:
        job = json.loads((DATA/(key+"-receipt.json")).read_bytes())
        files, outputs = sources(key, args.archive)
        stage(job, files, args.destination/key, outputs)
