# Replay the coupled two-interval comparison

The [protocol](PROTOCOL.md) was frozen at `09e54edb3`.
The [stationary Heun observer](../../../../../crates/mhd-vector-pot/src/moving3/frozen_tube/faces/recovery/common/zones/rim/coupled.rs)
is from `5d6ff76cd`. The [frame reader](states.py) is from
`c73388355` and the [comparison](feedback.py) from `b5482779e`.
The [manifest](runs.json) records the source revisions and
control receipts. The [six histories](measurements.json)
contain the grid commands, receipts, hashes and measurements.

## Repeat the comparison from the archived text

Use CPython 3.11 from the repository root. The scripts use
only the standard library. The reader verifies both earlier files
and [reference digests](references.json) before comparing the
individual jobs. Redraw the [figure](response.png) with
Matplotlib 3.9.4 after checking the comparison.

```sh
set -eu
d=benchmarks/m2/inclined-tube/recovery/rim-coupled
mkdir -p results
work=$(mktemp -d "$PWD/results/rim-coupled.XXXXXX")
cp "$d/feedback.py" "$d/references.json" "$d/measurements.json" "$work/"
cp "$d/../rim-history/report.json" "$work/prior.json"
cp "$d/../rim-history/measurements.json" "$work/origins.json"
(cd "$work" && python3.11 -B feedback.py > replay.json)
python3.11 -B - "$work/replay.json" "$d/report.json" <<'PY'
import json, sys
from pathlib import Path
assert json.loads(Path(sys.argv[1]).read_bytes()) == json.loads(Path(sys.argv[2]).read_bytes())
PY
python3 -B "$d/plot.py" "$work/response.png"
```

## Recover the original Drift rows and inputs

With an account able to read the original [paired runs](../rim-history/REPLAY.md),
keep the previous shell and directory. These are the same earlier
accepted states at tick 11, including the archived Local field.
The original file has the seed followed by one complete row at
every native step from tick 11 through tick 13. The first 16
binary64 values of each cell contain the five conserved gas
integrals, pressure, potential, cleaning scalar, curl and three
divergences. The final ten are the magnetic shadow, including
its divergences. The reference hash called `full` includes the
step and all 16 coupled values per cell. The `gas` and
`magnetic` hashes cover the same clock followed by the five
conserved integrals or the final ten values, respectively.

```sh
for n in 16 32; do
    mkdir "$work/$n"
    reana-client download -w "om26-itrim706b8381s$n-n$n.1" \
      -o "$work/$n" carried.bin.xz
done
python3.11 -B "$d/states.py" "$work/prior.json" \
    "$work/16/carried.bin.xz" "$work/32/carried.bin.xz" > "$work/refs.json"
python3.11 -B - "$work" <<'PY'
from hashlib import sha256
import json, lzma, sys
from pathlib import Path
work = Path(sys.argv[1])
references = json.loads((work / "refs.json").read_bytes())
for g, h in zip(references, json.loads((work / "references.json").read_bytes())):
    n = g["n"]
    for row, recorded in zip(g["rows"], h["rows"]):
        assert all(row[k] == recorded[k] for k in ("gas", "magnetic", "full", "digest"))
    folder = work / str(n)
    data = lzma.decompress((folder / "carried.bin.xz").read_bytes())
    header = f"PAIRED_TUBE_1 {n}\n".encode()
    width = 8+208*2*n**3
    frame = data[len(header)+width:len(header)+2*width]
    assert sha256(frame).hexdigest() == g["rows"][1]["digest"]
    (folder / "input.bin").write_bytes(frame)
PY
```

## Repeat the coupled observations

Use the [frozen tube MUSL cross-build](../../frozen/REPLAY.md#rebuild-the-test-executable)
at the observer revision and strip with LLVM 22.1.7. The
SHA-256 of the stripped solver was
`c3e82d97df3662a28f873b52516125530e7675c1a8d6f19175ae7f2a1e9ef7c0`.
Use the recorded image, one thread each for BLAS, OpenMP, MKL
and the Rust test harness, and a 900 s command limit.

Run both small Rust tests in separate concurrent REANA workflows
with one CPU and 3 GiB apiece. After both pass, stage the solver,
each grid's input, [states.py](states.py) and the [original frame
reader](../reversal/frames.py). First run both Drift controls, then
release the four remaining jobs after matching every original
coupled hash. Give each trajectory its own workflow with four
CPUs, four Rayon workers and 16 GiB. Keep the two origin
coordinates along x and y distinct. All three are recorded in
the original `ORIGIN` output's second vector and in the archived
command. The command below uses the corresponding n, rule and
comma-separated origin.

```sh
PAIR_N="$n" PAIR_RULE="$rule" PAIR_ORIGIN="$origin" ./solver --ignored --exact \
  moving3::frozen_tube::faces::recovery::common::zones::rim::coupled::coupled --nocapture
python3 -B states.py "$n"
xz -T1 -2 -c coupled.bin > coupled.bin.xz
sha256sum coupled.bin.xz
```

Archive the six receipts and outputs in the saved measurement
format. Run the independent comparison as a final REANA job with
one CPU and 3 GiB. The comparison pins the exact solver and reader
bytes used here. If a rebuilt executable differs, preserve the
original record and identify the new build separately.

## Check the six saved coupled trajectories

The new archives reuse the same layout with identical copies of
the coupled magnetic state in the final ten entries. This permits
the same independent decoder to be used without a second evolving
field. The following replay downloads the original six compressed
files, verifies each SHA-256 and checks all independently computed
values. CPython 3.11.15 reproduced the original values.
Other Python versions can give different last bits in the field
norm or the maximum pressure recovery error. The binary hashes
are independent of Python's floating-point reductions.

```sh
python3.11 -B - "$work" "$d" <<'PY'
from hashlib import sha256
import json, lzma, re, subprocess, sys
from pathlib import Path
work, d = (Path(a).resolve() for a in sys.argv[1:])
for key, job in json.loads((work / "measurements.json").read_bytes()).items():
    folder = work / key
    folder.mkdir()
    subprocess.run(["reana-client", "download", "-w", job["name"], "-o",
                    str(folder), "coupled.bin.xz"], check=True)
    data = (folder / "coupled.bin.xz").read_bytes()
    assert sha256(data).hexdigest()+"  coupled.bin.xz" in job["progress"]
    (folder / "coupled.bin").write_bytes(lzma.decompress(data))
    line = subprocess.check_output([sys.executable, "-B", str(d/"states.py"), key[-2:]],
                                   cwd=folder, text=True)
    saved, = re.findall(r"^COUPLED (.*)$", job["progress"], re.M)
    assert json.loads(line[8:]) == json.loads(saved)
PY
```

For a descriptive comparison of the two applied gas updates
at each native clock, run the [cell reader](gas.py) on the same
verified archives. The six maxima are separate componentwise
absolute differences among cells. The first five divide conserved
integrals by the uniform volume. Pressure is already intensive.

```sh
python3.11 -B "$d/gas.py" "$work" > "$work/gas.json"
cmp "$work/gas.json" "$d/gas.json"
```
