# Which part of the magnetic jump creates the axial error?

**At N = 16, changing only the tangential jump perpendicular to the
tube axis reduced both Figure 15 errors.** The axial reading entered
the printed stroke. Magnetic energy was still 0.6770 percentage
points above the published estimate, and translation error rose from
0.00517 to 0.01664. This experiment used the exact initial axis. It
provides no general rule for reconstructing fields.

## The directional comparison

The [earlier comparison](../README.md) isolated the magnetic jump.
The [Riemann solver](../../../../../crates/mhd-core/src/lib.rs) imposes
a single mean normal field on both sides, so only tangential jumps
enter the fan. The new [protocol](PROTOCOL.md) splits the difference
between Compact and line jumps into two orthogonal directions in the
tangent plane of each face. Transverse uses the component perpendicular
to the known tube axis (−1,0,2). Projected uses the component along
that axis projected onto the face. Both keep the line mean and the
original Drift gas primitives, face speeds and solver weights. Each
advances its own magnetic field. Drift and Jump are the
[pinned controls](../short-16.json).

At t = 1/16, energy is the percentage retained and axial is 1000
times the mean absolute axial component divided by the initial RMS
field. Translation is the mean vector error relative to the translated
discrete seed, normalized by field scale 0.001.

| Magnetic jump | Energy (%) | Axial × 1000 | Translation |
| --- | ---: | ---: | ---: |
| Figure 15 | 96.745299 | 0.951723 | — |
| Drift | 99.978295 | 0.510385 | 0.005171 |
| Transverse | 97.422324 | 0.940821 | 0.016638 |
| Projected | 99.887441 | 3.095230 | 0.005457 |
| Jump | 97.357018 | 2.952325 | 0.017182 |

The [fixed-grid readings](../../figure-15/README.md) are adapted from
Springel, Mayer & Pakmor (2026), [Figure 15](https://arxiv.org/abs/2609.35989v1)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The
energy stroke spans 96.6108–96.8833%. The axial stroke spans
0.87149–1.01314 in the table units. These bounds describe reading
precision.

## Where the change enters

Relative to Drift, Transverse reduced retained energy by 2.5560
percentage points, Projected by 0.0909. Projected raised the axial
reading by 2.5848 in the table units, Transverse by 0.4304. The
combined response differs from the sum of those two changes by
+0.02555 points of energy and −0.57334 in axial units.

The accepted updates reveal different routes to the axial field.
For Projected the finite-volume target contributed +3.2370 and
the subsequent curl recovery −0.1418. For Transverse those terms
were +0.2245 and +0.7163. These are signed sums of changes in a
nonlinear observable. Most of the final Transverse axial signal
arose during recovery even though the imposed jump change was
perpendicular to the axis. The result motivates examining how a
common induction target is recovered as a curl, with the original
field jumps held fixed. Any candidate for general use must work
without access to the exact axis.

The [results](report.json) include both energy budgets, independent
divergences and stage diagnostics. All seven Rust controls, two reader
controls, two replays and one reduction verified on REANA. Maximum
cell pressure mismatch was below 4.45 × 10⁻¹⁶, the target discrepancy
below 2.19 × 10⁻¹⁶ of field scale and the true solve residual below
1.85 × 10⁻¹⁴. The [manifest](runs.json) and [replay guide](REPLAY.md)
pin the distinct follow-up executable and source. No N = 32 simulation
used this extra information.
