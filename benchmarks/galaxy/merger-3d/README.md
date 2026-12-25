# Three-dimensional galaxies with star formation and feedback: results

25 December 2026. [PROTOCOL.md](PROTOCOL.md) fixes the tests and limits.
**The gas, gravity and star formation tests pass, and one galaxy keeps its disk
for 1 Gyr at both resolutions.** Two such galaxies
then merge within 2.5 Gyr, with a burst of star formation, at both resolutions. The gas has **no
magnetic field**.

## Tests of the parts

| Test | Result | Limit |
| --- | --- | --- |
| Uniform moving gas, largest error | 6.0e-9, 2.4e-9 with half the step | 1e-3 and falling |
| Sound wave, order on the finest pair | 2.11 | ≥ 1.8 |
| Rotating vortex, order on the finest pair | 2.49 | ≥ 1.5 |
| Shock tube, density error at 64 cells | 1.47%, order 0.79 | ≤ 3%, order ≥ 0.7 |
| Same tube in motion | 1.47% | within 10% of the one at rest |
| Point explosion, shock radius | 0.390, exact 0.374 | within 5% |
| Collapse of a cold sphere, 10⁴ cells: energy change | 1.21% | ≤ 2% |
| Same collapse, 8×10⁴ cells | 0.17% | ≤ 1% |

A restarted run is identical, and mass and metals are conserved to 1e-10
(`crates/galaxy-sim/tests/system.rs`). Two gas tests and the first collapse
failed at first. The amendments in the protocol say what changed in the program.

## One galaxy for 1 Gyr

Revision `1e2d0168`, one node with 48 cores. `Standard` has 20,000 gas cells and
255,000 particles at the start, and `fine` four times as many.

| Largest change within 1 Gyr | Standard | Fine | Limit |
| --- | ---: | ---: | ---: |
| Half-mass radius of the old stars | 4.9% | 4.6% | 20% |
| Half-mass height of the old stars | 44% | 8.5% | 50% |
| Net over absolute momenta | 3.8e-7 | 1.1e-7 | 1e-3 |

| Without a limit | Standard | Fine |
| --- | ---: | ---: |
| Star formation, 0.0–0.1 Gyr, solar masses per year | 6.08 | 6.28 |
| Star formation, 0.4–0.5 Gyr | 3.26 | 3.69 |
| Star formation, 0.9–1.0 Gyr | 1.90 | 2.08 |
| New stars, billion solar masses | 3.44 | 3.76 |
| Energy that cooling and stars do not explain | 0.06% | 0.02% |
| Steps | 2,616 | 3,771 |
| Run time, hours | 1.1 | 5.6 |

The fine galaxy forms 9% more stars. Two resolutions do not show convergence.

## Two galaxies merge

Two copies of the standard galaxy meet on a parabolic orbit. The run has no limit
to pass. It is compared with the same galaxy alone, counted twice.

| Event | Time, Gyr | Result |
| --- | ---: | --- |
| First pass | 0.28 | 15 kpc |
| Star formation after the first pass, largest | 0.59 | 7.6 solar masses per year, 1.42 times the control |
| Second and third pass | 1.55, 1.74 | 2.6 and 2.2 kpc |
| Star formation between the passes, smallest | 1.60 | 1.0 solar masses per year, half of the control |
| Centres stay within 1 kpc | 1.80 | |
| **Starburst** | 1.88 | **13.8 solar masses per year, 8.8 times the control** |
| End of the run | 2.50 | 1.2 solar masses per year, 1.17 times the control |

In the burst 95% of the young stars lie within 2 kpc of the centre. At the end the pair
has formed 13.1 billion solar masses of stars and the control 9.9 billion.

## The same merger with four times as many cells and particles

The finer merger starts with 362,382 cells and 2,040,000 particles instead of 92,667 and
510,000. It ran with revision `b0af0c92`. The control is the standard
galaxy in both columns, because the fine galaxy was only followed for 1 Gyr.

| | Standard | Finer |
| --- | ---: | ---: |
| First pass | 15 kpc at 0.28 Gyr | 14 kpc at 0.28 Gyr |
| Second pass | 2.6 kpc at 1.55 Gyr | 2.6 kpc at 1.58 Gyr |
| Centres stay within 1 kpc | 1.80 Gyr | 1.82 Gyr |
| Peak of the starburst, solar masses per year | 13.8 at 1.88 Gyr | 16.8 at 1.85 Gyr |
| Peak over the control | 8.8 | 10.3 |
| Time above half of the peak | 1.82–2.03 Gyr | 1.83–1.91 Gyr |
| Stars formed from 1.8 to 2.1 Gyr, billion solar masses | 2.66 | 2.33 |
| New stars after 2.5 Gyr, billion solar masses | 13.1 | 13.6 |
| Star formation at the end, solar masses per year | 1.17 | 1.28 |
| Energy that cooling and stars do not explain | 0.08% | 0.07% |

**The orbit and the total mass of new stars hardly depend on the resolution: they differ by
0.03 Gyr and 4%.** The shape of the burst does depend on it. The finer burst is
22% higher but less than half as long, and forms 12% fewer stars. Two resolutions do
not show convergence, and the peak could rise further with a third.

## The disk of the standard galaxy thickens

The height of the standard galaxy comes close to its limit after 1 Gyr. The same
galaxy continued alone to 2.5 Gyr as the control of the merger, and its height
then grew by up to 80%. The limit is registered for 1 Gyr only, but
`summary.py rows/control-1.tsv` reports this run as `FAIL`. The fine galaxy thickens
five times less within 1 Gyr. This points to too few particles as the cause. The thickness of disks
in the standard merger is therefore not a result.

## What this does not show

- Agreement with AREPO or with observed galaxies.
- Anything about magnetic fields. Stage M2d of the
  [merger plan](../../../docs/GALAXY_MERGER_PLAN.md) is open.
- Galactic winds, metal cooling, an ultraviolet background or black holes. The runs have none.
- Individual clocks or several processes. All matter shares one step on one node.
- A converged starburst.

## Output of the check

<!-- replay: python3 summary.py rows/alone-1.tsv rows/alone-2.tsv -->

```text
rows/alone-1.tsv: 1.000 Gyr in 2616 steps, 3800 s in the last job
  largest change of half-mass radius of the old stars: 0.0486 (limit 0.2) pass
  largest change of half-mass height of the old stars: 0.44 (limit 0.5) pass
  largest change of net over absolute momenta: 3.82e-07 (limit 0.001) pass
  largest change of metals without those of new stars: 0 (limit 1e-07) pass
  largest change of gas and new stars: 1.08e-08 (limit 1e-07) pass
  stars formed: 0.3437e10 solar masses, 37.2% of the gas
    0.0-0.1 Gyr: 6.08 solar masses per year
    0.1-0.2 Gyr: 5.19 solar masses per year
    0.2-0.3 Gyr: 4.38 solar masses per year
    0.3-0.4 Gyr: 3.70 solar masses per year
    0.4-0.5 Gyr: 3.26 solar masses per year
    0.5-0.6 Gyr: 2.84 solar masses per year
    0.6-0.7 Gyr: 2.50 solar masses per year
    0.7-0.8 Gyr: 2.25 solar masses per year
    0.8-0.9 Gyr: 2.06 solar masses per year
    0.9-1.0 Gyr: 1.90 solar masses per year
  energy not explained by the ledger: +0.06%; added by the floor: 0.04%
  cell steps without cooling: 2, clouds mixed: 2295949
  VERDICT pass
rows/alone-2.tsv: 1.000 Gyr in 3771 steps, 6486 s in the last job
  largest change of half-mass radius of the old stars: 0.0465 (limit 0.2) pass
  largest change of half-mass height of the old stars: 0.085 (limit 0.5) pass
  largest change of net over absolute momenta: 1.14e-07 (limit 0.001) pass
  largest change of metals without those of new stars: 0 (limit 1e-07) pass
  largest change of gas and new stars: 1.08e-08 (limit 1e-07) pass
  stars formed: 0.3760e10 solar masses, 40.6% of the gas
    0.0-0.1 Gyr: 6.28 solar masses per year
    0.1-0.2 Gyr: 5.46 solar masses per year
    0.2-0.3 Gyr: 4.74 solar masses per year
    0.3-0.4 Gyr: 4.12 solar masses per year
    0.4-0.5 Gyr: 3.69 solar masses per year
    0.5-0.6 Gyr: 3.22 solar masses per year
    0.6-0.7 Gyr: 2.85 solar masses per year
    0.7-0.8 Gyr: 2.56 solar masses per year
    0.8-0.9 Gyr: 2.28 solar masses per year
    0.9-1.0 Gyr: 2.08 solar masses per year
  energy not explained by the ledger: +0.02%; added by the floor: 0.01%
  cell steps without cooling: 11, clouds mixed: 5973930
  VERDICT pass
```

<!-- replay: python3 merger.py rows/merger-1.tsv rows/control-1.tsv rows/merger-1-centres.tsv -->

```text
2.50 Gyr in 11934 steps
  closest pictures: 14.6 kpc at 0.28 Gyr, 2.6 kpc at 1.55 Gyr, 2.2 kpc at 1.74 Gyr
  within 1 kpc for good from 1.80 Gyr
  largest rate over two isolated galaxies before 1 Gyr: 1.42 at 0.59 Gyr, 7.60 solar masses per year
  smallest rate over two isolated galaxies before 1 Gyr: 0.99 at 1.00 Gyr, 3.59 solar masses per year
  largest rate over two isolated galaxies after 1.5 Gyr: 8.75 at 1.88 Gyr, 13.76 solar masses per year
  smallest rate over two isolated galaxies after 1.5 Gyr: 0.50 at 1.60 Gyr, 1.00 solar masses per year
  largest share of young stars within 2 kpc: 95.4%
  at the end: 1.17 solar masses per year, 1.17 of two isolated galaxies
  new stars: 1.312e10 solar masses, two isolated galaxies 0.986e10
  net over absolute momenta: 9e-06; metals: 0; energy not explained by the ledger: +0.08%
```

<!-- replay: python3 merger.py rows/merger-2.tsv rows/control-1.tsv rows/merger-2-centres.tsv -->

```text
2.50 Gyr in 21323 steps
  closest pictures: 14.4 kpc at 0.28 Gyr, 2.6 kpc at 1.58 Gyr, 0.9 kpc at 1.76 Gyr, 1.0 kpc at 1.80 Gyr
  within 1 kpc for good from 1.82 Gyr
  largest rate over two isolated galaxies before 1 Gyr: 1.56 at 0.60 Gyr, 8.10 solar masses per year
  smallest rate over two isolated galaxies before 1 Gyr: 1.04 at 0.07 Gyr, 11.92 solar masses per year
  largest rate over two isolated galaxies after 1.5 Gyr: 10.31 at 1.85 Gyr, 16.76 solar masses per year
  smallest rate over two isolated galaxies after 1.5 Gyr: 0.32 at 1.63 Gyr, 0.62 solar masses per year
  largest share of young stars within 2 kpc: 97.6%
  at the end: 1.28 solar masses per year, 1.27 of two isolated galaxies
  new stars: 1.361e10 solar masses, two isolated galaxies 0.986e10
  net over absolute momenta: 4.8e-06; metals: 0; energy not explained by the ledger: +0.07%
```
