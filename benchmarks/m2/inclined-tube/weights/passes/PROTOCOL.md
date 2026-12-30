# Isolating the second correction at the first cell crossing

Supplement registered 30 December 2026 UTC after the short N = 16
[weight sweep](../PROTOCOL.md) and before any first-pass replays.
The six weights showed no joint improvement there. In the earlier
[face study](../../faces/RESULTS.md), Screened changed the weight,
the number of increments and the subsequent gas history together.

Use a 2 × 2 comparison on the N = 16 grid through t = 1/16. Repeat
s = (1/8192)^(2/3) and λ = 1 with either the first or both increments
applied. Always compute both to preserve the same operator, solve
path and diagnostics. In the first-only arm discard the second
increment at **each** predictor and corrector before feedback into
the next stage of that shadow. Use the same coupled reference in
every case. Keep all other methods, initial conditions, code units,
diagnostics and bounds as in the [two-pass protocol](../PROTOCOL.md).

On a fresh single test binary run the mesh identity, periodic mode
and first-only opening controls first. Require the discarded-increment
path to reproduce a direct first increment at the first predictor
and to differ from the two-increment result. Check both residual
fractions for the periodic mode to absolute 1e−10. Then run all four
pairs concurrently. Use a separate REANA workflow per case with one
CPU and 3 GiB per control or four Rayon workers, four CPUs and 4 GiB
per trajectory. Keep the four reference histories identical and verify
the repeated two-pass outputs against the original sweep byte for byte.

Measure the change from retaining the second increment at each weight
and the difference between those two changes in both observables. Keep
the original printed intervals. These fixed-input results cannot predict
how the evolving gas and magnetic face traces would respond to feedback.
