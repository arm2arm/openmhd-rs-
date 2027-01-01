"""One magnetic integration control per REANA workflow."""
from pathlib import Path
import gzip
from hashlib import sha256
import os,json,re,subprocess as sp,sys
def sha(data): return sha256(data).hexdigest()
raw=Path("plan.json").read_bytes()
assert sys.platform=="linux" and sha(raw)==sys.argv[1]
plan=json.loads(raw)
assert all(sha(Path(n).read_bytes())==d for n,d in plan["inputs"].items())
packed=b"".join(Path(x).read_bytes() for x in plan["parts"])
assert sha(packed)==plan["binary"]["gz"]
exe=Path("fixture")
exe.write_bytes(gzip.decompress(packed)); exe.chmod(0o700)
assert sha(exe.read_bytes())==plan["binary"]["raw"]
env=dict(os.environ,RUST_TEST_THREADS="1",RAYON_NUM_THREADS="1",OMP_NUM_THREADS="1",
    OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",UCX_TLS="self,sysv,tcp")
env.pop("OPENMHD_FG20_FILE",None)
method=plan["method"]
if method:
    command=["./fixture","--exact",method,"--nocapture"]
else:
    import mpi_runtime
    root=Path("mpi").resolve()
    env=mpi_runtime.environment(root,env,wheels=plan["wheels"])
    env["LD_LIBRARY_PATH"]=str(root/"lib/mpich")+":"+env["LD_LIBRARY_PATH"]
    from run import run
    completed=run(plan,env)
if method:
    p=sp.run(command,capture_output=True,env=env,timeout=2000)
    text=(p.stdout+p.stderr).decode()
    Path("log").write_text(text)
    print(text[-1700:],flush=True)
    passed=p.returncode==0 and "running 1 test" in text and "1 passed; 0 failed" in text and "test "+method+" ... " in text
    completed=dict(returncode=p.returncode)
else:
    passed=True
result=dict(plan_sha256=sys.argv[1],plan=plan,log=sha(Path("log").read_bytes()),passed=passed,**completed)
Path("result.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
print("RESULT",sha(Path("result.json").read_bytes()),flush=True)
if not passed:sys.exit(1)
