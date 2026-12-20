# Gas resolution in the crossed magnetic control

20 December 2026 UTC · #9 and #15

Retain the [four physical windows](INDUCTION.md), the 1e−10 magnetic
limit, the initial fields and the entire 8³ result including all
failures. Change only gas side length N to 16 and then 32. Keep
the particles at 8³, the PM grid at 16³, each gravity interval at
1/512 and gas caps at 1/512 and 1/1024 in the mixed cases. The
fast cases use 1/1024 throughout. Hold the same plane velocities
over the two equal steps. Reject a CFL change or extra motion
selection. This is a fixed-time, fixed-clock spatial study. Particle,
gravity grid and timestep errors can remain as N increases.

After the independent analytical and driver tests run all twelve
combinations of fixed, advected and capped Lloyd planes, fast and
mixed gas, and no gravity or live PM. Use two independent runs for
each resolution. Require both runs to reproduce the original 8³
trace bytes. Check the same arm at 16³ before launching 32³. Keep
the material from a failed arm and stop its dependents. Measure
each component of maximum absolute divergence, volume-weighted
mean absolute divergence and volume-weighted RMS separately at
the four fixed times. Compute log₂(error at N / error at 2N)
for each pair of comparable meshes with nonzero errors. Record
sign changes in the convergence rates. Measure the manufactured
flux closure and the exact cell-average controls separately.
No change to the reconstructed field, operator definition or
original acceptance criteria is authorized by this diagnosis.

Use the release cosmology example `adaptive-gravity induction-grid
N MOTION CLOCK FORCE THREADS` and supply the resulting trace to
`induction.py MOTION CLOCK FORCE TRACE --side N --norms`. For 8³,
the historical `induction` command and replay without the extra
options retain their previous formats. Store CPU and memory
allocation, exact revision and checksums with the Slurm results.

## Separate common clock after the first rejection

The original 8³ traces at `dac89646` matched all archived bytes in
array 6361. At 16³ in array 6362, the six mixed cases and both
fixed fast cases changed schedule at the first close in both
repeats. Only the four moving fast cases retained their assigned
work. Preserve those eight pairs of failures and stop their
original 32³ chains. The remaining four pairs proceed separately.

For a second experiment use `induction-grid-sub4` at **every**
resolution, holding the particle and PM grids fixed. Use sixteen
gravity intervals of width 1/2048, including two kicks per interval.
The gas caps are 1/2048 and 1/4096, or 1/4096 everywhere for the
fast controls. Retain the same end time 1/128. Require all sixteen
closing reports, two gas ticks for fast or four for mixed, one plane
selection per moving interval and the original positivity and
conservation checks. Sample the full fields at multiples of 1/512
as before. Pass `--subdivisions 4` to the reader. Compare resolutions
only within one clock. Retain the independent 1e−10 magnetic limit.
