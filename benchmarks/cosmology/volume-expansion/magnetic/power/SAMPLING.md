# Is the nonmonotone long-force error sensitive to particle sampling?

Registered 29 December 2026 UTC after collecting the baseline long
guide cases through n = 12. On the four-step clock the gas–particle
work residual changes from +2.056e−11 at n = 6 to −9.739e−11 at n = 12.
The gas self term decreases in magnitude. A coarsely sampled particle
lattice supplies additional short waves. Test sensitivity to that
sampling without filtering the force or modifying the magnetic update.

Use the [same long interaction and limits](PROTOCOL.md). Repeat the
n = 12 four-step guide run with 27 particles on the new binary.
Require each recorded interaction work, binding term, total defect,
field fundamental, surface diagnostic and divergence peak to agree
with the first long run within 1e−14 absolute. Require all example
controls including the new checkpoint and particle-inventory control,
and all new reader tests with the original power reader, before the
comparison. Require the previous long guide arithmetic and physical
checks. The separate TreePM n = 6 measurement is independent of
this long-only sensitivity test.

After the repeat passes, use 15 × 3 × 3 live particles with the same
continuous displacement evaluated at j/15 along x and particle mass
MD/135. This samples every second PM node in x before displacement.
Use the same transverse coordinates and integrated gas cells, same
G, grid, expansion, pressure and guide. Compare n = 3, 6, 12 and 24
at 2 and 4 steps. No changes to the kicks, energy source or time
interval. The extra particles also change the point-pair energy and
motion. Report all three interaction defects, the induction response,
temporal differences and restart checks. Require the absolute cross
residual and absolute total defect to decrease from 6 to 12 and from
12 to 24 on both clocks, and to be smaller at 12 than with 27 particles,
to support sampling as a remedy for this reversal. Report failed tests.
This does not require the n = 3 result to improve. The smooth law
excludes short-range terms. It cannot repair the full 27-particle
TreePM defect or establish broad energy convergence.

Use the [same build and REANA workflow policy](REPLAY.md), one CPU
and thread, 2 GiB for Rust, 1 GiB for Python. Give each independent
case its own workflow and submit each group concurrently.

    ./solver TEST --exact --nocapture
    python3 -B test_sampling.py Sampling.test_NAME -v
    timeout 900 ./solver power long guide 12 4
    timeout 900 ./solver power dense guide N STEPS
    python3 -B sampling.py sampling-rows repeat|all
