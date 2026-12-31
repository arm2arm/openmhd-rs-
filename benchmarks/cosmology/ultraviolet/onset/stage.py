"""Write REANA workflows using a verified build. No local execution of the solvers."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import tarfile

HERE = Path(__file__).resolve().parent
TESTS = sorted(("exact_node_once", "multiple_roots_are_not_selected",
                "marginal_and_endpoint_roots_are_unresolved", "failed_rate_propagates",
                "no_root_no_fallback", "density_outside_eos_refused"))
EPOCHS = {f"q{j}": 10**(-j/8) for j in range(9)} | {"a200": .2, "a205": .205}
CASES = {mode+"-"+key: dict(mode=mode, a=a) for mode in ("zero", "synthetic")
         for key, a in EPOCHS.items()}


def digest(raw):
    return sha256(raw).hexdigest()


def read(file):
    return json.loads(file.read_bytes())


def receipt(folder, revision):
    result = read(folder/"out/result.json")
    assert result["plan_sha256"] == digest((folder/"plan.json").read_bytes())
    assert result["plan"] == read(folder/"plan.json") and result["plan"]["revision"] == revision
    run = read(folder/"done")
    assert (folder/"intent").read_text().strip() == run["name"]
    assert run["status"] == "finished"
    return dict(result=result, run=run, sha256=digest((folder/"out/result.json").read_bytes()))


def stage(base, stage_name):
    work = base/"build"
    inputs = read(work/"build-input.json")
    build = read(work/"out/build.json")
    assert build["plan"] == digest((work/"build-input.json").read_bytes())
    assert build["revision"] == inputs["source_revision"] and build["status"] == "finished"
    assert not any(c["status"] or c["warnings"] for c in build["commands"])
    assert not (work/"out/fmt.diff").read_bytes() and build["methods"]["tests"] == TESTS
    tests = {f"control-{i}": dict(test=t) for i, t in enumerate(TESTS)}
    records = {}
    if stage_name in ("matrix", "summary"):
        for key, case in tests.items():
            r = receipt(base/key, build["revision"])
            assert r["result"]["passed"] and r["result"]["plan"]["case"] == case
            records[key] = r
    if stage_name == "summary":
        for key, case in CASES.items():
            r = receipt(base/key, build["revision"])
            assert r["result"]["plan"]["case"] == case
            records[key] = r
    jobs = {"controls": tests, "matrix": CASES, "summary": {"summary": {}}}[stage_name]
    for name, case in jobs.items():
        folder = base/name
        folder.mkdir()
        plan = dict(case=case, revision=build["revision"], build=build["plan"],
                    cpu=1, memory="2Gi", inputs={})

        def put(filename, data):
            (folder/filename).write_bytes(data)
            plan["inputs"][filename] = digest(data)

        if stage_name == "summary":
            put("summary.py", (HERE/"summary.py").read_bytes())
            put("records.json", json.dumps(dict(records=records, build=build,
                run=read(work/"done")), sort_keys=True).encode())
            command = "summary.py"
            outputs = ["overview.json", "comparison.csv", "receipts.json"]
        else:
            binary = "tests" if "test" in case else "solver"
            plan["binary"] = build[binary]
            data = (work/"out"/(binary+".gz")).read_bytes()
            assert digest(data) == plan["binary"]["gz"]
            for i in range(0, len(data), 2_500_000):
                put(f"binary.{i//2_500_000:03d}", data[i:i+2_500_000])
            put("worker.py", (HERE/"worker.py").read_bytes())
            if binary == "solver":
                put("compare.py", (HERE/"compare.py").read_bytes())
                put("reference.py", (HERE.parent/"reference/reference.py").read_bytes())
            command = "worker.py"
            outputs = ["result.json"]
        raw = (json.dumps(plan, sort_keys=True, indent=2)+"\n").encode()
        checksum = digest(raw)
        (folder/"plan.json").write_bytes(raw)
        # A single upload avoids independent transfers for each small driver.
        with tarfile.open(folder/"inputs.tar", "x") as archive:
            for filename in [*plan["inputs"], "plan.json"]:
                archive.add(folder/filename, arcname=filename, recursive=False)
        packed = (folder/"inputs.tar").read_bytes()
        if len(packed) > 2_500_000:
            raise ValueError("the REANA packet needs splitting")
        prepare = (f"echo '{digest(packed)}  inputs.tar' | sha256sum -c - && "
                   "python3 -m tarfile -e inputs.tar .")
        step = dict(name="onset-"+name, environment=inputs["image"], compute_backend="kubernetes",
                    kubernetes_cpu_request="1", kubernetes_cpu_limit="1",
                    kubernetes_memory_limit=plan["memory"],
                    commands=[f"{prepare} && timeout 900 python3 -Bu {command} {checksum}"])
        spec = dict(version="0.9.0", inputs=dict(files=["inputs.tar"]),
                    workflow=dict(type="serial", specification=dict(steps=[step])),
                    outputs=dict(files=outputs))
        (folder/"reana.yaml").write_text(json.dumps(spec, indent=2)+"\n")
        (folder/"intent").write_text(f"om26-onset-{checksum[:10]}-{name}\n")
        print(folder)


if __name__ == "__main__":
    stage(Path(sys.argv[1]), sys.argv[2])
