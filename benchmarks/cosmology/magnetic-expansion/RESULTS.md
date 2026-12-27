# The homogeneous expansion passed and the wave ladder failed

The homogeneous case conserved comoving flux and followed adiabatic
expansion. All four individual wave tests passed their absolute
accuracy limits. **The joint refinement rule failed between N = 16
and N = 32.** The joint error grew by a factor of 14.51 where the
[registered rule](PROTOCOL.md) requires at least a factor of two
reduction. The clocks and limits are unchanged.

The [five REANA logs and receipts](rows/provenance.json) used revision
`14e06abcead2b89009482f00ca5e4cd1a07300b8`, build 612789, one CPU
thread and 2 GiB per runtime. The first three wave rows form the
registered sequence. The last row is the separate time-step check.

| N | Intervals | Relative q_y RMS | Relative Bc_y RMS | Joint RMS | Signed Bc_y amplitude error |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 8 | 16 | 1.60296e−4 | 3.19799e−4 | 3.57724e−4 | −3.19799e−4 |
| 16 | 32 | 1.23483e−6 | 7.37686e−8 | 1.23703e−6 | +4.74272e−8 |
| 32 | 64 | 1.52052e−6 | 1.78877e−5 | 1.79522e−5 | −1.78875e−5 |
| 16 | 64 | 1.28237e−6 | 1.43907e−5 | 1.44478e−5 | −1.43907e−5 |

Across all five cases, the peak CFL ratio was 0.72907 or less, and the
largest energy residual after accounting for magnetic work was below
8.67e−15 of initial energy. The independent peak normalized divergence
was below 3.64e−13 for the cell least-squares trace and arithmetic
face means, and below 1.29e−12 for limited face values. All three were
zero for homogeneous expansion. These symmetry checks do not qualify a
general cosmological magnetic solver.

## Why the finer grid looks worse

Project each signed error on the exact cell-averaged mode and the
same mode shifted by one quarter wavelength. Normalize both by the
exact mode's squared norm. Measure the remaining relative RMS over
all cells. The three contributions add in quadrature to the original
field error. These projections are a follow-up diagnostic.

At N = 32 the magnetic amplitude is low by 1.78875e−5. The quadrature
coefficient is only +2.54e−10 and the RMS outside the two fundamental
components is 7.63e−8. Nearly the entire magnetic discrepancy is a
loss of amplitude. The velocity error also increases slightly.

At N = 16 halving the time step changed q_y and Bc_y by 5.27e−8 and
1.444e−5 of their exact RMS. Both satisfy the 10⁻³ time-sensitivity
limit. Yet the magnetic amplitude bias changed sign, from +4.74e−8
to −1.439e−5. At the same 64 intervals the N = 16 and N = 32 biases
therefore differ by only 3.50e−6. The small error on the original
N = 16 clock is consistent with cancellation. For example, a fit
of bias = b₀ + c / intervals² to the two N = 16 samples gives
b₀ ≈ −1.920e−5 and a 32-interval contribution of +1.925e−5. Two
clocks cannot establish the order or separate all spatial terms.
The matched-clock comparison does not replace the failed ladder.

The original strips also shrink transversely as N increases. The
[static induction-rate comparison](RATES.md) separates the target
flux from the corrected curl and checks a fixed transverse width.
No longer evolution, coupled magnetic box or matched AREPO comparison
follows from these measurements. The [Appendix A convention
questions](PROTOCOL.md#equation-choice-and-scope) stay open.

## Replay

From the repository root run

```sh
python3 -B benchmarks/cosmology/magnetic-expansion/check.py benchmarks/cosmology/magnetic-expansion/rows
```

[The replay](check.py) verifies the archived log digests, all endpoint
records, the linear solution and both clocks. A complete JSON report
with `ladder_pass` equal to `[true, false]`, `half_step_pass` true and
exit status 1 reproduces the failure. An exception indicates malformed
or missing evidence or a failed prerequisite.
