# Two fixed-state curl rows, registered before evaluation

1 January 2027, starting at 42b2d316b768b20069d46ae4292754debecbcf02.
The [segment](../README.md) already identified row 15822 as the
near maximum and 6761 as the wide maximum. These selected rows are
contrasts, not an unbiased sample. No new evolution, fit choice,
acceptance criterion or allocation.

## State and identity

Use only the 8168 step 130 archive at a = 1/8. Check gas, sidecar
and B digests against [the trace](../../../local-trace.json),
including state binding. Take the exact ordered two-ring indices from
sequence zero in ../substeps.txt for each row. Require the previous
and current index lists to agree at zero, no missing or duplicate
indices, and the same row's previous list to equal its prior output
through step 140. Check the sort interval and driver peak record.
Use the serial row order after the step 128 sort and before the next
at 192. Never equate rows across sorts. The step 140 trace lacks
per-neighbour geometry and A. Limit the later comparison to its
measured contrasts and reported neighbourhoods. Never substitute
a different epoch or another history for these two inputs.

Use wrapped centroid offsets on the nearest image of the periodic
50 Mpc/h box and h = V^(1/3) of the target row. Normalize A and B
with the saved uniform z seed in their respective units. Fit at the
same centres using [the original QR specification](../../../local-curl.patch)
at serial source 2b2b74b80, with dimensionless columns 1, x, y, z,
x²/2, y²/2, z²/2, xy, xz, yz. The row multipliers are (1+r²)^p
with p = −1/4 wide (W) and −3 local (N), r in cell widths. Require
rank ten, quadratic moments, zero constant response and agreement
between QR and independent SVD to 1e-10 at local scale. Check the
full N vector against b-0.1250.bin at both cells, the W and N vectors
at 15822 and the W peak at 6761 against sequence zero, allowing
1e-10 seed units times max(1, norm) for roundoff. Stop before any
interpretation on missing inputs, nonfinite values or failed controls.

## Registered comparisons

1. Save all derivative coefficients, distances and signed neighbour
   contributions. Report stencil size, h, spatial anisotropy from
   centred coordinate singular values, weighted design condition and
   the largest derivative norm. For gradient coefficient gⱼ, the
   3-by-3 block of the curl matrix is gⱼ × (·). Report the spectral
   gain for unit total perturbation and Frobenius gain for independent
   unit-RMS perturbations of each component, both physical and scaled
   by h. Apply the same analysis to D = N − W, retaining covariance.
   Confirm the linear response by applying the same leading right
   singular vector of hD to both fits with norm 1e-6 in A/h.
2. On these exact centres test identical periodic fields. Use wave
   vectors 2πm/50 times each positive Cartesian axis and the four
   body diagonals with positive x, m = 1, 4, 8. Use sin and cos phases
   centred at the target, potential amplitude 1/|k|. Test two unit
   transverse polarizations (exact unit curl for sine at the target)
   and the longitudinal polarization (exact zero). Report paired
   phase RMS vector errors and N−W differences by frequency. These
   probes test smooth-mode bias and gauge leakage, without assuming
   the archive consists of these modes.
3. On the actual potential subtract its common unweighted quadratic
   projection on each stencil. Require D on the residual to reproduce
   the N−W field vector. Decompose its norm as the product of the
   spectral gain of hD, the total residual norm in A/h and the
   fraction of that maximum realized by its direction. Compare all
   three factors across rows. Also report per-component residual RMS,
   the minimum-norm perturbation reproducing the gap and the largest
   individual signed contributions using the common residual projected
   onto the gap direction. A residual may contain resolved higher
   derivatives, discretization error and gauge structure. Neither its
   size nor a noise gain alone identifies stochastic noise.
4. Distinguish geometric sensitivity (same dimensionless perturbation),
   smooth response (known exact inputs) and actual variation (same
   archived A in both fits). State mixed or undetermined causes when
   necessary. Report numerical residuals and the conditional noise
   scale, with no claim about later instability or method acceptance.
   Keep the inherited gap separate from the already measured growth.
