# Gas inertia and the first front after the fold

**Reject the change as a remedy for the early shock.** With 64 gas
layers and 64 dark sheets, the new solver puts the front 47.54% too
far out at a = 1.20. Both clocks miss the original 30% limit. Both
also produce 11.67% too much total heat against the 10% limit.
The C2 gas shock stays open.

The [experiment](PROTOCOL.md) tests whether the error is due to
putting half a gas layer's mass on each boundary. The
[affine option](../../../../../../crates/cosmology/examples/plane_work/inertia.rs)
integrates the kinetic energy of a velocity that varies linearly
over each gas mass interval. It uses the corresponding periodic
mass matrix for the gas impulses. The dark sheets, gravitational
forces, curvature pressure and velocity interpolation are unchanged.
This isolates the effect of changing gas inertia at fixed force
quadrature. The [3D half-mass series](../../HALF.md) and its density,
heat and dark fold failures are separate.

## Where the improvement goes

At a = 1.20 the new method brings the radius at the **reference
mass** much closer. But it slows both layers beside the measured
half-speed crossing. Relative to the reference, the mass inside
the front increases from +0.00733 to +0.00919 of one side. The
mass shift and interpolation then offset almost all of the gain.

The entries below are additive percentage points of the signed
radius error on the positive side. Each row uses the same
[4096-layer reference](../../rows/reference-4096.json). Rate 2
halves both time-step limits.

| Inertia | Rate | At reference mass | Shift to measured mass | Centre interpolation | Net |
| --- | ---: | ---: | ---: | ---: | ---: |
| Half to each boundary | 1 | +26.391 | +15.547 | +5.881 | +47.819 |
| Linear element | 1 | +20.947 | +16.969 | +9.628 | +47.544 |
| Half to each boundary | 2 | +26.393 | +15.546 | +5.879 | +47.817 |
| Linear element | 2 | +20.949 | +16.967 | +9.626 | +47.542 |

At rate 1 the inward speeds of layers 11 and 12 counted from zero
fall from 0.08799 and 0.18338 to 0.08206 and 0.18060. The heat per
mass in layer 11 rises from 0.004232 to 0.009120. Velocity variation
inside the reference mass relative to peak speed changes from 0.180
to 0.195, 0.222 to 0.173 and 0.601 to 0.656 at the three scored epochs.

On the original path at a = 1.20, changing just the kinetic integral
would remove energy equal to 3.55% of the heat. On the new path the
same diagnostic is 2.99%. Neither amount is deposited as heat. The
two live calculations follow different paths and generate different
pressure work.

## Heating before the fold

The scale factor begins at 0.10. Gas and dark matter collapse in a
periodic unit box with the cold fold at 1.00. The gas fraction is
0.16, γ = 5/3 and the initial sound speed at mean density is 0.001.
Entries are percent excess over the independent pure-compression
heat. At 0.95 alone the denominator is the reference heat at 1.10,
as in the [frozen protocol](../../PROTOCOL.md).

| Layers and rate | 0.50 | 0.80 | 0.90 | 0.95 |
| --- | ---: | ---: | ---: | ---: |
| Original 32 / 1 | +0.325 | +8.943 | +35.690 | +0.1972 |
| Affine 32 / 1 | +0.422 | +10.189 | +40.666 | +0.2217 |
| Original 64 / 1 | −0.004 | +0.096 | +0.534 | +0.00391 |
| Affine 64 / 1 | +0.017 | +0.250 | +0.929 | +0.00587 |
| Original 64 / 2 | −0.004 | +0.096 | +0.534 | +0.00391 |
| Affine 64 / 2 | +0.017 | +0.250 | +0.929 | +0.00587 |

The 64-layer pre-fold limits still hold. The larger excess at all
four epochs is a regression. The coarse 32-layer numbers have no
absolute pass threshold and should not be read as small errors.

## After the fold

These are the measured errors of the affine case with 64 layers.
Each pair gives rate 1 and rate 2. All four 16-bin profile errors
fall on refinement from 32 to 64 at each of the three epochs.

| Measure | 1.20 | 1.35 | 1.50 | Limit |
| --- | ---: | ---: | ---: | ---: |
| Total heat % | **+11.669 / +11.668** | +8.028 / +8.027 | +6.748 / +6.748 | ±10 |
| Front distance % | **47.544 / 47.542** | 29.608 / 29.606 | 26.700 / 26.698 | 30 |
| Front mass | 0.00919 / 0.00919 | 0.00570 / 0.00570 | 0.00513 / 0.00513 | 0.031 |
| Density % | 6.214 / 6.215 | 4.359 / 4.358 | 4.299 / 4.299 | 15 |
| Speed % | 1.017 / 1.016 | 0.908 / 0.908 | 1.642 / 1.642 | 2 |
| Heat profile % | 11.676 / 11.675 | 8.029 / 8.028 | 6.748 / 6.748 | 20 |
| Entropy dex | 0.147 / 0.147 | 0.145 / 0.145 | 0.128 / 0.128 | 0.40 |
| Dark fold distance % | 0.255 / 0.254 | 0.132 / 0.132 | 0.182 / 0.182 | 10 |

The final jump proxy is 0.993887 and 0.993900 against 0.85–1.10.
Changing clocks moves the front by at most 1.30e-6 in mass and
the total heat by 8.61e-6 relative. These pass their own criteria.
They leave both failures at a = 1.20.

## Evidence and scope

The [eight Rust methods and four historical commands](rows/methods.json)
and [two reader controls](rows/readers.json) all passed on REANA.
All four previous pressure modes reproduced their complete 64/1
outputs byte for byte. The [three cases](rows/profiles.json) finished
in 2,175, 4,412 and 8,820 steps, with no retries and at most 17 trials
per step. The largest momentum change was below 1.40e-16. The impulse,
mechanical energy and gravitational work residuals were below 4.29e-16,
1.22e-16 and 1.02e-16 respectively. The largest final energy imbalance
was below 2.36e-7 of kinetic energy. Pressure stayed positive and
fractional entropy loss stayed below 1.08e-14.

The [analysis log](rows/analysis.txt), [full scores](rows/scores.json)
and [replay guide](REPLAY.md) cover the 19 REANA workflows. The
experiment stopped at the registered matrix. No larger or 3D runs,
parameter changes or changes to the previous limits followed.
This one-dimensional test has synchronized steps and no magnetic
field. It leaves the production gas solver unchanged.
