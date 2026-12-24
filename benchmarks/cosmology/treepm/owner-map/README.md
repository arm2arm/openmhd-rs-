# Who computes which particles

A small demonstration of the load balance of the rank-owned TreePM solver, and the source of two figures of the paper.
It is an illustration, not a registered test, and it does not measure speed.

32³ dark matter particles in a box of 50 Mpc/h go from z = 9 to 0. The eight ranks are threads of one laptop process that
exchange messages as MPI ranks do. The solver itself is the one used on the cluster. It counts work instead of measuring time, so
the borders do not depend on the computer.

```
python3 start.py                                                  # writes ic.bin
cargo run --release -p cosmology --example owner-map -- 8 ic.bin run8.bin
cd paper/final && python3 figures/make_balance.py RUN8            # path of run8.bin
```

| Way of dividing the box | Busiest rank at z = 0, work over mean | Largest in 72 steps |
|---|---:|---:|
| Equal volume | 1.93 | 1.94 |
| Equal number of particles | 1.57 | 1.60 |
| Measured work, as in the solver | 1.05 | 1.07 |

- **The curve.** `make_balance.py` computes the Peano–Hilbert curve again, independently of the Rust code. In all 72 steps every rank
  owns one unbroken stretch of it. Two particles of one step are off by one place, because the file stores positions
  in single precision.
- **The last row is measured** by the solver, over all force calculations of a step.
- **The first two rows are computed afterwards** from the work of each particle, which is saved for each kind of substep. This finds
  92 to 100% of the work that the solver counted. These rows do not include the extra waiting between substeps.
- Runs on 2, 4 and 8 ranks gave the same particle positions in every saved frame.
