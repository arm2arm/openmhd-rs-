# When do returned metals change cooling?

**The next source step.** In this manufactured expanding box the
first step started with pristine gas. It gave exactly the same transfer
budget with passive metals and with composition-dependent cooling.
By the next step the gas contained new metals. Gross cooling rose
from 22.7685040233 to 22.7685072276 in box energy units. The small
increase checks that the solver uses the new abundance on the next
step. The prescribed dependence cannot predict real metal-line cooling.

[Regression tests](../../../../../../crates/galaxy-sim/tests/cosmic_stars/enrichment.rs) ·
[Initial failure](initial.json) · [Corrected run](current.json)

## Failure and fix

An opening abundance can be valid even when newly returned metals
will exceed the table. At `00c157ab5` a table containing only Z = 0
accepted a step that made metals. A subsequent lookup would then
fail. The test required rejection of the first step and failed on
REANA because the solver committed it.

At `21efdd01d` each owner checks the final composition after stellar
and sink transfers. All owners must agree before the update commits.
The zero-only table now rejects the trial with the original serial
checkpoint intact. On three simulated ranks a table with an upper
bound of 10⁻¹⁴ also rejected the update, preserving time, steps, gas,
dark matter, forces, stars and integrated source time. This guard
uses the actual abundance bounds, with no clipping. The primordial
control deliberately keeps metals passive.

## Measurement

Reuse the [dense lattice](../../../../../../crates/galaxy-sim/tests/cosmic_stars.rs)
with the initial metal tracer reset to zero. This artificial periodic
Einstein–de Sitter box has 4³ gas cells, 4³ dark particles, side
1 comoving Mpc/h, h = 0.678, γ = 5/3 and binary64 arithmetic.
It starts at a = 0.01 with 60% cold mass. Advance to 0.0100001 and
0.0100002 with a shared clock and no external UV, black hole or winds.

Keep H/He internal energy, charge and UV heating. Multiply only
gross atomic emission by 1 + 100 Z between metallicity nodes
0 and 0.02. Retain the signed CMB term once. Use densities
10⁻²⁶ to 10⁻¹⁸ kg/m³ in decades, temperatures 10⁻² to 10⁹ K
in quarter decades and redshifts 98 and 99. The first step
produces metals with the gas still using its opening composition.
Cumulative new metals after the second step were 1.44535 × 10⁻⁸
in units of 10¹⁰ solar masses/h. The energy unit is that mass unit
times (km/s)².

The mass and integrated scaled thermal transfer checks use 10⁻¹²
relative tolerance and the metal budget uses 10⁻¹¹. Writing after
one step on two simulated ranks and resuming on three reproduced
the uninterrupted two-rank budget exactly. These partition tests
exercise local peers. They provide no multi-node performance result.

## Reproduce

On REANA at the indicated revisions use the locked offline root
workspace with four CPUs, 16 GiB, two test threads, two Rayon
threads and one OpenMP and BLAS thread. The two JSON receipts
include the actual commands and log digests. The targeted run is

```sh
cargo test --locked --offline -p galaxy-sim --test cosmic_stars -- enrichment:: --nocapture
```

The corrected job passed all 29 stellar, cooling and UV tests,
one driver test, workspace formatting, all-target all-feature Clippy
and the serial release build. The [earlier one-zone study](../README.md)
checks timestep refinement separately. Neither study determines the
temperature or density range of a physical enriched cooling table.

The separate [MPI workspace](mpi.json) passed formatting, Clippy,
four tests, release compilation and dynamic linkage at `21efdd01d`.
The physical limits of the table model remain unchanged.

At the same revision the [full root workspace](full.json) passed
2,109 tests, with 114 ignored and zero failures. This job used
`cargo test --workspace --locked --offline --no-fail-fast` on four
CPUs and 16 GiB. It set four test threads and one Rayon thread.
Optimization level 1 kept overflow checks and debug assertions enabled.
The receipt records the remaining settings and log digest.
