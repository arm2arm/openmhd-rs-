"""Replay one accepted 3D checkpoint in a fresh process and compare native outputs."""
import gzip
import hashlib
import json
import subprocess
import time
from pathlib import Path


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    case=json.loads(Path("case.json").read_bytes())
    binary=gzip.decompress(Path("program.gz").read_bytes())
    if sha(binary)!=case["binary"]:
        raise ValueError("wrong native executable")
    program=Path("program").resolve()
    program.write_bytes(binary)
    program.chmod(0o755)
    checkpoint=Path("checkpoint.bin")
    logs={}
    outputs={}
    def invoke(name,threads,mode=(),args=None):
        argv=[str(program),*(case["args"] if args is None else args),str(threads),*mode]
        started=time.monotonic()
        try:
            p=subprocess.run(argv,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=360)
            out,err,code=p.stdout,p.stderr,p.returncode
        except subprocess.TimeoutExpired as e:
            out,err,code=e.stdout or b"",e.stderr or b"",None
        Path(name+".stdout.gz").write_bytes(gzip.compress(out,mtime=0))
        Path(name+".stderr").write_bytes(err)
        outputs[name]=out
        logs[name]=dict(argv=argv[1:],returncode=code,seconds=time.monotonic()-started,
                        stdout=sha(out),stderr=sha(err),bytes=len(out))
        return code
    path=str(checkpoint)
    cut=str(case["cut"])
    threads=case["threads"]
    full=invoke("full",threads[0])
    prefix=invoke("prefix",threads[1],["--save-after",cut,path])
    resumed=bad=None
    first_digest=None
    if prefix==0 and checkpoint.exists():
        first_digest=sha(checkpoint.read_bytes())
        resumed=invoke("resume",threads[2],["--resume-after",cut,path])
        # Same checkpoint bytes, deliberately different benchmark metadata.
        other=list(case["args"])
        other[0]="uniform" if other[0]!="uniform" else "advection"
        bad=invoke("mismatch",threads[2],["--resume-after",cut,path],other)
    all_stages={name:logs.get(name) for name in ("full","prefix","resume","mismatch")}
    field_rows=outputs["full"].splitlines()
    counts={k:sum(row.startswith(k.encode()+b" ") for row in field_rows)
            for k in ("INITIAL","FINAL","STAGE","CELL_LEDGER","GAUGE")}
    n=int(case["args"][4])**3
    expected=dict(INITIAL=n,FINAL=n,STAGE=2*int(case["args"][2]),CELL_LEDGER=2*n,GAUGE=1)
    exact=outputs["full"]==outputs["prefix"]+outputs.get("resume",b"")
    mismatch_reason=Path("mismatch.stderr").read_bytes() if bad is not None else b""
    passed=(full==prefix==resumed==0 and bad not in (None,0) and
            b"checkpoint does not match the requested benchmark and step" in mismatch_reason
            and first_digest is not None and first_digest==sha(checkpoint.read_bytes())
            and counts==expected and exact)
    for missing in ("resume","mismatch"):
        if missing not in logs:
            Path(missing+".stdout.gz").write_bytes(gzip.compress(b"",mtime=0))
            Path(missing+".stderr").write_bytes(b"")
    # A missing checkpoint is distinct from an empty successful file.
    present=checkpoint.exists()
    if not present: checkpoint.write_bytes(b"")
    Path("result.json").write_text(json.dumps(dict(case=case,commands=all_stages,checkpoint_present=present,
        checkpoint_sha256=first_digest,counts=counts,byte_identical_transcript=exact,passed=passed),
        sort_keys=True,indent=2)+"\n")


if __name__=="__main__":
    main()
