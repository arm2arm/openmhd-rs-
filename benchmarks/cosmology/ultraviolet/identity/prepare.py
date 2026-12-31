"""Stage changed Rust files against an existing, verified serial or MPI build."""
from io import BytesIO
import json
from pathlib import Path
import sys
import tarfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3]/"scripts"))
from prepare_linux_build import DRIVERS, SOURCES, git, sha


def bundle(path, files):
    with tarfile.open(path, "x") as archive:
        for name, data in files.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            archive.addfile(entry, BytesIO(data))


def stage(previous, folder, *, onset=None):
    raw = (previous/"build-input.json").read_bytes()
    old = json.loads(raw)
    verified = json.loads((previous/"out/build.json").read_bytes())
    assert verified["plan"] == sha(raw) and verified["status"] == "finished"
    assert not any(row["status"] for row in verified["commands"]
                   if not (onset and row["name"] == "fmt"))
    run = json.loads((previous/"done").read_bytes())
    assert run["status"] == "finished" and str(run["run_number"]) == "1"
    base = old["source_revision"]
    tip = git("rev-parse", onset or "HEAD").decode().strip()
    assert not git("status", "--porcelain", "--", *SOURCES, *DRIVERS)
    lines = git("diff", "--no-renames", "--name-status", base, tip, "--", *SOURCES).decode()
    paths = []
    for line in lines.splitlines():
        status, path = line.split("\t")
        if status not in ("A", "M") or not path.endswith(".rs"):
            raise ValueError("use a fresh build for "+line)
        paths.append(path)
    if not paths:
        raise ValueError("no changed sources")
    changed = git("archive", "--format=tar", tip, "--", *paths)
    script = (HERE.parent/"build.py").read_bytes()
    plan = dict(old, source_revision=tip, identity=True, magnetic=False, format=paths,
                example="cosmic-ids-mpi" if old["mpi"] else "cosmic-box",
                delta=dict(base=base, base_plan=sha(raw), sha256=sha(changed), files=paths))
    if onset:
        assert old["example"] == "uv-onset" and not old["mpi"]
        plan.update(example=old["example"], identity=False, format=old["format"])
    plan["drivers"]["build.py"] = sha(script)
    links = []
    for driver in DRIVERS:
        name = Path(driver).name
        assert sha(git("show", tip+":"+driver)) == plan["drivers"][name]
        links.append(name)
    for archive in plan["archives"].values():
        links.extend(archive["parts"])
    packed = (json.dumps(plan, sort_keys=True, indent=2)+"\n").encode()
    key = sha(packed)
    label = ("onset-" if onset else "ids-")+key[:10]
    folder.mkdir(parents=True, exist_ok=False)
    (folder/"build-input.json").write_bytes(packed)
    payload = folder/(label+".tar")
    bundle(payload, {"changes.tar": changed, "build-input.json": packed, "build.py": script})
    assert payload.stat().st_size < 2_500_000
    command = (f"echo '{sha(payload.read_bytes())}  {payload.name}' | sha256sum -c - && "
               f"mkdir {label} && cd {label} && python3 -m tarfile -e ../{payload.name} . && "
               "ln -s "+" ".join("../"+part for part in links)+" . && "
               f"timeout 2700 python3 -Bu build.py {key}")
    spec = json.loads((previous/"reana.yaml").read_bytes())
    step, = spec["workflow"]["specification"]["steps"]
    step.update(name="build-"+label, commands=[command])
    spec["inputs"]["files"] = [*links, payload.name]
    spec["outputs"]["files"] = [label+"/"+s for s in ("build.json", "fmt.diff", "clippy.log")]
    if onset:
        spec["outputs"]["files"].extend([label+"/tests.gz", label+"/solver.gz"])
    (folder/(label+".yaml")).write_text(json.dumps(spec, indent=2)+"\n")
    (folder/"origin").write_text(run["name"]+".1\n")
    (folder/"label").write_text(label+"\n")
    print(folder, label, len(paths), payload.stat().st_size)


if __name__ == "__main__":
    if len(sys.argv) == 4:
        stage(Path(sys.argv[1]), Path(sys.argv[2]), onset=sys.argv[3])
    else:
        for kind in ("root", "mpi"):
            stage(Path(sys.argv[1])/kind, Path(sys.argv[2])/kind)
