"""Stage one independent REANA job for each schedule control."""
import json
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from collect import collect, digest, read

SERIAL = ("serial-legacy", "serial-full", "serial-resume", "missing", "repeated", "descending",
          "nan", "above", "double", "start", "end", "syntax")
MPI = ("mpi-legacy", "mpi-full", "mpi-resume", "dark", "rank", "changed", "omitted", "tampered")


def stage(base, key, labels=None, driver=None):
    build = collect(base, key)
    folder = base/key
    image = read(folder/"build-input.json")["image"]
    n = 2 if key == "mpi" else 1
    for label in labels if labels is not None else (MPI if n == 2 else SERIAL):
        job = base/label
        job.mkdir()
        plan = dict(label=label, ranks=n, inputs={}, revision=build["revision"], build=build["plan"],
                    binary=build["solver"], parts=[], memory="4Gi")
        paths = [HERE/"control.py"]
        if driver is not None:
            paths.append(driver)
        if n == 2:
            paths.append(folder/"mpi_runtime.py")
            plan["wheels"] = build["wheels"]
        for path in paths:
            shutil.copyfile(path, job/path.name)
            plan["inputs"][path.name] = digest(job/path.name)
        with (folder/"out/solver.gz").open("rb") as binary:
            while chunk := binary.read(2_500_000):
                part = f"solver.gz.part{len(plan['parts']):03d}"
                (job/part).write_bytes(chunk)
                plan["parts"].append(part)
        (job/"plan.json").write_text(json.dumps(plan, sort_keys=True, indent=2)+"\n")
        checksum = digest(job/"plan.json")
        entry = "control.py" if driver is None else driver.name
        step = dict(name="stops-"+label, environment=image, compute_backend="kubernetes",
                    kubernetes_cpu_request=str(n), kubernetes_cpu_limit=str(n),
                    kubernetes_memory_limit=plan["memory"],
                    commands=[f"timeout 1200 python3 -Bu {entry} {checksum}"])
        files = [*plan["inputs"], *plan["parts"], "plan.json"]
        spec = dict(version="0.9.0", inputs=dict(files=files),
                    workflow=dict(type="serial", specification=dict(steps=[step])),
                    outputs=dict(files=["result.json", "progress"]))
        (job/"reana.yaml").write_text(json.dumps(spec, indent=2)+"\n")
        (job/"intent").write_text(f"om26-stops-{checksum[:10]}-{label}\n")
        print(job)


def verify(base, dest):
    builds = {key: collect(base, key) for key in ("root", "mpi")}
    records = {}
    for label in SERIAL+MPI:
        job = base/label
        out = job/"out/result.json"
        report = read(out)
        plan = report["plan"]
        build = builds["mpi" if label in MPI else "root"]
        assert (report["passed"] and plan == read(job/"plan.json") and plan["label"] == label
                and plan["build"] == build["plan"] and plan["binary"] == build["solver"]
                and digest(job/"plan.json") == report["plan_sha256"]
                and report["progress"] == digest(job/"out/progress")
                and digest(out) in (job/"logs.last").read_text())
        report.update(run=read(job/"done"), receipt_sha256=digest(out))
        assert report["run"]["status"] == "finished"
        records[label] = report
    dest.mkdir(parents=True, exist_ok=True)
    # Archive strict failures too. The dependent comparison checks raw bytes
    # and separately diagnoses differences in the box timer.
    bundle = dict(builds=builds, controls=records)
    (dest/"controls.json").write_text(json.dumps(bundle, sort_keys=True, indent=2)+"\n")
    tables = []
    for label, record in records.items():
        if "outputs" not in record:
            continue
        history = base/label/"trace/box/history.tsv"
        assert digest(history) == record["outputs"]["history.tsv"]
        tables.append(label+".tsv")
        shutil.copyfile(history, dest/tables[-1])
    shutil.copyfile(HERE/"compare.py", dest/"compare.py")
    action = f"timeout 300 python3 -Bu compare.py {digest(dest/'controls.json')} {digest(dest/'compare.py')}"
    step = dict(name="compare-stops", environment=read(base/"mpi/build-input.json")["image"],
                compute_backend="kubernetes", kubernetes_cpu_request="1",
                kubernetes_cpu_limit="1", kubernetes_memory_limit="2Gi", commands=[action])
    spec = dict(version="0.9.0", inputs=dict(files=["controls.json", "compare.py", *tables]),
                workflow=dict(type="serial", specification=dict(steps=[step])),
                outputs=dict(files=["comparison.json"]))
    (dest/"reana.yaml").write_text(json.dumps(spec, indent=2)+"\n")
    (dest/"intent").write_text(f"om26-stops-{digest(dest/'reana.yaml')[:10]}-compare\n")


if __name__ == "__main__":
    if sys.argv[2] == "verify":
        verify(Path(sys.argv[1]), Path(sys.argv[3]))
    else:
        stage(Path(sys.argv[1]), sys.argv[2])
