"""One frozen import, unittest method, or original face-exposure calculation on REANA."""
import contextlib
import hashlib
import importlib
import inspect
import json
from pathlib import Path
import platform
import sys
import traceback
import unittest


def main():
    job=json.loads(Path("job.json").read_bytes())
    witness=dict(job=job, python=sys.version, machine=platform.machine(), passed=False)
    with Path("job.log").open("x") as stream,contextlib.redirect_stdout(stream),contextlib.redirect_stderr(stream):
        try:
            for name,expected in job["source_files"].items():
                source=Path(name).read_bytes()
                if hashlib.sha256(source).hexdigest()!=expected:
                    raise ValueError("source digest "+name)
                compile(source,name,"exec")
            calc=importlib.import_module("s20_area")
            tests=importlib.import_module("test_s20_area").TransientAreaTests
            methods=sorted(name for name in vars(tests) if name.startswith("test_")
                           and inspect.isfunction(vars(tests)[name]))
            if methods!=job["selectors"]:
                raise ValueError("test method inventory")
            role=job["role"]
            if role=="import":
                witness.update(methods_executed=0,paths_compiled=len(job["source_files"]))
            elif role=="test":
                selector=job["selector"]
                if selector not in methods:
                    raise ValueError("unregistered selector")
                result=unittest.TextTestRunner(stream=stream,verbosity=2).run(tests(selector))
                witness.update(methods_executed=result.testsRun,failures=len(result.failures),errors=len(result.errors),
                               skipped=len(result.skipped),expected_failures=len(result.expectedFailures),
                               unexpected_successes=len(result.unexpectedSuccesses))
                if result.testsRun!=1 or not result.wasSuccessful() or result.skipped or result.expectedFailures:
                    raise ValueError("regression control failed")
            elif role=="area":
                data={}
                for name,digest in job["original_outputs"].items():
                    raw=Path(name).read_bytes()
                    if hashlib.sha256(raw).hexdigest()!=digest:
                        raise ValueError("original DE input digest "+name)
                    data[name]=json.loads(raw)
                area=calc.area_exposure(data["literal.json"],data["certificate.json"])
                raw=calc.encode(area)
                Path("area.json").write_bytes(raw)
                witness.update(area_sha256=hashlib.sha256(raw).hexdigest(),methods_executed=0)
            else:
                raise ValueError("unknown role")
            witness["passed"]=True
        except Exception as exc:
            witness.update(error_type=type(exc).__name__)
            traceback.print_exc(file=stream)
    witness["log_sha256"]=hashlib.sha256(Path("job.log").read_bytes()).hexdigest()
    Path("witness.json").write_text(json.dumps(witness,sort_keys=True,indent=2,allow_nan=False)+"\n")
    if job["role"]=="area" and not Path("area.json").exists():
        Path("area.json").write_text(json.dumps({"error_type":witness.get("error_type")})+"\n")


if __name__=="__main__":
    main()
