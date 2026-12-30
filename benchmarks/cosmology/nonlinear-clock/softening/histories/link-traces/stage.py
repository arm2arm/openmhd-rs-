"""Recover the fixed ID cohort and short windows from the original C1 archives."""
import argparse
import csv
import json
from pathlib import Path

from packet import compact, digest, require, restore

HERE = Path(__file__).resolve().parent
OLD = HERE.parent
CLOCKS = ("coarse", "local", "fine", "joint")
EPOCHS = (0.3535533905932738, 0.5946035575013605)
LATE = ["late-" + k for k in CLOCKS]
RESTARTS = [f"a{i}-{k}" for i in (1, 2) for k in CLOCKS]
SHARED = [f"s{i}-{k}" for i in (1, 2) for k in CLOCKS[1:]]
KEYS = LATE + RESTARTS + SHARED


def links():
    with (OLD/"bridges/margins.tsv").open() as stream:
        return [(int(row["primary"]), int(row["id1"]), int(row["id2"]))
                for row in csv.DictReader(stream, delimiter="\t")
                if any(row[k].startswith("eps020-") for k in ("transition", "cut"))]


def ids():
    return sorted({key for _, i, j in links() for key in (i, j)})


def archived(stage, clock):
    key = "eps020-" + clock
    folder = OLD/stage
    row = json.loads((folder/"provenance.json").read_bytes())["runs"][key]
    raw = (folder/(key + ".txt")).read_bytes()
    require(digest(raw) == row["archived_sha256"], key + " receipt")
    return json.loads(raw)


def step_log(folder, files, epoch):
    def read(name):
        require(digest((folder/name).read_bytes()) == files[name], name + " archive")
        with (folder/name).open() as f:
            return list(csv.DictReader(f))

    snapshot = read("snapshots.csv")[epoch]
    step = int(snapshot["step"]) + 1
    rows = [r for r in read("block_timesteps.csv") if int(r["step"]) == step]
    require(rows and all(float(r["scale_start"]) == EPOCHS[epoch-1]
                         and r["mesh_evaluations"] == "1" for r in rows), "original step")
    return rows


def encode(plan):
    return (json.dumps(plan, sort_keys=True) + "\n").encode()


def stage(native, clustered, target):
    target.mkdir(parents=True, exist_ok=False)
    require(len(links()) == 11, "cohort")
    plans = {}
    for key in KEYS:
        group, clock = key.split("-")
        source = "coarse" if key in SHARED else clock
        late = archived("late", clock)
        args = late["command"]
        selected = ids()
        args[8:8] = ["--trace-ids", ",".join(map(str, selected))]
        expected = {}
        if key in LATE:
            initial = clustered
            packet = "late.bin"
            start, end = late["epochs"]
            expected = late["files"]
            input_hash = late["initial"]
        else:
            epoch = int(group[1])
            folder = native/("eps020-" + source)
            files = archived("full", source)["files"]
            rows = step_log(folder, files, epoch)
            initial = folder/f"particles-{epoch:04}.csv"
            packet = f"a{epoch}-{source}.bin"
            start, end = EPOCHS[epoch-1], float(rows[0]["scale_end"])
            input_hash = files[initial.name]
            args[-4] = str(start)
            expected = {"configuration.txt": late["files"]["configuration.txt"],
                        "particles-0000.csv": input_hash}
        path = target/packet
        if not path.exists():
            raw = initial.read_bytes()
            require(digest(raw) == input_hash, key + " input")
            data = compact(raw)
            require(restore(data, start) == raw, key + " non-reversible packet")
            path.write_bytes(data)
        plan = dict(key=key, start=start, end=end, selected=selected, command=args,
                    initial=input_hash, packet=packet, packed=digest(path.read_bytes()),
                    originals=expected, clock=rows if key in RESTARTS else None)
        (target/(key + ".json")).write_bytes(encode(plan))
        plans[key] = plan
        print("staged", key, flush=True)
    return plans


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("native", type=Path)
    cli.add_argument("clustered", type=Path)
    cli.add_argument("target", type=Path)
    opt = cli.parse_args()
    stage(opt.native, opt.clustered, opt.target)
