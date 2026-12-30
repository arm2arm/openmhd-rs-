"""Stage the single-rank pressure diagnostic with the common locked Linux builder."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3]/"scripts"))
from prepare_linux_build import prepare, sha


def stage(folder):
    prepare(folder, False, "uv-onset", "galaxy-ism")
    plan_path = folder/"build-input.json"
    plan = json.loads(plan_path.read_bytes())
    script = (HERE.parent/"build.py").read_bytes()
    (folder/"build.py").write_bytes(script)
    plan["drivers"]["build.py"] = sha(script)
    plan.update(cpu=2, memory="8Gi", format=["crates/galaxy-ism/"+name+".rs" for name in
                ("src/closure", "src/closure/onset", "tests/onset", "examples/uv-onset")])
    raw = (json.dumps(plan, sort_keys=True, indent=2)+"\n").encode()
    plan_path.write_bytes(raw)
    spec_path = folder/"reana.yaml"
    spec = json.loads(spec_path.read_text())
    spec["inputs"]["files"].append("build.py")
    step, = spec["workflow"]["specification"]["steps"]
    step.update(kubernetes_cpu_request=str(plan["cpu"]), kubernetes_cpu_limit=str(plan["cpu"]),
                kubernetes_memory_limit=plan["memory"],
                commands=["timeout 2700 python3 -Bu build.py "+sha(raw)])
    spec["outputs"]["files"] = ["build.json", "fmt.diff", "solver.gz", "clippy.log", "tests.gz"]
    spec_path.write_text(json.dumps(spec, indent=2)+"\n")
    (folder/"intent").write_text("om26-onset-"+sha(raw)[:10]+"-build\n")


if __name__ == "__main__":
    stage(Path(sys.argv[1]))
