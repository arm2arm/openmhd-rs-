# Reproduce the particle link measurements

Run these commands in this directory. The offline checks use the Python
standard library (3.10 or later). They verify REANA receipts, reconcile
all 28 contributor matches against the earlier group catalogue, and
recompute the signed distance margins from the retained coordinates.
The archived workflow outputs supply the graph and velocity results.

```sh
set -eu
shasum -a 256 -c SHA256SUMS
python3.12 -B review.py | cmp - margins.tsv
python3.12 -B review.py --timing | cmp - timing.tsv
```

[contributors.json](contributors.json) lists the four original coarse
groups in increasing particle ID order. We copied the IDs for each
coarse leader from the final label cache of the
[previous study](../matched-objects/REPLAY.md). The coarse job rebuilds
those groups from scratch and requires exact equality. All four ID
sets stay fixed. [points.json](points.json) contains the final periodic
coordinates in comoving Mpc/h for every endpoint in the table.
A margin is the separation minus 0.3125 in the same units. The timing
table gives minimum and maximum distances of each snapshot's own
critical edge. A one in a graph column means both majorities belong
to one component.

## Review with the full inputs

Use the [previous retrieval and stage commands](../matched-objects/REPLAY.md)
to create `$D/native/full` and `$D/staged`. The stage requires the
original archived matched box, including its GADGET snapshots. These
are external to the Git checkout. Use a fresh directory for `$D/velocity`.
The subset extraction used Python 3.12.13, NumPy 2.6.0 and SciPy 1.18.1.
It runs a periodic tree search to collect all components touching the
specified contributor IDs at the velocity search radius.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
python3.12 -B review.py --ordered "$D/staged" --points | cmp - points.json
python3.12 -B review.py --native "$D/native/full" --stage "$D/velocity"
python3.12 -B subset.py "$D/velocity"
python3.12 -B review.py --native "$D/native/full" --ordered "$D/staged" \
    --subsets "$D/velocity" | cmp - margins.tsv
```

The native review hashes the original final CSVs, requires increasing
IDs, checks q = v at a = 1 and reconstructs both binary packets. The
position files must match the [earlier REANA input digests](../matched-objects/spatial.json).
Records in `ordered.bin` use a little-endian unsigned 64-bit ID followed
by three binary64 coordinates. The velocity file contains three
little-endian binary64 values per ordered particle in km/s. The two
subset files combine the ID and all six numbers.

## Repeat the REANA jobs

Use the project image pinned by digest in each receipt. Stage the files
under their recorded names. Copy `spatial.py` from
[the earlier study](../matched-objects/spatial.py). Each JSON file
stores the argument list, file hashes, resources, workflow name,
timestamps and unmodified output of each job. Run each independent
case in a fresh concurrent workflow with a single CPU and thread.
Use 1 GiB for controls and common offsets, 2 GiB for full catalogues.
Require the control jobs to pass before running their dependent cases.

| Registration | Code | Controls | Archived measurements |
| --- | --- | --- | --- |
| `0de856be0` | `7238d39a9` | [5 graph cases](controls.json) | [7 catalogues](catalogues.json) |
| `a3035aba9` | `b7530fadf` | [4 velocity cases](velocity-controls.json) | [4 velocity bounds](velocities.json) |
| `2178ba4f0` | `d2902c0ac` | [2 common time cases](offset-controls.json) | [2 common offsets](offsets.json) |

For a catalogue key K use `$D/staged/K.bin` as `ordered.bin`.
For a velocity case also stage `$D/velocity/K-v.bin` as
`velocities.bin` and the generated `candidates.json`. For each common
offset stage `plan.json` and `subset.bin` from the directory named by
the corresponding key in `offsets.json`. The jobs require the subset
to reproduce the whole catalogue's three graph results before applying
a common offset. All jobs finished as run number one. Two interrupted
velocity uploads (local and PM only) resumed under their original names
after verifying their unstarted state and replacing incomplete inputs.

The first offline replay used Python 3.14 compensated float summation
and differed by one last bit for six unshifted distances. The reader
now accumulates x, y and z squares in order, as in the pinned REANA
image. This reproduced every unshifted distance exactly without
changing the link test. Evaluating a shifted separation after moving
the two positions changes rounding relative to shifting the relative
vector. The reader allows 10⁻¹³ Mpc/h for that arithmetic cross-check
only. Every FoF decision uses the original inclusive length.
