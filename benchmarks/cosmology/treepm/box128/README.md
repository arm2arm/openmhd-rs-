# 128³ dark matter in a periodic TreePM box

## Down to today, 25 December 2026

The box went from z = 63 to z = 0 with the rank-owned TreePM on one node with 48
cores. It took 840 steps and 10.2 hours. All limits of the
[protocol](TODAY_PROTOCOL.md) pass ([output](today/judge.txt)):

| Check | Result | Limit |
| --- | ---: | ---: |
| 60 snapshots with the same particles and masses, finite and inside the box | all | exact |
| Change of the summed momentum over the sum of the momentum sizes | 1.2e-16 | 1e-12 |
| Growth of the modes with \|n\| ≤ 2 to z = 7 against linear theory | −1.51% | 3% |
| Largest difference in power against the older solver at z = 1 | 0.054% | 1% |
| The same at z = 0.41, the latest epoch both have reached | 0.142% | 1% |

The same checks as printed by [today.py](today.py) from the [measured rows](today/rows.jsonl):

<!-- replay: python3 today.py judge today/rows.jsonl today/older.jsonl -->

```text
epochs: 60 after the start, last a = 1.0, pass
particles: same particles and masses, finite, inside the box, pass
momentum: largest change 1.2e-16, largest net share 2.6e-11, pass
growth to z = 7: 62.93, linear theory 63.90 (-1.51%), pass
spectrum at z = 1.00: largest difference +0.0538% in bin 28, pass
spectrum at z = 0.41: largest difference -0.1422% in bin 28, pass
VERDICT pass
```

![Dark matter in a slab of 12.5 Mpc/h at six epochs](today/maps.webp)

![Matter power spectrum, and the difference to the older solver](today/power.webp)

### Reported without a limit

**Largest waves.** The power in the modes with |n| ≤ 2 falls behind linear theory
at late times: −4.6% at z = 3, −13.0% at z = 1 and −24.7% at z = 0. The older
solver has the same power in these modes to 3e-6 at z = 1. Only 16 independent
waves are in this range, and they are no longer small at z = 0 in a box of
50 Mpc/h. Coupling to other waves is a plausible reason. No independent code has
tested it on this box. The limit covers the growth to z = 7 only.

![Growth of the largest waves](today/growth.webp)

**Halos.** [halos.py](halos.py) links particles closer than 0.2 mean spacings. At
z = 3 its group sizes equal those of SciPy's pair search. Groups of at least 32
particles, against the mass function of Sheth and Tormen (1999) for the input
spectrum (shape 0.21, σ₈ = 0.9):

| z | Halos | Theory | Largest halo, solar masses/h |
| --- | ---: | ---: | ---: |
| 3 | 2281 | 2005 | 1.4 × 10¹³ |
| 1 | 3092 | 3030 | 5.1 × 10¹³ |
| 0 | 2854 | 2733 | 1.8 × 10¹⁴ |

![Halo mass function](today/halos.webp)

Small halos are resolved with few particles, and one box has few large ones.
The grid pattern in the early maps and in the voids is the initial particle
lattice. This is no comparison with GADGET-4 and no test of convergence with
resolution, softening or box size.

## Early test, 21 December 2026

On 21 December 2026 the single-process solver advanced 2,097,152
collisionless particles in a periodic 50 Mpc/h cube from z = 63 to
z = 61.5. Both a five-step trajectory and a restart after step one gave
the same final particle file. [Timings and file hashes](cases.csv),
[clock history](clock.csv) and [independent reductions](summary.json)
cover this short interval. Every particle stayed in bin 0 throughout.
The [mixed-bin controls](../lanes/README.md) use a different, smaller
fixture. Late structure formation, MPI evolution, gas and the C1
power spectrum and halo comparisons remain open.

### Inputs and physics

The [2LPT plan](https://github.com/arm2arm/openmhd-rs-/blob/3dc41ea7184cf5d8ea4db7c5df7478bfb4ce20af/benchmarks/cosmology/c1_box128_log16.json)
pins the GADGET-4 revision, 256³ initial mesh and seed 181170.
Use the [converted input from job 1271](https://github.com/arm2arm/openmhd-rs-/blob/3dc41ea7184cf5d8ea4db7c5df7478bfb4ce20af/tests/reference/c1_periodic_dark_matter/32ab5c1/box128-log16/result.json)
with SHA-256 `47bf5ff4615bc96c91deba8f7d54ba794fc0b49187660829ed0c3f8a43969aca`.
The historical run used PM alone. This experiment reuses only its initial
conditions and initial normalized snapshot digest. Each particle has
mass 0.5093952007948054 in 10¹⁰ solar masses/h. Positions are comoving
Mpc/h, velocities are peculiar km/s and canonical q = a v.
The flat background uses Ωm = 0.308, ΩΛ = 0.692 and h = 0.678.

[TreePM](../../../../docs/C1_TREEPM.md) combines a compensated TSC
256³ periodic Fourier mesh with a reciprocal octree walk, quadrupole
moments and opening angle parameter 0.3. We chose the fixed comoving
Plummer-equivalent ε = 50 / 128 / 50 Mpc/h = 7.8125 ckpc/h for this
pilot. Direct spline softening ends at 2.8 ε = 21.875 ckpc/h. This is
a trial value. The power spectrum, halo statistics and convergence with
softening still need dedicated measurements.

Before the evolution, jobs 609932 and 609933 checked the [pair force
protocol](https://github.com/arm2arm/openmhd-rs-/pull/362). All 288
sampled TreePM pair forces pointed inward. Across 224 samples at or
beyond the spline radius the largest relative vector error against
the periodic point reference was 0.1271%. Four **separate** signed
axis controls at ±2 and ±4 grid cells retained the wrong-sign
bare PM force. The corresponding TreePM forces were attractive.
These pair controls do not establish an error bound in a clustered box.

### Performance and verification

Rust 1.85.1, release mode and one Slurm task per case. The first
six jobs in [the table](cases.csv) used Intel Xeon 6960P nodes.
Elapsed time covers the process from reading the particles to writing
the output, including initialization and the first force. The
elapsed time excludes subsequent file checks. The step cap is 0.005
in ln(a) for the one-step runs to a = 0.0156875 and 0.002 for the
two-step controls to the same epoch. Both use η = 0.005 and bin cap 8.

<!-- replay: python3 timings.py -->

| Method | Workers | One step (s) | Two steps (s) |
| --- | ---: | ---: | ---: |
| Original serial tree | 16 | 424.59 | 736.73 |
| Reuse complete endpoint forces | 16 | 242.60 | 359.88 |
| Reuse and 144 deterministic tree lanes | 16 | 37.53 | — |
| Reuse and 144 deterministic tree lanes | 96 | 31.80 | — |

These are single observations with concurrent work on the cluster.
The combined gain at 16 workers was 11.31×. Moving from 16 to 96 workers
gave only another 1.18× and the 96-worker job averaged 16.54 CPU cores.
The comparison covers different nodes and does not measure MPI scaling.

* Reusing the force at unchanged synchronized positions preserved both
  serial particle files bit for bit. The two time resolutions differed
  by 1.383 × 10⁻⁶ ckpc/h RMS and 7.430 × 10⁻⁹ relative L2 in q.
* At width 144 the 16- and 96-worker runs matched byte for byte. Against
  the serial tree the RMS position difference was 5.490 × 10⁻¹⁸ ckpc/h
  and relative L2 in q was 1.457 × 10⁻¹⁷. Job 609957 checked all IDs,
  masses, periodic coordinates, velocities, momenta and clocks.
* On an independent Xeon Gold 6252 build, jobs 7967–7970 checked
  24 workers against a 16-worker prefix followed by 24 workers.
  The intermediate and final particles matched exactly and the clock
  histories agreed after offsetting restart step numbers. The final
  change in net momentum divided by the initial sum of momentum
  magnitudes was 1.511 × 10⁻¹⁹. RMS displacement was 3.1762 ckpc/h.
* Job 7972 compared all particles after step one across builds with
  16 workers. All positions agreed. For 503 particles q differed,
  with maximum difference 2.220 × 10⁻¹⁶ in code units and relative L2
  of 5.200 × 10⁻¹⁹. The cross-build limits were 10⁻¹² of box length
  for RMS position and 10⁻¹² for relative L2 in q.

### Recovery history

The first submission failed to enter its working directory. Jobs
609934 and 609935 then hit a shared home quota. One initial export
was empty and the other contained holes. The first independent review
rejected the output. Jobs 609947 and 609948 repeated on scratch.
The latter exited unsuccessfully when comparing the new initial file
with the damaged earlier copy. Job 609950 verified both fresh initial
hashes, the 1,792 surviving pages of the partial copy and the full
final files, then recomputed the physical checks. The damaged initial
files were excluded from the timing and accuracy comparisons.

### Reproduction

Use the source in [the table](cases.csv) for each row. Build the combined
version at `37bf3d420cf64ff8379b680aa4f9c68055089fec` for the following
commands. The tests and supporting documentation added afterwards leave
the measured solver unchanged. The solver expects a new output directory.
Use a scratch allocation with at least 24 CPUs for the example.
Set `IC` to the absolute path of the converted particle CSV described
above. The large particle files are external to this repository.

```bash
set -euo pipefail
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
cargo build --locked --release -p cosmology --example cosmology-box
solver="$PWD/target/release/examples/cosmology-box"
checks="$PWD/benchmarks/cosmology/treepm/box128"
mkdir replay && cd replay
printf '0.0156875\n0.016\n' > both.txt
printf '0.0156875\n' > first.txt
printf '0.016\n' > last.txt
options=(--treepm-quadrupole 0.0078125 0.3 --tree-lanes 144 --block-step 0.005 8)
box=(50 256 0.308 100 43.0187083681447)
"$solver" --threads 24 "${options[@]}" "$IC" "${box[@]}" 0.015625 .005 both.txt through
"$solver" --threads 16 "${options[@]}" "$IC" "${box[@]}" 0.015625 .005 first.txt prefix
python3 -B "$checks/verify_segment.py" prefix 0.0156875 > first.json
"$solver" --threads 24 "${options[@]}" prefix/particles-0001.csv "${box[@]}" 0.0156875 .005 last.txt resume
python3 -B "$checks/verify_segment.py" resume 0.016 first.json > final.json
cmp through/particles-0001.csv prefix/particles-0001.csv
cmp through/particles-0002.csv resume/particles-0001.csv
cmp through/block_timesteps.csv "$checks/clock.csv"
```

[The interval checker](verify_segment.py) pins the configuration and
initial state, checks the predecessor hash, the full particle inventory,
clock coverage, finite values, box bounds and q/a, and enforces a
normalized drift below 10⁻¹⁰. Job 7973 passed both intervals and
rejected a wrong predecessor and an incorrect target epoch. Use
Python without optimization so assertion checks remain active.

### Longer run protocol

Job 7974 reran the two intervals in `both.txt` as separate processes
with 24 workers. [The interval driver](run_segments.sh) reproduced
the independent audit JSON byte for byte at both boundaries. The solver
took 60.08 s and 126.40 s respectively, excluding validation. Every
interval must pass the same checks before the next may start.

[The longer schedule](epochs.txt) divides each of the 15 previous
logarithmic output intervals into four. It targets a = 1. Adding
synchronization points changes the time discretization relative to
the five-step pilot. Start from the original CSV in an empty scratch
directory with at least 76 GB free. Supply a deadline in Unix seconds
inside the scheduler's wall limit. For example, with 24 workers and
a 23 h 50 min allocation, after defining the absolute paths above, run

```bash
bash "$checks/run_segments.sh" "$solver" "$IC" "$checks/epochs.txt" 24 "$(($(date +%s)+84600))"
```

Only directories with a verified `result.sha256` contain completed
intervals. Check it with `sha256sum --strict -c result.sha256` from
that directory before recovery. Use the last verified
`run/particles-0001.csv` with its exact `audit.json` scale factor and
the remaining schedule, keeping the force and lane settings unchanged.
Discard no failed trials. The driver stops on failure or deadline and
never requeues itself. The schedule alone provides no z = 0 result.
