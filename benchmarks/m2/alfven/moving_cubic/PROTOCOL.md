# Can the 2.5-width cubic curl recover the archived mode?

Register on 20 December 2026 UTC before measuring any cubic field.
Use only the [twelve original snapshots](../moving_modes/README.md)
at `10d5bd29`. Preserve all accepted trajectories and failed comparisons.
This is a fixed-geometry diagnostic with two inputs per snapshot.

1. Recheck the sealed histories and snapshot digests. Keep the six W1
   openings and six W108 endpoints, the point potentials, cell-mean
   magnetic targets, all boosts, units and binary64 definitions. The
   fields are periodic, on initially Cartesian 8³ cells with prescribed
   motion. Use the same ideal gas with γ = 5/3 and permeability one.
2. Recover both incidences, the original periodic lifts, the central
   covariance and all ten central third surface moments. For slivers
   and thin triangle wedges recover exact vertex differences from the
   dyadic generator cover. Certify the cycle against the saved words.
   Integrate in a local chart so small positive faces survive rounding.
   Require positive area and agreement to 2e−12 in area and centroid
   with the [existing thin-face observer](../moving_modes/modes.py).
3. Before any cubic comparison, run the existing
   [Rust metric profile](../../../../crates/mhd-vector-pot/examples/m2c-curl-profiles.rs)
   in `shared metric` mode on each measured potential. Recover the
   original magnetic components to 2e−12 and every signed linear-fit,
   arithmetic-face and limited-face divergence to 2e−11. Recheck
   limiting independently. Require degree-three polynomial and
   triangle controls, periodic closure and cancellation of constants.
   Stop on a failed control.
4. Use exactly `shared cubic-compact-metric`, with radius
   $2.5 V_i^{1/3}$, free intercept and least-squares objective
   weights $(1-|d|^2/R^2)^4$ strictly inside the support. Do not
   change the fit, project the input or search for another radius.
   Cross-check the 20-column native pivoted QR with an independent SVD,
   positive support gap above 1e−12 in squared radius units, scaled
   condition below 1e8 and exact cubic face integration by triangle
   quadrature. Require agreement in field and signed diagnostics at
   the same controls above. Compare each input with the target on its
   own mesh. Report all three raw volume-weighted RMS diagnostics.
5. Apply the same curl to the exact centroid samples and the actual
   samples, retaining the guide $G$. Repeat the
   [signed and squared error budgets](../moving_modes/PROTOCOL.md)
   including the direct action on the potential difference, replay
   residual and signed interference. Keep the original complex helical
   convention and raw 1e−9 normalized magnetic mean gate. Leave gas
   integrals fixed and report pressure from them for both fields.
   These alternative fields are instantaneous measurements. A larger
   raw divergence or lost positivity precludes adoption from this test.
   No step, resolution ladder or method decision follows the comparison.

Run each trajectory on one nnewl2 Slurm CPU with 2 GiB and at most
two concurrent workers. Retain the native reply words and their input
digests. The same twelve snapshots remain the only field inputs.
