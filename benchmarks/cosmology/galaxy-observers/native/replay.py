"""Verify the stored dense packets and remeasure native outputs without evolution."""
import argparse
import json
import tarfile
import tempfile
from pathlib import Path

from measure import ENDS, UNIT, check_archive, digest, require

HERE = Path(__file__).resolve().parent
CONTROLS = HERE / "controls"
FIRST_SOLVER = "042f5b1362c9feaad15d29c3ff9eac702ddc9208ad7b055074a9ad2333d81b22"


def verify(group, names):
    scripts = [HERE.parent.parent / "parent-halo/parent_halo.py", HERE.parent / "observers.py",
               HERE / "measure.py", HERE / "run.py"]
    inputs = {path.name: digest(path) for path in scripts}
    if group.endswith("01"):
        # The first three runs used the original scripts at e6356ba28.
        inputs["solver"] = FIRST_SOLVER
        inputs["measure.py"] = "d9fb25b81afcc5a3f04355764528b31882f452d7e21434ec58ac7efc5dce06f0"
        inputs["run.py"] = "1b1b097e5a7d82cba3a0732823c8d046a58ddea75c81e1bfc34736a8ec111190"
    else:
        inputs["solver"] = "8c34031277ceaaa79bb2d10f8c7b7244259fa69bb2bea95610e6877b1a839513"
    records = json.loads((CONTROLS / f"{group}.json").read_bytes())
    for name, run in zip(sorted(names), records, strict=True):
        log = CONTROLS / (name + ".txt")
        require(run["name"] == f"c1a30-{group}-{name}.1" and run["inputs"] == inputs and
                run["cpu"] == run["threads"] == 1 and run["memory"] == "4Gi" and
                run["output_sha256"] == digest(log), "invalid receipt " + name)
        receipt = (CONTROLS / (name + ".receipt")).read_text().splitlines()
        require(all(f"{h}  {k}" in receipt for k, h in inputs.items()) and
                "status 0" in receipt and digest(log) + "  progress" in receipt,
                "worker receipt " + name)
        if name in ("compile", "launchpre"):
            require("dense observer v1" in log.read_text(), "preflight")
        else:
            require(run["snapshots_sha256"] + "  snapshots" in receipt and
                    run["args"] == ["python3", "-B", "run.py", name, "snapshots"] and
                    run["snapshots_sha256"] == digest(CONTROLS / (name + ".tar.gz")) and
                    name + " verified " in log.read_text(), name)


def unpack(name, folder):
    folder.mkdir()
    with tarfile.open(CONTROLS / (name + ".tar.gz"), "r:gz") as archive:
        for member in archive:
            path = Path(member.name)
            require(member.isfile() and not path.is_absolute() and ".." not in path.parts,
                    "unsafe archive")
            target = folder / path
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as out:
                out.write(archive.extractfile(member).read())


def replay(folder):
    verify("densepre01", ["compile"])
    verify("densecases01", ["active", "dense", "seed"])
    verify("densepre02", ["launchpre"])
    verify("densecases02", ["launch"])
    report = {}
    for case in ENDS:
        root = folder / case
        unpack(case, root)
        data = check_archive(root, case)
        require(data == json.loads((root / "audit.json").read_bytes()), "different audit " + case)
        final = root / "box" / f"a-{ENDS[case][-1]}.bin"
        require(final.read_bytes() == (root / "box/restart.bin").read_bytes(), "final checkpoint")
        if case == "launch":
            data["excess_if_kicks_added_over_initial"] = data["kicked_msun"] / (UNIT * data["initial_gas"])
        report[case] = dict(data, inputs={str(p.relative_to(root)): digest(p) for p in root.rglob("*")
                                         if p.is_file()})
    print(json.dumps(report, indent=2, allow_nan=False, sort_keys=True))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--keep", type=Path, help="empty folder for extracted control packets")
    args = cli.parse_args()
    with tempfile.TemporaryDirectory() as work:
        dest = args.keep or Path(work)
        dest.mkdir(parents=True, exist_ok=True)
        replay(dest)
