# Where does the long-range binding change enter?

This follow-up to the [path work account](WORK.md) uses only the
eight approved [volume trajectories](PROTOCOL.md). The path work
at a single representative point omits the changing density
assignment over the cell. Rebuild that assignment independently.
All comparisons below are arithmetic diagnostics of the recorded
states. No subsequent evolution is released.

## Independent assignment

Reuse the accepted archive reader and all of its checks. For each
fixed generator ID reconstruct the product intervals from periodic
bisectors to its neighbours on each coordinate axis. Integrate the
one-dimensional unit cloud-in-cell (CIC) hat at every touched node
piecewise over that interval and divide by its width. Take the tensor
product of the three results. For a point use the zero-width limit.
Use unit comoving box length and G = 1. Form the total mass M at
each PM node. For integer mode vector l use k = 2πl, n the PM
side and rₛ = 1.5/n. Apply the compensated Gaussian kernel

    K(k) = −4π exp(−rₛ² |k|²) / [|k|² ∏ⱼ sinc⁴(kⱼ/(2n))],
    K(0) = 0,    sinc(x) = sin(x)/x.

Use the unit-box Fourier series normalization for node **masses**.
Check Udep = Mᵀ K M/2 and each point's signed diagonal
mᵢ² Wᵢᵀ K Wᵢ/2, where Wᵢ is the assignment vector. Sum these
diagonals to D. The long energy is Udep − D. Compare gas-only,
mixed and point-only energies to the split from the two sets of
mass derivatives and recorded short energies.

Independently enumerate all 351 unordered particle pairs in each
snapshot. Require every nearest periodic distance r to lie outside
the softening support 2.8 × 0.005. For r < c = 8rₛ sum the product
of masses times erfc(4)/c − erfc(r/(2rₛ))/r. The short pair energy
is zero at and beyond the cutoff. This check covers the point term.
It leaves the short volume integrals with their own refinement test.

## Change of the assignment during a step

Use arithmetic endpoint means denoted by bars. Set C = −ā K M̄.
By symmetry of K, the contributions to −ā Δ(Udep − D) are

- mass transfer, Cᵀ Σ_g W̄ᵢ Δmᵢ
- motion and deformation of gas weights, Cᵀ Σ_g m̄ᵢ ΔWᵢ
- particle motion, Cᵀ Σ_d mᵢ ΔWᵢ
- removal of the point diagonal, +ā ΔD.

The split follows directly from Δ(mW) = W̄ Δm + m̄ ΔW. For the
gas, compare the transfer term with the long component of the
endpoint face-work account. The average of the two endpoint
products Wᵀ K M differs from W̄ᵀ K M̄ by ΔWᵀ K ΔM/4. The
average of aΦ differs from ā Φ̄ by Δa ΔΦ/4. Keep these differences
separate. No inference about the spatial derivative of the force
follows from this equality of energies.

Use one independent REANA workflow for each method of Assignment
with assignment.py, test_assignment.py and review.py, one CPU, one
thread and 1 GiB. Run `python3 -B test_assignment.py Assignment.test_NAME -v`.
Require the standard-library controls first. Replay the original
records using NumPy for the Fourier calculation with
`python3 -B assignment.py rows`. Keep signed discrepancies and
report any absolute difference above 10⁻¹⁴. This reporting scale
does not replace any force, work or physical acceptance limit.

## What the archive shows

All [five controls](assignment-controls/provenance.json) passed
individually on REANA. The [replay](assignment.json) used Python
3.12.13 and NumPy 2.5.5 for the 32 boundaries and 24 intervals.
The largest absolute differences from the archived deposit energy
and signed point diagonal were 6.08 × 10⁻¹⁸ and 1.74 × 10⁻¹⁸ or less.
The reconstructed step work differed from the archived PM binding
change by at most 7.18 × 10⁻¹⁸. All 11,232 pair distances exceeded
0.3168, safely outside the spline support. Exactly 81 pairs per
boundary lay inside the cutoff. The largest short point energy
difference was below 2.16 × 10⁻²³.

The following sums use the positive work sign for a decrease in
binding energy. They cover the four-step offset runs on 30³.

| Long-range contribution | Fixed | Expanding |
|---|---:|---:|
| Gas mass transfer | −1.02736e−10 | −2.56937e−11 |
| Motion and deformation of gas weights | +1.13934e−9 | +2.84897e−10 |
| Point motion before removing self binding | −5.75808e−12 | −3.60055e−13 |
| Change of signed point diagonal | +1.27436e−11 | +7.96860e−13 |
| Total PM work | +1.04359e−9 | +2.59640e−10 |
| Endpoint PM face term minus gas mass transfer | −3.39908e−21 | −9.56301e−21 |

Motion of the extended gas assignment contributes about 11.1 times
the magnitude of the gas mass transfer, with opposite sign. Its
unsigned sum over sites and steps is about four times its signed
sum. In expansion, the total PM work of +2.59640 × 10⁻¹⁰ combines
with −6.30149 × 10⁻¹¹ of short work to give +1.96625 × 10⁻¹⁰.
The impulses supplied +3.30485 × 10⁻¹⁰. The [measured gap](RESULTS.md#energy-and-gas-transport)
therefore persists when the entire PM assignment is included.

Here `pm_face` multiplies each endpoint mass change by the negative
mean of the two gathered aΦ values. Its closure checks the expansion
of that product. The separate [trajectory reader](review.py) sums
the actual face rows and checks mass incidence and total work.
The agreement of the reconstructed **energies** leaves the spatial
derivatives of the PM force and the short gas integrals to be tested
separately. These measurements do not identify a unique energy update.

The [translation and width comparison](SHAPE.md#results) further
separates the two geometric terms. On the expanding 30³ four-step
run, width changes supplied 56.1% of their signed sum.
