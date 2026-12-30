# Where does initial mesh regularity matter?

Supplement registered at `c7a1a925b` during the original matrix.
Eight of fifteen packets had been collected. At N = 96 the quiet
start reduced core F MAE from 2.2072% to 1.8104%. All three motion
alternatives increased that error. This motivates a complementary
pair of additional site controls. Do not select or refit a cutoff
from the results. Keep the [first protocol](PROTOCOL.md), cases,
results, failures and decision criteria intact.

Retain gas-following motion and use the exact same perturbed tile as
in flow. Define a central group by the **unperturbed** site centres
within four nominal spacings of the collision plane. This is one
tile of eight columns, four on each side. In the inner case reduce
all three site offsets in this group to one tenth of the original
amplitude (multiply by 0.1). Keep all other sites byte-identical to
flow. In the outer case do the reverse. Verify that every original
and every reduced-offset site appears exactly once in this pair,
with the same cell labels. These controls change geometry and the
sample points. They do not change the continuous initial fields.

Run both at N = 96, 144, 192 and apply the original frozen comparison,
including both tracers and the guard. Use the same switch time only
as a diagnostic checkpoint, with flow throughout. A smaller inner
error than outer error at all three N would localize the stronger
sensitivity to this group. Compare each to unmodified and fully
quiet meshes and retain the interaction

    MAE(quiet) − MAE(inner) − MAE(outer) + MAE(flow).

This is a finite difference of a nonlinear statistic. It cannot
assign a fraction of the total error to a region. This extension
is motivated by an earlier result and is exploratory.

Repeat the five preflight controls and add a site identity check on
the new executable before submitting six concurrent independent
REANA workflows. Keep separate binary and workflow names. All
original parameters and resource requests apply.
