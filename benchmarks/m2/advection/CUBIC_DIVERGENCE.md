# Cubic divergence over an F01 crossing

The laboratory-fixed and rigid-comoving cubic F01 ladders have two independent divergence estimates close to floating-point roundoff. Both use the centered difference in exact arithmetic. The face-adjacency linear fit receives the six equal-area neighbours. The arithmetic-face estimator uses the mean of the two values on each shared face. For axis $j$, both reduce to

$$
D_j b = \frac{b(\mathbf x+h\mathbf e_j)-b(\mathbf x-h\mathbf e_j)}{2h}.
$$

## Fourier cancellation

The shared-face curl fits each potential component with the same periodic linear operator. Let $K_j(\mathbf k)$ denote the symbol for differencing its integrated face samples in direction $j$. On a uniform cube, $K_j$ is odd in $k_j$ and even in the other coordinates. Coordinate exchange swaps the corresponding $K_j$. The symbol vanishes in a direction with $k_j=0$.

Each nonconstant F01 wave has two equal-magnitude nonzero wave numbers and a third zero wave number. The two nonzero components of $\mathbf K$ therefore have equal magnitudes and the signs dictated by reflection. The centered symbol $D_j=i\sin(k_jh)/h$ has the same direction. The two symbols are parallel, so the measured curl satisfies $\mathbf D\cdot(\mathbf K\times\widehat{\mathbf A})=0$ on these modes. The constant harmonic magnetic field is also annihilated by $\mathbf D$. The nonlinear limited-face divergence is a separate operator.

The argument covers a fixed or rigidly translated cubic cell geometry and the stated Fourier support. Rigid comoving transport keeps the reduced potential in that support. A fixed mesh with nonlinear transport requires checking the evolved field. A deforming mesh changes the derivative operators even when its generators start in a cubic array.

## Archived full crossings

Four independent REANA audits used the twelve original endpoints and verified all raw input hashes. They recomputed both periodic divergences cell by cell and fit the evolved centroid potential to the six registered wave pairs and component constants. The largest cellwise difference from either native diagnostic was $7.11\times 10^{-14}$. [Audit summaries](../../../tests/reference/m2c_one_box_transport/cubic-endpoint-audits/archived-crossings.json) · [Exact endpoints, scripts and workflow records](../../../tests/reference/m2c_one_box_transport/cubic-endpoint-audits/archived-crossings.tar.gz)

| Original cubic family | Largest component RMS as a share of the static budget | Largest relative off-mode potential L2 | Limited-face RMS at 8³ → 16³ → 32³ |
| --- | ---: | ---: | --- |
| Fixed, zero background | 0.262% | $1.48\times10^{-15}$ | 2.901 → 1.122 → 0.266 |
| Fixed, imposed background | 0.258% | $1.48\times10^{-15}$ | 2.901 → 1.122 → 0.266 |
| Rigid, zero background | 0.527% | $1.42\times10^{-15}$ | 7.343 → 1.753 → 0.326 |
| Rigid, imposed background | 0.513% | $1.42\times10^{-15}$ | 7.343 → 1.753 → 0.326 |

The comparison scale is the previously registered static bound $128\epsilon_{64}[(2\pi+\|\mathbf B_0\|_2)/h+1/h^2]$. Adding $2^{-30}\sin(2\pi x)$ to a copy of $B_x$ produced at least 116 times that bound in both independent estimators. The unequal-wave control uses the analytic cell-average curl of $\sin(2\pi x)\sin(4\pi y)\,\mathbf e_z$. Its centered divergence is proportional to $2\sin(2\pi h)-\sin(4\pi h)$, and remained resolved at all three levels. The archived F01 verdicts record the strict decreases for each of the three operators. [Prior static rule](../../../docs/galaxy/M2C_CUBIC_ROUNDOFF_V2.md) · [Original F01 ladder decisions](../../../tests/reference/m2c_one_box_transport/bc35d81047/ladders)

## Frozen rates for the new stencil

Separate REANA workflows used the exact cubic native initialization at 8³ and 16³ and sampled the compact and blended point rates at eight phases along the analytic translation. With weighted projections onto the component wave pairs, the maximum blended rate outside that span and the constant was $5.03\times10^{-15}$ at 8³ and $1.21\times10^{-14}$ at 16³, in potential units per simulation time. These are instantaneous rates on the prescribed analytic states. Full crossings determine the spectrum of the evolved potential and the registered ladder decisions. [Frozen phase measurements](../../../tests/reference/m2c_one_box_transport/cubic-endpoint-audits/frozen-cubic-rates.json) · [Rate arrays and workflow receipts](../../../tests/reference/m2c_one_box_transport/cubic-endpoint-audits/frozen-cubic-rates.tar.gz)

## Low-dissipation first-refinement audits

Four REANA reviews matched the eight low-dissipation Cartesian endpoints to the original workflow IDs and reproduced the two independent centered divergence measurements. The largest centered RMS used 0.527% of the established static budget. The largest weighted relative potential residual outside the registered modes was $1.42\times10^{-15}$. The injected compressive mode exceeded the budget by at least 388 times, and the analytic unequal-wave control decreased on both centered operators from 8³ to 16³. The limited-face divergence also decreased in each family. [Independent audits](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/cubic-first-refinements.json) · [Original inputs and audit receipts](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/cubic-first-refinements.tar.gz)

## Prospective 32³ roundoff diagnostic

Use the separate identifier `openmhd-f01-cartesian-roundoff-v1` for the four fixed or rigid Cartesian families with the prescribed equal-wave potential, zero or imposed background, and `low-dissipation-point-v1` transport. The 8³ and 16³ endpoints are the ones above. Execute the corresponding four already prepared 32³ input sets as individually named diagnostic workflows. Each uses two CPU threads, 8 GiB and a two-hour bound. Use the same native binary and the same periodic Fourier reference.

The three-level reader records the original strict result and the following diagnostic checks.

- Verify all original endpoint checks and the original three-level field and harmonic-mean gates.
- Require both native and independently reconstructed centered RMS measurements at every level to satisfy the existing dimensional roundoff budget. Require the weighted residual of the evolved potential outside the registered Fourier support to be at most $128\epsilon_{64}$ of the reference potential L2 norm.
- Require strict decrease of the limited-face divergence at both refinements.
- Require both reconstructed centered estimators to detect the known compressive perturbation and the analytic unequal-wave curl at every level. Require the unequal-wave RMS to decrease strictly on both refinements.

The diagnostic reports only the four equal-wave Cartesian families. The original F01 matrix records its own strict gate decisions. [Reader](review_cubic_roundoff.py) · [First-refinement decisions](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/first-refinements.json)

## Measured 32³ diagnoses

The four separately named diagnostic workflows reached time 1, and all four independent reviews passed. The new 32³ normalized magnetic-field L1 error was 0.0447% for both fixed cases and 0.0235% for both rigid cases. The fixed ladders had order 3.81. The rigid crossings reproduced the initial discrete potential and magnetic field exactly. The maximum centered RMS was 0.527% of the static budget over the twelve endpoints. The limited-face and analytic unequal-wave diagnostics decreased at both refinements in all four families. Each review retains its original strict divergence verdict and the separate roundoff decision. [Four diagnostic decisions and eight workflow IDs](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/cartesian32-diagnostics.json) · [Original endpoint and review records](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/cartesian32-diagnostics)

These four decisions form the roundoff part of the owner's scoped F01 qualification of 1 December 2026. Their strict verdicts remain failed, and the diagnostic covers only these four families and the two centred estimators. [Qualification record](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/f01-qualification.json)
