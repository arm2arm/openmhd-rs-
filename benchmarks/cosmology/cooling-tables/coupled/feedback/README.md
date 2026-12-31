# Metal-dependent heating and cooling during star formation

**Eight manufactured one-zone cases passed.** The tests exercise gas
that heats, gas that cools, and clouds that evaporate or gain mass while
forming stars. Each source step uses its opening abundance. The next
step uses the gas left by stellar mass loss and enrichment. No production
cooling law or threshold changed.

[Registered limits](PROTOCOL.md) · [Rust cases](../../../../../crates/galaxy-ism/src/cooling_table/tests/feedback.rs) · [Logs and build](controls.json) · [Reduced values](summary.json) · [Verifier](verify.py) · [Receipt](receipt.json)

## Refinement

At fixed redshift and volume, advance 2 × 10¹² s using one, two, four
or eight equal source intervals. Ordinary gas starts entirely hot.
Dense gas starts with 40% of its mass in cold clouds. The first two
error columns below compare ordinary gas against an analytic solution.
The last two compare the dense runs with four versus eight steps.
All columns are relative differences in percent.

| Redshift | Initial metal mass fraction | Ordinary energy, 1 step | Ordinary energy, 8 steps | Dense formed mass | Dense thermal energy |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 0 | 0.000593 | 0.0000744 | 0.0169 | 0.000171 |
| 1 | 0.015 | 0.00405 | 0.000510 | 0.0347 | 0.0000912 |
| 3 | 0 | 0.00163 | 0.000205 | 0.0169 | 0.000326 |
| 3 | 0.015 | 0.0111 | 0.00141 | 0.0684 | 0.000398 |

In ordinary gas the reference evolves as
u(t) = u_eq + (u₀ − u_eq) exp[−10⁻¹⁵ (2 + z)(1 + m)t], where m = 100 Z
and u_eq = 10⁹ (2 + m/4)/(1 + m) J/kg. Every halving reduced the
error by at least 1.8. No ordinary cell formed stars. The initially
pristine cells warmed and the enriched cells cooled.

All dense runs formed stars, returned metals and evaporated clouds.
Only the enriched dense gas condensed. At z = 3 and eight steps,
the initially pristine gas formed 4.4286 kg of stars before immediate
mass return, compared with 4.4631 kg at Z = 0.015 in the same artificial
10³⁰ m³ volume. This difference is a test of the prescribed source law.
It cannot estimate the effect of real metals on a galaxy.

The largest relative difference between an integrated channel and its
independent endpoint formula was 6.67 × 10⁻¹⁶ or less. The largest
residual of the gas, cold mass, metals and energy budgets was below
1.52 × 10⁻¹⁶ of the opening gas mass or thermal energy. These budgets
include stellar locking, yields and supernova energy. The larger time
discretization errors in the table above remain relevant.

## Reproduction on REANA

The tested revision was `96e69b08e23874418658bcbee4cdceee001e9f4d`.
The first build found a formatting difference. The final build
`om26-uv-9cfae10acd-root.1.14` passed formatting and all-target,
all-feature workspace Clippy with no warnings. It compiled the workspace
test programs. Only the eight selected tests ran for this study.
Use the workspace lockfile, the Rust version in the build receipt,
4 CPUs and 16 GiB on a Linux worker.

```sh
cargo fmt --all -- --check
cargo clippy --locked --offline --workspace --all-targets --all-features
cargo test --workspace --locked --offline --no-run
cargo test --release --locked --offline -p galaxy-ism --lib --no-run --message-format=json
```

For each name in `controls.json` run the resulting `galaxy_ism` test
binary with `--exact NAME --nocapture` in a separate workflow with
4 CPUs, 6 GiB and one test and Rayon thread. The tests print the
table digest and four rows with the number of intervals, formed mass
in kg, terminal energy in J, terminal gas metal mass fraction,
maximum channel error and maximum budget residual.

The independent workflow `om26-c547-aa706a43fe-verify.1` checked
the receipts and reconstructed the ordinary solution directly from
the energies. To replay from this directory on a worker with 1 CPU and
2 GiB, run `python3 -B verify.py`. The output digest must match
`summary` in [receipt.json](receipt.json).

The table uses manufactured radiation and zero electron density.
It tests neither a physical UV spectrum nor a metal ionization network.
The fixed threshold, physical cooling of enriched star-forming gas,
black hole heating and spatial convergence remain open in
[#547](https://github.com/arm2arm/openmhd-rs-/issues/547).
