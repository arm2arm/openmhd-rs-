# Short dark clocks in an expanding gas box

The two outer steps of a 4,096-cell, 4,096-particle test each used 2,047
dark particles on the outer clock, 2,047 on half steps and two on eighth
steps. A three-rank MPICH run, its continuation on two ranks and the
serial run produced the same final checkpoint bytes. The one-bin control
reproduced the ordinary shared step exactly. See the [registered
protocol](PROTOCOL.md), [measured values](results.json) and [REANA
receipts](workflows.json).

The separate [thermal G3 replay](../stars-clocks/README.md) exercises the
same clock with live star formation.

## Using the clock

Call `Universe::step_dark_blocks(end, eta, maximum_bin)` in place of one
`Universe::step(end)`. It returns global bin populations, scheduled short
pair half-kicks and the finest number of drifts. In the serial `cosmic-box`
and distributed `cosmic-box-mpi` examples, append `--dark-blocks 0.0001 8`
to a `gas`, `gas-flow` or `gas-collapsing` command. Use the same options on
restart. The driver records the clock alongside the mesh motion in
`motion.txt`. Existing plain motion files select the shared clock.

The outer step still obeys the gas and total-gravity limits. At each
synchronization the dark-only TreePM force selects the smallest bin b
satisfying

    Δln(a) / 2ᵇ ≤ H(a_end) sqrt(2 η ε a_start³ / |g_dark|).

Here ε is the comoving softening. A pair follows its faster member and
its impulses are reciprocal. Only short dark self-gravity receives the
extra kicks, with the two coarse weights subtracted at the endpoints.
The [rank-owned solver](../../../crates/cosmology/src/domain/evolve.rs)
retains its existing active imports and returns particles to the
[gas-box interface](../../../crates/galaxy-sim/src/cosmic/block_clock.rs),
which exchanges them back to their catalogue owners. Insufficient depth
fails before the box changes. After an error in the subsequent hydro or
joint gravity solve, resume from a synchronized checkpoint.

## What changed numerically

The table gives absolute vector RMS errors per object against 32 shared
steps. Positions use minimum-image distances. The driver uses Mpc/h,
10¹⁰ solar masses/h and canonical velocities a v_pec in km/s.

| Clock | Dark position | Dark velocity | Gas mass | Gas momentum |
| --- | ---: | ---: | ---: | ---: |
| 2 shared | 7.758e−9 | 2.935e−5 | 1.248e−5 | 8.075e−5 |
| 2 with blocks | 1.346e−7 | 6.324e−6 | 1.248e−5 | 8.069e−5 |
| 4 with blocks | 1.949e−9 | 5.757e−7 | 1.192e−5 | 5.812e−5 |

**The two-step dark position error grew** even as dark velocity improved.
Halving the outer interval reduced all four errors. Gas mass changed
little between the two coarsest schedules. In the adaptive two-step case
both species kept their initial total mass to the reported precision,
the relative momentum change was 6.35e−17 and all thermal energies stayed
positive. The two outer intervals span a = 0.24505 to 0.25505 and meet
at the normal a = 0.25 output. This checks restart at that boundary only.

Every outer step requires an additional dark mesh solve for bin selection
and a dark tree. No speedup or strong-scaling result follows. The gas
advances on its existing Courant schedule. The fixture has no magnetic
field, source terms, adaptation of the cell count or mid-block saves.

## Reproduction on REANA

The [runner](run.py) builds the same starting binary snapshot in each
workflow. Follow the [build metadata and individual commands](workflows.json).
Use the locked release examples with LTO off and 16 codegen units. In
each fresh workflow provide the example executable as `./solver`, set
`RAYON_NUM_THREADS=1` and use one thread for each numerical library.
Run `python3 -B run.py CASE`. Keep `restart.bin` and `clocks.txt` as
`CASE.bin` and `CASE.txt` for the reduction.

1. Run the three `galaxy-sim --test cosmic_blocks` controls separately.
2. Submit `shared`, `coarse`, `active`, `half`, `fine` and `mpi` concurrently.
   Use the MPI executable and MPICH 5.0.3 for `mpi` (three ranks).
3. Pass its `mid.bin` unchanged into `resume` (two ranks) and `mismatch`
   (serial). The latter must refuse a clock change and preserve the file.
4. In a separate job stage the seven successful endpoints and reports,
   [compare.py](compare.py) and [run.py](run.py). Run
   `python3 -B compare.py` to reproduce [results.json](results.json).

The halved and fine schedules use intermediate CLI targets and reload
the state between targets. Their step counts describe the physics
integration only. The receipts also include five existing pure TreePM
checks and two shared and divided gas regressions.
