# Which term accounts for the rejected shear window?

This diagnostic replays only the existing trajectories to Ωt = 4.
The [failed window](RESULTS.md) and its 10% limit remain in force.
It cannot release the longer runs. Use both γ values and all the
[original simulation settings](PROTOCOL.md), including 32² cells,
Ω = 1, shear S = 1.5, area 64, Δt = 1/64 and no magnetic field.

## Measurement registered before the replay

Compare an opt-in observer with the unchanged stepper in the same
executable. Require identical native checkpoint bytes after every
step. Reproduce the 65 archived samples of each run, including the
rejected endpoint for γ = 2. Compare each scalar to 10⁻¹¹ absolute,
and the saved step 128 checkpoint digest exactly.

In the frame of the local affine velocity U, the peculiar energy
rate is E′ − U p′ᵧ + U² m′/2. For the common face-frame y momentum
flux F, the two frame changes produce S A Δx F of shear power.
Use each shared face once with the signed image separation Δx and
normalize by the area of the domain. Include seam faces and report
their subtotal. Measure the following contributions separately.

1. Cell Reynolds stress times S, then the change to the mean of the
   left and right limited advective traces.
2. Mean pressure flux P nᵧ of the same traces on the inclined faces.
3. Difference between the high-order Riemann flux and those two terms.
4. Difference between the applied flux and the high-order Riemann flux.
5. The applied viscous power and a separate cell-gradient estimate.
6. Gravity shear power, gravity work, background work, orbit and seam
   powers, and both laboratory and peculiar rates from the cell sums.

At each of the 768 stages require laboratory power = seam + orbit +
gravity work, peculiar power = applied face + viscous + gravity work
− background work, and agreement of the two viscous evaluations.
Integrate in solver order with weights (1,1,4)/6 at offsets (0,1,1/2).
Check cumulative exchanges, laboratory energy plus cooling, and the
following identity on all 256 individual steps and each unit window.

    ΔE + Δcooled − Δgravity_balance = ∫(face + viscous + gravity) dt

E includes the potential and excludes affine kinetic energy. All
checks use 10⁻¹¹ absolute per area, in code units. Use the original
trapezoid rule for the saved stresses. Decompose the registered
residual into the four changes to Reynolds power above, the three
differences between stage and sample quadrature (Reynolds, viscous
and gravity), and Δgravity_balance. Require their signed sum to
match the old residual to 10⁻¹¹. The face decomposition is an
accounting convention and cannot establish convergence on its own.

## Execution

First run `python3 -B failure.py` from this directory. The old
failure must be reproduced. Build one locked, formatted and
Clippy-checked Linux release of the mhd-vector-pot example
`sheet-stress` with LTO off and 16 codegen units. On REANA run
`timeout 900 ./solver --stage-work g2` and the corresponding g53
command in separate concurrent workflows. Allocate one CPU, one
Rayon thread and 2 GiB per case with single-threaded BLAS. Verify
the executable SHA-256 inside each job. Store both logs as
`stages/NAME.txt`, with provenance, and run `python3 -B stages.py stages`.
Keep any failure without extending the duration or changing a limit.
