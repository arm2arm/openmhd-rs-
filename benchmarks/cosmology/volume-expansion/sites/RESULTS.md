# Rebuilding the gas sites improves the particle force

All 14 [short histories](PROTOCOL.md) passed their engineering and
sampling checks on 27 December 2026 UTC. On the expanding trajectory
the largest mass-weighted RMS error in the dark matter acceleration
at the finest sampling was **1.80 × 10⁻⁷ with fresh sites and
1.88 × 10⁻⁶ with retained sites**. Both methods used the same number
of sites. The difference arose even though the largest relative
volume change was only 1.26 × 10⁻⁴.

This completes the C2 sampling measurement for continuously deforming
product cells with reciprocal short forces on a common clock. The
study covers four steps on 27 gas cells and 27 particles, zero field,
a unit periodic cube, G = 1 and a 30³ PM grid. It includes a fixed
background and Einstein–de Sitter expansion from a = 1/4. The
[earlier split and merge study](../../../m4/adaptation/volume/remap/sampling/RESULTS.md)
used PM alone. Edits during expansion, general cell shapes, collapse
and longer histories remain untested here.

## Same-state comparisons

The two integrated controls reproduced all 5,880 archived state
scalars exactly. At each opening and closing kick we evaluated six
site choices on the same state and compared each with the refined
volume force. The reciprocal short field was unchanged by sampling.
Refining the short integral itself changed the acceleration by at
most 2.45 × 10⁻¹⁵ in vector norm and binding by at most 5.43 × 10⁻¹⁹
over all 112 kick states, including the live trajectories.

Each entry is the maximum over eight kicks of the mass-weighted RMS
vector error in box acceleration units on the integrated trajectory.
The two backgrounds agree to the precision shown except where listed.

| Site choice | Points per tetrahedron | Fixed gas | Fixed particles | Expanding gas | Expanding particles |
|---|---:|---:|---:|---:|---:|
| Fresh | 4 | 1.38925e−4 | 7.84363e−5 | 1.38925e−4 | 7.84363e−5 |
| Fresh | 32 | 3.74319e−6 | 3.96675e−6 | 3.74318e−6 | 3.96675e−6 |
| Fresh | 256 | 2.29933e−7 | 1.79668e−7 | 2.29931e−7 | 1.79668e−7 |
| Retained | 4 | 1.38925e−4 | 7.93212e−5 | 1.38925e−4 | 7.93211e−5 |
| Retained | 32 | 3.98157e−6 | 4.76663e−6 | 3.98155e−6 | 4.76662e−6 |
| Retained | 256 | 3.88897e−7 | 1.88408e−6 | 3.88888e−7 | 1.88404e−6 |

All 64 registered fresh refinements decreased the error. All 64
retained comparisons did too. The eight kicks per trajectory visit
five distinct states. Each closing state repeats at the next opening
except the final one. Identical site digests and accelerations at
those boundaries were required.

## Live trajectories

Applying each sampled acceleration to both species changed the
subsequent histories. Comparing the RMS errors on the live and
integrated trajectories at matching times changed the values by
at most 4.41 × 10⁻¹². The [full record](results.json) includes
the ordinary RMS, maximum vector norm and mass-weighted RMS at
every kick, all per-owner impulse bounds reduced to their maximum,
and the measured state differences.

For the finest rule the table compares the maximum over owners of
Σ Kᵢ ‖δgᵢ‖ to the actual maximum final change in canonical velocity
q relative to the integrated run. The sum bounds the accumulated
force error on a specified trajectory. It does not bound the response
of a different trajectory.

| Background | Rule | Gas sum | Gas Δq | Particle sum | Particle Δq |
|---|---|---:|---:|---:|---:|
| Fixed | Fresh | 2.4500e−10 | 2.4484e−10 | 2.1600e−10 | 2.1600e−10 |
| Fixed | Retained | 2.9504e−10 | 2.8269e−10 | 1.1548e−9 | 1.1541e−9 |
| Expanding | Fresh | 6.1266e−11 | 6.1227e−11 | 5.4012e−11 | 5.4012e−11 |
| Expanding | Retained | 7.3784e−11 | 7.0696e−11 | 2.8878e−10 | 2.8861e−10 |

Across all levels, maximum final position changes were below
8.59 × 10⁻¹¹ for gas and 4.80 × 10⁻¹¹ for particles. The gas
fundamental amplitude ratio changed by at most 3.23 × 10⁻⁹.
All 14 midpoint restarts reproduced the remaining samples and
checkpoint bytes with the original sampling rule reconstructed.

The maximum sampled net force was 5.91 × 10⁻¹⁹ or less. Cumulative
mass and kick-work errors stayed below 3.54 × 10⁻¹⁸ and 4.50 × 10⁻¹⁹.
The endpoint ledger closed to within 2.04 × 10⁻¹⁹. The signed defect
remained positive, from 5.317 to 5.891 × 10⁻¹⁰ at fixed scale and
1.333 to 1.476 × 10⁻¹⁰ during expansion. These diagnostics use
integrated binding on each trajectory. They leave the gas work
and shock-heating questions open.

## What causes the error?

The [independent reconstruction](SPLIT.md) recovered all 120
distinct boundary and rule combinations to within 8.52 × 10⁻¹⁶
in vector norm. The particle gather is identical in both methods.
Its full error relative to the base force therefore comes from
placing gas mass on the grid. For the finest fresh rule at the
last expanding boundary the deposition and gathering contributions
to the gas acceleration had RMS magnitudes 4.066 × 10⁻⁸ and
1.899 × 10⁻⁷. For retained sites they rose to 3.257 × 10⁻⁷ and
4.810 × 10⁻⁷. Their cross term was negative in the retained case.
The [signed decomposition](split.json) keeps that cancellation.

## Memory and replay

The three rules used 2,592, 20,736 and 165,888 gas sites. The
corresponding array payloads were 669,600, 5,314,464 and 42,473,376
bytes per rule, including particle stencils. The highest Linux peak
resident set was 64,876 KiB including the solver, reference work,
multiple rules and buffers. Refined work reached 156,755,614 charged
evaluations per field. The slowest run took 333.57 seconds.

The [30 receipts](rows/provenance.json) include ten example tests,
six reader tests and fourteen trajectories on REANA. The release
solver came from `eeba8610f0`. From this directory use

```sh
python3 -B compare_sites.py rows --through expanding | cmp - results.json
```

The byte comparison uses CPython 3.9.6. A second replay with CPython
3.12.13 reproduced the decisions. The two versions differ slightly in
vector norms. Eight reported differences of near-unit amplitude
ratios missed an initial 10⁻¹⁶ absolute replay bound, by rounding
of up to 4.44 × 10⁻¹⁶ in the reported value. The [portable replay](../../../roadmap-20261227/replay_recent.py)
allows two units in the last place at one for these differences only.
All physical decisions are still checked exactly. The [separate
reconstruction](SPLIT.md) requires NumPy and has ten additional
reader controls.
