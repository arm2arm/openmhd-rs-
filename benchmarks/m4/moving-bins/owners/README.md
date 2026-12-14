# Moving MHD with owner-local cell clocks

14 December 2026 UTC · [Integrated solver at c39e6bdc7a](https://github.com/arm2arm/openmhd-rs-/tree/c39e6bdc7a69f7b9a94500a9daf6d9840e87fedc) · [Archive and build checks](../../../../tests/reference/m3_moving_owners/c39e6bdc7a/checks.json) · [Moving midpoint method](../METHOD.md)

**All six two-node runs reproduced the serial checkpoints at every tick.**
This includes restarting with nonzero flux on slower clocks, changing
the number of MPI ranks and rebalancing between cell updates. The six
cases cover 96 serial ticks. Each case checks both the uninterrupted MPI
run and a prefix plus restart against the same serial trace.

The [four-window comparison](balance/README.md) keeps the manual
migration stress test and measures a separate policy that reuses the
previous assignment when work stays balanced. The [incident face
comparison](halo/README.md) retains the same ownership decisions and
measures the cost of collecting native checkpoints on one writer.
The [moving gas comparison](stencil/README.md) then limits predicted
gas delivery to the cells needed by the local solves and metric terms.
The [distributed magnetic comparison](projection/README.md) partitions
the iterative induction correction and measures the cost of the new
matrix exchanges at fixed core count.

## Where the state lives

The opt-in [distributed session](../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/owned.rs)
starts from a synchronized state or a verified native pending checkpoint.
It uses the same face order, moving volumes and dyadic schedule as the
serial total-energy solver. The example uses one Rayon worker per MPI
rank, Peano–Hilbert cuts and the sparse MPI transport.

1. Initially give each cell equal weight. Retain the committed gas,
   potential, cleaning scalar, deferred integrals and field rates for
   locally owned cells. Check the permanent IDs, owner order and bins
   collectively. The schedule, generator catalogue and image keys remain
   available to every rank.
2. Solve each shared face once and apply the signed flux and swept-metric
   correction at the two endpoint owners in canonical face order. A
   periodic self-image contributes zero. Only the owner predicts and
   commits a cell. On a due cell every incident interval must have
   closed. Its predicted integral must equal the committed value plus
   all posted exchanges.
3. At the first fine close in each of two windows, repartition by
   scheduled cell closes (2 to the power of the bin index), using the
   current positions. The face solve partition remains separate.
   [Alltoallv](../../../../apps/openmhd-mpi/src/transport/halo.rs)
   moves each changing owner's row only to its new rank. Rows contain
   the ordinal in the agreed ID catalogue, current tick, bin, nine state
   values, six pending integrals and four rates. The entropy slot stays
   zero. Each row is 22 binary64 words, or 176 bytes. Validate the new
   local sets and agree on success before replacing any ledger.
4. Collect rows for an explicit native checkpoint. Its bytes must be
   identical before and after each migration. Restart uses the existing
   bounded replay from the synchronized parent, then repartitions for
   the new communicator. Restore uses the same executable. Native restart
   fingerprints include the solver source and build settings.

The synchronized rollback state, geometry, metric quadratures, face
samples and magnetic projection remain replicated. The predictor
exchange gathers a common-time state and five posted totals for the
global closure and the ID-ordered budget. The native checkpoint also
uses a temporary complete ledger. These costs remain in M3. This test
does not cover a topology event, a refinement, a gravity kick or the
experimental two-bin shared-stage quadrature.

## Two-node measurements

The [fixture](../../../../crates/mhd-vector-pot/examples/moving_bins/fixture.rs)
uses a periodic unit cube, binary64 code units, ideal gas with γ = 5/3,
unit magnetic permeability and no gravity. The 8³ oblique travelling
wave has prescribed motion and the 8³ compressive gas uses a plane
constraint. Both end at 1/512. The 4³ irregular cloud uses independent
fluid motion and ends at 2⁻¹⁹. Both fluid paths use one Lloyd correction
with a 0.1 sound-speed cap. The [existing spatial operators](../METHOD.md)
are unchanged. These are restart and conservation checks. They supply
no new field convergence or divergence qualification.

“Waiting” counts cells with deferred flux at the restart. The other
counts are for the uninterrupted run at the larger rank count. A cell
can move in both windows. Peak local storage counts in-flight cell rows
only. Elapsed seconds include launch, initialization, per-tick checkpoint
comparisons and file output.

| nnewl2 job | Motion and clocks | Ranks | Waiting | Migrated rows carrying flux / all moved | Peak local rows | Serial / MPI seconds |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 2042 | Irregular Lloyd, two levels | 4 → 8 | 32 | 40 / 80 | 12 | 114.00 / 119.09 |
| 2043 | Wave, two levels | 4 → 16 | 128 | 208 / 832 | 48 | 3.52 / 6.12 |
| 2044 | Planar Lloyd, two levels | 4 → 12 | 256 | 384 / 768 | 64 | 2.62 / 5.02 |
| 2045 | Wave, four levels | 6 → 14 | 128 | 20 / 156 | 58 | 12.38 / 15.49 |
| 2046 | Wave, four levels | 4 → 8 | 128 | 0 / 0 | 64 | 12.13 / 15.29 |
| 2049 | Wave, two levels | 4 → 96 | 128 | 244 / 992 | 8 | 3.47 / 9.68 |

Job 2046 retained the same cuts with the new weights. It checks empty
payloads in the collective. Job 2045 checks actual four-level migration.
Job 2049 had an exclusive allocation of two 48-core nodes. Its two
redistributions sent 174,592 bytes in aggregate. Replicating those same
rows at every peer would have sent 17,121,280 bytes. This comparison
excludes the predictors, geometry, checkpoints and all other traffic.
Serial was faster at these sizes. No throughput benefit is established.

All ranks maintained positive density and pressure. Across the six runs,
the maximum absolute normalized budget residual was below 8.78 × 10⁻¹⁵,
the relative volume closure defect below 6.21 × 10⁻¹⁴ and the projection
residual below 1.00 × 10⁻¹¹. The existing limits are 10⁻¹⁰, 10⁻¹² and
10⁻⁹ respectively. The two repeated input cases produced the same
endpoint hashes across layouts. Preliminary job 2032 shared CPU masks
with other allocations and is excluded from this table. All entries use
the integrated source after the shared-stage changes landed on main.

## Reproduce the checks

From the repository root, replay the compact evidence using Python 3.9
or newer and its standard library.

```sh
python3 -B benchmarks/m4/moving-bins/owners/test_owners.py -v
python3 -B benchmarks/m4/moving-bins/owners/audit.py tests/reference/m3_moving_owners/c39e6bdc7a/*.json.gz
```

The [auditor](audit.py) checks clock coverage, rank placement, local
ownership counts, sent and received totals, measured MPI payload, stage
diagnostics and SHA-256 checkpoint digests from every rank. Hostnames
are replaced by ordinals. The compact data contain the rank traces.
Job 2062 passed the replay and its corruption tests.
Repeating the binary comparison itself requires the executable and a
fresh calculation. Job 2037 passed 900 workspace tests with ten ignored
on Rust 1.85.1. Job 2038 passed all 25 MPI tests with all targets and
features, and strict Clippy for the example, on Rust 1.97.1 and Open MPI
5.0.10. The two source archives had identical SHA-256 digests.

For a new calculation build the [example](../../../../apps/openmhd-mpi/examples/moving-owners-mpi.rs)
from the pinned revision using a checkout containing this guide. Run one case per Slurm
allocation with a shared directory, two nodes, one CPU per task, 48 GiB
per node and one thread per numerical library. The [runner](run.py)
uses the site's PMIx v4 launch option. For the 96-rank row, reserve
both nodes exclusively with 48 tasks per node and run the following
commands in the same shell from the checkout root.

```sh
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
set -euo pipefail
out=$(mktemp -d "$PWD/results-owners-XXXXXXXX")
revision=c39e6bdc7a69f7b9a94500a9daf6d9840e87fedc
git archive --prefix=source/ "$revision" Cargo.toml Cargo.lock rust-toolchain.toml crates apps docs/galaxy/fixtures | tar -xf - -C "$out"
export CARGO_TARGET_DIR="$out/target"
cargo build --locked --release --manifest-path "$out/source/apps/openmhd-mpi/Cargo.toml" --example moving-owners-mpi
strip -o "$out/driver" "$CARGO_TARGET_DIR/release/examples/moving-owners-mpi"
git rev-parse "$revision" > "$out/revision"
cp benchmarks/cosmology/planar-gas/slurm/affinity.py "$out/"
cp benchmarks/m4/moving-bins/owners/{run,audit}.py "$out/"
cd "$out"
{ rustc --version; cargo --version; mpirun --version | head -1; } > toolchain
python3 -B run.py wave mixed 4 96
python3 -B audit.py --pack compact "case-$SLURM_JOB_ID"
```

The other rows use `irregular mixed 4 8`, `wave mixed 4 16`,
`gas mixed 4 12`, `wave deep 6 14` and `wave deep 4 8`. Allocate half
the final rank count per node. The solver rejects a mismatched native
build. Recreate the serial reference with the same executable as the MPI
segments on every rebuild.
