# Paired width diagnostics and independent sheet audit

29 December 2026 UTC, before reducing the new archive selections or running
these controls. This is a diagnosis of existing failures. No application
gate or limit changes. At registration the published D and W measurements,
sheet pilot, job inventory and last times were known. The two disc checkpoints
match the hashes in [the section renderer](../../../paper/final/figures/make_voronoi.py).
The [seeded sheet](../sheet-turbulence/PROTOCOL.md) and separate magnetic
pilots are already in flight elsewhere. Never relaunch them here.

## Vertical structure

Use the [D and W model and limits](../dust-layers/PROTOCOL.md) at input
St = 0.1. The dimensionless initial isothermal speed, nominal gas column
and Ω are one. Gas has γ = 5/3, G = 1/π, β = 10. Dust has Epstein drag,
initial dust/gas = 0.01 and recoil. There is no magnetic field. The sliding
x boundary has q = 3/2, y is periodic and the walls at ±3 reflect.
Gas and dust gravitate together with vacuum vertical images. Both runs
have five nominal cells per initial height on the moving Voronoi mesh.
Widths are 20 and 40. Matched sampling does not control the realization
of the turbulence or the physical wavelengths of the initial motions.

1. Reconstruct the 26 simultaneous pairs of pictures at 50, 52, …, 100.
   Require the printed RMS heights, mean dust-weighted cell size, sound
   speed and mean square vertical gas speed in layers.tsv to relative
   1e-5. Use the same 60-bin mass deposition. Also measure the
   [observer](../dust-flux/PROTOCOL.md) heights on 61 bins, including the
   mean instantaneous ratio and ratio on mean profiles, with equal
   picture weights here. Test whether the gas or a change of dust relative
   to gas dominates the width change by splitting log(W/D) for Hd into
   the sum for Hg and Hd/Hg. Repeat for Hg split into sound speed and
   Hg/sound. Report both terms even when opposite. To measure broadening
   by displaced columns, split the exact centroid second moment in squares
   of side 1, 2 and 5 in physical x,y into within-square variance plus
   mean squared square centroid, pooling by species mass. Use the same
   physical tiles on each mesh. This split depends on smoothing scale.
   It does not assign a physical cause to vertical motion.
2. On the existing 0.1-cadence histories retain the original absolute
   energy verdict from 20 to each original end (D 200, W 100). Also take
   signed Δ(E+owed+cooled−added) minus 1.5 times integrated Reynolds plus
   gravity stress, over Δcooled. Use trapezoids over [20,50], [50,100],
   and its five successive ten-unit blocks. Keep mass-weighted centroid
   heights, stress over pressure and mean sound in those same intervals.
   The original limits are strict 5% energy, 1e-9 mass, 15% for each
   layer height and 20% for stress. Require 1.5 effective cells for a
   resolved dust RMS layer. Subintervals and alternative estimators are
   diagnostic only. No replacement of the failed gas A/B resolution gate.
3. At 100 alone combine the sealed native dust momenta and masses with
   picture geometry. Check hashes, time, size, order, positive masses
   and summed volume (relative 1e-6 for float32 geometry). Use the same
   clipped column approximation as the observer. No earlier picture
   contains grain velocity. Do not infer it from the gas.
4. Independently interrogate copies of both native states with the
   unchanged binary64 disc example on REANA for four more rows at
   100.1 through 100.4. Use --dust-flux. Separately run new initial
   controls at both widths with 5 and 7 nominal cells per height and the
   same input physics, observing 0 through 0.4. These six independent
   controls are bounded to 1800 s each with one process, 24 CPU and
   Rayon threads, 32 GiB and single-threaded BLAS and OpenMP. Require
   full coverage, positive masses, 61 bins, volume within 1e-10 relative,
   drifts in total gas and dust each below 1e-9 relative, mass per area
   within 1e-9 absolute of the histories, and finite moments. Retain the
   signed energy residual and compare its magnitude with 5% also for
   each short window. Use [0,0.4] and [100,100.4] with initial endpoints
   from the archive where necessary. Flag failure and do not escalate.
   Compare the new D history to the archived continuation. A new build
   and sum order need not match bitwise. No new long run is authorized.
5. For all available flux frames use the existing 61-bin C, K and Dz,
   crossing and gas fit definitions. For the new time windows give
   trapezoidal averages and undefined counts. In the 20 off-centre
   bins at 0 < |z| ≤ 1 also report outward C and K (multiply each by
   sign z), the no-intercept slope −ΣKC/ΣK² and how often the flux
   opposes the gradient. Weight each bin equally and time by trapezoids.
   Report the normalized RMS residual of C + slope K over RMS(C).
   No denominator floor or absolute-value diffusivity. Undefined inputs
   propagate. A common slope is a descriptive regression. These windows
   cannot give a steady diffusivity, a converged turbulence comparison or
   a test of the paper's cooling or grain parameters.

## Seeded sheet

Read independent copies of the original 256² histories (533b933fe) and
the restarted 512² series (1705bdaec, see the 30 December local-time
amendment a2dada315). Compare the latter against the superseded runs
where they overlap, including every common physical column apart from
cumulative heat and work budgets. Require contiguous quarter-unit times
from zero, finite rows and zero magnetic diagnostics for hydrodynamics.
Recompute the original full run and quarter limits, including Q ordering
and all five grid pairs. Never promote a partial matrix, a failed replay
or a comparison-only seed. Print completed quarters even for partial runs.
The γ = 5/3, τ = 10 control carries no fragmentation verdict. Audit
magnetic initialization and targets against Riols & Latter §§3–4 and the
external solver. No magnetic physics runs without the hydro prerequisite.

## Preflight

Use f9f670a61, locked Linux release, LTO off and 16 codegen units after
formatting and strict example Clippy. Run the five exact Rust observer
tests and five Python observer controls plus each new analytic control
individually on REANA (1 CPU/thread, 2 GiB, single-threaded libraries).
Verify input, executable and output hashes and exact test counts.
The disc runs require successful observer and capture preflight. Other
independent analysis has its own controls. An invalid archive is an error.

## Executable amendment, 29 December 23:32 UTC

Before any Rust test or evolution in this series, the new build was
queued behind unrelated work. Use the existing verified dust-flux
release from 1ffc5b2a5a (build 612821) for all six runs and repeat
its exact test preflight. The source archive and both executable
hashes match the build log and the [observer record](../dust-flux/logs/provenance.json).
This makes the observer directly comparable to its restart study.
The example, observer, disc, layer and dust sources match f9f670a61.
Other gas and restart code differs. No cross-build equality is assumed.
Build 613866 remains a static build only. No other change to the cases,
resources, measurements or criteria.
