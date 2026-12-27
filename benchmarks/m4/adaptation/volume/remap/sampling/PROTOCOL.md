# Refining the initial gas sites on a changing mesh

Pre-execution registration for the C2 sampling diagnostic. The
[volume archive](../../../../../../tests/reference/m4_volume_cic/0971eb5da1/index.json)
contains nine frames of each short trajectory. The
[previous sampling check](../../README.md#force-sampling) refined a fresh
tetrahedral integration at every frame. The [retained method](../../../GRAVITY.md#retained-pm-sources)
carried just one centroid per initial gas cell. Here the number of
quadrature points increases on **both** the initial and current geometry.

## Scope and inputs

Use the REANA trace of `mixed-4`, `mixed-8`, `mixed-16`, `fixed-8` and
`off-8` from source `0971eb5da1`. The suffix gives the PM grid side.
Use the archived start, then each of four edit and hydro endpoint pairs.
The unit box is periodic, G = 1, scale factor 1 and γ = 5/3. The four
shared gravity intervals are each 2⁻²⁰ in code time. There are 64
initial Lloyd gas cells and 64 live particles. Two splits and two
merges occur in mixed and kicks-off cases. The fixed-count control
still has mesh motion. Use binary64 throughout.

Replay only. Keep the trajectories, masses, point CIC for dark matter,
common spectral PM force and transpose gather fixed. The
[recorded analytic rows](../../../../../../crates/cosmology/src/mesh/volume.rs)
integrate CIC over the current piecewise-constant gas cells. No trial
acceleration feeds back into the state. The measurement is conditional on
these archived paths. It cannot establish long-term sampling, storage at
larger cell counts, continuum force accuracy, energy closure, expansion
or a reciprocal short-range correction.

## Three assignments on every frame

* **Volume** uses the recorded analytic rows.
* **Fresh** uses the current cell centroid or the current polyhedral fan
  with 4, 32 and 256 sites per oriented tetrahedron.
* **Retained** uses the corresponding initial centroid or initial fan.
  Each site ℓ of donor j has initial position x⁰ⱼℓ and weight wⱼℓ. Tetrahedra
  are weighted by their volume fraction within j. Within each use equal
  weights and the [original rule and octasections](../../sample.py).

With i the current owner and c the periodic CIC vector, evaluate

    retained_row(i) = Σⱼ Wᵢⱼ Σℓ wⱼℓ c(x⁰ⱼℓ + ΔXⱼ).

Initialize W to the identity and shifts to zero. At an edit keep
positions fixed. A split leaves each survivor's fractions unchanged
and gives the inserted cell the mass-weighted mixture of the transferred
parts. A merge mixes the removed fractions into each recipient using
its mass gain. Between edits keep W fixed. Update each shift by the
centroid displacement averaged with the **opening** contributions
mᵢ Wᵢⱼ. Use the nearest periodic displacement in each coordinate and
require magnitude below 0.1 per coordinate. Use closing masses for
the endpoint PM solve. This duplicates the [original transport
law](../frozen.py) for every site of one donor. The donor translates
rigidly and all its sites share the same ownership fractions. No
subsite follows an independent deformation or selects a child by position.

## Checks and measurements

The [reader](measure.py) pins the archive index and checks the XZ,
trace and upstream analysis digests, source job success and original
spatial prerequisite. Require all nine frames with the expected owner
counts and epochs. On every frame require the analytic acceleration
and deposited energy within 10⁻¹⁰ of the record. Check fan volumes and
relative centroids within 10⁻¹² absolute. Reject an oriented tetrahedral
volume below −10⁻¹⁶ and count smaller roundoff negatives set to zero.
Require nonnegative CIC rows with unit sums within 10⁻¹¹. Check fresh
RMS and mean row L1 differences against the archived quadrature at
each level within 10⁻¹⁰. Require retained and fresh rows to agree at
the start within 10⁻¹². Require absolute net force components ≤10⁻¹⁰.

At each edit use the original 10⁻¹⁴ allowance for reversed mass due
to rounding. Require positive donor masses, nonnegative fractions,
row sums within 10⁻¹² and donor mass changes ≤10⁻¹³. At every retained
level require maximum changes in gas mass per PM node, total deposited
potential energy and dark-matter acceleration components ≤10⁻¹⁰.
Do not require unchanged gas accelerations across an owner change.

Report vector acceleration RMS in code length per squared code time
for gas and dark matter separately, with equal weights for owners of
each species within a frame, then equal weights for the nine frames.
Each pair is ordered [gas, dark matter]. Compare retained with volume,
fresh with volume, retained with fresh at the same level, and retained
with the preceding level. Report all frames, including any reversals,
and maximum retained-versus-volume vector errors over owners. No
monotonicity or accuracy limit is imposed on the new comparisons.
A difference persisting after quadrature refinement can reflect the
rigid donor shape, ownership mixing or the current piecewise-constant
reference. It cannot uniquely identify a dynamical error.

## Memory accounting

The [sampler](sampling.py) stores W by nonempty column entries using
64-bit offsets, owner indices and fractions, plus three binary64
displacements per donor. Report peak entries, maximum donors per
owner and bytes. Regenerate subsites from the fan in blocks of at
most 32 tetrahedra from one donor, at most 8,192 active points.
Report initial and current point counts at the finest level, peak
current owners, nonzero retained CIC entries per matrix and widest row.
The PM comparison uses dense owner-by-node arrays. It never forms a
matrix indexed by all subsites.

Report NumPy payload bytes for each fan, one dense owner matrix and
the explicit stream buffers including the quadrature rule, corner
scratch and one temporary bincount vector. The paired sampling figure
adds the sparse map, distinct fans, stream and both sampled output
matrices. It excludes Python containers, temporary edit maps, archive
input and parsing, other comparison arrays, FFT work, allocator and
library overhead. Also report the Linux process high-water RSS through
the nine-frame reduction, in bytes, including archive and solver work.
This whole-process peak covers all levels in one case. Neither figure
is a production memory bound.

## REANA release

Use Python 3.9 or later and NumPy, one CPU, one thread for each BLAS
and OpenMP runtime, 2 GiB and 15 minutes per workflow. Preserve
repository-relative paths. From this directory first run the
[synthetic preflight](test_sampling.py) as a separate workflow.

    export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
    python3 -B test_sampling.py -v

Require all three tests to pass. They check streamed weights against
the original implementation at all three levels and two block sizes,
a hand-computed split, periodic drift with changing mass and merge,
and rejection of reversed transfers, invalid fans and ambiguous motion.
Use 10⁻¹³ absolute for the row and mass comparisons and 10⁻¹⁴ for
displacements. Then submit five simultaneous independent jobs, each
with one of the case names above in place of CASE.

    python3 -B measure.py CASE

Save JSON stdout for each case, errors and return codes, source
revision, payload and output SHA-256, runtime and workflow receipts.
A failed prerequisite blocks the measurement. A failed case remains
on record. No subsequent evolution or larger calculation is released.
