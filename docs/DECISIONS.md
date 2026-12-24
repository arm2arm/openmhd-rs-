# Architecture decision records (provisional)

## ADR-001 — Rust 2024, f64

**Proposal:** Rust 2024 with double precision in scientific kernels. Report floating-point nondeterminism across rank/thread reduction orders.

## ADR-002 — MPI + Rayon

**Proposal:** rsmpi for inter-node communication and Rayon for shared-memory parallelism; MPI calls initially on a single thread. Native libraries using OpenMP internally must not oversubscribe cores.

## ADR-003 — Geometry abstraction

**Proposal:** internal mesh geometry interface; benchmark candidate Voronoi implementations for moving topology, periodic domains, degeneracies and distributed halo handling before selecting one.

## ADR-004 — Global timesteps first

**Proposal:** validate synchronized second-order integration before adaptive individual timesteps.

## ADR-005 — Public repository with MIT license

**Decision:** the repository is **public** and includes an [MIT License](../LICENSE) created with the repository, with copyright notice for 2026 Arman. The license must be respected when reusing material; any imported code and numerical dependencies must be checked for license compatibility. On 2026-11-28 UTC the owner confirmed MIT for new original Rust contributions, with contributors retaining copyright. [Contribution and scientific review policy](../CONTRIBUTING.md) · [Third-party notices](../THIRD_PARTY.md)

## ADR-006 — Physics correctness before optimization

**Proposal:** derive exact paper-specific vector-potential update before performance tuning. Reject solver versions whose physics diagnostics fail even if scaling improves.

## ADR-007 — Serial workspace bootstrap and deferred crates

**Decision, 2026-11-04 (issue #3):** accept the delivered four-library/two-application serial workspace. Keep stepping with its solver and CSV writing with its driver until shared APIs warrant extraction. Introduce `parallel` with M3. The separately named `time-integrator`, `parallel` and `output` crates remain explicit architectural targets, as detailed in [ARCHITECTURE.md](ARCHITECTURE.md#delivered-bootstrap-and-deferred-crate-boundaries). The user approved these deferrals for bootstrap closure; they do not certify later solver or HPC functionality.

**Toolchain and dependency policy** (compiler version replaced by ADR-008): Rust 2024, declared minimum Rust 1.85, tested/pinned Rust 1.85.1 with rustfmt and Clippy in `rust-toolchain.toml`. Physics states and numerical geometry use `f64`. Commit `Cargo.lock`; builds and tests use `--locked`. Current Cargo dependencies are local workspace crates only, so serial builds need no MPI, HDF5 or other numerical FFI library. Before adding an external dependency, record its purpose/license compatibility and update the lockfile intentionally; FFI and parallel runtimes require their own documented build and validation setup. Toolchain changes must update the pin and CI together and rerun the workspace checks.

## ADR-008 — Rust 1.101.0 and optimized release builds

**Decision, 2026-12-24:** pin Rust 1.101.0 (minimum 1.101) instead of 1.85.1, and build releases with `lto = "fat"` and `codegen-units = 1`. The owner asked for the change if it brings speed or convenience.

Measured on one node with two Xeon Gold 6252 processors and 48 threads or ranks. The galaxy is the first 15 million years of the isolated galaxy with 20,000 gas cells. The box is one epoch of 14 steps with 128³ dark matter particles. The magnetic wave takes one step on 32³ cells with two ranks of 23 threads. Times are in seconds, the mean of two runs for the first two rows and one run for the last.

| Program | 1.85.1 | 1.101.0 | 1.85.1, optimized | 1.101.0, optimized | 1.85.1, optimized for this processor | 1.101.0, optimized for this processor |
|---|---:|---:|---:|---:|---:|---:|
| Galaxy | 83.2 | 82.9 | 76.4 | 76.4 | 78.0 | 79.7 |
| Dark matter box | 54.9 | 55.4 | 47.4 | 47.4 | 44.1 | 44.2 |
| Magnetic wave | 113.3 | 113.8 | 107.4 | 107.1 | 110.8 | 111.9 |

- The compiler version alone does not change the speed. Builds take 5–12% less time with it.
- The build settings make the programs 5–14% faster and change no bit of the results. A release build takes about twice as long.
- Code for one processor type slows the galaxy and the wave slightly and gives the box another 7%. It would not run on other processors, so it is not the default. Use `RUSTFLAGS="-C target-cpu=native"` for a long run.
- The dark matter box gives the same bytes with both versions. The galaxy and the magnetic wave differ on Linux. Both use `f64::cbrt`, which changed. The first 10 million years of the galaxy look the same in every printed digit. In 100,000 samples the old one missed the nearest number in 51,090 and the new one in none. The 34 other operations tested agree bit for bit.

Recorded results stay as they are and keep the compiler they were made with. The launchers in `reana/galaxy_*.py` and the validators of past builds are pinned to those records and still expect 1.85.1.

