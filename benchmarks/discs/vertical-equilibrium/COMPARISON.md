# Follow-up on the Figure 4 discrepancy

The [printed equations](PROTOCOL.md) gave a numerical half-density height
of 0.155 $H_g$ for $\tilde\xi=1$ and both $Q^{3D}$ equal to 0.05. The
first orange curve in [Figure 4](https://arxiv.org/pdf/2503.13136#page=9)
passes through half density near 0.24 $H_g$. The right panels differ too.
At (50, 50) in the top row, the printed equations give a log error of
−4.11, while the top-right part of the published map is inside the −7
contour. The independent RK45 check agrees with the direct DOP853
reduction. Keep all those results.

## Alternative normalization to test, registered before the second run

This is an exploratory reconstruction motivated by the discrepancy.
We do not know which implementation produced the published plot.

- A midplane density inferred from a Gaussian column introduces a
  $\sqrt{2\pi}$ factor. In the equal-temperature limit the gas and dust
  form a single fluid. The observed strong-gravity width suggests
  a factor of about 2.5 in the combination multiplying the densities,
  since the width goes as the inverse square root of that combination.
  Test $Q^{3D}_{\rm physical}=\sqrt{2\pi}\,Q_{\rm axis}$ for both species.
  In the notation of the protocol this gives $A_i=1/(2Q_{i,\rm axis})$.
- To compare the small errors in the light-disc corner, keep the full
  Eq. 19 Taylor curvature in the model. Apply the Appendix E factor
  $\pi/4$ only in the inferred widths, retaining $k$ from the protocol
  with the above $A_i$. In the exponential replace each $A_i\Theta$
  term by $(4/\pi)A_i\Theta$. This preserves the first nonzero density
  derivative at the midplane and leaves the pure stellar term unchanged.
  It is a different approximation from the literal Eq. 22.
- Run the same preflight and three map calculations. Compare numerical
  half-density heights and log errors directly with the published markers
  and colour bar. Keep the two sets separate. The original profiles use
  $H_g$, the gas scale height including effective turbulent support.
  It is distinct from the initial isothermal unit $H_0$ in our disc runs.

Neither diagnostic is an amendment of a project gate, a claim of author
intent, or a validation of the 3D gas and dust solver.
