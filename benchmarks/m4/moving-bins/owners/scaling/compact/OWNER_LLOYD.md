# Owner-local Lloyd prediction in a moving MHD window

The opt-in `MovingSteps3::distribute_owner_lloyd` route computes trial
generator positions and centroid corrections only for sites assigned to
the current rank. The 64-cell gas case, its pending restart and the
prescribed wave match serial within each build. This small gas case
costs **1.20% more** in counted communication than the
[owner-column control](OWNER_COLUMNS.md).

## Scope of the distributed calculation

The [opening](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/opening.rs)
uses the opening Peano–Hilbert cut before it knows the new timestep
weights. The [predictor](../../../../../../crates/moving-mesh/src/three_d/lloyd/owner.rs)
checks the immutable parent, flow, iteration limit, cap and cut by
digest. Each owner drifts its own generators. The [2R coordinate
search](NARROW_SITES.md) supplies the clipping neighbourhood. If a
validated remote clip needs another site, every rank discards the
unpublished build and retries with the 4R cover. The prediction uses
the compact plane triples. It needs centroids, so it can omit derivative
supports. The accepted mesh still retains them.

The correction relative to the original gas trajectory uses the same
periodic windings, sound speed and arithmetic as the serial predictor.
All ranks participate in deciding whether any velocity changed, including
ranks with no cells. MPI stays on the calling thread. Rayon handles the
local drifts and corrections. At the end, one velocity publication
binds each row to its ordinal and iteration. Every rank still needs
those velocities for the accepted trajectory, restaging and checkpoint.

## Matched trajectories

Use the [periodic fixtures](../../../../../../crates/mhd-vector-pot/examples/moving_bins/fixture.rs)
in binary64 code units with ideal gas γ = 5/3 and unit permeability.
Both runs cover four windows, each with three mixed ticks and a common
close. The irregular 4³ gas uses an initially uniform magnetic field,
one Lloyd correction capped at 0.1 times the local sound speed, and
two predictive rebuilds at each opening. It ends at 2⁻¹⁹. The 8³
switching wave uses prescribed motion and ends at 1/512. It must
record zero owner rebuilds throughout.

REANA ran two serial references, the four-rank gas control, both
four-rank trials, an eight-rank gas trial and the two legs of a
two-to-four-rank restart. The restart saved 32 pending cells after
tick 2. Its next 14 ticks matched the uninterrupted gas history.
All final native file hashes matched their respective serial result.
The four wave closes also matched every cell digest and all reported
peak, RMS and integrated divergences for the linear cell least-squares,
face-mean and limited-face [operators](../../../../../../apps/openmhd-mpi/examples/moving_owners/scaling.rs).
These comparisons assess reproducibility. They do not establish that
a physical divergence threshold has been met.

| Largest REANA diagnostic over 16 ticks | Irregular gas | Switching wave |
| --- | ---: | ---: |
| Relative geometric conservation defect | 2.562e−15 | 3.773e−15 |
| Absolute conservation budget component | 4.441e−16 | 6.224e−15 |
| Projection residual | 8.208e−12 | 9.984e−12 |

The values are upper bounds rounded outwards. The driver requires
positive density and pressure, no rejected trials and respective
bounds of 1e−12, 1e−10 and 1e−9. REANA also passed formatting, strict
Clippy, 999 workspace tests and three MPI tests. The ten separate
release cases were skipped in that workspace run.

On nnewl2 the release build and 202 vector-potential tests passed on
job 4831. Jobs 4832, 4833, 4834, 4835, 4836 and 4837 ran the two serial
references, the matched four-rank pairs on two nodes and the two
restart legs. Each paired rank used two workers. Job 4838 checked
the trajectories and actual checkpoint files. Job 4840 replayed 121
tests in 18 suites, including the original failed transfer.

| nnewl2 measurement | Gas control | Gas trial | Wave control | Wave trial |
| --- | ---: | ---: | ---: | ---: |
| Slowest rank advance in seconds | 19.270 | 17.417 | 2.932 | 2.695 |
| Counted bytes received | 15,138,532 | 15,319,684 | 152,319,732 | 152,319,732 |

Each pair ran once. Compare native bytes within each build. Independent
platforms can round the same scientific trajectory differently.

## Why the first trial failed

The [first paired run](../../../../../../tests/reference/m3_owner_lloyd/9a033e0c8d/failed-4816.json)
on job 4816 reproduced the native file but failed the clip-traffic
check. The derivative builder sent 12-byte defining triples where
the predictor needed four. The excess clip payload across the ranks
was 1,011,840 bytes. Downstream cases stopped. The new implementation
uses the compact format and repeats the same test. The complete
four-rank `LLOYD` counts now match on all four openings.

The four-rank gas trial received 15,319,684 bytes across ranks,
compared with 15,138,532 bytes in the control. On this fixture all
64 coordinates are needed at each prediction and no retry is needed.
The eight site searches, including directory checks and votes, add
124,704 bytes. The four final velocity publications add 56,448 bytes.
Their sum accounts for all 181,152 extra bytes. The counters include
application framing and omit MPI implementation overhead. This trial
does not measure a large-mesh memory saving or a repeatable speedup.

## Reproduction

Build [the MPI example](../../../../../../apps/openmhd-mpi/examples/moving-owners-mpi.rs)
from solver `9a033e0c8d5b0440c229c282891ec1686e75a701`.
Use a fresh output directory and two physical cores per rank for the
four-rank trials. Use the same binary for the references and comparisons.

```bash
cargo build --manifest-path apps/openmhd-mpi/Cargo.toml --release --locked \
  --features large-geometry-budget --example moving-owners-mpi
exe="$PWD/apps/openmhd-mpi/target/release/examples/moving-owners-mpi"
export RAYON_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
opts=(--peers --sync-rows --compact-lloyd --owner-proofs --local-lloyd
      --local-sweeps --incident-supports --owner-columns)
"$exe" serial irregular mixed new end gas-reference forced
mpiexec -n 4 "$exe" 2 "${opts[@]}" irregular mixed new end gas-control assembly
opts+=(--owner-lloyd)
mpiexec -n 4 "$exe" 2 "${opts[@]}" irregular mixed new end gas-trial assembly
mpiexec -n 2 "$exe" 1 "${opts[@]}" irregular mixed new pending gas-pending assembly
mpiexec -n 4 "$exe" 2 "${opts[@]}" irregular mixed gas-pending end gas-resumed assembly
mpiexec -n 8 "$exe" 1 "${opts[@]}" irregular mixed new end gas-eight assembly
"$exe" serial --scaling wave switch new end wave-reference forced
mpiexec -n 4 "$exe" 2 --scaling "${opts[@]}" wave switch new end wave-trial assembly
```

For archived evidence use the current checkout. The
[REANA replay](test_owner_velocity.py) binds the
[original runner](../../../../../../tests/reference/m3_owner_lloyd/9a033e0c8d/lloyd_case.py.txt)
and [archive](../../../../../../tests/reference/m3_owner_lloyd/9a033e0c8d/reana.json.gz).
The Slurm [runner](dyadic.py) uses the source pin at
`b6b9fa1f7ad5a7ba794deb2d6910fbc7b088238b` and the
[replay](test_owner_lloyd.py) checks the
[two-node summary](../../../../../../tests/reference/m3_owner_lloyd/9a033e0c8d/summary.json).

```bash
d=benchmarks/m4/moving-bins/owners/scaling/compact
python3 -B "$d/test_owner_velocity.py" -v
python3 -B "$d/test_owner_lloyd.py" -v
```

The global ID and owner directory, ordered geometry summaries, accepted
mesh, synchronized fields and rollback parent still limit scaling.
The mixed window still requires fixed incidence. M3 remains open.
