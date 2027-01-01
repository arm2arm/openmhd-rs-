# Kelvin–Helmholtz primary mode · frozen 1 January 2027

## Part A

Use McNally, Lyra & Passy (2012), [ApJS 201, 18](https://doi.org/10.1088/0067-0049/201/2/18),
[§§2–3, equations 1–9](https://arxiv.org/pdf/1111.1764).
Use dimensionless inviscid Euler gas with γ = 5/3, p = 2.5 initially,
zero magnetic field and no forces. Both axes of the unit square wrap.
Sample primitive variables at square cell centres on 128², 256² and 512².
With d = 0.25 − |y − 0.5| and a = exp(−|d|/0.025)/2, take
f = a outside (d < 0), 1 − a inside. Set ρ = 1 + f,
u = 0.5 − f, v = 0.01 sin(4πx). No noise. Use binary64,
the existing mhd-core ideal gas and HLLD face solver on a fixed grid,
primitive monotonized central reconstruction, one signed shared flux per
face and synchronized Heun stepping. Cap dt at 0.4 h / max(|u|+c,|v|+c)
over all cells at step start. Stop at each output.

Measure every 0.02 from 0 to 1.50 inclusive. For w = exp(−4π|d|),
M = 2 |Σ w v exp(i4πx)| / Σ w. Also report max(ρv²/2).
Compare directly to the [authors' revision 0 series](https://www.colinmcnally.ca/khcomp/khmode_rev0.txt),
SHA-256 ce9f36369d5f0178b976e12abb0eb99c95fcd37b01f41bbd77379d13d0fcb340.
Match every timestamp within 1e-10. Report the unweighted least-squares
slope of ln M versus t on [0.50, 1.00] inclusive for all four series.
This measures growth over a finite interval after the start-up transient.
The reference is compressible and time dependent. Quote the reference
GCI uncertainty separately. Do not subtract it from errors.

All these project limits must pass together.

* All 76 samples at each resolution must have finite positive M, density
  and thermal pressure. Reject invalid states. |M(0) − 0.01| ≤ 1e-12.
* At every sample require absolute changes in mass and total energy
  divided by their respective initial values and absolute changes in
  each momentum component divided by initial mass ≤ 1e-10 in code units.
* Growth slopes must be positive and within 15%, 8%, 4% of the reference
  respectively. Require decreasing relative curve error
  sqrt(Σ(M−Mref)² / Σ Mref²) over all 76 samples on each refinement,
  reaching ≤ 5% on the finest grid. This allows truncation error far
  larger than the reference uncertainty while requiring improvement.
  Report endpoint and adjacent error orders without extra gates.

Keep every failure. As a sensitivity check repeat 128² with u increased
by 0.5. Compare the translation-independent M and slope without a gate.
No inference about late secondary modes or magnetic evolution.

## Part B

Select density ratio, opposite speeds and duration visually using
short coarse runs. Fix physical smoothing length across the production
pair. Use one transverse sine and no noise. Curved boundaries supply
additional wavelengths and normal velocity jumps. Report the same
conserved quantities, extrema and a matched density comparison.
This is a visualization experiment without a growth target. Use a 16:9
factor-two ladder starting at the output pixel grid, with a half-size
control if needed. Estimate the largest safe single-job rung from
measured throughput, allowing for I/O and timestep variation. Keep
each job under 12 hours and cumulative reservations below 48 node-hours.
