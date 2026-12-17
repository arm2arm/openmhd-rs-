"""Compare complete and distributed periodic trajectory indexes on a pending restart."""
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
    wave, mode = case["wave"],case["mode"]
    control=mode=="control"
    if control:
        mode="restart"
    if mode=="fault":
        args=["mpiexec","-n",str(ranks),sys.executable,"-B",__file__,str(exe),"direct","owner-slopes"]
        process=subprocess.run(args,env=env,timeout=2350)
        if process.returncode:
            for path in sorted(Path(".").glob("run-*.log")):print(path,path.read_text()[-480:],flush=True)
            raise ValueError("fault driver failed")
        logs=[Path(f"run-{rank}.txt").read_text().splitlines() for rank in range(ranks)]
        for rank,lines in enumerate(logs):
            if len(lines)!=13 or f"SLOPEFAULTS {rank} finite missing close opening rollback retry" not in lines or f"SIDEFAULTS {rank} surface rollback retry" not in lines or f"BLOCKFAULTS {rank} finite missing rollback retry" not in lines or f"TENSORFAULTS {rank} finite missing rollback retry common flux" not in lines or f"CURLFAULTS {rank} column motion raw rollback retry" not in lines or f"INPUTFAULTS {rank} vector scalar close opening rollback retry" not in lines or f"FIELDFAULTS {rank} close opening gather rollback retry" not in lines:raise ValueError("fault audit")
        Path("receipt.json").write_text(json.dumps(dict(case=case,faults=logs),allow_nan=False,indent=2)+"\n")
        return
    start = "new"
    if mode == "restart":
        raw = gzip.decompress(Path("pending.gz").read_bytes())
        if sha(raw)!=case["parent"]:
            raise ValueError("wrong checkpoint")
        Path("initial").write_bytes(raw)
        start = "initial"
    args = [sys.executable,"-B",__file__,str(exe),"serial" if mode=="serial" else str(workers)]
    if wave:args+=["--scaling"]
    if mode!="serial":
        args += ["--peers","--sync-rows","--compact-lloyd","--owner-proofs","--local-lloyd","--local-sweeps","--incident-supports","--owner-columns"]
        args+=["--owner-lloyd","--split-mean"]
        args+=["--split-gas"]
        args+=["--owner-rollback","--lloyd-close","--incident-close","--replay-planes","--owner-parent","--stencil-open","--compact-columns","--writer-rates","--owner-gas-close"]
        args+=["--owner-close-matrix"]
        args+=["--owner-close-field"]
        args+=["--owner-close-inputs"]
        args+=["--owner-close-curl"]
        args+=["--owner-close-tensors"]
        args+=["--rank-drift-metrics"]
        args+=["--owner-incidences"]
        args+=["--owner-slopes"]
        args+=["--tight-path" if control else "--path-halo"]
        if mode=="restart":args+=["--restart-reader="+str(ranks-1),"--audit-restart"]
        if mode in ("trial","prior") and case["side"]==4 and ranks in (3,8):args+=["--reject-window"]
    args+=["wave" if wave else "irregular","switch" if wave else "mixed",start,"pending" if mode=="prefix" else "end","checkpoint","forced" if mode=="serial" else "assembly"]
    if case["side"]==8:args+=["8"]
    if ranks > 1:
        args = ["mpiexec", "-n", str(ranks), *args]
    begin=time.monotonic()
    process=subprocess.run(args,env=env,timeout=2350)
    if process.returncode:
        for path in sorted(Path(".").glob("run-*.log")):print(path,path.read_text()[-480:],flush=True)
        raise ValueError("driver failed")
    raw=Path("checkpoint").read_bytes()
    out=dict(case=case,seconds=time.monotonic()-begin,ranks=[],checkpoint=sha(raw))
    Path("native.gz").write_bytes(gzip.compress(raw,mtime=0))
    offset=2 if mode=="restart" else 0
    ticks={"prefix":2,"restart":14}.get(mode,16)
    for rank in range(ranks):
        stdout=Path(f"run-{rank}.txt").read_text().splitlines()
        stderr=Path(f"run-{rank}.log").read_text().splitlines()
        rows = [s for s in stdout if s.startswith(("TICK ","RESUME ","DIV "))]
        diag = [s for s in stderr if s.startswith(("PATHHALO ","PATHSITES ","SAMPLES ","OPENSAMPLES ","REUSEFITS ","LIMITED ","OPENLIMITED ","PHASE ","CLIP ","OPFACES ","OPENFACES ","PARENT ","RESTART ","WINDOW ","LLOYD ","PREDICTED ","COST ","DIVB ","MEAN ","FIELD ","GAS ","FOLD ","BACKUP ","RESTORED ","WRITE ","SUPPORTS ","SWEEPS ","SYNCROWS ","DRIFT ","SCALAR ","PAIRING ","POLYGONS ","TENSORS ","BLOCKS ","INCIDENCES ","ADJACENCY ","OPENADJ ","FITSETUP ","OPENSETUP ","REVIEWS ","LLOYDFLUX ","REOPEN ","ROUTE ","MOMENTS ","COLUMNS ","PLANES ","ACCEPTED ","RESUPPLY ","OPENROWS ","OPENMATRIX ","WRITERRATES ","CLOSEGAS ","CLOSEMATRIX ","CLOSECURL ","CLOSEFIELD ","FIELDCUT ","INPUTS ","AVECTOR ","CLEANING ","LINEAR ","MATRIX ","FITS "))]
        scientific = [r.split() for r in rows if r.startswith("TICK ")]
        if len(scientific)!=ticks:raise ValueError("clock length")
        for i,row in enumerate(scientific,1):
            if len(row)!=20 or row[:3]!=["TICK",str(rank),str(i)] or not (float(row[14])>0 and float(row[15])>0 and 0<=float(row[16])<=1.e-12 and 0<=float(row[17])<=1.e-10 and 0<=float(row[18])<=1.e-9):
                raise ValueError("trajectory")
            if wave and float(row[8])!=i/8192:raise ValueError("wave clock")
            if not wave and float(row[8])!=(i+offset)*2.**(-23 if case["side"]==4 else -27):raise ValueError("gas clock")
        if scientific[-1][-1]!=out["checkpoint"]:raise ValueError("native file digest")
        predicted=[r.split() for r in diag if r.startswith("PREDICTED ")]
        if len(predicted)!=(0 if mode=="serial" else ticks):raise ValueError("prediction coverage")
        for i,row in enumerate(predicted,1):
            t=i+offset
            if row[:3]!=["PREDICTED",str(rank),str(i)] or len(row)!=6:
                raise ValueError("prediction clock")
            if (t-1)%4!=0:
                if row[3:]!=["0","0","0"]:raise ValueError("unexpected rebuild")
                continue
            n=case["side"]**3
            # Reproduce the independently replayed narrow Lloyd directory
            # from the earlier dense physical-field reference at this cut.
            expected=n
            if t>1 and case["side"]==8 and ranks==8:
                expected=[498,494,498,498,498,512,512,512][rank]
            if list(map(int,row[3:]))!=[2,expected,0]:
                raise ValueError("prediction phase")
        if mode != "serial":
            for tag in ("OPFACES", "OPENFACES"):
                data = [s.split() for s in diag if s.startswith(tag + " ")]
                expected = list(range(1, ticks + 1)) if tag == "OPFACES" else [i for i in range(1, ticks + 1) if i + offset in (5,9,13)]
                if [int(v[2]) for v in data] != expected:
                    raise ValueError("metric view coverage")
                if any(len(v)!=8 or int(v[1])!=rank or int(v[3])<=0 or int(v[4])!=0 or int(v[5])<=0 or int(v[6])!=1 or not 0<=int(v[7])<=int(v[3]) for v in data):
                    raise ValueError("metric view storage")
            cuts = [s.split() for s in diag if s.startswith("PATHSITES ")]
            windows = [s.split() for s in diag if s.startswith("WINDOW ")]
            if [(v[1],v[2],v[3]) for v in cuts] != [(w[1],w[2],w[4]) for w in windows]:
                raise ValueError("unmatched path counter")
            if any(not (0 <= int(v[3]) <= int(v[5]) <= int(v[4])) for v in cuts):
                raise ValueError("invalid path inventory")
            patches = [s.split() for s in diag if s.startswith("PATHHALO ")]
            if [(p[1],p[2]) for p in patches] != ([] if control else [(w[1],w[2]) for w in windows]):
                raise ValueError("unmatched trajectory profile")
            for p,w in zip(patches,windows):
                total,stored=map(int,p[3:])
                if not (int(w[4]) <= stored <= total and total in {0,case["side"]**3}):
                    raise ValueError("invalid number of local trajectories")
            reused = [s.split() for s in diag if s.startswith("REUSEFITS ")]
            previous = [s.split() for s in diag if s.startswith("OPENADJ ")]
            if reused != ([["REUSEFITS", *s[1:4]] for s in previous]):
                raise ValueError("unmatched reused fits")
            for tag, expected_tags in (("SAMPLES", "MOMENTS"), ("OPENSAMPLES", "REOPEN")):
                data = [s.split() for s in diag if s.startswith(tag+" ")]
                ref = [s.split() for s in diag if s.startswith(expected_tags+" ")]
                if [v[1:3] for v in data] != ([v[1:3] for v in ref]):
                    raise ValueError("motion rate coverage")
                for v in data:
                    faces, sides, fits, uses, built, peak = map(int,v[3:])
                    if not (0 <= fits <= sides <= 2*faces and 0 <= peak <= built <= uses):
                        raise ValueError("motion rate inventory")
            for tag in ("LIMITED", "OPENLIMITED"):
                data = [s.split() for s in diag if s.startswith(tag+" ")]
                expected = list(range(1, ticks+1)) if tag=="LIMITED" else [i for i in range(1, ticks+1) if i+offset in (5,9,13)]
                if [int(v[2]) for v in data] != expected:
                    raise ValueError("limiter coverage")
                for v in data:
                    owned, kept, sent, got = map(int,v[3:])
                    if int(v[1])!=rank or kept!=owned+got or min(owned,sent,got)<0 or kept>case["side"]**3:
                        raise ValueError("limiter inventory")
        out["ranks"].append(dict(trace=rows,diagnostics=diag))
    if mode!="serial":
        for tag in ("LIMITED", "OPENLIMITED"):
            ranks=[[list(map(int,s.split()[3:])) for s in r["diagnostics"] if s.startswith(tag+" ")] for r in out["ranks"]]
            for records in zip(*ranks):
                own, kept, sent, got=map(sum,zip(*records))
                if own!=case["side"]**3 or sent!=got or kept!=own+got:
                    raise ValueError("limiter conservation")
    Path("receipt.json").write_text(json.dumps(out,allow_nan=False,indent=2)+"\n")


if __name__=="__main__":
    if len(sys.argv)>1:child(int(os.environ.get("PMI_RANK","0")),sys.argv[1:])
    else:run()
