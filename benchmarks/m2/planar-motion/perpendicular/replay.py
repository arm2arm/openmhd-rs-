"""Stage or execute the archived perpendicular shock analysis on REANA."""
import argparse
import json
from pathlib import Path
import shutil
import sys

from campaign import BINARY, BRANCHES, GROUPS, HERE, IMAGE_SHA, SHOCK, SIZES, path_for, require, sha

OUTPUTS = ("perpendicular.png", "runs.csv", "snapshots.csv", "regions.csv",
           "changes.csv", "decisions.csv")


def cases():
    yield "controls", "jump"
    for mode in BRANCHES:
        for control in ("uniform", "probe"):
            yield "controls", f"{mode}-{control}"
        for n in SIZES:
            yield "profiles", f"{mode}-{n}"


def pack():
    """Package the last downloaded receipt on the worker, before the full replay."""
    import lzma
    import shlex
    from campaign import packet
    meta = json.loads(Path("meta.json").read_text())
    tag = "moving-64"
    phase = "profiles"
    name = f"om26-{GROUPS[phase]}-{tag}"
    status, = json.loads(Path("status.last").read_text())
    require(status["name"] == name and str(status["run_number"]) == "1"
            and status["status"] in ("finished", "failed"), "profile workflow")
    require(meta["inputs"] == {"solver": BINARY}, "profile executable")
    require(name == meta["name"] and meta["cpu"] == meta["threads"] == 4, "case")
    require(meta["memory"] == "4Gi" and meta["image_sha256"] == IMAGE_SHA, "resources")
    digest = sha(Path("execute.sh").read_bytes())
    require(digest == meta["command_sha256"], "case command")
    payload = (f"{name}.1\n{digest}  execute.sh\n".encode() + Path("progress").read_bytes()
               + b"--- REANA receipt ---\n" + Path("receipt").read_bytes())
    target = path_for(phase, tag)
    target.write_bytes(lzma.compress(payload, preset=6))
    # The full receipt check independently rebuilds the registered command.
    packet(phase, tag, shlex.join(meta["args"]))


def stage(destination, raw):
    """Only copy small inputs and write a spec. Do not decompress on the submission host."""
    project = HERE.parents[3]
    sys.path.insert(0, str(project/"scripts"))
    from reana_cases import IMAGE
    require(IMAGE.endswith("@sha256:"+IMAGE_SHA), "unexpected analysis image")
    destination.mkdir(parents=True, exist_ok=False)
    shock, bench = (str(p.relative_to(project)) for p in (SHOCK, HERE))
    inputs = []
    steps = ["set -eu", "export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1",
             "export PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=$PWD/mpl",
             "sha256sum -c inputs.sha256", f"b={bench}",
             f"mkdir -p {shock}/rows $b/rows/controls $b/rows/profiles"]
    def copy(path, target=None):
        require(path.name not in inputs, "input collision")
        shutil.copyfile(path, destination/path.name)
        inputs.append(path.name)
        if target:
            steps.append(f"cp {path.name} {target}/")
    for filename in ("campaign.py", "reduction.py", "localize.py", "figure.py", "replay.py"):
        copy(HERE/filename, "$b")
    copy(SHOCK/"prepare.py", shock)
    copy(SHOCK/"rows/jump.txt", shock+"/rows")
    for phase, tag in cases():
        if raw and tag == "moving-64":
            continue
        copy(path_for(phase, tag), "$b/rows/"+phase)
    if raw:
        for file in ("meta.json", "status.last", "execute.sh", "out/progress", "out/receipt"):
            copy(raw/file)
        steps.append("python3 -B $b/replay.py --pack")
    steps += [
        "date -u",
        """python3 -B -c 'import sys,numpy,matplotlib;print(sys.version,numpy.__version__,matplotlib.__version__)'""",
        "python3 -B $b/campaign.py preflight",
        "python3 -B $b/campaign.py receipts",
        "for dir in primary repeat; do",
        '    python3 -B $b/reduction.py --csv "$dir" > "$dir.log"',
        '    python3 -B $b/localize.py "$dir" >> "$dir.log"',
        '    python3 -B $b/figure.py "$dir"',
        "done",
        "diff -rq primary repeat",
        "echo Identical CSV and plot bytes",
        "cmp primary.log repeat.log",
        "echo Identical replay logs",
        "cat primary.log",
        "sha256sum primary/*",
        "cp $b/rows/profiles/moving-64.txt.xz .",
        "cp primary/* .",
        "date -u",
    ]
    outputs = ["moving-64.txt.xz", *OUTPUTS]
    steps.append("sha256sum " + " ".join(outputs))
    (destination/"analyze.sh").write_text("\n".join(steps)+"\n")
    (destination/"inputs.sha256").write_text("".join(
        f"{sha((destination/name).read_bytes())}  {name}\n" for name in inputs))
    inputs.extend(("analyze.sh", "inputs.sha256"))
    step = dict(name="replay", environment=IMAGE, compute_backend="kubernetes",
                kubernetes_cpu_request="1", kubernetes_cpu_limit="1",
                kubernetes_memory_limit="2Gi",
                commands=["bash analyze.sh > analysis.log 2>&1 || { tail -30 analysis.log; exit 1; }"])
    spec = dict(version="0.9.0", inputs=dict(files=inputs),
                workflow=dict(type="serial", specification=dict(steps=[step])),
                outputs=dict(files=[*outputs, "analysis.log"]))
    (destination/"reana.yaml").write_text(json.dumps(spec, indent=2)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, nargs="?")
    parser.add_argument("--last-profile", type=Path,
                        help="Include the original unpacked final download")
    parser.add_argument("--pack", action="store_true", help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.pack:
        pack()
    elif options.destination:
        stage(options.destination, options.last_profile)
    else:
        parser.error("Provide a new staging directory")
