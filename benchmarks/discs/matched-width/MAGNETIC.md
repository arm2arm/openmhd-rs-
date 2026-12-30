# Which magnetic comparisons are eligible?

**None in this record.** Three required [hydrodynamic Q checks](README.md)
at 256² fail, including γ = 5/3, τ = 50. This audit uses the magnetic driver's
source and the external job inventory only. It launches no sheet
evolution, judges no magnetized history and registers no new magnetic
acceptance tolerances.

## Required initial states

[Riols & Latter §§2.4, 3.2 and Figs. 2–3](https://arxiv.org/pdf/1605.01873#page=4)
use Ω = 1, initial Σ = 1 and adiabatic sound speed 1, G = 0.2,
a 40 × 40 sheet with sliding radial and periodic azimuthal boundaries.
The main mesh is 2048² with a 1024² check. For γ = 2 and Ωτ = 20
the seed field goes into already turbulent gas. The actual field
amplitude matters. Equation 12 gives β₀ = 2/By₀², e.g. 3200 at
0.025 despite the rounded 3000 in §3.2.1. Use 0, 0.01, 0.025,
0.05, 0.1 and 0.4 for the illustrated hydro, weak and intermediate
states. The separate strong-field limit in §3.2.3 includes β₀ = 1
and 0.5. Do not silently include it in a β₀ > 1 sample or infer
undocumented point coordinates from Fig. 4. Record mean Q, mean
magnetic, thermal and kinetic energies, all four stresses and α.
At γ = 2, τ = 20 the registered cooling relation yields 1/90,
whereas §3.2.2 prints 0.022. Keep that discrepancy explicit.

[Table 1 and §4.1](https://arxiv.org/pdf/1605.01873#page=10) require
switching on η = 1/Rm **after saturation of the corresponding ideal
magnetic case**, then measuring the new steady state. The target values
below are in the order (Q, Em, Em/U). The common hydro reference in
this table is 3.02. Retain the printed entries independently, including
the ratios. The paper used HLL except for the marked HLLD run.

| Rm | By₀ = 0.05 | By₀ = 0.1 |
|---:|---|---|
| 10 | 3.16, 0.0011, 0.002 | — |
| 100 | 3.2, 0.005, 0.0026 | 3.1, 0.024, 0.012 |
| 250 | — | 7.6, 0.28, 0.026 |
| 500 | 3.4, 0.025, 0.012 | 10.9, 0.84, 0.035 |
| 1000 | 4.9, 0.16, 0.031 | 12.5, 1.35, 0.045 |
| 5000 | 5.7, 0.27, 0.037 | 13.6, 1.78, 0.05 (HLLD) |
| ideal | 5.8, 0.36, 0.042 | 13.7, 1.88, 0.053 |

[Section 4.2](https://arxiv.org/pdf/1605.01873#page=10) starts
both zero-flux branches from the same existing By₀ = 0.1 magnetic
state and uses Rm = 5000. Preserve the fluctuations. Remove the
uniform component in Zs. In Zl also add a box sinusoid with energy
equal to the removed uniform component. Confirm the pre-switch
checkpoint and document its parent resistivity, which the text
does not uniquely specify. The reported Zs decay by 150 and Zl
persistence through at least 1000 are time comparisons. The paper
does not give a numerical cutoff for negligible energy here.

## Driver and evidence audit

At f9f670a61 the driver is hydro only. At the external
[1705bdaec example](https://github.com/arm2arm/openmhd-rs-/blob/1705bdaecbaed51407890f6dbc53761f867c5e24/crates/mhd-vector-pot/examples/sheet-turbulence.rs)
the optional field event calls set_resistivity and add_field once
when the clock exactly equals AT. The snapshot written at AT precedes
the switch. Use copied checkpoints from that same build, exact
quarter-time events and a verified pre/post magnetic energy ledger.
The history's open column collapses the absolute conservation budgets
to their maximum per area. Its divergence column gives one face RMS.
A gate would also need explicit mean-field and independent divergence
checks, Maxwell stress, magnetic energy in storage and event work
separate from cooling. The hydro judge omits these terms.

* A uniform field on hydro supports ideal injection. A zero-amplitude
  increment on a saturated ideal state changes η without doubling
  the mean. Starting with both field and resistivity on hydro skips
  the required ideal parent.
* A negative uniform increment can remove a known mean for Zs. The
  wave option sets the **increment** of the mean to zero. On a
  net-flux state it leaves the old mean in place. A single event
  supplying both the negative mean and oscillatory potential is
  missing for Zl. The underlying add_field accepts both. Request
  a joint event from the driver owner, check the discrete curl's
  actual energy and mean, and preserve the original fluctuations.
  A wave on pure hydro also misses the magnetic parent.

External Slurm pilot 613784 (b8766e6b6, 256², 12 threads per branch)
copied a gas state at 50. Its two ideal branches at 0.05 and 0.1
stopped at 359.823 and 347.991 and the 0.1, Rm = 500 branch at
367.865. The unmagnetized branch reached 600. The 512² attempts
613825/613826 failed the same-build checkpoint check. The replacement
613865 at 1705bdaec was queued at the inventory cut, with a new hydro
start to 75 and separate 0.1 ideal and Rm = 100 branches. No
registered two-stage resistive or zero-net-flux comparison follows.
No running jobs were changed.

Binary SHA-256 for the b8766e6b6 pilot was
`15e5415090c5e2bfc622f5a6cec33e0d8dd5053f4f6b71e9cdcaa5e8727445df`.
External pilot stdout/stderr SHA-256 at inspection, in branch order:

```text
7526173d275031b3076363120c9285845c52335207138ae602a73d984e56975a  0.05-ideal
cf362365f85c44253626045427476132937bd6d72ee7f81bc856dfd75ad099fc  0.1-ideal
aa890557cf5edce5f19767bbe53b48bcee3410356e0585d9f4aedbc6ea53c478  0.1-500
1423e081adf7935db0405b1940e7e077cbb15c5631ad42cc85737664fdebd1c3  none
40bd67bd109f34b3a526df97552ba85cc283488d3e0002ea2ca4361d478f1e22  both failed 512 logs
```
