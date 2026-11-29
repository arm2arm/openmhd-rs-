"""Run one registered native M01 or smooth M02 trajectory and retain the raw scientific observations."""
import gzip
import hashlib
import json
import subprocess
import time
import traceback
from pathlib import Path

from evaluate import evaluate
from ladders import registered
from records import require


def sha(body):
    return hashlib.sha256(body).hexdigest()


def publish(name, obj):
    Path(name).write_text(json.dumps(obj,sort_keys=True,indent=2,allow_nan=False)+"\n")


def run():
    selection=json.loads(Path("selection.json").read_bytes())
    args=selection["arguments"]
    raw_path=Path("measurement.bin")
    metrics=None
    details={}
    returncode=None
    finished=False
    started=time.monotonic()
    with Path("stdout.txt").open("xb") as stdout, Path("stderr.txt").open("xb") as stderr:
        try:
            require(registered(selection["family"])[selection["key"]]==args,"case selection")
            expected_timeout=845 if selection["family"]=="m02" else 565
            require(selection["threads"]==1 and selection["native_timeout_seconds"]==expected_timeout,
                    "declared resources")
            for name,pin in selection["inputs"].items():
                require(sha(Path(name).read_bytes())==pin,"changed released input "+name)
            native=gzip.decompress(Path("program.gz").read_bytes())
            require(native.startswith(b"\x7fELF") and sha(native)==selection["binary_sha256"],"native executable")
            exe=Path("motion-driver")
            exe.write_bytes(native)
            exe.chmod(0o700)
            done=subprocess.run([str(exe.resolve()),*args,str(raw_path)],stdin=subprocess.DEVNULL,
                                stdout=stdout,stderr=stderr,timeout=expected_timeout)
            returncode=done.returncode
            if returncode==0:
                metrics=evaluate(raw_path.read_bytes(),args)
                finished=True
        except Exception as exc:
            details={"error_type":type(exc).__name__, "detail":str(exc),"traceback":traceback.format_exc()}
    raw=raw_path.read_bytes() if raw_path.exists() else b""
    packed=gzip.compress(raw,compresslevel=4,mtime=0)
    Path("measurements.gz").write_bytes(packed)
    publish("metrics.json",metrics)
    paths=("stdout.txt","stderr.txt","metrics.json","measurements.gz")
    report=dict(schema="openmhd-native-motion-case-v1",case=selection,returncode=returncode,
                complete=finished,passed=finished and metrics["passed"],seconds=time.monotonic()-started,
                raw_sha256=sha(raw),raw_bytes=len(raw),artifacts={p:sha(Path(p).read_bytes()) for p in paths},
                **details)
    publish("result.json",report)


if __name__=="__main__":
    run()
