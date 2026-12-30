"""Collect small, public REANA receipts and stage a single dependent reduction."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def job(path):
    info, = read(path/"status.last")
    return {k: info[k] for k in ("name", "run_number", "started", "ended", "status")}


def collect(base, label):
    path = base/label
    if label in ("mpi", "root"):
        receipt = path/"out/build.json"
        report = read(receipt)
        assert report["plan"] == digest(path/"build-input.json")
        assert report["status"] == "finished"
        assert all(c["status"] == 0 for c in report["commands"])
        for key in ("tests", "solver", "cooling", "blocks", "magnetic"):
            if key in report:
                assert report[key]["gz"] == digest(path/"out"/(key+".gz"))
    else:
        checked = path/"reader" if (path/"reader/done").is_file() else path
        receipt = checked/"out"/("audit.json" if checked != path else "result.json")
        report = read(receipt)
        assert report["passed"] and report["plan"] == read(path/"plan.json")
        assert report["plan_sha256"] == digest(path/"plan.json")
        assert report["progress"] == digest(path/"out/progress")
        case = report["plan"]["case"]
        pair = report["plan"].get("pair")
        if pair:
            assert label == f"pair-{case}-{len(pair['epochs'])}-{pair['seed']}"
        else:
            assert case == label
        if report["plan"]["test"]:
            report["measurement"] = [s for s in (path/"out/progress").read_text().splitlines()
                                      if "HOT_CELLS " in s or "PRIMORDIAL " in s]
        if checked != path:
            report["first_reader"] = job(path)
            assert report["first_reader"]["status"] == "failed"
            assert "could not convert string to float" in (path/"logs.last").read_text()
            path = checked
    assert digest(receipt) in (path/"logs.last").read_text()
    report["run"] = read(path/"done")
    assert report["run"]["status"] == "finished"
    report["receipt_sha256"] = digest(receipt)
    return report


def stage(base, section):
    jobs = ["root", "mpi"]
    if section != "lower":
        jobs += ["unit-"+str(i) for i in range(5)]
    if section == "uv":
        jobs += ["rank", "missing", "changed", "receipt", "transfer", "zero", "public",
                 "fine", "prefix", "resume"]
    elif section in ("grids", "lower"):
        if section == "grids":
            jobs += ["lookup-"+str(i) for i in range(6)]
        jobs += [("low-" if section == "lower" else "")+key
                 for key in ("gridtransfer", "finetransfer", "direct", "grid", "gridfine")]
    else:
        raise ValueError(section)
    reports = {key: collect(base, key) for key in jobs}
    output = base/("reduce-"+section)
    output.mkdir()
    reader = output/"reduce.py"
    shutil.copyfile(HERE/"reduce.py", reader)
    bundle = output/"cases.json"
    bundle.write_text(json.dumps(reports, sort_keys=True, indent=2, allow_nan=False)+"\n")
    image = read(base/"mpi/build-input.json")["image"]
    action = f"timeout 300 python3 -Bu reduce.py {section} {digest(bundle)} {digest(reader)}"
    step = dict(name="uv-reduce", environment=image, compute_backend="kubernetes",
                kubernetes_cpu_request="1", kubernetes_cpu_limit="1",
                kubernetes_memory_limit="2Gi", commands=[action])
    spec = dict(version="0.9.0", inputs=dict(files=["cases.json", "reduce.py"]),
                workflow=dict(type="serial", specification=dict(steps=[step])),
                outputs=dict(files=["summary.json", "evolution.csv"]))
    (output/"reana.yaml").write_text(json.dumps(spec, indent=2)+"\n")
    identity = sha256(action.encode()).hexdigest()
    (output/"intent").write_text(f"om26-uv-{identity[:10]}-compare\n")


if __name__ == "__main__":
    stage(Path(sys.argv[1]), sys.argv[2])
