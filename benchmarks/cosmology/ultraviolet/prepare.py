"""Stage uncompressed local source, locked dependencies and the Linux UV builder."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]/"scripts"))
from prepare_linux_build import prepare, sha


def stage(folder, mpi):
    prepare(folder, mpi, "cosmic-box-mpi" if mpi else "cosmic-box", None if mpi else "galaxy-sim")
    plan_path = folder/"build-input.json"
    plan = json.loads(plan_path.read_bytes())
    script = (HERE/"build.py").read_bytes()
    (folder/"build.py").write_bytes(script)
    plan["drivers"]["build.py"] = sha(script)
    plan["format"] = ["apps/openmhd-mpi/examples/cosmic-box-mpi.rs"] if mpi else [
        "crates/galaxy-ism/src/"+name+".rs" for name in ("lib", "radiation", "photo")
    ] + ["crates/galaxy-sim/"+name+".rs" for name in (
        "src/cosmic", "src/cosmic/thermal", "src/cosmic/stars", "src/cosmic/stars/checkpoint",
        "src/cosmic/stars/checkpoint/divided", "src/cosmic/stars/stellar_mpi",
        "examples/cosmic-box", "tests/cosmic_uv", "tests/cosmic_cooling")]
    raw = (json.dumps(plan, sort_keys=True, indent=2)+"\n").encode()
    plan_path.write_bytes(raw)
    spec_path = folder/"reana.yaml"
    spec = json.loads(spec_path.read_text())
    spec["inputs"]["files"].append("build.py")
    step, = spec["workflow"]["specification"]["steps"]
    step["commands"] = ["timeout 2700 python3 -Bu build.py "+sha(raw)]
    spec["outputs"]["files"] = ["build.json", "fmt.diff", "solver.gz", "clippy.log"] + (
        ["linked.log"] if mpi else ["tests.gz", "cooling.gz"])
    spec_path.write_text(json.dumps(spec, indent=2)+"\n")
    kind = "mpi" if mpi else "root"
    (folder/"intent").write_text("om26-uv-"+sha(raw)[:10]+"-"+kind+"\n")


if __name__ == "__main__":
    for kind in ("root", "mpi"):
        stage(Path(sys.argv[1])/kind, kind == "mpi")
