"""Recreate independent REANA inputs as uncompressed slices of the recorded files."""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[5]
DATA = HERE/"evidence"
REFERENCE = HERE.parents[3]/"gas-box/arepo"
sys.path.insert(0, str(HERE.parent))
from prepare import stage

PHASES = {"checks": "controls.json", "input": "extracts.json",
          "join": "joined-receipt.json", "plot": "summary-receipt.json"}


def inputs(phase, key, archive):
    files = {"lineage.py": HERE/"lineage.py", "measure.py": HERE/"measure.py",
             "cosmic_groups.py": REPO/"scripts/cosmic_groups.py"}
    if phase == "plot":
        return {"summary.py": HERE/"summary.py", "cosmic_groups.py": files["cosmic_groups.py"],
                "joined.json": DATA/"joined.json"}
    if phase == "checks":
        files["test_lineage.py"] = HERE/"test_lineage.py"
        if key == "native":
            for name in ("a-0.0156.bin.gz", "a-0.0157.bin.gz", "a-0.0157.bin.ids.gz"):
                files[name] = archive/name
    elif phase == "input":
        if key == "initial":
            for side in (32, 64):
                for name in (f"start{side}.bin", f"ics{side}.hdf5"):
                    files[name] = archive/name
        else:
            index, side = key.split("-")
            files["state.hdf5"] = archive/(key+".hdf5")
            if index == "004":
                files["z4.json"] = HERE.parents[1]/"dense/evidence/z4.json"
            else:
                files["published.json"] = REFERENCE/f"rows/arepo-{side}.json"
    elif phase == "join":
        for tag in sorted(json.loads((DATA/"extracts.json").read_bytes())["jobs"]):
            for name in (tag+".json", tag+".gz"):
                files[name] = DATA/name
    return files


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=PHASES)
    cli.add_argument("destination", type=Path)
    cli.add_argument("--archive", type=Path)
    args = cli.parse_args()
    if args.phase in ("checks", "input") and not args.archive:
        cli.error("--archive required for controls or source catalogues")
    receipts = json.loads((DATA/PHASES[args.phase]).read_bytes())
    for key, job in receipts["jobs"].items():
        folder = args.destination/key
        stage(job, inputs(args.phase, key, args.archive), folder)
        if args.phase in ("input", "plot"):
            path = folder/"reana.yaml"
            spec = json.loads(path.read_bytes())
            spec["outputs"]["files"].append("payload.gz" if args.phase == "input" else "membership.png")
            path.write_text(json.dumps(spec))
