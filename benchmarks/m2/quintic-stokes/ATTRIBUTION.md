# Signed diagnostic attribution after the first refinement

This is a follow-up to [the frozen comparison](PROTOCOL.md) run at
`cbf2530e`. We have observed both increases on the localized fields
and a limited-face increase on the irregular wave. No decision or
sample changes. Use only 8³ and 16³ for xy, xyz and the irregular
wave. Keep all signed components in owner order.

1. Reconstruct the free, area-weighted affine fit on the neighbors
   by SVD, including a constant. Evaluate each face at its actual
   centroid in the appropriate periodic image. Recompute the three
   registered signed diagnostics on the stored cubic and quintic
   fields within $2\times10^{-11}$ of field scale, cell by cell.
   Reapply exactly the same rules to independent magnetic averages.
2. Keep the same gradients and disable clipping only inside the
   observer to isolate the effect of the limiter. Denote the two
   diagnostic arrays by $U$ (unlimited) and $L$ (limited). Check
   $\|L\|^2=\|U\|^2+2\langle U,L-U\rangle+\|L-U\|^2$
   in normalized volume weights and report all terms. A signed
   cross term can dominate the change in mean square.
3. For each native field and each of the three registered operators,
   repeat that identity with $U$ the diagnostic of the independent
   field averages and $L$ the diagnostic of the native field.
   Compare the changes in all terms between 8³ and 16³. For the
   nonlinear operator, always use the difference of the two evaluations.
4. Check constant fields, periodic images, orientation reversal, a
   pure mode and a perturbed signed diagnostic. Budget $2\times
   10^{-11}$ scaled for signed tests and squared identities.
   An observer disagreement stops the attribution. Independent values
   are estimates at the existing quadrature budgets. No mesh
   refinement, substitute diagnostic or physical acceptance follows.
