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

## Measurements on 20 December 2026

**The evolved magnetic field failed the registered test.** On the
original clock (driver `dac89646`), all four remaining 32³ pairs also
changed the schedule (6409). There is no three-level comparison on
that clock. The archive retains all 56 original attempts, including
the 24 rejections. Neither a rejected run nor an unlaunched dependent
contributes a norm.

On the new common clock (driver `c1011b84`, reader `e3c069f3`),
all 72 Slurm runs reproduced their paired trace hash and independent
measurements. Arrays 6419, 6420 and 6469 used four CPU threads per
run. The original arrays used four threads per run at 8³ and 16³,
six at 32³. Reduction 6495 checked case identities, files and checksums,
scheduled advances, worker repeats and control errors. Test 6497
reproduced the 624 rows from the archived measurements.

Across twelve combinations and four nonzero times, the 16³ → 32³
**maximum and RMS both increased in all 48 comparisons per operator**.
Every maximum at each resolution exceeded 1e−10. The table gives
the range of orders for the maximum at fixed physical times. Positive
order means that refinement reduced the error.

| Divergence on the actual field | 8³ → 16³ | 16³ → 32³ |
| --- | ---: | ---: |
| Area-weighted cell least squares | −0.811 to +0.984 | −2.242 to −0.315 |
| Arithmetic face sum | −0.806 to +0.643 | −2.254 to −0.650 |
| Limited face sum | +0.083 to +1.083 | −3.287 to −1.225 |

For fixed generators and mixed steps **without gravity**, the final
cell least-squares maximum rose from 3.90726e−7 to 6.71499e−7 in
field per box length. PM gravity and mesh deformation are therefore
unnecessary for this failure. At fixed particle resolution, PM resolution
and clock, the test cannot establish asymptotic spatial order. The
commuting product-grid control stayed below 4.51e−18. It evaluates
a separate field reconstructed from the potential. It cannot certify
the solver field. Keep the original thresholds. Next isolate temporal
error on fixed generators with gravity off and a common sequence of
smaller intervals before changing reconstruction.

### Replay

The [reduced measurements](../../../../../../../../../../../tests/reference/m4_adaptation/c1011b8455/measurements.json.gz)
store paired job IDs, trace fingerprints, clock records, controls and norms,
including the original stop reasons. The [table](../../../../../../../../../../../tests/reference/m4_adaptation/c1011b8455/norms.csv)
has one row per successful pair, operator and nonzero time. The
reduction uses `all_maxima_pass` for the joint decision. The individual
maximum is in `max`. Full cell traces remain on the cluster.

From this directory use Python 3.12 with the standard library.

```sh
python3 -B test_resolution.py -v
python3 -B resolution.py --report ../../../../../../../../../../../tests/reference/m4_adaptation/c1011b8455/measurements.json.gz > /dev/null
```

With the two original run directories available, add
`--collect ORIGINAL SUB4` to [the reducer](resolution.py) and give
`--report` a new path. This additionally checks the full trace hashes
and paired runs before generating the CSV.
