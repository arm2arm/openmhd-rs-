# Gas pressure, gravitational work and spatial resolution

Registered 29 December 2026 UTC on solver c852de513, before the new runs.
Three separate questions. None changes the default or the earlier verdicts.

## Accelerate the difficult implicit sheet steps

Use the [strain study](../../../coupled-box/material/crossing/strain/PROTOCOL.md)
unchanged except for the trial solver. The previous END 128 histories
used at most 15 iterations. At step 346 of the failed 128/384 run the
residual magnitude shrinks by a factor near 0.498 per trial. For an
alternating stiff mode, a convex combination of consecutive iterates
should remove most of that mode.

For each new step keep the original 0.8 relaxation through trial 15.
From trial 16 combine this and the previous relaxed gas image with
the weight on the previous image that minimizes the Euclidean norm
of the same combination of the two undamped gas residuals. Constrain
the weight to [0,1], default zero for a zero difference. Use the full
particle candidate. Test the original **undamped** maximum of both
species against 5e-13 before any relaxation or mixing and accept the
full candidate only. No change to 32 trials, pressure, entropy, force
or clock. Recompute the accepted path as before.

1. Locked offline Linux release with 16 codegen units, LTO off,
   format and strict example Clippy. Run all 39 original material
   Rust methods and both new mixer methods, the five original Python
   strain methods and five older command hash controls of the strain
   study. Also reproduce the original strain 128 384 128 hash.
2. On success run `timeout 1800 ./solver strain-mix N CLOCK 192`
   for (64,384), (128,384) and (128,768). These rerun just the
   failed final group. Require the exact archived strain END 98
   and END 128 hashes after replacing the tag, step count and end
   marker and cutting the suffix. Repeat the original independent
   audit of every accepted step including both force quadratures,
   momentum, gas order, pressure, energy, local work, local and
   cumulative entropy and reflection. Keep all [numerical limits](../../../coupled-box/material/crossing/refine/PROTOCOL.md).
   Report the pressure variation, heating, central state, native
   and common-interval jump tests and changes on both refinements.
   A failed check blocks extension. Completion does not imply a shock.

Separate concurrent REANA workflows per group, one CPU and thread
per case, 2 GiB Rust, 1 GiB Python, BLAS and OpenMP single-threaded.

## Isolate halo and dense gas differences

Read only the archived z = 0 32³ and 64³ unrefined Collapsing and
AREPO snapshots. Check the original seven numbers and verdicts with
the [same definitions](../../arepo/PROTOCOL.md), retaining the two
64³ misses. Compare each native sphere with both codes at the smaller
radius about their respective centres, then about the same periodic
midpoint. Separate the mass difference by species and the temperature
difference by density (cut at 1000 times mean gas density) and radius
(cut at one quarter of the smaller radius). Report mass weighting
and within-bin temperature changes separately, plus cell masses and
box shares. This is diagnostic only. No 128³ rerun or steering change.
