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
