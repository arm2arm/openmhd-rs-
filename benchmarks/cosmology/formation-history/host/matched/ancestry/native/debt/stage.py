"""Recreate independent REANA jobs from raw chunks and immutable receipts."""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
DATA = HERE/"evidence"
PREVIOUS = HERE.parent/"evidence"
ROOT = HERE.parents[7]
sys.path.insert(0, str(HERE.parents[2]))
from prepare import stage

PHASES = dict(checks=["test-entropy", "test-bins", "test-union"],
              inputs=["initial-32", "initial-64",
                      *(f"reference-{k}-{n}" for k in (0, 1) for n in (32, 64))],
              native=[f"box-{k}-{n}" for k in (0, 1) for n in (32, 64)],
              summary=["balance"])


def sources(key, archive):
    if key == "balance":
        files = {"summary.py": HERE/"summary.py"}
        prior = ["initial-32", "initial-64",
                 *(f"{code}-{k}-{n}" for k in (0, 1) for n in (32, 64)
                   for code in ("box", "reference"))]
        for tag in prior:
            for ext in (".json", "-receipt.json"):
                files[tag+ext] = DATA/(tag+ext)
        return files
    files = {f.name: f for f in [HERE/"fields.py", HERE.parents[1]/"lineage.py",
                                 HERE.parents[1]/"measure.py", ROOT/"scripts/cosmic_groups.py"]}
    kind, *args = key.split("-")
    if kind == "test":
        files["test_fields.py"] = HERE/"test_fields.py"
        return files
    if archive is None:
        raise ValueError(f"{key} requires --archive")
    files["opening.py"] = HERE/"opening.py"
    n = args[-1]
    if kind == "initial":
        files["state.bin"] = archive/f"start{n}.bin"
    elif kind == "reference":
        name = f"ref-{args[0]}-{n}"
        files["frame.json"] = PREVIOUS/(name+".json")
        files["state.hdf5"] = archive/(name+".hdf5")
    elif kind == "box":
        z = (20, 10)[int(args[0])]
        files["audit.py"] = HERE/"audit.py"
        files["initial.json"] = DATA/f"initial-{n}.json"
        files["native.json"] = PREVIOUS/f"native-{n}.json"
        files["view.json"] = PREVIOUS/f"view-7-{n}.json"
        files["view.gz"] = PREVIOUS/f"view-7-{n}.gz"
        files["target.json"] = PREVIOUS/"target-7.json"
        files["state.bin"] = archive/f"z{z}-{n}.bin"
        files["state.ids"] = archive/f"z{z}-{n}.bin.ids"
    else:
        raise ValueError(kind)
    return files


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=PHASES)
    cli.add_argument("destination", type=Path)
    cli.add_argument("--archive", type=Path)
    cli.add_argument("--only")
    args = cli.parse_args()
    cases = PHASES[args.phase]
    if args.only:
        if args.only not in cases:
            cli.error(f"unknown case {args.only!r} in {args.phase}")
        cases = [args.only]
    for key in cases:
        job = json.loads((DATA/(key+"-receipt.json")).read_bytes())
        stage(job, sources(key, args.archive), args.destination/key)
