"""Link the verified analysis to the REANA rendering and offline archive."""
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


def analysis(base):
    job = base/"reduce-paired"
    result = job/"out/summary.json"
    r = read(result)
    if not (digest(job/"cases.json") == r["cases"] and digest(job/"reference.json") == r["reference"]
            and digest(job/"compare.py") == r["source"] and digest(result) in (job/"logs.last").read_text()
            and digest(job/"out/pairs.csv") == r["pairs_csv"]
            and digest(job/"out/evolution.csv") == r["evolution_csv"]
            and read(job/"done")["status"] == "finished"):
        raise ValueError("unverified analysis")
    return job, r


def stage(base):
    job, r = analysis(base)
    if not r["matched"]:
        raise ValueError("interrupted reference mismatch")
    folder = base/"report-paired"
    folder.mkdir()
    for name in ("summary.json", "evolution.csv"):
        shutil.copyfile(job/"out"/name, folder/name)
    shutil.copyfile(HERE/"report.py", folder/"report.py")
    action = f"timeout 300 python3 -Bu report.py {digest(folder/'report.py')} {digest(folder/'summary.json')}"
    step = dict(name="paired-uv-plot", environment=read(base/"mpi/build-input.json")["image"],
                compute_backend="kubernetes", kubernetes_cpu_request="1",
                kubernetes_cpu_limit="1", kubernetes_memory_limit="2Gi", commands=[action])
    inputs = ["summary.json", "evolution.csv", "report.py"]
    spec = dict(version="0.9.0", inputs=dict(files=inputs),
                workflow=dict(type="serial", specification=dict(steps=[step])),
                outputs=dict(files=["paired.html"]))
    (folder/"reana.yaml").write_text(json.dumps(spec, indent=2)+"\n")
    identity = sha256(action.encode()).hexdigest()
    (folder/"intent").write_text(f"om26-uv-{identity[:10]}-paired-report\n")
    print(folder)


def package(base, destination):
    job, r = analysis(base)
    report = base/"report-paired"
    chart = report/"out/paired.html"
    if not (r["matched"] and read(report/"done")["status"] == "finished"
            and digest(chart) in (report/"logs.last").read_text()
            and digest(report/"summary.json") == digest(job/"out/summary.json")
            and digest(report/"report.py") == digest(HERE/"report.py")
            and digest(job/"compare.py") == digest(HERE/"compare.py")):
        raise ValueError("unverified rendering")
    files = [job/"cases.json", job/"out/summary.json", job/"out/pairs.csv",
             job/"out/evolution.csv", chart]
    receipt = dict(analysis=read(job/"done"), report=read(report/"done"),
                   renderer=digest(report/"report.py"), outputs={p.name: digest(p) for p in files})
    destination.mkdir(parents=True, exist_ok=True)
    for path in files:
        shutil.copyfile(path, destination/path.name)
    (destination/"receipts.json").write_text(json.dumps(receipt, sort_keys=True, indent=2)+"\n")


if __name__ == "__main__":
    if len(sys.argv) == 2:
        stage(Path(sys.argv[1]))
    else:
        package(Path(sys.argv[1]), Path(sys.argv[2]))
