"""Write the original workspace and coupled step to an uncompressed REANA build stage."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[10]/"scripts"))
from prepare_linux_build import prepare, sha


def stage(destination):
    prepare(destination, False, "sheet-force", "cosmology")
    plan = destination/"build-input.json"
    detail = json.loads(plan.read_bytes())
    spec = destination/"reana.yaml"
    data = json.loads(spec.read_bytes())
    for name in ("build.py", "coupled.rs", "node.rs"):
        raw = ((HERE.parent if name == "coupled.rs" else HERE)/name).read_bytes()
        (destination/name).write_bytes(raw)
        detail["drivers"][name] = sha(raw)
        data["inputs"]["files"].append(name)
    plan.write_text(json.dumps(detail, sort_keys=True, indent=2)+"\n")
    data["workflow"]["specification"]["steps"][0]["commands"] = [
        "timeout 2700 python3 -Bu build.py "+sha(plan.read_bytes())]
    data["outputs"]["files"] = ["build.json", "build.log", "unit.gz", "formatted.rs"]
    spec.write_text(json.dumps(data, indent=2)+"\n")


if __name__ == "__main__":
    stage(Path(sys.argv[1]))
