# C03 sphere advection ladder: why it fails (8 December 2026)

The frozen C03 sphere ladder failed in Phase 1. Its lower bound on
$\tfrac12\log_2(E_8/E_{32})$ was 0.642 on the fixed mesh and 0.679 in the
rigid rest frame, against the frozen 1.8. The `tube_z` ladder passed. The
owner asked why, using only existing data. This note uses the Phase 1
endpoints, the frozen F02 targets and the M2c F02 records. It submitted no
Newton job and changes no freeze, limit, ladder or verdict. **The sphere
ladder remains a C03 failure.**

[Diagnosis script](diagnose_sphere_ladder.py) ·
[Tests](test_diagnose_sphere_ladder.py) ·
[Measured values](../../../tests/reference/m2c_c03_initial/c03-sphere-investigation-20261208/diagnosis.json) ·
[Input hashes and provenance](../../../tests/reference/m2c_c03_initial/c03-sphere-investigation-20261208/provenance.json)

## Method

Every frozen displacement of the field relative to its mesh is a whole
number of cells at $8^3$, $16^3$ and $32^3$: $(1,\tfrac12,-\tfrac14)$ on the
fixed mesh and $(\tfrac12,\tfrac34,-\tfrac38)$ in the rigid rest frame. On
these periodic Cartesian meshes the exact $t=1$ cell averages are therefore
a permutation $S$ of the $t=0$ targets. The exact discrete translation
$S B_0$ of the projected initial field is also available. Each endpoint
error splits exactly:

$$
B_T-\bar B_T=(B_T-S B_0)+S(B_0-\bar B_0),
$$

that is, transport relative to a perfect discrete translation plus the
translated initial projection misfit (review finding N2). The permuted
targets reproduce all twelve reviewed ladder errors. The copied snapshots
hash to the reviewed traces. All errors below are volume-weighted vector
$L_1$ norms over the field scale $A_0=10^{-3}$.

## 1. Where the error comes from (measured)

| Fixed mesh | $E_N$ | Initial misfit | Transport $\lVert B_T-SB_0\rVert$ | Target norm $\lVert\bar B\rVert$ | $E_N/\lVert\bar B\rVert$ | Endpoint / initial magnetic energy |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| $8^3$ | 0.1133 | 0.1332 | 0.1878 | 0.0698 | 1.62 | 0.059 |
| $16^3$ | 0.1049 | 0.0123 | 0.1065 | 0.0760 | 1.38 | 0.215 |
| $32^3$ | 0.0465 | 0.0011 | 0.0468 | 0.0782 | 0.59 | 0.605 |

The rigid rest frame agrees to within 6%: $E_N$ is 0.1123, 0.1043 and 0.0438,
and transport is 0.1873, 0.1060 and 0.0441.

- **Initial projection misfit.** At $8^3$ it exceeds $E_8$, and the
  projected initial field has 2.6 times the target's $L_1$ norm. At $16^3$
  and $32^3$ it is 12% and 2.5% of $E_N$. It falls by a factor of about 11 per
  refinement.
- **Transport.** From $16^3$ on, transport makes up essentially all of
  $E_N$. A Fourier split of its squared $L_2$ error puts 89–93% in the
  per-mode amplitude and 7–11% in phase and polarization, at every
  resolution and in both frames. The transport is dissipative: over one
  crossing the sphere keeps 6%, 22% and 61% of its magnetic energy at $8^3$,
  $16^3$ and $32^3$.
- **Sphere edge.** At $32^3$ the transport error is spread across the
  regions: 21% in the core ($r<R/2$, 136 cells), 29% in the interior, 28% in
  the edge band ($\lvert r-R\rvert\le\sqrt3h/2$, 968 cells) and 21% outside
  the support. Per cell, the core error is 5.4 times the edge-band error. The
  error sits where the field changes fastest, not at the support edge.
- **Limiter clipping** (*interpreted*). The note applies the solver's
  smooth potential-limiter formula with central-difference gradients in
  place of the solver's fitted gradients. On the evolved potentials it
  clips 1.2–1.4% of reconstruction increments at $8^3$, at most
  $3.5\times10^{-4}$ at $16^3$ and at most $10^{-6}$ at $32^3$. On the projected initial potentials it clips
  1.3–4.5%, mostly in the small structure that the projection leaves
  outside the support. Clipping is a minor contributor.

## 2. Is the low order a pre-asymptotic 8³ effect?

**Measured.** Order from $8^3$ to $16^3$ is 0.11; from $16^3$ to $32^3$ it
is 1.17 fixed and 1.25 rigid. At $8^3$ and $16^3$ the endpoint error exceeds
the norm of the target itself (ratios 1.62 and 1.38): a zero field would
score better. The $8^3$ point is saturated, and the initial misfit alone
is larger than $E_8$. Dropping $8^3$ does not rescue the ladder: the
$16\to32$ order of 1.17–1.25 is also below 1.8.

**Measured, per mode.** On wavevectors present at both $16^3$ and $32^3$,
the per-mode transport error $\lvert1-G(k)\rvert$ converges as follows.

| Cycles per box $\lvert k\rvert/2\pi$ | Share of sphere power | $\lvert1-G\rvert$ at $16^3$ | at $32^3$ | Local order | Tube power share |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0–2 | 4% | 0.029 | 0.0041 | 2.80 | 58% |
| 2–4 | 51% | 0.53 | 0.11 | 2.24 | 37% |
| 4–6 | 43% | 0.95 | 0.43 | 1.13 | 5% |
| 6–8 | 2% | 1.00 | 0.79 | 0.34 | 1% |

The values are for the fixed mesh; the rigid frame gives 2.79, 2.34, 1.22
and 0.34.

**Interpreted.** The operator converges at second order or better on modes
it resolves. The sphere puts 45% of its power at 4–8 cycles per box: 2–4
cells per wavelength at $16^3$ and 4–8 at $32^3$. Its field peaks at
$r=R/\sqrt7\approx0.076$, which is 0.6, 1.2 and 2.4 cells from the center at
$8^3$, $16^3$ and $32^3$. The ladder is therefore pre-asymptotic at all
three levels, not only at $8^3$. The tube passes because its rule asks only
for a strict decrease. Its power lies mainly below 4 cycles per box, where
the local orders are 2.7–3.0. Its overall order, 0.86–0.88, is set by the jump
in its field.

## 3. Comparison with F02 in M2c

| Sphere ladder (errors in $10^{-6}$ code units) | $8^3$ | $16^3$ | $32^3$ | Order lower bound |
| --- | ---: | ---: | ---: | ---: |
| C03 coupled projected-initial, fixed | 113.3 | 104.9 | 46.5 | 0.642 |
| C03 coupled projected-initial, rigid rest | 112.3 | 104.3 | 43.8 | 0.679 |
| F02 `low-dissipation-point-v1`, fixed regular | 108.92 | 133.73 | 36.50 | 0.789 |
| F02 quintic characteristic probe, fixed regular | 103.53 | 81.09 | 18.12 | 1.257 |
| F02 compensated seventh-degree probe, fixed regular | 110.02 | 67.66 | 8.33 | 1.862 |
| F02 `characteristic-v1`, all 12 sphere families | — | — | about 1.05 | 3.008–3.183 |

The F02 rows are from
[COMPACT_FIELDS.md](../advection/COMPACT_FIELDS.md#separating-spatial-reconstruction-and-transport).
The $32^3$ value for `characteristic-v1` is from its fixed, original-jitter
pilot.

**Measured, from the records.** The original F02 profile failed every fixed
sphere ladder, with order 0.727–0.789. On fixed meshes only high-order
characteristic transport passed. The scoped F02 qualification covers
`openmhd-f02-periodic-kinematic-characteristic-v1`, which is kinematic
only. The C03 profile uses the coupled `LinearUpwind` potential transport;
the coupled solver has no characteristic option. Every non-characteristic
F02 row above had an $8^3$ error of $(1.04\text{–}1.10)\times10^{-4}$, close
to C03's. With such an $E_8$, passing needs about $E_{32}\le9\times10^{-6}$;
C03 has $(4.4\text{–}4.7)\times10^{-5}$.

**Interpreted.**
- The sphere is not a sharp-edge field. Its potential $(1-q)_+^4$ makes
  $B\propto(1-q)^3$, so $B$ and its first two derivatives vanish at
  $r=R$, and the edge band does not dominate the error.
- The failure is a known limit of non-characteristic face-upwind
  potential transport on this narrow, compact fixture at $8^3$–$32^3$. M2c
  measured it before C03, and C03 inherited it with its coupled profile.
- F02's low-dissipation transport was mostly dispersive: 94–99% of its
  error was phase, measured against $C(A_\mathrm{exact})$. The C03 transport
  is mostly dissipative.
- The time step plays no role. The cap gives a Courant number per axis of
  at most 1/64, and F02 measured under 0.34% change when it halved the step.

## 4. What would change the verdict, and its cost

Nothing within the frozen C03 configuration can change it. The runs are
deterministic, as the Phase 0 identity check showed byte for byte, and the
rule uses only $E_8$ and $E_{32}$. **Every option below is post hoc, needs
the owner's approval and has not been done.**

| Option | What it changes | Cost | Expected effect (*interpreted*) |
| --- | --- | --- | --- |
| Record the failure and narrow the C03 claim | C03 makes no convergence-order claim for smooth compact-field advection; `tube_z`, boosts and stage checks stand | None | Verdict stays failed, with the scope stated |
| Add $64^3$ sphere runs and judge $16$–$32$–$64$ | The ladder definition | 2 runs × 4,096 steps, about 14 h wall each at the 12.6 s/step measured in Phase 2 at $64^3$. About 4.8 node-hours plus a $64^3$ target export. The campaign total would pass the ~12 node-hour cap | Shifting the measured per-band ratios one octave gives $E_{32}/E_{64}\approx3.9\text{–}4.8$ and an order of about 1.55–1.76. Passing needs a ratio of at least 5.1–5.4. **Likely still fails**, though not certainly. A $64^3$ point does not enter the frozen rule |
| Characteristic potential transport in the coupled driver | The configuration | New coupled code, source review, a new Phase 0 identity check and 6 sphere runs (about 0.2 node-hours) | F02 kinematic evidence gives order 3.0–3.2. A single C03 configuration would also require rerunning blast, vortex and boosts (about 10 node-hours) |
| A different or wider fixture | The fixture | New targets and 6 runs (about 0.2 node-hours) | A better-resolved field raises the apparent order. Choosing it after a failure is tuning |
| A smaller time step | Nothing useful | 6 runs | No change: the error is spatial |

The $64^3$ estimate assumes that each band behaves between $32^3$ and $64^3$
as the band at half its wavenumber did between $16^3$ and $32^3$, and weights
$\lvert1-G\rvert$ by the initial power. The lower end rescales by the ratio
of the measured $L_1$ change to this weighted change from $16^3$ to $32^3$.

Phase 2 (jobs 1544–1547) was not touched by this investigation.
