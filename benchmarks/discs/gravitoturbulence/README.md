# A gas disc that stirs itself: results

The disc program holds the balance of cooling and stress that [Gammie (2001)](https://doi.org/10.1086/320631) derived.
Runs A and C pass this check in a window of ten cooling times. **Both failed it in the first, shorter window**, and
the finer run B passes it in the original window. **The resolution test fails.**
Changing from five to eight cells per initial scale height changes the mean
sound speed beyond the registered limit. None of the runs has a magnetic field.

The [protocol](PROTOCOL.md) fixes the setup and the limits. The equations are in section 8 of the
[paper](../../../paper/final/main.pdf).

| Run | Window | Stress / pressure | Expected | Off balance, limit 10% | Energy error, limit 5% | |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| A | 50 to 100 | 0.082 | 0.100 | 17.7% | 3.3% | **fail** |
| A, longer | 100 to 200 | 0.103 | 0.100 | 2.7% | 3.3% | pass |
| C | 50 to 100 | 0.034 | 0.050 | 31.3% | 3.6% | **fail** |
| C, longer | 100 to 300 | 0.051 | 0.050 | 2.2% | 3.0% | pass |
| D, with dust | 50 to 100 | 0.093 | 0.100 | no limit | no limit | – |
| B, finer mesh | 50 to 100 | 0.094 | 0.100 | 5.65% | 3.02% | pass |

Times are in units of 1 / Ω. One orbit is 6.28.

- **The longer window** was fixed after C had failed and before A had ended ([Amendment 1](PROTOCOL.md)).
- **Swings in run A.** After t = 100 the stress of the flow swings by up to half of the pressure within an orbit. It calms down
  after t = 175. The swings grow slowly, so the restart at t = 100 did not start them. Their cause is not known. The two halves of the window give
  0.105 and 0.101 of the pressure.
- **Dust in run D.** Its layer has a height of 0.25, against 0.57 for the gas. In single cells the dust reaches 0.38 of the gas density. No
  clump lasts. One cell is as thick as the dust layer, so this height is not resolved well.
  The [dust-layer study](../dust-layers/README.md) continued this run. The fit passed for three grain sizes, but the wider box failed the height and energy checks.

## Resolution at fixed cooling time

Use the original interval 50 ≤ Ωt ≤ 100 for both A and B. The registered
comparison divides the coarse value by the fine one. The stress ratios
are 0.0823 and 0.0943, a difference of 12.7% against 15%. The sound
speeds are 0.888 and 1.206 in units of the initial sound speed, a
difference of **26.4% against 10%**. The gas is also thicker on the
fine grid. Its mean height rises from 0.513 to 0.770 in units of H₀.
The peak cell density in that window rises from 12.1 to 17,949 in
code units. A peak in one cell cannot establish resolved fragmentation.

B ended at Ωt = 100 after 71,034 steps with 529,434 cells. It passed
the first balance check, so the protocol calls for no second window.
The saved history includes both parts of the [restart](PROTOCOL.md#change-of-the-program-during-run-b-26-december-2026).
All overlapping physical columns match through Ωt = 41.1, before the
averaging window. Only elapsed time differs on the last common line.
The reducer keeps the last sample at each repeated time. The 1,001 distinct
times run from zero to 100 at spacing 0.1. The uncompressed history has
SHA-256 `538e0cb351e35fa898b9539d2ea2346065db9a63640019ff174f169b2a85e406`.

## Output of the check

<!-- replay: python3 judge.py rows -->

```text
run a to t = 100: 130346 cells
  stress / pressure 0.0823 (expected 0.1000), of it gravity 0.70
  speed of sound 0.888, height 0.513, densest 12.1
  energy: 3.30e-02, limit 0.05: pass
  balance: 1.77e-01, limit 0.1: FAIL
  mass: 0.00e+00, limit 1e-09: pass
run b to t = 100: 529434 cells
  stress / pressure 0.0943 (expected 0.1000), of it gravity 0.44
  speed of sound 1.206, height 0.770, densest 17949.0
  energy: 3.02e-02, limit 0.05: pass
  balance: 5.65e-02, limit 0.1: pass
  mass: 0.00e+00, limit 1e-09: pass
run c to t = 100: 130346 cells
  stress / pressure 0.0343 (expected 0.0500), of it gravity 0.74
  speed of sound 0.910, height 0.535, densest 5.9
  energy: 3.60e-02, limit 0.05: pass
  balance: 3.13e-01, limit 0.1: FAIL
  mass: 0.00e+00, limit 1e-09: pass
run d to t = 100: 130346 cells
  stress / pressure 0.0926 (expected 0.1000), of it gravity 0.62
  speed of sound 0.970, height 0.574, densest 10.3
  height of the dust 0.248, largest ratio of dust to gas 0.38
resolution, stress: 0.127, limit 0.15: pass
resolution, sound: 0.264, limit 0.1: FAIL
FAIL or incomplete
```

<!-- replay: python3 judge.py rows --longer -->

```text
run a to t = 200: 130346 cells
  stress / pressure 0.1027 (expected 0.1000), of it gravity 0.63
  speed of sound 0.916, height 0.524, densest 17.4
  energy: 3.27e-02, limit 0.05: pass
  balance: 2.73e-02, limit 0.1: pass
  mass: 0.00e+00, limit 1e-09: pass
run b-long is not complete
run c to t = 300: 130346 cells
  stress / pressure 0.0511 (expected 0.0500), of it gravity 0.70
  speed of sound 0.917, height 0.536, densest 7.1
  energy: 2.95e-02, limit 0.05: pass
  balance: 2.17e-02, limit 0.1: pass
  mass: 0.00e+00, limit 1e-09: pass
```

`rows` holds the histories of the runs. The first 100 / Ω of `a-long` and `c-long` are runs A and C.

## Repeat

```sh
cd apps/openmhd-mpi
cargo build --release --example disc-mpi
mpirun -np 2 target/release/examples/disc-mpi 5 20 10 100 9.5 FOLDER 0.1 0.01
```

The numbers are cells per unit length, width, β, end, hours of the job, folder, stopping time and share of the dust. The last two are left out
for runs without dust.
