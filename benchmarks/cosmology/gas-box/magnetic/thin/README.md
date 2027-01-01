# A more local curl improves thin gas but destabilizes the box

**Rejected on 1 January 2027.** Newton 8168 stopped at 32³ before
z = 0. The original magnetic-pressure guard tripped. The last saved
state is at a = 0.4 (z = 1.5). No fine run was admitted. There are
no candidate endpoint verdicts. The [original results](../README.md)
and [protocol](../PROTOCOL.md) stand. Both the carried-field problem
and the separate mhd-vector-pot roadmap question remain open.

## Where the original field first departs

We used the [registered diagnostics](DIAGNOSTICS.md) on the original
32³ history. A uniform comoving seed along z contributes one unit.
In expanding voids the curl of the periodic potential must cancel much
of that unit. The original quadratic fit uses two rings of gas cells
with weak distance weighting, out to four cell widths. It averages
over gradients that matter to the cancellation.

At z = 20 the sub-mean bin already differs slightly. The 0.1–0.32
bin exceeds a factor 1.25 against the frozen estimate at z = 5, with
only four native cells and no AREPO gas there. **The first resolved
excess is at z = 3**, with 223 native cells, 96 AREPO cells and 170
positive-volume samples of the dark sheet. The thinnest bin only
reaches 20 in all three samples at z = 0. The exact continuum formula
is evaluated by centred differences on the dark lattice. The slightly
displaced initial lattice, gas versus dark trajectories and unpaired
bin populations limit this comparison. See the [original trace](baseline.json).

Values below are seed units in the second bin. The static column
uses the candidate curl on the **original** potential and mesh.
The evolved column uses the candidate at every step.

| z | Original | Static | Evolved | AREPO | Frozen |
|---:|---:|---:|---:|---:|---:|
| 3 | 0.619 | 0.523 | 0.532 | 0.499 | 0.458 |
| 2 | 0.625 | 0.516 | 0.523 | 0.472 | 0.443 |
| 1.5 | 0.628 | 0.515 | 0.519 | 0.463 | 0.434 |
| 0 | 0.671 | 0.554 | stopped | 0.420 | 0.407 |

At z = 3 the static change is −0.096 and the additional change in the
evolved run is +0.009. Much of the original excess therefore arises in
the reconstruction itself. At z = 0 the static fit takes the thinnest
bin from 0.492 to 0.272 against 0.228 frozen but worsens the third.
The [paired static replay](REFIT.md) reproduces the original vectors
to within 7.5e-13 seed units. The additional change includes transport,
feedback and shifts of gas between bins. It cannot identify their
individual errors.

The uniform component divided by √a stays within 3.2e-15 of its seed
in the archive. Replaying the original mass weighting and unit conversions
recovers the published endpoints. Equal cell weights increase the two
thin medians. These checks and the affine update and expansion controls
give no evidence of a missing expansion factor, a sign error in the
mean term or a comparison artifact large enough to explain the bias.

## Why the candidate failed

The [candidate](CANDIDATE.md) changes the distance weights of the
same quadratic fit. In the [smooth curl and affine controls](affine.txt)
it reduced smooth relative error from 9.24% to 3.54% and reproduced
the affine map. All [five release controls](waves.txt) passed. At 32³
the collapse error fell from 1.48% to 0.62% and the Alfvén speed and
field errors fell from 1.2% and 1.5% to 0.3% and 0.7%.

The [trial trace](local-trace.json) shows rapid amplification in dense
gas. At z = 5 the peak was 53.5 seeds against 3.92 originally. At
z = 3 it reached 3,669 seeds in gas at 189 times the mean density.
At z = 1.5 it reached 10.77 million in gas at 140 times the mean
density, against an original peak of 97.0. The volume mean was
88.0 against 1.10. The linear-fit and arithmetic-face divergence
ratios were 1.101 and 1.022 against 0.0458 and 0.0474. The number of
linear fallbacks accumulated to 23 by this epoch. The independently
rebuilt mean and energy agree with the stored field. The rapidly
growing field is present in the evolution. The precise unstable mode
and the relative roles of backtracing, interpolation and force feedback
remain unresolved.

The [last printed row](history-32.tsv) at step 567, a = 0.442320,
has peak 32.19 million seeds and magnetic to thermal pressure ratio
0.297. Later the [damping guard](stop.txt) detected a ratio above
one and returned an error. The exact failing scale factor was not
printed. Both restart files equal the a = 0.4 snapshot pair.
The [initial audit](initial.json) found the same gas sites, volumes,
centres, masses, momenta, energies, dark rows and seed. Only 21
entropy tracer values differed, at most 1.93e-16 relative. The catalogue
was identical. This was not a byte-identical initial state.

## Decision and evidence

[Replaying all original checks](original.json) gives six internal
passes and ten of thirteen against AREPO. The original 64³ failures
are factors 1.72 and 1.55 against 1.25 at 0.032–0.1 and 0.1–0.32,
and 2.04 against 2.0 at 100–320. The candidate could not reach those
checks. Its failed [source and tests](local-curl.patch) stay isolated
from the current solver. No limit, input or reference was adjusted.
The [audit](audit.txt) reproduced all five patched Rust files from the
tested base, verified the static and incomplete records and replayed
the archived decisions. [Replay instructions](REPLAY.md) and
[Newton jobs, costs and revisions](JOBS.md) accompany the measurements.
The notes name commits by their original ids. [Commit ids in this public
copy](PUBLIC-COPY.md) lists the matching ones here.
