# Gas work on changing Voronoi contacts

14 December 2026 UTC · [Parent budget](../budget/README.md) · [Gravity](https://github.com/arm2arm/openmhd-rs-/issues/15) · [Individual steps](https://github.com/arm2arm/openmhd-rs-/issues/14)

The earlier direct-pair calculation at H/4 attributed 94.27% of the
total energy change to the work done on gas by particles and the
gas part of the changing cross potential. Determine how much comes
from the actual transfer of gas across the changing faces.

1. Extend the optional moving and adaptive KDK transfer record to
   the certified event path. Keep each periodic image distinct.
   Include the accepted corrector and the corrected sweep from
   every finest interval, even when a neighbour is inactive. Exclude
   predictors and the other two trial branches. Preserve ordinary
   smooth subcycles before and after the topology event. Return
   records only after review, closing force and kick succeed.
2. Repeat the [live contact cases](../PLAN.md) on nnewl2. Use one
   independent Slurm allocation per case with four Rayon workers,
   one process, one BLAS thread and 12 GiB. Keep binary64 states, the
   periodic unit cube, G = a = magnetic permeability = 1, ideal MHD
   with γ = 5/3, 27 magnetized moving cells and 64 live particles.
   Use volume CIC on the 8³ force mesh for gas including gas–DM
   interactions. Repeat all four particle methods (CIC, direct,
   fully opened TSC TreePM at 32³ and 64³) and all three intervals
   H, H/2 and H/4 through 2H, with H = 1/256. Require the previous
   trajectory, contact review, joint restart, independent divergence
   and conservation limits at each resolution. Exercise rejection
   and a failed closing force. Do not advance past a failed check.
3. Independently sum the two endpoint rates and geometric correction
   on each finest event face. Check keys, counts, births, retirements
   and transfers. Reconstruct each cell's volume, mass, momentum and
   energy over every gravity step. Check both half kicks, restart
   transfers, magnetic energy and pressure. Use 1e-10 absolute error
   in code units. Require finite values and positive density and
   pressure throughout. Include corruption controls.
4. For each gravity interval and each source (gas or particles), let
   ψ be the mean endpoint volume weights dotted into the mean
   endpoint grid potential. A transfer F from i to j contributes
   F (ψⱼ − ψᵢ) to the mass part of the potential change. Verify the
   sum against the [independent endpoint identity](../budget/PLAN.md).
   Report the signed and absolute contributions of the faces born
   or retired within this interval separately from persistent faces.
   Compare the interval containing the contact with smooth intervals.
5. Check the local thermal consequence of replacing gas kick work in
   an independent copy. Use the common arithmetic mean of ψ on each
   face and the existing per-cell change of volume weights. Compare
   pressure and P/ρ^γ with the original endpoints. Keep impulses
   fixed. Do not propagate this alternative, change any production
   update or infer an entropy loss from a cell ratio alone.
