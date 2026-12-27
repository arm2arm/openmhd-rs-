# Does refinement improve the force at fixed Gaussian length?

The [periodic force study](../RESULTS.md) and [all spline contacts](../close/RESULTS.md)
passed the absolute limits, yet RMS errors increased on finer grids.
The old refinement changed two lengths together. It held the Gaussian
split at 1.5 mesh cells, so the physical long-force smoothing and the
short-force cutoff each halved whenever the grid doubled. This
registration isolates the grid change at one fixed split length.

## Operator and controls

Use the identical [64³ late state](../../LATE.md) and the [previous
mesh protocol](../PROTOCOL.md). Retain a = 1, the periodic 100
comoving Mpc/h box, ε = 0.01, the spline kernel, direct buckets, G,
H₀, Ωm and zero mean. Take no steps. On every mesh set

    rₛ = 1.5 × 100 / 128 = 1.171875 comoving Mpc/h
    r_cut = 8 rₛ = 9.375 comoving Mpc/h.

Use exp[−(k rₛ)²] for the long part and the complementary Gaussian
subtraction at separation r/(2 rₛ) for the short part. The TSC
assignment and gather still divide out their combined sinc⁶(k Δx/2)
per axis at the true mesh spacing Δx. Thus rₛ in grid cells is 1.5,
3 and 6 on 128³, 256³ and 512³. Use the same origin, whole-cell
and half-cell translations as before, specified in mesh cells.
Require the three 128³ native CSV digests to match the original
records. The new option applies only to initial direct TSC forces.

## Measurements registered before the new force evaluations

Keep the exact output inventory, native hashes, displacement and
finiteness checks of the [nine earlier captures](../PROTOCOL.md).
Compare both [Ewald splits](../EWALD.md) within each of the original
64 selected rows, the [2,339 close and 128 dense rows](../close/PROTOCOL.md).
Require the original tail and split checks, relative RMS ≤ 0.05
against both references for every sample and capture, ≤ 10⁻⁸ and
≤ 0.02 for each whole and half shift relative to the origin over
all particles, and ≤ 0.05 for each origin pair over all particles
using the finer reference. Preserve every failure.

For each set, mesh and reference, with F₀ and F½ the fields for
the two distinct phases, measure the relative RMS error of
(F₀ + F½)/2, and the RMS amplitude of (F½ − F₀)/2 divided by the
reference RMS. The second quantity measures sensitivity to the
chosen phase pair. It need not capture all aliases. Record whether
the origin and half-phase errors each decrease strictly on the
two successive refinements. This trend is a measurement with no
new acceptance tolerance. A fixed short cutoff leaves a shared
truncation error. Neither an unchanging error nor a decreasing one
certifies full-history convergence or agreement with GADGET-4.

## Execution

Build the locked Linux example and both test harnesses in release
mode with LTO off and 16 codegen units. Require formatting and strict
Clippy. Check the original [periodic controls](../../FOUNDATION.md)
and all previous [reference and mesh receipts](../logs/provenance.json).
Run the new filter and kernel checks, invalid length rejections,
CLI exclusions and legacy identity test. Repeat both existing
input-convention tests and the Gaussian seam and uniform controls.
Run each Rust control separately with `--exact --nocapture`, four
CPUs, four Rayon workers and 6 GiB. Run all [reduction controls](test_physical.py)
separately with 1 CPU, one thread and 1 GiB. Use single-threaded
OpenMP and BLAS throughout. Run all controls and measurements on REANA.

After preflight, start nine independent concurrent jobs with 8 CPUs,
8 Rayon workers, 20 GiB and 900 s per solver invocation. Stage the
same verified binary as solver, the verified initial.csv and
[physical_case.py](physical_case.py). Run `python3 -B physical_case.py KEY`
for each KEY of the form SIDE-PHASE. Preserve the compressed native
force tables and all digests. Replay [the reader](reduce_physical.py)
on the archives as follows. Use NumPy and SciPy. NATIVE_DIR contains
one KEY.csv.gz per job.

    python3 -B reduce_physical.py initial.csv NATIVE_DIR --samples samples.json.gz > results.json
