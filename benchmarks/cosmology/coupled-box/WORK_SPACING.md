# Diagnose the first loss of pressure

Run short paired diagnostics on the same release `787eb7e4e3` after
the [rejected crossing](RESULTS.md#gravitational-work-and-positivity).
Retain its original failure. Change only the fixed spline length to
1/32 or 1/8 for each 8³ and 16³, 192-step [crossing](CROSSING.md).
Keep the 64³ force grid, full 3D carrier catalogue, opened tree,
same gas entropy, shared clock and perturbation. Use both the velocity
and [face source](FACE_WORK.md). Run each of the eight independent
REANA diagnostics on eight cores with 10 GiB. Keep the existing
positivity stops. No retries, floors, longer evolutions or new restarts.

Compare the two sources at the last accepted sample in common and
at the last sample with a ≤ 0.3125. Track the minimum plane entropy
relative to the initial value and the thermal energy bound, density,
peak cumulative energy defect divided by initial gas energy and
work difference. Record the last accepted scale factor and failure
reason. Check every complete history with the original diagnostics.
Report whether any length preserves positive states at both sizes
and both sources. These variants diagnose sensitivity only. They
change the force model and cannot clear the original failed decision.
