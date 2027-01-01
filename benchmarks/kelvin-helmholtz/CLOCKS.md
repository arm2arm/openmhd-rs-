# D · Individual timesteps

[Gas::prepare](../../crates/galaxy-sim/src/gas.rs) takes the minimum
Courant time over the domain. Gas::step accepts one dt and advances all
gas cells together. The movies use a continuously recalculated common
step, shortened at outputs. The spatial edits in C change the number
of cells, independently of the clock.

The separate [moving local solver](../../crates/mhd-vector-pot/src/moving3/local_steps.rs)
uses MAX_BIN = 3, hence at most four dyadic levels. [MovingSteps3](../../crates/mhd-vector-pot/src/moving3/local_steps/moving.rs)
selects bins and velocities at synchronization. [AdaptiveSteps3](../../crates/mhd-vector-pot/src/moving3/local_steps/moving/adaptive.rs)
wraps that schedule and supports split and merge at synchronized boundaries.
We held the cell inventory fixed to isolate the clocks.

## Measured cost

We used Rust release mode with six Rayon workers on the Mac.
The [pilot](clocks/main.rs) starts the same smooth, unmagnetized shear on
8 × 8 × 4 cells in a periodic 1 × 1 × 0.5 box. A single interval has
width 1/1024, i.e. h/128. Equal fine steps are half that width. The
mixed run imposes this shorter cap on 88 of the 256 cells, using the
integer predicate in the driver. This deliberately exercises two bins.
We timed only the advances, summing event.committed_cells, including
the intermediate fine commits.

The **fluid-following** pilot returned NeedsEvent before the first
commit (1.413 s including setup). This is a demand for a separate
topology certificate, not a gas solution. An earlier 6 × 6 × 3 pilot
with width 1/768 returned NeedsEvent for the fluid case (0.351 s) and
“quadratic fit support changed on smooth path” in both rigid runs
(0.096 s mixed, 0.080 s equal coarse, including setup). The 8 × 8 × 4
dyadic lattice allowed a complete **rigid translation** control with
mesh velocity (0.125, 0, 0).

| Rigid control | Updates | Seconds | M at 1/1024 |
|---|---:|---:|---:|
| Equal coarse | 256 | 0.102959 | 0.009963564776359 |
| Equal fine | 512 | 0.200179 | 0.009963564920431 |
| Individual | 344 | 0.370256 | 0.009963564641653 |

Relative to equal fine, the mixed run saved 168 commits (32.8%) and
changed M by −2.79e-10. It took 1.85 times as long. A single interval
on eight cells across cannot establish a growth rate.

At 64 × 64 × 4, linear scaling in cell count gives a factor of 64.
At h/128 we would need 12,288 synchronized intervals through t = 1.5.
That gives 80.9 hours mixed and 43.7 hours equal fine at measured
throughput. Even the rigid path exceeds the 12-hour single-job limit
in this estimate. It is an extrapolation from one interval on a different
machine, with no assumed parallel speedup or event cost. Under the
[registered cost rule](MOVING_PROTOCOL.md) we stopped at the pilot.
There is no full individual-clock growth comparison.

```sh
cd clocks
cargo build --release --locked
export RAYON_NUM_THREADS=6
target/release/timing fluid mixed  # expected NeedsEvent
target/release/timing rigid equal
target/release/timing rigid fine
target/release/timing rigid mixed
```
