# One alternative, registered before measuring it

1 January 2027, Berlin. [Plan](PLAN.md) c1105028f, [matched
history](matched.txt) 8173 and [probe](probe.txt) 8174.
All nine snapshot pairs passed the digest check. The first printed
difference at step 3 is small (peak ×1.0024). The first common
peak factor above two is 2.059 at step 140, a = 0.131633.
The first common volume RMS doubling is at step 316 and pressure
doubling at step 433. Unmatched rows bound the time resolution.

| a | Original wide | Original near | 8168 wide | 8168 near |
|---:|---:|---:|---:|---:|
| 1/21 | 1.219 | 1.304 | 1.222 | 1.310 |
| 1/11 | 1.685 | 2.042 | 1.707 | 2.098 |
| 1/8 | 2.346 | 3.667 | 2.438 | 4.244 |
| 1/6 | 3.921 | 17.44 | 4.869 | 53.51 |
| 1/4 | 32.20 | 57.22 | 263.9 | 3,669 |
| 0.4 | 97.02 | 453.5 | 1,651,030 | 10,771,356 |

These are independently maximized fields in seed units. At 1/8
the near peaks share cell 15822 and at 1/6 they share 15821.
Static sensitivity dominates early. At 1/6, even with the near
readout fixed, changing the history triples the peak. Pressure is
still tiny (maximum 1.86e-6 at a different cell, 6691). Fallbacks
first appear at printed step 307. By 0.4 the peak and maximum
pressure ratio share cell 12183, and even a wide readout leaves
enormous fields. No omitted fits in these snapshot measurements.

## Mechanism and risk

Rigid translation with the gas reduces the historical update for
periodic A to A + u dt ∇Aₓ. An exactly skew derivative would add
the positive squared increment to the squared norm each step.
On the jittered lattice the measured first increment is 0.396 of A
for near and 0.156 for wide. Twice its normalized inner product with A
is only 0.000483 and 0.000265. At step 96 the longitudinal potential
has grown ×1116 and ×3.58, respectively. B RMS grows from 0.0155
to 35.97 and 0.0172 to 0.0883 even though exact B is zero. Transverse
B changes by at most 3.1e-15 RMS at that step. Rest is invariant.
No feedback or physical stretching is needed. With a real 1/8 state
the boost changes B by 0.0321 vs 0.0267 seeds RMS over 32 steps,
a much smaller effect. Its mean field adds a uniform potential shift.
The synthetic mode demonstrates sufficiency, without identifying every
contribution in the nonuniform box.

Use the plain covector pullback in carried.rs for periodic A,
A' = (DX)ᵀ A(X), retaining the original mean term and damping.
It differs from 8168 by the gradient of ξ·A(X) in the continuum.
On a rigid boost DX = I, so there is no explicit gauge derivative.
Velocity-gradient errors now multiply A, a serious risk for coherent
potentials and dense gas. Keep the 8168 near fit throughout for the
observed thin-gas derivative gain and a single update difference.
No further parameters, filters, gauge resets or variants. Independent
opt-in --material-curl, tag carryA08, clean serial base
25c466285035d64c9b2282d6bdf58d132b077ba0. No production changes.
Keep the original guard, seed, catalogue, clock, heat, force, limiter,
fallback, expansion, units, bins, weighting and reference.

## Admission and stop conditions

* Repeat the probe on both fits using the original input. Require
  finite results, no failed or linear fits in the boost, same static
  reconstruction, and B change below 1e-10 RMS in all material
  translations (seed units in the archive). Keep the original paired
  release controls including restart, smooth curl and affine tests.
  Stop before the box if any fail.
* Only then run one fresh GROUP 4, shared-clock 32³ to a = 1, seed
  1e-14 h gauss. Apply [the original coarse rules](../CANDIDATE.md)
  via decide.py unchanged except the opt-in tag. Require all five
  single-grid checks, both thin factors improved against both references,
  third frozen factor ≤1.25, finite outputs and no lost eligible bins.
  Record divergence, peak, pressure, fallbacks and all available
  comparisons. Preserve any stop or failed gate. No retry, tuning,
  larger grids or extrapolated fine verdicts.
* Newton pilot, [account redacted], one node per job. At registration 32,663
  allocated core seconds including 8.965 prior hours. Estimates from
  launch in Berlin. Allow 4–6 min for clean release build (12 CPUs,
  32 GiB, cap 12 min), under a minute each for format and lint
  (8 CPUs, 16 GiB, cap 5 min), affine (4 CPUs, 4 GiB, cap 2 min)
  and boost (12 CPUs, 16 GiB, cap 4 min), 5–7 min for paired controls
  (32 CPUs, 32 GiB, cap 15 min). Run independent controls concurrently.
  Estimate 11–20 min for the box (48 CPUs, 48 GiB, cap 35 min),
  under a minute per reduction (4 CPUs, 8 GiB, cap 5 min) or small
  audit (1 CPU, 2 GiB, cap 2 min). Check availability before submission.
