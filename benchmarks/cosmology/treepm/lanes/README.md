# Periodic mutual short-tree lanes

The single-process periodic octree can evaluate disjoint *interactions*
in parallel. An interaction contributes to both endpoints. Endpoint
sets of separate jobs can overlap, so the jobs use private partials.
The serial planner walks unordered pairs and keeps the original
minimum-image, opening and fastest-member clock checks. A job covers
one subtree or two disjoint subtrees. Each side contains at most
`clamp(floor(N / 16), 16, 768)` particles for a catalogue of size N.
Oversized leaves and groups accepted above that boundary run on the planner.

Call `ParticleMesh::with_tree_lanes(NonZeroUsize)` after `with_octree`.
For the example driver the option belongs immediately after the opening
parameter, as in the following 16³ mixed-clock run.

```sh
cosmology-box --threads 4 --treepm-quadrupole 0.00125 0.3 --tree-lanes 144 \
  --block-step 0.001 8 input.csv 1 32 0.3 1 1 1 0.005 live.epochs live
```

The lane count limits queued jobs, while `--threads` controls the Rayon
team. One lane and the default preserve the serial addition order.
Use the same lane count on synchronized restart. The worker count can
change. Results are collected by job index and folded in fixed order
before propagating the node fields. Regrouping changes rounding relative
to serial. The separate Peano–Hilbert rank-share traversal stays unchanged.

Each batch holds at most 4,096 jobs and 64 MiB of particle and node
partial field payload combined. Its storage is 32 bytes per participating
particle and 104 bytes per participating postorder node in each job.
Descriptors, vector headers, allocator overhead and worker stacks are
additional. The catalogue, tree, base solution and PM grid remain shared
within a process. Construction, planning, merging and final field
propagation still use serial work.

## Measurements on 21 December 2026

[Timings, residuals, field digests and mixed clocks](summary.json) use
solver `8586a3b81b5e38e16a08e321043ec3bed8d16dba`, Rust 1.85.1,
release mode and a single 48-core x86-64 Slurm node. The figures cover
`tree_short` including tree construction. They exclude the long-range
PM solve, particle evolution and file output. The synthetic 32³ catalogues
have alternating masses 0.75/N and 1.25/N in a periodic cube with L = G = 1,
64³ TSC split, ε = 1/1600, θ = 0.3 and a strict cutoff at 12/64.
Both use deterministic jitter. The clustered case compresses each 4³
block by a factor of 16 about its center.

<!-- replay: python3 table.py -->

| Catalogue | Workers | Lanes | Median seconds | Peak process KiB |
| --- | ---: | ---: | ---: | ---: |
| Lattice | 1 | default | 3.45026 | 9,760 |
| Lattice | 1 | 144 | 3.53309 | 16,280 |
| Lattice | 10 | 144 | 0.50029 | 22,444 |
| Clustered | 1 | default | 0.11942 | 9,788 |
| Clustered | 1 | 144 | 0.13511 | 15,712 |
| Clustered | 10 | 144 | 0.03583 | 25,172 |

One warm-up preceded three timed calls. Each repeated field had to
match the warm-up byte for byte. Linux `VmHWM` includes the whole
probe and its comparison buffers. The ten-worker medians gave 6.90×
and 3.33× over the serial medians. Lane overhead increased one-worker
times by 2.4% and 13.1%. Independent jobs shared the node on separate
cores. Larger boxes, more workers and full-step timings remain unmeasured
by this experiment.

Slurm jobs 7933–7940 ran the initial controls. **Review 7941 failed**
with `missing quadrupole or exact pair` because all 14,833,006 lattice
pairs within range opened fully. Its three medians were 3.45195,
3.47089 and 0.49903 s in table order. The follow-up kept this exact-pair
case and added the clustered case to require accepted groups at the
same opening. Review 7956 compared the new lattice field files and all
four evolution output directories byte for byte against the first run.

The two new direct counts each screened all 536,854,528 unordered pairs
without the tree. The lattice again had zero groups. The clustered
case had 1,032,192 exact pairs and 21,387 accepted groups covering
19,906,560 pairs in total. Both counts matched the direct inventory.
Changing one to ten workers at width 144 preserved all counts, energy,
accelerations and potentials bitwise. Against serial, the largest
absolute field difference was 7.11 × 10⁻¹⁵, and the short energy
difference was at most 7.17 × 10⁻¹⁵. The norm of the net mass-weighted
acceleration stayed below 4.07 × 10⁻¹⁷.

The 16³ evolution used a periodic seam pair, Ωm = 0.3, L = H0 = G = 1,
total mass 3 Ωm / (8 π), Δ ln a ≤ 0.005 and epochs 1, 1.004 and 1.008.
Both steps had bin populations 4094, 1 and 1. All three live runs had
identical bin and kick histories. Width 144 gave identical particle
files at one and four workers, including the four-to-one-worker
restart at 1.004. The maximum state difference relative to serial
was 8.68 × 10⁻¹⁹ or smaller.

## Reproduction

Use a fresh Linux build and output directory. Set `OMP_NUM_THREADS`,
`OPENBLAS_NUM_THREADS` and `MKL_NUM_THREADS` to one. The build jobs
7927–7928 ran formatting, checks and targeted release tests. The
[tree tests](../../../../crates/cosmology/src/split/tree/tests/batched.rs)
include uniform level 3 versus unbinned bitwise agreement, mixed-bin
direct counts, rank shares, momentum, potential closure and rollback.
The follow-up in job 7960 compares the internal node centers, masses,
radii, second moments and inherited potential, acceleration and Hessian
bitwise at widths 1, 3, 19, 144 and `usize::MAX`. Only the test source
changed after the timings.

```bash
set -euo pipefail
probe="$PWD/benchmarks/cosmology/treepm/lanes"
work="$(mktemp -d)"
export CARGO_TARGET_DIR="$work/target"
export RUST_TEST_THREADS=1 RAYON_NUM_THREADS=1
common=(--locked --release -p cosmology)
cargo fmt -p cosmology -- --check
cargo check "${common[@]}" --lib --tests --example cosmology-box
cargo clippy "${common[@]}" --all-targets --all-features --no-deps -- -D warnings
cargo test "${common[@]}" --lib -- split::tree
cargo test "${common[@]}" --test periodic_box --example cosmology-box
cargo build "${common[@]}" --lib --example cosmology-box
release="$CARGO_TARGET_DIR/release"
libs=("$release"/deps/libmhd_parallel-*.rlib)
test "${#libs[@]}" = 1
rustc --edition 2024 -O -L dependency="$release/deps" \
  --extern "cosmology=$release/libcosmology.rlib" --extern "mhd_parallel=${libs[0]}" \
  "$probe/measure.rs" -o "$work/measure"
```

After the build, preparation job 7943 also checked rejection of lane
counts `0` and `nope`. Run each row below in its own new subdirectory
of `$work` with the indicated CPUs, one task, 4 GiB, core binding and
`RAYON_NUM_THREADS` equal to the allocation. Here `$box` denotes
`$release/examples/cosmology-box`. Jobs can overlap on disjoint cores.
Start the restart only after the team run passes. Collect from `$work`
with `python3 -B "$probe/check.py"` once every case has succeeded.

| Job | Directory | CPUs | Command |
| --- | --- | ---: | --- |
| 7944 | serial | 1 | `../measure 1 0 lattice > timing` |
| 7945 | ordered | 1 | `../measure 1 144 lattice > timing` |
| 7946 | parallel | 10 | `../measure 10 144 lattice > timing` |
| 7947 | group-serial | 1 | `../measure 1 0 clusters > timing` |
| 7948 | group-ordered | 1 | `../measure 1 144 clusters > timing` |
| 7949 | group-parallel | 10 | `../measure 10 144 clusters > timing` |
| 7950 | truth-lattice | 1 | `../measure 1 0 lattice count > pairs` |
| 7951 | truth-clusters | 1 | `../measure 1 0 clusters count > pairs` |
| 7952 | plain | 1 | `python3 -B "$probe/snapshots.py" "$box" plain` |
| 7953 | single | 1 | `python3 -B "$probe/snapshots.py" "$box" single` |
| 7954 | team | 4 | `python3 -B "$probe/snapshots.py" "$box" team` |
| 7955 | restart | 1 | `python3 -B "$probe/snapshots.py" "$box" restart` |

Only the measurement probe uses a width of zero to select the default
serial tree. The example driver requires a nonzero lane count.
