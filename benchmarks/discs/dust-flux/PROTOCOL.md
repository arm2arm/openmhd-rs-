# Dust density crossings and correlated vertical flux

The [archived disc comparison](../riols-comparison/README.md) cannot
recover the dust velocities. Preserve the legacy ten-column pictures
and histories. Add an opt-in observer after the processes have joined
the cells, without coupling it back into the update. This registration
covers sampling, conservation and restart. It has no turbulent interval.

## Measurement

For the unmagnetized [disc model](../gravitoturbulence/PROTOCOL.md) use
binary64, closed vertical walls at z = ±3, shear q = 3/2 and Ω = 1.
The initial isothermal speed and nominal surface density are one.
Gas has γ = 5/3. Dust is pressureless with Epstein drag, recoil and
joint gravity. Retain the code's isothermal speed in the stopping time.

In the [disc example](../../../crates/galaxy-sim/examples/disc.rs)
append `--dust-flux` after STOKES RATIO. Each new history row i at
Ωt = i/10 gets a file named dust-IIIIIIII.tsv with a zero-padded
eight-digit index. Use 61 equal bins so the middle bin is centred on
zero. As in the [older RMS analysis](../dust-layers/PROTOCOL.md),
approximate the vertical extent by the cube root of the cell volume
around the gas centroid. Clip each interval to the walls and distribute
the whole cell by its overlap fractions with these bins. This avoids
losing mass near the walls. It does not evaluate the exact polyhedron
intersections or improve the physical resolution.

Write the step index, time, bin, height and five extensive quantities
per bin. For each of volume V, gas mass M and dust mass D sum over
the fractional cells. Also sum V w and D w with w the dust velocity
in the z direction, not the gas velocity. A cell of zero dust mass
does not define w for this volume-weighted measurement. Reject it.
Report empty bins without filling gaps. No division in this observer
changes a cell. Any existing conflicting record must survive untouched.

## Reduction

Use [Riols et al. (2020), §3.3.1, Eq. 23](https://arxiv.org/pdf/2003.01167#page=6)
on each density profile D/V. Take the first crossing of exp(−1/2)
times its central value on each side by linear interpolation. Average
both positive distances to obtain Hd. Fit log(M/V) to a constant
plus b z² by ordinary least squares over the 21 centres with |z| ≤ 1.
For b < 0 set Hg = 1/√(−2b). The fit window, binning and interpolation
are our choices. Keep mean instantaneous Hd/Hg, the ratio of mean
heights and the ratio from time-mean profiles distinct.

For [Eq. 25](https://arxiv.org/pdf/2003.01167#page=7) use the signed
density–velocity covariance C and denominator K at each interior bin.
Let r = D/M and Δz = 6/61.

    C = Σ(D w)/V − (D/V) Σ(V w)/V
    K = (M/V) (r[j+1] − r[j−1])/(2 Δz)
    Dz = −C/K

The bin volume is the represented volume. Report its ratio to the
nominal volume. Use no one-sided derivative at the caps and no
extrapolation through empty bins. If a necessary value is missing
or a denominator vanishes, report null. Retain both signs and raw
moments. A nearly uniform dust fraction makes Dz ill-conditioned.
Use trapezoids over the requested inclusive window with no filling
of missing samples. For one frame use that sample. Report the mean
of −C/K separately from −mean(C)/mean(K), including invalid counts.

## Controls before physical use

Build the locked Linux release example and its test harness from one
source after formatting and strict Clippy. Use LTO off and 16 codegen
units. Run each exact test in [the Rust observer](../../../crates/galaxy-sim/examples/disc/dust_flux.rs)
independently on REANA with one CPU, one Rayon thread, 2 GiB and
`--exact --nocapture`. Verify wall and internal overlaps, velocity
moments, invalid inputs, opt-in parsing and replay of existing files.
Run the five [analytic Python controls](test_flux.py) independently
on REANA with one CPU and 1 GiB. Keep BLAS and OpenMP single-threaded.

After all ten checks pass, run two input stopping parameters 0.006
and 0.016 with β = 20 and dust/gas = 0.0035. These are engineering
inputs, not a match to the measured midplane Stokes numbers of
Riols et al. Use four nominal cells per initial scale height in
a 4 × 4 × 6 box with the standard initial perturbations and both
fluids present from the start. Run each of three paths for both
stopping times as six concurrent independent REANA jobs. Use one
CPU and thread, 4 GiB, a 900 s process limit and a fresh folder
per path. Use the same binary and retain the output and digests.

* Plain uses the original command `./solver 4 4 20 0.4 1 run STOKES 0.0035`.
* Observed adds `--dust-flux`.
* Resumed adds the same option and first runs to 0.2, then to 0.4
  from its own saved state in the same folder.

Require five ordered history rows per path. Exclude only the wall
clock from exact history comparison. Require identical final native
checkpoint and first picture hashes across paths, no new records on
the plain path and identical sets of five TSVs on the other two.
For each frame require relative volume error below 10⁻¹⁰ against
96, and relative gas and dust mass changes below 10⁻⁹. Compare
per-area gas mass and dust mass with the rounded history to 10⁻⁹
absolute. Require that both signed means can be recomputed from
the archived moments, without any accuracy threshold on heights
or fluxes here. Report missing values and all failures. The 0.4
interval spans 2% of one cooling time. No turbulence, long-time
diffusivity, box-size convergence or matched-paper verdict follows.
