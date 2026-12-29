# OpenMHD-RS software map

[Download the interactive explorer](architecture.html) · [Read the 12-page PDF](architecture.pdf) · [Open the vector overview](architecture.svg)

The map covers the [root workspace](../../Cargo.toml) and the separate
[MPI workspace](../../apps/openmhd-mpi/Cargo.toml). The source snapshot
is `a902a2b7` on `codex/roadmap-validation`. It includes experimental
drivers that may be absent from other checkouts.

![OpenMHD-RS applications, solvers, shared libraries and research workflow](architecture.svg)

## How to read the map

Open the downloaded HTML file locally. It works offline. Select a package
to see its callers, dependencies, Cargo features and Rust module tree.
Search accepts names such as `moving3::projection` and paths such as
`cosmology/src/mesh`. Enable **Test modules** to include test code.
**Targets** lists binaries, libraries, integration tests, examples and the
build script. **Connections** isolates incoming or outgoing links on
hover or keyboard focus.

| PDF pages | Contents |
| --- | --- |
| 1–2 | The first diagram selects useful paths. The matrix lists all 36 normal and three development-only internal links, with external crates alongside. |
| 3–5 | MHD steps, galaxy and cosmology paths, parallel execution and independent checks |
| 6–9 | Rust roots and non-test module trees in all 14 product packages |
| 10–11 | Example programs and integration test targets by package |
| 12 | All direct internal links from consumer to provider |

## Where to start reading the code

| Question | Entry points and ownership |
| --- | --- |
| How does the planar update differ from the 2.5D solver? | [openmhd](../../apps/openmhd/src/main.rs) steps [mhd-planar](../../crates/mhd-planar/src/lib.rs). The separate [vector-potential binary](../../apps/openmhd/src/bin/vector-potential.rs) runs [general](../../crates/mhd-vector-pot/src/general.rs). The [field-loop pilot](../../apps/field-loop/src/main.rs) prescribes its velocity. |
| Where do geometry and field evolution meet? | [moving3](../../crates/mhd-vector-pot/src/moving3.rs) coordinates [three-dimensional geometry](../../crates/moving-mesh/src/three_d/mod.rs), [stage updates](../../crates/mhd-vector-pot/src/moving3/stage.rs) and [gas and flux states](../../crates/mhd-core/src/lib.rs). The [shearing solver](../../crates/mhd-vector-pot/src/shearing.rs) has its own update. |
| Which code drives galaxies? | [System](../../crates/galaxy-sim/src/system.rs) combines its own [gas](../../crates/galaxy-sim/src/gas.rs) and [Voronoi](../../crates/galaxy-sim/src/voronoi.rs) implementation with [ISM sources](../../crates/galaxy-ism/src/lib.rs) and the isolated tree from [cosmology](../../crates/cosmology/src/lib.rs). The [gravity crate](../../crates/gravity/src/lib.rs) supplies a separate reference. |
| Where is magnetic expansion coupled? | [expanding-guide](../../crates/cosmology/examples/expanding-guide.rs) is an example target that can use development dependencies. The [cosmic galaxy driver](../../crates/galaxy-sim/src/cosmic.rs) evolves nonmagnetic gas. |
| How do ranks share work? | The [MPI driver](../../apps/openmhd-mpi/src/main.rs) uses [parallel layouts and teams](../../crates/mhd-parallel/src/lib.rs). [Ownership varies by driver](../PARALLEL_HPC.md). Some magnetic paths retain replicated state. |
| Where are results checked? | [REANA](../REANA.md) separates independent cases. [Checkpoint rules](../CHECKPOINT_RESTART.md), [validation requirements](../VALIDATION.md) and [the roadmap](../ROADMAP.md) describe recovery, measured failures and the scope of accepted results. |

## Coverage and regeneration

The interactive index covers all 377 tracked Rust files under the product
`src/` directories, including inline declarations. Its 527 entries include
crate roots and 184 test-only entries. Both feature-gated and ordinary
source declarations are visible. Generated code and macro expansions
are outside this view. The 213 Cargo targets include examples and tests
whose internal modules are not expanded. The M2 and M3 benchmark Cargo
roots, geometry dependency audit and frozen historical workspace sit
outside the product inventories.

With Python 3.9 or later, ReportLab, Git and the repository's Rust toolchain,
run this from the checkout root.

    python3 -B scripts/architecture/build.py --output results/architecture

The [inventory reader](../../scripts/architecture/inventory.py) uses locked
offline Cargo metadata. It fails on an uncovered tracked Rust source file.
The [renderer](../../scripts/architecture/plates.py) checks the selected
overview arrows against those manifests. It also writes separate SVGs and
`inventory.json` into the output directory. Review the explanatory text and
execution order against the source before publishing a new edition.
