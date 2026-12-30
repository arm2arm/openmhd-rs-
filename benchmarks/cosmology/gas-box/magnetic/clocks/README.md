# Dark gravity substeps with a magnetic gas box

The opt-in `gas-magnetic` driver can subcycle the short-range gravity
of dark pairs in an undivided box. The default still uses one gravity
clock. The vector potential, magnetic force and heat follow the gas
on its Courant schedule. Births, winds and black holes run on a separate
source path that does not carry the field.

```sh
cosmic-box gas-magnetic START.csv GROUP END HOURS FOLDER SEED --dark-blocks ETA MAX_BIN
```

`SEED` sets the initial uniform comoving field along z in h gauss.
`ETA` controls the target dark displacement as a fraction of the
softening. The deepest allowed bin is `MAX_BIN` in 0 through 16.
Bin b uses 2ᵇ intervals in ln(a) per outer step. Preserve the clock
arguments and keep each `.bin` with its corresponding `.field` file.
The exported `b-*.bin` vectors are for analysis. Restart needs the
potential and heat history stored in the companion file.

## One gas interval with a close pair

At a = 0.25, a periodic unit cube contains 64 moving cells and 64
dark particles. The gas fraction is 0.16. Two dark particles start 0.05
apart in a lattice with spacing 0.25. A damped, force-coupled field
starts along z with magnitude 10⁻⁴ in the solver's scaled units.
The [fixture and assertions](../../../../../crates/galaxy-sim/tests/cosmic_blocks.rs)
specify the pressure, softening and gravity solver.

- With only bin zero allowed, the box at a = 0.251
  [matched the shared solver](evidence/blocks-3.txt) exactly, including
  gas cells, particle states, accelerations and the complete carried field.
- With `ETA = 10⁻⁵` and `MAX_BIN = 8`,
  [62 particles occupied bin zero and two occupied bin three](evidence/blocks-0.txt).
  The solver recorded 144 short-pair kicks in bin three across eight
  fine intervals. The largest net momentum component was 2.58 × 10⁻²¹
  against a sum of momentum norms of 3.88 × 10⁻⁵.
- Both steps use the same opening pull on the gas. The sites and magnetic
  state agreed exactly after the gas flow. The dark trajectory and the
  final gas kick changed. Later gas and field updates can therefore differ.
- [Rejected combinations](evidence/blocks-4.txt) left the live state unchanged.
  The driver refuses a magnetic source parent if it finds the companion file.
  A detached gas snapshot has no field marker of its own.

## Restart on the uniform lattice

The [registered restart check](PROTOCOL.md) used 16³ gas cells, 16³
dark particles and a 10⁻¹⁴ h gauss comoving seed. It took one bin-zero
step from a = 1/64 to 0.0157, removed the original input and resumed
to 0.0158. The largest relative field error was 1.58 × 10⁻¹⁶.
At each endpoint the epoch and restart files matched byte for byte
for both gas and magnetic data. Switching to a shared clock or to
dark-only evolution failed without changing the saved directory.

The [matched AREPO comparison](../README.md) still misses three of
thirteen limits. These controls cover short intervals and a fixed
cell count. They provide no measurement of a cosmological speedup.

## Field controls with the shared clock

The [collapsing plane wave](evidence/magnetic-1.txt) starts at a = 0.1
and ends at 0.6. In this passive-field test the reference transverse
field follows the local density. The reported field error is the sum of
volume-weighted absolute errors divided by the volume-weighted reference
magnitude. Both [divergence operators](../../../../../crates/galaxy-sim/src/magnetic/resolution.rs)
use the same reconstructed field. The first takes the trace of the fitted
gradient. The second sums outward face fluxes using the arithmetic mean
of adjacent fields and divides by cell volume. Each column reports
Σ V V¹ᐟ³ |div B| divided by Σ V |B|.

| Grid | Steps | Field error | Gradient trace | Face flux |
| --- | ---: | ---: | ---: | ---: |
| 16³ | 90 | 4.91% | 0.0020 | 0.0020 |
| 32³ | 100 | 1.48% | 0.00030 | 0.00029 |

The fine error is below 2% and below 0.4 times the coarse error.
The [uniform expansion](evidence/magnetic-0.txt), [field file](evidence/magnetic-2.txt)
and [compression against magnetic pressure](evidence/magnetic-4.txt)
also passed their original assertions.

For the [Alfvén wave](evidence/magnetic-3.txt) the reference amplitudes
come from the coupled velocity and induction equations over a = 0.1
to 0.2. The normalized velocity error fell from 4.8% to 1.2% and the
normalized field error from 6.3% to 1.5% between 16³ and 32³. Both
passed the 2% fine limit and the factor-of-0.4 refinement limit.
The reported energy residual was 6.6 × 10⁻⁹ and 4.7 × 10⁻⁹ respectively.
These comparisons use shared gravity. They do not measure convergence
of a subcycled magnetic collapse.

## Verification on 30 December 2026

The [REANA receipts](evidence/receipts.json) cover Rust source
`acc862ae9` and the driver controls at `c74936623`.
All 29 independent cases passed. The six block tests and five magnetic
tests ran alongside five UV and six cooling tests. Seven more cases
checked the programs themselves, including a serial and a two-rank
restart with a synthetic radiation history. The two-rank magnetic
checks require explicit rejection of unsupported modes.

Both manifests passed formatting and all-target, all-feature Clippy with
zero warnings. The workspace commands compiled 118 root and two MPI
test programs with `--no-run`. Only the selected cases ran.
See [replay instructions](REPLAY.md) for staging and receipt checks.
