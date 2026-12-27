# Local entropy falls before the first crossing

At the last recorded time before the cold fold, the two 32³ runs on
the finer clock had **11.36% and 16.10% of the gas mass below its
initial entropy**. Both had rising central and mean entropy. The
strongest post-fold pressure drops were too close to a boundary of
each half-box for a two-sided jump measurement. The shock location
remains unresolved.

This [replay](profile_replay.py) covers the original unpaired
[integrated-layer histories](../RESULTS.md#spatial-comparison-at-fixed-softening).
The [measurement plan](PROTOCOL.md) separates the cold map's fold
at a = 0.4 from the measured particle reversal, gas heating and the
spatial evidence for a shock. The later [first-step viscosity
trial](../entropy-viscosity/PROTOCOL.md) has no post-fold trajectory
in this comparison.

## Same time, different gas sampling

The table uses the 384-interval clock at step 196, a = 0.3990756424.
The coarser clock records the same epoch at step 98. K is p/ρ^(5/3),
R is K divided by its initial value, and L is the mass-weighted
mean of log R in units of cᵥ. The thermal ratio compares total heat
with the adiabatic minimum at the measured densities. The last column
uses the original 10⁻¹⁰ tolerance.

| Face policy | N | Central R | Minimum R | L | Thermal ratio | Mass below bound |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Drift | 8 | 0.43026 | 0.43026 | −0.40444 | 0.61104 | 55.53% |
| Drift | 16 | 1.16578 | 1.01920 | +0.12375 | 1.14982 | 0% |
| Drift | 32 | 1.09857 | 0.85848 | +0.02932 | 1.05344 | 11.36% |
| Limited linear | 8 | 0.32747 | 0.32747 | −0.59054 | 0.51257 | 73.47% |
| Limited linear | 16 | 1.14859 | 1.00285 | +0.11193 | 1.13643 | 0% |
| Limited linear | 32 | 1.08229 | 0.96357 | +0.03687 | 1.05586 | 16.10% |

At 32³ the positive and negative contributions to L were +0.04666
and −0.01734 for Drift, and +0.04266 and −0.00579 for limited linear.
The worst *earlier* loss on each of these runs occurred in plane 14.
The table gives cumulative terms in R−1 at that location and time.
The kick column compares gravitational work on transported mass
with the kinetic energy of the two applied impulses.

| Policy | a | R | Hydro | Work minus kicks | Potential curvature |
| --- | ---: | ---: | ---: | ---: | ---: |
| Drift | 0.379571 | 0.85095 | −0.01712 | −0.12694 | −0.00500 |
| Limited linear | 0.375069 | 0.95262 | +0.03482 | −0.07621 | −0.00598 |

The 16³ Drift minimum had already reached 0.94196 at a = 0.28438
and recovered by the tabulated snapshot. Fixed-plane entropy
includes mass exchange and numerical mixing. Its change alone cannot
measure irreversible heating of a gas parcel.

At matched volumes, refining 16³ to 32³ on the finer clock changed
the density profiles by 0.240% and 0.138% of mean density for Drift
and limited linear. The corresponding mass-weighted absolute
differences of log R were 0.09919 and 0.07511. Halving the time step
at 32³ changed log R by only 0.0001763 and 0.0001698 in the same norm.
Both species change spatial resolution together. The original spatial
and time comparisons do not distinguish particle from gas sampling.

## No supported jump measurement

The first particle reversal on the finer clock occurred at a = 0.44644
and 0.44640 at 16³ and 0.43681 and 0.43679 at 32³. Immediately before
the sampled 32³ reversals, central R was already 1.14880 and 1.14525.
The earlier rise precludes using this reversal as a clock for the
onset of gas heating.

All **1,323 accepted snapshots after a = 0.4** lacked room for the
chosen one-sided estimates on both halves of the box. This includes
1,128 snapshots in eight complete 16³ and 32³ histories and 195
snapshots in four truncated 8³ histories. At a = 0.625 in every
complete history, the largest outward log pressure drop was one plane
from the centre. Its two positions were 0.4375 and 0.5625 at 16³,
and 0.46875 and 0.53125 at 32³. These are pressure-gradient locations.
Only one interior plane separates each from the symmetry centre.
Excluding the plane touching the candidate leaves no independent
downstream plateau. The Rankine–Hugoniot consistency checks could
therefore be applied to **zero** measured candidates. No shock speed,
jump or converged shock position can be inferred here.

All four 8³ runs stopped on loss of pressure. Limited linear at 8³
stopped before the central labels reversed. The four complete 16³
runs failed final central heating. The four 32³ runs passed their
registered endpoint checks and still lost entropy locally. All twelve
original histories retain a local loss somewhere in time.

## Reproduce the measurements

Run from the repository root with Python 3 and NumPy. The synthetic
checks use only the standard library and run separately on REANA.

```sh
d=benchmarks/cosmology/coupled-box/shock-profile
python3 -B -m unittest discover -s "$d" -p 'test_*.py' -v
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -B "$d/profile_replay.py" > measured.json
```

The [report](results.json) contains both clocks, original archive hashes,
all source terms, counts by side, last accepted states and matched
comparisons. The maximum error in the original [Fourier accounting
identities](../slurm/HEAT.md#identify-the-local-loss) was 1.47 × 10⁻¹²
or smaller. Doubling the number of positive modes changed the cumulative
contributions by less than 9.81 × 10⁻¹⁴. Allow floating-point roundoff
across Fourier library builds. Successful reduction verifies the
historical measurements. All physical failures stay in force.

All seven [independent REANA tests](rows/provenance.json) passed on
27 December 2026 UTC. They include a known Mach-two jump under
reflection and boosts and rejection of an unresolved pressure drop.
