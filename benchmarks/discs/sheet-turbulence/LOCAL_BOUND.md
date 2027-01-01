# Local density ratio in the shearing transport bound

Registered 31 December 2026 UTC for the open M6a hydrodynamic turbulence
study. This amends only the explicit-step safety bound in
`crates/mhd-vector-pot/src/shearing/transport.rs`; it changes no flux,
physical coefficient, EOS, cooling law, gravity kernel or acceptance limit.

The [long study](LONG.md) stopped `fine-512` at Ωt = 137.82 with
`step exceeds shearing transport bound`. The old viscous bound used the
global density maximum and minimum,

    viscous = 2 ν max(Σ) / min(Σ),

so a tiny cell anywhere in the box shrank the allowed time step for every
unrelated cell. The viscous transfer through a face depends only on the two
cells that share it. The revised bound takes the maximum adjacent ratio,

    R = max_i [ max(Σ_i, Σ_j over the faces of i) / Σ_i ],
    viscous = 2 ν R.

It equals the old bound for a uniform sheet and whenever the extreme
densities are neighbours. The six frozen [sheet-transport controls](../sheet-transport/PROTOCOL.md)
have uniform or two-column densities and retain their states; one diagnostic
assertion that required exact equality to the global formula is relaxed to
`new ≤ old + thermal`, since the local ratio is slightly smaller when the
extreme cells are not exactly one face pair. The old formula remains an
upper bound because `R ≤ max(Σ)/min(Σ)`. The other terms, including thermal conductance
against the global minimum density, are unchanged. With `split-heat` the
conductivity is zero in the gas stage, so the long-run bound is the
viscous and resistive part above.

Require on REANA: formatting, strict Clippy of the package, the new
`local_density_bound_ignores_distant_extremes` test, the original transport
and shearing-sheet controls, and the focused sheet integration tests. No
physical turbulence result is claimed until a fresh fine-grid run passes
its registered limits. Existing 256² `Q` failures and the failed `fine-512`
history remain on record unchanged.

## Validation on 31 December 2026

The full source `1e20efcaa` passed formatting and strict package Clippy and
built the library and four focused integration test executables on REANA.
The library filter (`shearing::`) initially exposed one exact-formula
diagnostic assertion in `stage_limits_preserve_contact_trajectory`; the
assertion was relaxed to the upper-bound relation in `4fe67f6be` without
changing any state or tolerance. At that commit the library suite passed
42/42 tests (413 filtered), including the new local-bound test. The four
integration suites passed 4/4 (`sheet_transport`), 5/5
(`sheet_turbulence`), 4/4 (`sheet_split_heat`) and 6/6
(`sheet_magnetic`). Receipts and binary hashes are in
[rows/local-bound.json](rows/local-bound.json).

No fine-grid turbulence rerun has been launched in this validation; the
`fine-512` and `fine-1024` Q limits remain unmet and no limit changed.
