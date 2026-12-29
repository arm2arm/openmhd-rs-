# Cells of similar mass in the gas box: withdrawn

The limits are in [PROTOCOL.md](PROTOCOL.md) and were written before the first run. State of 29 December 2026.

**`refined-32` passed every limit that applies at 32³, and its gas is still wrong.** The mean temperature is half of that without refinement.
The limits did not test this at 32³. `refined-64` was stopped by hand at a = 0.40, when the cause was known. No new box uses `gas-refined`.

| At z = 0, 32³ | `refined-32` | Limit | Without refinement |
|---|---:|---:|---:|
| Energy equation, open part over kinetic energy | 1.66% | 2% | 0.15% |
| Total momentum over the sum of its sizes | 4.7e-14 | 1e-6 | 4.8e-14 |
| Change of the gas mass | 0 | 1e-10 | 0 |
| Power of all matter against the run with dark matter alone | 1.30% | 2% | 0.99% |
| Power of gas against dark matter, k < 0.4 h/Mpc | 4.93% | 5% | 2.73% |
| Repeated steps | 0 of 1 047 | 1% | 0 of 1 029 |
| Gas mass in cells outside 0.5 to 2 times the mean | 1.1% | 5% | |
| Mean temperature by mass, million K | **0.87** | none | 1.76 |
| Temperature of the median cell, million K | 0.049 | none | 0.120 |
| Temperature of the largest halo, million K | 10.7 | none | 13.8 |

Numbers: [refined-32.json](rows/refined-32.json), [history](rows/refined-32-history.tsv).

Refinement should hardly change the mean temperature. The public AREPO gives 2.22 million K with it and without it, from [the same first state](../arepo/PROTOCOL.md).

## The cause

Joining or splitting a cell gives its gas to other cell centres. That changes the potential energy of the box, although the gas itself stays where it is. On average the
energy rises. The program took it from the heat. A copy of the program that weighed the box before and after each change found this:

- Up to a = 0.29 it charged 1.6e7 for 645 joined and 778 split cells. The heat at that time is 2.9e7 with refinement and 4.0e7 without.
- The potential energy had in fact risen by 1.8e7.

The gas then falls back and moves faster. At z = 0 its kinetic energy is 29% higher than without refinement, and the heat is 51% lower.

**Leaving the charge out is no cure.** The mean temperature is then 2.18 million K. But the box gains energy from nothing, 1.92% of the kinetic energy by z = 0, which is a quarter of
all heat. The power of the gas misses its limit with 5.3%. ([uncharged-32.json](rows/uncharged-32.json))

**Too many cells change.** This run joined 16 905 cells and split 15 014, with 32 768 cells at the start. Without refinement the cells of this program end between 0.02 and 18 times the mean mass,
those of AREPO between 0.14 and 3.1. The program steers a site towards the centre of its cell whenever it is off by more than about a quarter of the radius. Vogelsberger et al. (2012, MNRAS 425,
3024) describe that rule: it moves the mesh away from dense regions, and cells there become heavy. They steer only cells whose widest face is seen from
the site under a large angle. That rule comes next.
