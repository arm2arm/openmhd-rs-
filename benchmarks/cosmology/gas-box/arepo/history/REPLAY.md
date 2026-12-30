# Replaying the 64³ host comparison

[PROTOCOL.md](PROTOCOL.md) was frozen at cb138ec85. [ADJACENT.md](ADJACENT.md)
followed at 0b468ecb6 after the first time series in 3230ac371.
The adjacent reader and its original result are at 9cadf8bb9.
The run is gas plus dark matter, periodic, unrefined, ideal γ = 5/3,
without magnetic field or cooling. The [manifest](provenance.json)
pins 28 archive inputs and seven REANA controls. No production build
or evolution was made for this comparison.

## Archive convention

Use ROOT containing the two folders listed in the manifest, preserving
relative names. The local handoff has these under results/b at the
repository root, outside Git. Retrieval needs access to the original
archives. The script checks every input SHA-256 before reduction.
The two final files also match [the earlier input hashes](../rows/apertures-64.json).
The files total about 1.1 GB. No other worktree is required.

* OpenMHD-RS is the 24caf269595b6f3179abb62ca6d797c65812ba8a
  collapsing-64 archive. Inspect that revision of
  crates/galaxy-sim/examples/cosmic-box.rs, functions read, start,
  save and the epoch loop, and crates/galaxy-sim/src/cosmic/order.rs,
  Universe::sort. Binary64 little-endian. The file has six header
  numbers, 16 per gas cell and seven per dark particle. The latter
  are mass, three positions and three canonical velocities. Original
  input groups are Morton ordered before the species displacement.
  Dark positions exceed sites by half the mean spacing per axis
  modulo the box. The run reorders both species by Hilbert key every
  64 steps without storing IDs. The first two outputs are steps
  56 and 138. The final output is step 1906, after 29 reorders.
  The source identification is from the archived run name and its
  documented schema. The binary files contain no executable hash.
* AREPO snapshot headers name 351aa8111a32e2e7433866bf8367ab7eba155d39.
  The [IC conversion](../start.py) at 88749e115 assigns gas IDs 1
  through 262144 followed by dark IDs 262145 through 524288. Dark
  ID minus 262145 indexes the original OpenMHD dark row. All outputs
  pass both range and uniqueness checks. No gas ID is used to infer
  ancestry. The HDF5 header and saved [settings](../param.txt) specify
  50 comoving Mpc/h, 10¹⁰ solar masses/h, km/s, matter 0.308,
  baryons 0.0482, Λ 0.692 and h = 0.678. The stored velocities
  multiplied by a^(3/2) give canonical u = a² dx/dt. Peculiar
  velocity is u/a. The temperature is specific canonical internal
  energy divided by a² and by 1.5 × 0.0082544 / 0.588. Use
  [compare.py](../compare.py) from 63da3ef56, including its
  periodic correction for the shift between AREPO gas sites and
  centroids, and [judge.py](../../judge.py) from f9f670a61.
  No correction is applied to dark matter.

## Controls

Each method ran in its own REANA workflow with cache off, one CPU
requested and limited, 2 GiB and one thread each for BLAS, OpenMP,
Rayon and Rust tests. Stage track.py, test_track.py and judge.py
flat from 24fc6f34a, matching the recorded SHA-256 values. Use the
image pinned in scripts/reana_cases.py and recorded in the manifest.
Submit all cases concurrently using the exact argument vectors
`python3 -B test_track.py History.test_CASE -v` for seam, id,
overlap, clock, phase, edge and empty. Capture both streams as progress,
require status zero, the named test and one OK. The manifest includes
workflow IDs, observed resources, UTC times, command and receipt hashes
and [output](controls) hashes.

During the initial concurrent submission the service interrupted two
uploads and returned three launch errors. The two incomplete uploads
were resumed before execution in their original workflows. The three
launch-error records for id, edge and empty still showed queued with
no start time at 00:10:14 UTC. They are listed separately under
unsuccessful. Distinct second submissions with identical inputs and
arguments completed for those methods. Only the seven verified
receipts count. No numerical claim depends on those earlier requests.

## Read-only reduction

From this directory use Python 3.12.13, NumPy 2.6.0, SciPy 1.18.1
and h5py 3.16.0. Supply the absolute archive root as ROOT.

```sh
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -B history.py "$ROOT" | cmp - rows.json
python3 -B adjacent.py "$ROOT" | cmp - adjacent.json
```

Rows are keyed by AREPO output number. times lists actual scale
factors in increasing order. The shell budget uses inclusive mass.
Relative changes are fractions. The first series retains the
candidate with most final IDs, including the disconnected 005 case.
The adjacent series stops at that failed link. AREPO roster hashes
encode sorted little-endian unsigned 32-bit IDs. The OpenMHD group
hashes encode zero-based row indices **within each snapshot only**.

In adjacent.json the native transition matrix has inside and outside
in that order. The shared matrix has inside R, R to 2R and beyond 2R.
Rows are 010, columns 011. Each entrant and exit record stores AREPO
ID, three initial comoving coordinates, initial distance to the
initial cohort mean, then distance to the corresponding native AREPO
centre at 010 and at 011. All distances are periodic in Mpc/h.
These records and the final roster identify changes within AREPO
only. Read [RESULTS.md](RESULTS.md) for the numerical decision.
