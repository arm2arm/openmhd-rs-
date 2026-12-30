# A held bin did not propagate through the next crossing

30 December 2026 UTC · [Issue #66](https://github.com/arm2arm/openmhd-rs-/issues/66)

**All three live clock tests passed.** A tied pair released both
particles on exit. A second encounter on the same particle produced
a new one-bin delay when the ordinary proposal slowed again. A faster
encounter took the finer bin at once. The result was the same after
saving, restoring and rejecting two invalid restores.

## Which gap did the tests cover?

The [earlier replay](../crossing-restart/RESULTS.md) matched six
post-restart snapshots. No particle was held twice within either of
its four-step histories. The existing
[single-delay test](../../../../../../crates/cosmology/src/block/crossing.rs)
checked that a delay leaves the ordinary proposal in memory. The
[checkpoint controls](../../../../../../crates/cosmology/src/block/crossing/checkpoint.rs)
checked valid round trips and rejected files. They did not combine
a saved hold with a second crossing on the same particle.

The [new tests](../../../../../../crates/cosmology/src/block/crossing/checkpoint/repeated.rs)
exercise the production clock, direct split forces, reciprocal kicks,
drift and serialization. Initial positions, masses and momenta arrange
the crossing sequence. No bin, force or later state is injected.

## Which bin is used?

A larger bin number halves the step at each increment. The table
follows particle 100 in namespace 7. Save after interval two, during
which it used the earlier faster clock. The last column is an
arithmetic comparison on the recorded proposals. It shows what
storing the applied bin would imply on the same final opening.

| Encounter | Ordinary proposals | Applied bins | Final bin if previous applied bin were stored |
| --- | --- | --- | ---: |
| Tied pair enters and exits | 3 → 2 → 2 | 3 → 3 → 2 | 3 |
| New partner and another slowdown | 3 → 2 → 1 | 3 → 3 → 2 | 3 |
| New partner and immediate refinement | 2 → 1 → 3 | 2 → 2 → 3 | 3 |

* The tied pair moves from separation 0.0105 to 0.004499 and back
  outside ε = 0.01 to 0.019496. After the initial two holds, the
  proposal stays at bin 2. Carrying bin 3 into the next comparison
  would cause an extra delay on exit.
* With another slowdown the first partner moves away. The next
  partner approaches from 0.012901 to 0.001903. The second hold
  uses the previous proposal of 2. A restart without history
  would take bin 1, while remembering the applied bin would take 3.
* When the incoming particle is heavier and faster it approaches
  from 0.054004 to 0.008014. The proposal rises from 1 to 3.
  The solver uses bin 3 immediately. It schedules 32 reciprocal
  half kicks there for the two pairs owned by particle 100.

The [table](decisions.tsv) includes every particle's proposals,
the actual held ID counters and bins, the final populations and
scheduled work. The counterfactual column uses the recorded
openings, with no extra evolution.

## What survives a failed restore?

Each test decodes the saved bytes to check the unmodified proposals.
It restores into a fresh synchronized system and attempts two invalid
replacements. The first is a valid checkpoint from the prior epoch.
The second has a nonfinite last coordinate inside a correctly sealed
record. Both must fail, leaving the saved clock bytes unchanged.
The next step must still compare the openings. The resumed and
uninterrupted systems agree on work, samples, forces, particles,
retained IDs and bins, and the next checkpoint bytes.

These are deliberately fast crossings in tiny dimensionless periodic
fixtures. They test scheduling and state continuity. No physical
accuracy claim follows for these encounters, for TreePM or for MPI.
No production setting, threshold or default changed. The [registered
result](../RESULTS.md) remains 144/144 power comparisons and 23/24
halo counts. The 35 versus 42 discrepancy is unresolved.

## Verification and reproduction

The [scope](PROTOCOL.md) was fixed at `07c8287fd`. The test revision
is `78bc5f627`. All [three REANA workflows](controls.json) ran once
concurrently using one CPU, one thread and 2 GiB each. The initial
local reader expected the test name and success marker on one line.
The harness put the measurements between them. The updated reader
verified the same original receipts and multiline stdout. No case
was rerun.

Read the retained evidence with CPython 3.12.13 from this directory.

```sh
set -eu
shasum -a 256 -c SHA256SUMS
python3.12 -B check.py | cmp - decisions.tsv
```

For fresh tests build the cosmology library test harness for x86-64
Linux from the project root using rustc 1.101.0, LTO disabled and
16 release codegen units.

```sh
export CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
cargo fmt --all -- --check
cargo clippy --locked -p cosmology --all-targets --all-features
cargo test --locked --release -p cosmology --lib --no-run
```

Stage the executable as `solver` in a fresh REANA workspace per
method. Use the recorded image, resource and argument fields, with
Rust test, Rayon, OpenMP and BLAS threads set to one. Run
`timeout 240 ./solver --exact METHOD --nocapture` with the full
method name from each receipt. Preserve the command, input and
output hashes, stdout and status separately for new runs.
