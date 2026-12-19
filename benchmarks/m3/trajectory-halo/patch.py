"""Compare all exact trajectory certificates against the complete index."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

def sha(data):
    return hashlib.sha256(data).hexdigest()


def child(rank, cmd):
    for fd, extension in ((1, "txt"), (2, "log")):
        with open(f"run-{rank}.{extension}", "xb") as stream:
            os.dup2(stream.fileno(), fd)
    os.execv(cmd[0], cmd)


def run():
    from mpi_runtime import environment
    case = json.loads(Path("case.json").read_bytes())
    unpacked = gzip.decompress(b"".join(Path(f"binary-{i}").read_bytes() for i in range(case["parts"])))
    if sha(unpacked) != case["binary"]:
        raise ValueError("changed driver")
    exe = Path("/tmp/driver")
    exe.write_bytes(unpacked)
    exe.chmod(0o700)
    env = environment("/tmp/mpienv", dict(os.environ, RAYON_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1"))
    ranks, workers = case["ranks"], case["workers"]
    kind,side=case["kind"],case["side"]
    command=["mpiexec","-n",str(ranks),sys.executable,"-B",__file__,str(exe),kind,str(side),str(workers)]
    subprocess.run(command,env=env,timeout=2350,check=True)
    records=[]
    for rank in range(ranks):
        tokens=Path(f"run-{rank}.txt").read_text().strip().split()
        if len(tokens)!=12 or tokens[:5]!=["PATCH",kind,str(side),str(workers),str(rank)]:
            raise ValueError("incorrect trajectory record")
        owned,local,events,broad,tight,received,ns=map(int,tokens[5:])
        if not (0<=events<=owned<=local<=side**3 and owned<=tight<=broad and received>=0 and ns>0):
            raise ValueError("invalid trajectory counts")
        if not owned and (local or broad or tight):
            raise ValueError("nonempty idle rank")
        records.append(dict(rank=rank,owned=owned,local=local,events=events,broad=broad,tight=tight,received=received,ns=ns))
    if sum(r["owned"] for r in records)!=side**3:
        raise ValueError("incomplete ownership")
    Path("receipt.json").write_text(json.dumps(dict(case=case,ranks=records),allow_nan=False))

if __name__=="__main__":
    if len(sys.argv)>1:child(int(os.environ.get("PMI_RANK","0")),sys.argv[1:])
    else:run()
