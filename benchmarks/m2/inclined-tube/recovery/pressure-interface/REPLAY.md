# Replay the coupled pressure interfaces

The [protocol](PROTOCOL.md) was fixed at `6e95a1b31`. The
[local sensor](../../../../../crates/mhd-vector-pot/src/moving3/stage/tube/pressure.rs)
and [stationary Heun observer](../../../../../crates/mhd-vector-pot/src/moving3/frozen_tube/faces/recovery/common/zones/rim/coupled.rs)
are from `6d3b56bfb`, the [vector decoder](observe.py) from
`52740623a`, the [stage audit](audit.py) from `03a2c5e4f`
and the [comparison](compare.py) from `f9a2fbcc8`.
The [manifest](runs.json) records the source revisions, small
checks and comparison receipt. The [compressed measurements](measurements.json.xz)
contain the 12 trajectory commands, workflow IDs, receipts,
input and output hashes and complete progress streams.

## Compare the records without rerunning the solver

Use CPython 3.11 from the repository root. The comparison needs
the Python standard library. The plotting command uses Matplotlib
3.9.4 and writes two figures plus the table of 520 matched
rows in `matched.csv`. The comparison pins the [prior observations](../pressure-contrast/measurements.json)
and [calibrated source samples](../phase/report.json) by SHA-256.
See the [source extraction](../phase/REPLAY.md) to reproduce
the samples from the archived published vertices.

```sh
set -eu
d=benchmarks/m2/inclined-tube/recovery/pressure-interface
mkdir -p results
work=$(mktemp -d "$PWD/results/interfaces.XXXXXX")
cp "$d/observe.py" "$d/audit.py" "$d/compare.py" "$d/measurements.json.xz" "$work/"
cp "$d/../pressure-contrast/census.py" "$work/"
cp "$d/../pressure-contrast/measurements.json" "$work/prior.json"
cp "$d/../phase/report.json" "$work/phase.json"
(cd "$work" && python3.11 -B compare.py > comparison.json)
cmp "$work/comparison.json" "$d/report.json"
python3 -B "$d/plot.py" "$work"
```

The `short` group starts at 11/1024 with the inherited magnetic
state. The `track` group starts from the original seed and runs
continuously through 1/16. Both use native step numbers. At N = 32
one native step is half a common tick. The `curve` arrays give
normalized energy and normalized axial field at every native step.
The `separation` arrays subtract the coarse value from the fine
value at each common tick. Reported `interface_worse_ticks`
belong to the comparison with the named reference rule. At those
times the absolute error relative to the center of the printed
stroke was larger for Interface.

The initial score controls at `73ed29fb2` included the seed
when finding the first negative separation. The Rust numerator
uses ordinary sums while the independent seed denominator uses
accurate sums. Their ratio at the seed differs slightly from
one. The difference between the two energy ratios at tick zero
was −6.88 × 10⁻¹⁵. This is a summation artifact before any step.
The corrected reader reports the first negative **positive-time**
tick, retains all seed differences and lists each simultaneous
stroke hit. The two revised controls at `f9a2fbcc8` additionally
check initial roundoff, reversal on the very first step and the
joint tick list. Both revisions use the same physical time
windows, reference values, masks, limits and solver.

The `SENSOR` records contain the number of marked cells, SHA-256
of one byte per cell (1 marked, 0 otherwise) and the stage field
hash in owner order. `FLUX` records give the selected Local face
count, changed gas flux count, CFL fraction and digest of all
eight flux components in mesh order. `CHECK` records give the
exchange discrepancy, mean divided by field scale, minimum density,
minimum pressure, solve residual and the five signed budget errors.
The `CURVE` rows contain step, mean squared field, mean absolute
axial component, mean vector norm and field hash. These three
scalars are in code units. The initial reference for normalization
comes from the independent saved-vector reader.

## Retrieve and decode the measured vectors

Use the same shell and an account able to read the recorded
REANA workflows. The [paired layout](../../frozen/REPLAY.md#file-layout)
contains two identical magnetic copies for this coupled experiment.
The `coupled` digest covers the first 128 bytes of each 208-byte
cell record, without the clock. The `frame` hash includes the
eight-byte clock and both magnetic copies. The first and last
Drift control digests are the prior `frame_hashes` at
[N = 16](../report.json) and [N = 32](../local-32/report.json).
The other complete Drift frames through tick 13 are compared
directly with the [pressure archive](../pressure-contrast/REPLAY.md).

```sh
python3.11 -B - "$work" <<'PY'
from hashlib import sha256
import json, lzma, re, subprocess, sys
from pathlib import Path
work = Path(sys.argv[1])
groups = json.loads(lzma.decompress((work/"measurements.json.xz").read_bytes()))
for mode, jobs in groups.items():
    filename = "coupled.bin" if mode == "short" else "history.bin"
    for key, job in jobs.items():
        folder = work / (mode+"-"+key)
        folder.mkdir(exist_ok=True)
        dst = folder / (filename+".xz")
        if not dst.exists():
            subprocess.run(["reana-client", "download", "-w", job["name"],
                            "-o", str(folder), dst.name], check=True)
        data = dst.read_bytes()
        assert sha256(data).hexdigest()+"  "+dst.name in job["progress"]
        (folder/filename).write_bytes(lzma.decompress(data))
        args = [sys.executable, "-B", str(work/"observe.py"), mode, key[-2:], key[:-2]]
        replay = subprocess.check_output(args, cwd=folder, text=True)
        block, = re.findall(r"^SCAN (.*)$", job["progress"], re.M)
        assert replay.startswith("SCAN ") and json.loads(replay[5:]) == json.loads(block)
PY
```

The independent decoder forms its two-edge stencil by enumerating
integer offsets with sum of absolute components at most two,
then wrapping each coordinate on the periodic cubic mesh. Its
reconstruction audits saved opening states. Predictor vectors
were transient. The hashes and flux and budget checks of their
applied stages are retained. The final state is saved after the
last correction, so no additional selection is made on that state.

## Run new cases on REANA

Use the [MUSL cross-build](../../frozen/REPLAY.md#rebuild-the-test-executable)
at the solver revision above and strip with LLVM 22.1.7.
The executable SHA-256 was
`594ef6f5a17c1abff9925980e14e2a5d79c035dcdc7c94d7e396657ce2ceb118`.
If a rebuilt binary differs, keep its evidence separate from the
original and pin the new digest in its copy of the audit.

Use the command arrays, pinned image, input names and hashes
in the receipts. Use one harness thread and keep OpenMP, MKL
and OpenBLAS at one thread each. Keep all independent cases in
separate workflows and submit ready cases concurrently. Use
one CPU and 3 GiB per small control and joint comparison, and
four CPUs, four Rayon workers and 16 GiB for each trajectory.

1. After formatting, strict Clippy and compilation, run the nine
   individual Rust tests. Stage the [original census](../pressure-contrast/census.py)
   and the reader modules above with each of the six Python
   control methods. The manifest lists the exact subsets.
   The original `score` and updated `score_clock` receipts use
   the two comparison revisions documented above. For a fresh
   run use the latter revision.
2. Recover the two `input.bin` files by following the earlier
   [paired input guide](../rim-coupled/REPLAY.md#recover-the-original-drift-rows-and-inputs)
   in a separate shell. Run the four short combinations using
   their full auxiliary origins, the executable,
   [states.py](../rim-coupled/states.py), [frames.py](../reversal/frames.py),
   [census.py](../pressure-contrast/census.py), and
   [observe.py](observe.py). The archived commands preserve
   the original Pressure census and check both sets of opening
   masks. Require the previous Pressure results and the matched
   entry states before releasing the full eight cases.
3. For each of `drift`, `local`, `pressure` and `interface`
   on each grid, stage the solver, `observe.py` and `census.py`.
   Use the 3600 second limit for the full command. All other
   workflows use 900 seconds.

```sh
PAIR_N="$n" PAIR_RULE="$rule" ./solver --ignored --exact \
  moving3::frozen_tube::faces::recovery::common::zones::rim::coupled::track --nocapture
xz -T1 -2 -c history.bin > history.bin.xz
sha256sum history.bin.xz
python3 -B observe.py track "$n" "$rule"
```

4. Retain the twelve verified trajectory receipts and outputs
   in the compressed measurements format. Run `compare.py` on
   REANA with the files in the first replay block. The independent
   comparison verifies the job and command identities and rejects
   altered historical controls, incomplete curves, failed budgets,
   unmatched masks and changes in the original Drift measures.

## Plot both masks on the initial shared field

After decoding the short cases above, run the [plotter](locations.py)
on the recovered Interface rows. It requires the same initial
frame hashes under both rules and reconstructs both marking
decisions before drawing. The slice uses the first plane above
z = 1 and wraps y by half a period. The geometric rim is
overlaid only after selection.

```sh
python3 -B "$d/locations.py" "$work" "$work/locations.png"
```

For the additional illustration of the continuous Interface
trajectory, use the same command with the recovered track vectors
and the history option. This descriptive comparison shows the
opening masks at ticks 0 and 48. It uses no new solver runs.

```sh
python3 -B "$d/locations.py" "$work" "$work/selection.png" --history
```

## Supplemental axial sums

The [supplement](REGIONS.md) was specified at `74be32801`
before computing the group sums. The [regional reader](regions.py)
at `1f9bfc0cf` uses the unmodified periodic radial bins from
[frames.py](../reversal/frames.py). Both independent software
checks and the two separate archival reductions used one CPU,
one thread, 3 GiB and a 300 s command bound on REANA.
The [four receipts](region-runs.json) include exact arguments
and input digests. The input named `measured` is the Interface
job's original progress stream.

After restoring the vectors above, replay the spatial sums
without invoking a solver.

```sh
python3.11 -B - "$work" "$d" <<'PY'
import json, lzma, subprocess, sys
from pathlib import Path
work, d = (Path(arg).resolve() for arg in sys.argv[1:])
cases = json.loads(lzma.decompress((work/"measurements.json.xz").read_bytes()))
jobs = json.loads((d/"region-runs.json").read_bytes())["regions"]
for n in ("16", "32"):
    folder = work/("track-interface"+n)
    (folder/"measured").write_text(cases["track"]["interface"+n]["progress"])
    args = [sys.executable, "-B", str(d/"regions.py"), n]
    result = subprocess.check_output(args, cwd=folder, text=True)
    assert result == jobs[n]["progress"]
PY
```
