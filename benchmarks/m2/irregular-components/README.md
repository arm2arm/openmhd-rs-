# Which component changes the divergence of a localized curl?

## Protocol of 20 December 2026 UTC

The original seed-1 periodic unit-box potentials have only a z component.
Their magnetic field has constant $B_z=0.4$, including the imposed mean.
The [two-cap](../irregular-feasibility/) and [three-cap](../irregular-nonlinear/)
16³ diagnostics can vary **all** shared trace components. For each
independently verified archive, check each potential once. Keep the
original binary64 code units, cubic fields, reference averages, geometry
and raw limits. No evolution or physical solver is involved.

Separate each archived magnetic field into $P=(B_x,B_y,0.4)$ and
$Z=(0,0,B_z-0.4)$. Each diagnostic $D$ sums contributions by component.
The limited-face contributions use componentwise extrema. Consequently
$D(B)=D(P)+D(Z)$ for this split, even though arbitrary superposition
would fail for the limiter. Use the same native Rust observer with fresh
coefficients on both parts. Compare all signed responses with independent
reconstruction and the archived total to $10^{-12}$ scaled. Check
the original harmonic mean, paired face sums, reference uncertainty
and the actual mean of $Z$. Reject inconsistent identities or data.
Retain the weighted RMS values, cap differences, signed interaction
$2\langle D(P),D(Z)\rangle_V$, physical L1 and maximum and RMS z errors.
Check the squared RMS identity with a $10^{-12}$ relative or absolute
floor. Verify the constant case and rejection of altered samples first.

This is a diagnostic decomposition of already measured vectors. $P$
is not asserted to come from a shared trace or sampled potential.
Stripping a component cannot count as a correction or acceptance.
These checks do not change the original results, extend a failed
refinement or establish necessity for other fields.

## Two linear caps

The [native decomposition](feasibility.json) shows that the added
vertical structure helps both linear divergences by cancellation.
With the two horizontal components held unchanged, restoring the
physical constant z component reduced the magnetic error **and lost
all four linear passes**. Each pair below gives the full trace
witness followed by its planar part.

<!-- replay: python3 ../irregular_tables.py components-linear -->

| Field | RMS of z error | Peak z error | Relative L1 | Cell fit | Arithmetic face | Limited face |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| xy | 0.01445 | 0.13477 | 19.09% → 18.40% | 0.31341 → 0.37135 | 0.37864 → 0.46757 | 0.61606 → 0.61567 |
| xyz | 0.00390 | 0.03005 | 20.42% → 19.54% | 0.07895 → 0.10104 | 0.10685 → 0.13514 | 0.15585 → 0.16157 |

For example, the xy arithmetic-face mean square is
$0.46757^2+0.15615^2-0.09963$ to the shown precision. Its coarse RMS
limit is 0.38046. The signed cross term puts the full RMS below that
limit. Neither full witness passed the separate limited-face cap.

Protocol `fac51596` preceded `c89d6506`. Slurm job 7483 passed twelve
controls. Each case in array 7484 ran on one core with a 4 GiB limit.
The two inspections took 3.33 and 3.45 seconds and at most 109,028 KiB
on nnewl2. Job 7485 checked both digests. The largest scaled difference
in the signed additivity check was below 6.44e−15.

## All three caps

With active limiting in the search, all six raw RMS values of the
two full-vector witnesses fell below the coarse bounds. Restoring
the correct constant $B_z$ while holding $B_x$ and $B_y$ fixed
improved L1 again but left **only one** RMS below its bound, the
limited-face comparison for xyz. The [signed data](nonlinear.json)
show negative interaction terms for every pair. These specific
solutions used the vertical component to cancel horizontal
divergence. The result cannot establish that any other solution
would have to do so.

<!-- replay: python3 ../irregular_tables.py components-all -->

| Field | RMS of z error | Peak z error | Relative L1 | Cell fit | Arithmetic face | Limited face |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| xy | 0.01424 | 0.12066 | 19.09% → 18.41% | 0.29930 → 0.36581 | 0.36216 → 0.45968 | 0.41031 → 0.43955 |
| xyz | 0.00374 | 0.02657 | 20.42% → 19.63% | 0.08346 → 0.10460 | 0.10682 → 0.13600 | 0.13141 → 0.14355 |

At `d2d1cabc`, Slurm 7492 passed twelve controls. Array 7493 used
3.19 and 3.37 seconds and at most 108,544 KiB with the same limits.
Job 7494 checked both digests. The largest scaled additivity discrepancy
was below 8.59e−15. See the [separate constrained search](AXIAL.md)
for a direct test of the z-only potential constraint.

## Replay

Use the [same Rust observer and Python environment](../irregular-feasibility/README.md)
as the original submissions. Run the tests first. Then run each study
and family in a separate clean working directory on a compute node.
Set `root` to the checkout and `program` to the absolute observer path
from commit `08919c5b`. Each command prints one JSON record that can be
compared with the corresponding key of the study's JSON here.

```sh
set -eu
d="$root/benchmarks/m2"
export PYTHONPATH="$root/reana:$d/irregular-joint-trace:$d/irregular-feasibility"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
python3 -B "$d/irregular-joint-trace/test_joint.py" -v
python3 -B "$d/irregular-feasibility/test_feasibility.py" -v
python3 -B "$d/irregular-components/test_audit.py" -v
# study is feasibility or nonlinear. family is xy or xyz.
python3 -B "$d/irregular-components/audit.py" "$d/irregular-$study" "$family" "$program"
```
