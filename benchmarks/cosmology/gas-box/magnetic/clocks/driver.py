"""Exercise the coupled CLI on one REANA worker. Each label is a separate job."""
import json
import math
from pathlib import Path
import struct
import subprocess as sp
import sys

from control import configure, digest, inventory, require


def uniform_csv(path):
    side = 128
    dx = 50 / side
    mass = 3 * 0.308 * 100**2 / (8 * math.pi * 43.0187083681447) * dx**3
    with path.open("x") as stream:
        stream.write("id,mass,x,y,z,u,v,w\n")
        for i in range(side):
            for j in range(side):
                start = (i * side + j) * side
                stream.writelines(f"{start+k+1},{mass},{i*dx},{j*dx},{k*dx},0,0,0\n"
                                  for k in range(side))


def main(checksum):
    record, env, launch = configure(checksum)
    label, n = record["plan"]["label"], record["plan"]["ranks"]
    folder = Path("box")

    def invoke(args, error=None):
        cmd = (launch+[str(n)] if n > 1 else [])+["./solver"]+args
        proc = sp.run(cmd, stdout=sp.PIPE, stderr=sp.STDOUT, env=env, timeout=360)
        with Path("progress").open("ab") as out:
            out.write(proc.stdout)
        text = proc.stdout.decode(errors="replace")
        print(text[-800:], flush=True)
        record["commands"].append(dict(argv=cmd, status=proc.returncode, rejection=error))
        require("panicked" not in text and "STOPPED" not in text, "unexpected solver stop")
        if error is not None:
            require(proc.returncode != 0 and error in text, error)
        else:
            require(proc.returncode == 0 and "COMPLETE" in text and "dark-blocks step=" in text,
                    "accepted block step")

    args = ["gas-magnetic", "uniform.csv", "8", "0.0157", "0.25", "box", "1e-14"]
    clock = ["--dark-blocks", "1", "0"]
    if label == "field-mpi":
        invoke(args+clock, "gas-magnetic requires a single process")
    elif label == "field-parent":
        Path("c2.field").write_bytes(b"presence must stop the read before decoding gas")
        invoke(["stars-test-uv", "--c2-angled", "c2.bin", "0.2", "0.25", "box", "0.678", "0.1", "17"],
               "stellar sources cannot import a magnetic C2 snapshot")
    elif label == "field-seed":
        invoke(args[:-1]+["NaN"], "invalid magnetic seed")
    elif label == "field-flags":
        invoke(args+["--source-stops", "0.0157"], "expected {gas")
    elif label == "field-cycle":
        uniform_csv(Path("uniform.csv"))
        invoke(args+clock)
        Path("uniform.csv").unlink()
        initial = inventory(folder)
        require(initial["restart.bin"] == initial["a-0.0157.bin"]
                and initial["restart.field"] == initial["a-0.0157.field"], "first snapshot")
        args[3] = "0.0158"
        invoke(args, "this run began with gas-magnetic dark-blocks-v1")
        invoke(["dark"]+args[1:6], "a magnetic restart requires gas-magnetic")
        require(initial == inventory(folder), "rejected restart changed the run")
        invoke(args+clock)
        after = inventory(folder)
        require(after["restart.bin"] == after["a-0.0158.bin"]
                and after["restart.field"] == after["a-0.0158.field"]
                and after["restart.bin"] != initial["restart.bin"]
                and after["restart.field"] != initial["restart.field"], "resumed snapshot")
        rows = [list(map(float, s.split())) for s in (folder/"history.tsv").read_text().splitlines()]
        require([row[0] for row in rows] == [0.015625, 0.0157, 0.0158]
                and [row[1] for row in rows] == [0, 1, 2]
                and all(len(row) == 26 and all(map(math.isfinite, row)) for row in rows),
                "complete magnetic history")
        errors = []
        for epoch in ("0.0156", "0.0157", "0.0158"):
            raw = (folder/f"b-{epoch}.bin").read_bytes()
            require(len(raw) == 16**3*24, "field size")
            errors.append(max(math.dist(v, (0., 0., 1e-14))/1e-14
                              for v in struct.iter_unpack("<3d", raw)))
        require(all(math.isfinite(e) and e < 1e-6 for e in errors), "uniform comoving field")
        record.update(outputs=after, history=rows, field_errors=errors)
    else:
        raise ValueError(label)
    if label != "field-cycle":
        require(not folder.exists(), "rejection after initialization")
    record.update(passed=True, progress=digest("progress"))
    Path("result.json").write_text(json.dumps(record, sort_keys=True, indent=2, allow_nan=False)+"\n")
    print("Verified", digest("result.json"), flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
