# The softening hardly changes the matched box, but one halo count misses its limit

**29 December 2026, for [#66](https://github.com/arm2arm/openmhd-rs-/issues/66).** The [protocol](PROTOCOL.md) and its limits
are of 27 December, before the runs. Eight new histories of 64³ particles from z = 63 to 0, with half and twice the softening, join
the four [adaptive histories](../../MATCHED.md) at ε = 0.01 Mpc/h. All passed the checks of their files, clocks and momentum.

**Registered verdict: not passed.** All 144 comparisons of power between clocks pass, and 23 of 24 halo counts. One count fails.

## Does the time step still matter?

Halo counts are for a = 1. Limits: 1% in power, 0.999 in coherence, and in the counts the larger of 15% and the square root of the count.

| ε | Clocks | Bands passed | Largest power difference | 128–255 particles | 256–511 particles |
| ---: | --- | ---: | ---: | ---: | ---: |
| 0.005 | coarse → fine | 12/12 | 0.15% | 70 / 71 | 38 / 38 |
| 0.005 | coarse → local | 12/12 | 0.09% | 70 / 68 | 38 / 40 |
| 0.005 | fine → joint | 12/12 | 0.08% | 71 / 71 | 38 / 40 |
| 0.005 | local → joint | 12/12 | 0.33% | 68 / 71 | 40 / 40 |
| 0.01 | coarse → fine | 12/12 | 0.12% | 69 / 69 | 39 / 38 |
| 0.01 | coarse → local | 12/12 | 0.33% | 69 / 70 | 39 / 41 |
| 0.01 | fine → joint | 12/12 | 0.12% | 69 / 73 | 38 / 38 |
| 0.01 | local → joint | 12/12 | 0.42% | 70 / 73 | 41 / 38 |
| 0.02 | coarse → fine | 12/12 | 0.04% | 75 / 67 | 35 / 41 |
| 0.02 | coarse → local | 12/12 | 0.15% | 75 / 67 | 35 / 42, **fails** |
| 0.02 | fine → joint | 12/12 | 0.06% | 67 / 66 | 41 / 41 |
| 0.02 | local → joint | 12/12 | 0.21% | 67 / 66 | 42 / 41 |

The failed count differs by 7 halos where 6.48 are allowed. The neighbouring bin differs by 8 the other way, so together
the two bins hold 110 and 109 halos. This suggests that halos near 256 particles changed sides, but single halos were not followed.
The failure belongs to the coarsest clock. The three finer clocks agree at every softening.

## Does the softening matter?

No limit was registered for this part. The table gives the largest or the full range over the four clocks.

| Smaller minus larger ε | a | Power, any band | Position, RMS in Mpc/h | Velocity, RMS in km/s | Pairs in the same group kept |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0.005 − 0.01 | 0.354 | 0.06% | 0.12 | 157–159 | 78–82% |
| 0.005 − 0.01 | 0.595 | 0.16% | 0.31 | 326–329 | 78–79% |
| 0.005 − 0.01 | 1 | 0.22% | 0.48–0.49 | 467–468 | 79–81% |
| 0.01 − 0.02 | 0.354 | 0.04% | 0.13 | 158–159 | 76–82% |
| 0.01 − 0.02 | 0.595 | 0.16% | 0.30–0.31 | 324–326 | 79–81% |
| 0.01 − 0.02 | 1 | 0.34% | 0.48 | 461–464 | 79–81% |

- **Statistics:** power up to mode 16 changes by at most 0.34% when ε doubles. The number of halos with 64 particles or more stays between 289 and 299 in all twelve runs.
- **Single particles:** their response to ε is not resolved. At ε = 0.01 a change of the clock alone moves them by 0.42 to 0.44 Mpc/h and
  451 to 456 km/s at a = 1. The response to ε also differs between clocks by more than its own size from a = 0.595 on
  (1.25 to 1.39 times in velocity). Orbits inside halos lose their phase, whatever is changed.

## What it means

- The softenings 0.005 to 0.02 give the same large-scale power and nearly the same halo counts in this box. The study does not choose one of them.
- Halo profiles were not compared. The [force itself](../RESULTS.md) changes by half when ε is halved, so the centres of halos can still differ.
- This is one box of 100 Mpc/h with few halos per bin.
- The registered rule asks all four clocks to pass at each softening. ε = 0.02 did not. On 30 December 2026 the owner [closed the roadmap item](closure.json) with this failure on record. The verdict above does not change.

## Files and how to repeat

[full/](full/provenance.json) holds the records of the eight runs with the hashes of all particle files, and
[full.json.gz](full.json.gz) the unchanged output of the registered reader. The runs took 5 to 13 hours on eight processors each.
The particle files (800 MB) stay in the REANA workspaces `om26-sah27f-*`.

```sh
python3.12 -B full.py ROOT MIDDLE > full.json   # exit status 1, one limit missed
```

`ROOT/full/KEY` holds an unpacked `trajectory.tar.gz` with its `receipt.json`, and `MIDDLE/KEY` the original adaptive runs. It takes five
minutes with NumPy 2.6 and SciPy 1.18.

The [later ID and mass comparison](matched-objects/RESULTS.md)
traces the seven entries against all three GADGET-4 references and
measures enclosed mass around the same particles. The failed count
stands.
