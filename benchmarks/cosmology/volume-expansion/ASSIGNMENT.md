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
