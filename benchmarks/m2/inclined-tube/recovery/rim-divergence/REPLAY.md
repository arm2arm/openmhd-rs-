# Replay the divergence accounting

The [design](PROTOCOL.md) was frozen at `19492582c`.
The [reader](squares.py) and [controls](test_squares.py)
were run at `d3d798ef3` on the [coupled records](../rim-coupled/README.md)
from `e3e348914`. The two grids use separate workflows. Their
[receipts](runs.json) retain the commands, pinned image digest,
file hashes, resource declarations and output hashes.

## Check the archived sums without the original vectors

Start at the repository root with Python 3.11. The saved JSON
contains exact integers, some larger than 2⁵³. Use a reader
that preserves them. For each column a single common exponent
`shift` expresses every binary64 sample as an integer times
2 raised to the negative of that exponent. The whole-array
square sums and regional signed numerators therefore use one
denominator, the number of cells times 2 raised to twice
`shift`. All 24 closures can be checked without any rounding.

```sh
set -eu
d=benchmarks/m2/inclined-tube/recovery/rim-divergence
python3.11 -B - "$d" <<'PY'
from hashlib import sha256
import json, sys
from pathlib import Path
d = Path(sys.argv[1])
runs = json.loads((d / "runs.json").read_bytes())
prior = json.loads((d.parent / "rim-coupled/report.json").read_bytes())
checks = 0
for n in (16, 32):
    data = (d / f"n{n}.json").read_bytes()
    assert sha256(data).hexdigest() == runs["reductions"][f"n{n}"]["output_sha256"]
    for row in json.loads(data)["windows"]:
        metrics = prior["grids"][str(n)]["windows"][str(row["tick"])]["metrics"]
        for i, name in enumerate(("cell_ls", "face_mean", "face_limited")):
            op = row["operators"][name]
            for rule in ("local", "rim"):
                assert op[rule+"_rms"] == metrics[rule]["divergence_rms"][i]
            total = op["rim_square_sum"]-op["local_square_sum"]
            den = op["cells"] << (2*op["shift"])
            assert total/den == op["mean_square_change"]
            for key in ("opening", "endpoint"):
                regions = op["partitions"][key]["regions"]
                assert sum(r["numerator"] for r in regions.values()) == total
                assert all(r["numerator"]/den == r["change"] for r in regions.values())
                checks += 1
assert checks == 24
PY
```

The [figure](shares.png) can be regenerated with Matplotlib 3.9.4.

```sh
mkdir -p results
work=$(mktemp -d "$PWD/results/rim-divergence.XXXXXX")
python3 -B "$d/plot.py" "$work/shares.png"
```

## Recover the original vectors

Keep the same shell and working directory. With a REANA account
able to read the original [coupled jobs](../rim-coupled/measurements.json),
download the two histories for each grid. These are the exact
paired archives. No new physical job is needed.

```sh
python3.11 -B - "$work" "$d" <<'PY'
from hashlib import sha256
import json, subprocess, sys
from pathlib import Path
work, d = (Path(s).resolve() for s in sys.argv[1:])
records = json.loads((d.parent / "rim-coupled/measurements.json").read_bytes())
for n in (16, 32):
    for rule in ("local", "rim"):
        folder = work / str(n) / rule
        folder.mkdir(parents=True)
        job = records[f"{rule}{n}"]
        subprocess.run(["reana-client", "download", "-w", job["name"], "-o",
                        str(folder), "coupled.bin.xz"], check=True)
        raw = (folder / "coupled.bin.xz").read_bytes()
        assert sha256(raw).hexdigest()+"  coupled.bin.xz" in job["progress"]
        (folder.parent / f"{rule}.bin.xz").write_bytes(raw)
PY
for n in 16 32; do
    cp "$d/squares.py" "$d/../reversal/frames.py" "$work/$n/"
    cp "$d/../rim-coupled/report.json" "$work/$n/prior.json"
    (cd "$work/$n" && python3.11 -B squares.py "$n" > replay.json)
    python3.11 -B - "$d/n$n.json" "$work/$n/replay.json" <<'CHECK'
import json, sys
from pathlib import Path
saved, replay = (json.loads(Path(s).read_bytes()) for s in sys.argv[1:])
for a, b in zip(saved["windows"], replay["windows"]):
    for name, old in a["operators"].items():
        new = b["operators"][name]
        key = "rounded_square_minus_change"
        x, y = new["local_rms"], new["rim_rms"]
        assert y*y-x*x-new["mean_square_change"] == old[key]
        if new[key] != old[key]:
            print("Power rounding", a["tick"], name, old[key], new[key])
            assert new[key] == y**2-x**2-new["mean_square_change"]
        del old[key], new[key]
assert saved == replay
CHECK
done
```

The [binary layout](../rim-coupled/REPLAY.md) stores two copies of
each coupled magnetic state. Zero-based columns 13–15 and 23–25
are the three divergences. The reader validates all native
frame hashes and takes both complete endpoints at ticks 12 and
13. It checks each original operator RMS on both histories.
The two histories at tick 11 must match across every recorded
quantity. Only their later endpoints enter the accounting.

## Floating-point replay detail

The original REANA outputs are preserved exactly. Replaying on
macOS with CPython 3.11.15 reproduced the N = 32 JSON byte for
byte. At N = 16 the only difference was
`rounded_square_minus_change` for the limited operator at tick
13. The expression `rim_rms**2` gave 2.9794458803871403 × 10⁻⁸
locally, one unit in its last place below the direct product.
The diagnostic was −2.0679515313825692 × 10⁻²⁴ locally and
+1.2407709188295415 × 10⁻²⁴ on REANA. Computing the diagnostic
with `rim_rms*rim_rms - local_rms*local_rms - mean_square_change`
matches all 12 archived diagnostics. All exact integer sums,
regional changes, shares and RMS values matched directly.
The rounding diagnostic never enters the signed decomposition.

## Repeat the REANA controls

Stage the reader and [radius helper](../reversal/frames.py)
alongside the test file. Run the signed and membership controls
separately and concurrently using the commands and image in
the manifest. After both pass, stage each grid directory above
without the test file or replay output. Run the two reduction
commands concurrently. Each job requested one CPU and 3 GiB
with a 300 s command timeout, no nested parallelism and one
thread per library.
