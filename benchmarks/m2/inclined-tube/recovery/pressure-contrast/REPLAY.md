# Replay the pressure comparison

The [protocol](PROTOCOL.md) was fixed at `45ebbd459`.
The [selector](../../../../../crates/mhd-vector-pot/src/moving3/stage/tube/pressure.rs)
and [coupled observer](../../../../../crates/mhd-vector-pot/src/moving3/frozen_tube/faces/recovery/common/zones/rim/coupled.rs)
are from `ac199e79a`. The [cell audit](census.py) is from
`051149c76` and the [comparison](comparison.py) from
`f8e54ba15`. The [manifest](runs.json) records source revisions,
small control receipts and the comparison receipt. The [eight
observations](measurements.json) contain the trajectory commands,
workflow names, hashes, progress logs and receipts.

## Repeat the comparison from the saved text

Start in the repository root with CPython 3.11. The comparison
uses the standard library and helpers from
the [earlier comparison](../rim-coupled/feedback.py). It pins
both earlier inputs. Use Matplotlib 3.9.4 for the final figure.

```sh
set -eu
d=benchmarks/m2/inclined-tube/recovery/pressure-contrast
mkdir -p results
work=$(mktemp -d "$PWD/results/pressure.XXXXXX")
cp "$d/comparison.py" "$d/../rim-coupled/feedback.py" "$d/measurements.json" "$work/"
cp "$d/../rim-coupled/report.json" "$work/prior.json"
cp "$d/../rim-coupled/measurements.json" "$work/original.json"
(cd "$work" && python3.11 -B comparison.py > replay.json)
cmp "$work/replay.json" "$d/report.json"
python3 -B "$d/plot.py" "$work/response.png"
```

All trajectory jobs must have distinct IDs, matching binary and
input digests, the expected commands, successful receipts and
matching output hashes. For the six original controls, require
the same initial pressure change, endpoints, geometric counts,
flux rows, stage audits, decoded frames and compressed archive
hashes. The only omitted field in these record types is elapsed
nanoseconds for the geometric lookup.

## Recover the two pressure trajectories

Keep the same shell and use a REANA account able to read the
jobs. The [binary layout](../rim-coupled/REPLAY.md#recover-the-original-drift-rows-and-inputs)
is unchanged. After the eight-byte step counter, each cell has
26 binary64 values in little-endian order. Its curl starts at
byte 80. The second copy of the magnetic state must equal the
first. Every opening state occurs at one accepted native step.
Predicted fields are transient. Their field and marking digests
are available in the logs, but the predicted vectors are unsaved.

```sh
python3.11 -B - "$work" "$d" <<'PY'
from hashlib import sha256
import json, lzma, re, subprocess, sys
from pathlib import Path
work, d = (Path(a).resolve() for a in sys.argv[1:])
jobs = json.loads((work / "measurements.json").read_bytes())
for n in ("16", "32"):
    job = jobs["pressure"+n]
    folder = work / n
    folder.mkdir()
    subprocess.run(["reana-client", "download", "-w", job["name"], "-o",
                    str(folder), "coupled.bin.xz"], check=True)
    data = (folder / "coupled.bin.xz").read_bytes()
    assert sha256(data).hexdigest()+"  coupled.bin.xz" in job["progress"]
    (folder / "coupled.bin").write_bytes(lzma.decompress(data))
    for tag, script in (("COUPLED", d.parent/"rim-coupled/states.py"), ("CENSUS", d/"census.py")):
        line = subprocess.check_output([sys.executable, "-B", str(script), n],
                                       cwd=folder, text=True)
        saved, = re.findall("^"+tag+" (.*)$", job["progress"], re.M)
        assert line.startswith(tag+" ") and json.loads(line[len(tag)+1:]) == json.loads(saved)
PY
```

For each accepted opening state the audit rebuilds the periodic
six-neighbor graph by index. It reconstructs the marked cells
and counts each undirected face once via the three positive
directions. The independent comparison checks the SHA-256 of
one byte per cell in index order (1 marked, 0 unmarked), the
opening field and frame digests, cell and selected face counts
and the size of the original rim. Geometric overlap uses the
earlier common interval's opening clock, including the second
native step at N = 32.

## Repeat the REANA runs

Use the [frozen tube MUSL cross-build](../../frozen/REPLAY.md#rebuild-the-test-executable)
at the solver revision above and strip with LLVM 22.1.7.
The binary SHA-256 was
`09b092b74ae6374f7465930cf48b229e83b4197b2e6deca824fd899d135a11dd`.
If the build differs, retain the original data and use a separate
record for the new build. In a separate shell, recover both
`input.bin` files from the [prior instructions](../rim-coupled/REPLAY.md#recover-the-original-drift-rows-and-inputs)
using the scratch directory set up at the start of that guide.

Use the image digest, input hashes and exact argument vectors
recorded in the manifests. Keep the 900 second command limit,
one test harness thread and one thread each for BLAS, OpenMP and
MKL. Run all independent jobs at a given step concurrently in
separate workflows. A failed prerequisite stops that sequence.

1. Check formatting, strict Clippy for the target library and
   tests, and build. Run the six Rust controls with one CPU and
   3 GiB apiece. Stage [census.py](census.py) and [test_census.py](test_census.py)
   for the two graph checks. Stage [comparison.py](comparison.py),
   [test_comparison.py](test_comparison.py) and [feedback.py](../rim-coupled/feedback.py)
   for the two reader checks. Use one CPU and 3 GiB for each.
2. After the Rust and graph controls, run Drift, Local and rim
   on both grids. Each needs the solver, its grid's `input.bin`,
   [states.py](../rim-coupled/states.py) and [frames.py](../reversal/frames.py).
   Keep the full auxiliary position in each recorded command.
   Compare these six runs against the prior measurements.
3. After the six matches and both reader controls, stage the
   extra [census.py](census.py) and run both pressure trajectories.
   All eight trajectories use four CPUs, four Rayon workers and
   16 GiB apiece. For the two new cases the command is

```sh
PAIR_N="$n" PAIR_RULE=pressure PAIR_ORIGIN="$origin" ./solver --ignored --exact \
  moving3::frozen_tube::faces::recovery::common::zones::rim::coupled::coupled --nocapture
python3 -B states.py "$n"
xz -T1 -2 -c coupled.bin > coupled.bin.xz
sha256sum coupled.bin.xz
python3 -B census.py "$n"
```

4. Retain the eight receipts and logs in the recorded format.
   Run the final comparison in its own one-CPU, 3 GiB workflow
   with the same five inputs as in the text replay above.

## Plot the opening fields

After recovering the two pressure trajectories above, use
Matplotlib to draw the [opening slices](locations.png) from
the same two files. The [plotter](locations.py) verifies the
saved frame and cell decision digests before taking one slice
on each grid. It prints the minimum, median and maximum of
squared field divided by (0.001)² across all marked cells in
each volume. The slice uses the first plane above z = 1.
The vertical display coordinate is y shifted by half a period.
The two dashed curves are overlaid after reconstruction.

```sh
python3 -B "$d/locations.py" "$work" "$work/locations.png"
```
