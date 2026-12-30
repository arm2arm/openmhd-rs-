# The restored crossing clock reproduces six subsequent snapshots byte for byte

30 December 2026 UTC · [Issue #66](https://github.com/arm2arm/openmhd-rs-/issues/66)

**The direct block clock can now resume with its previous opening.**
Across two short 64³ histories, every subsequent particle file and
every new clock sidecar has the same SHA-256 digest as its
uninterrupted counterpart. The [registered halo count](../RESULTS.md)
still fails at 35 versus 42 in the 256–511 bin. The 23/24 halo and
144/144 power results stand. No default, acceptance limit or force
law changed.

## What is saved?

The [implementation](../../../../../../crates/cosmology/src/block/crossing/checkpoint.rs)
stores the last opening positions, the unmodified proposed bins and
the last interval width. Those are needed to detect a slowing pair
crossing the comoving softening radius in either direction. Saving
the applied bins would risk carrying an old delay into a later step.
Particle CSVs retain their original format. Each optional sidecar
adds **6,553,720 bytes** at 64³, or 25 bytes per particle
plus 120 bytes per file.

Use `--delay-crossings --save-clock` to write the sidecar at each
new output. Resume from that particle CSV with the exact scale factor
and `--delay-crossings --resume-clock clock-0001.bin`, adjusting
the filename to the chosen output. An explicit restore checks the
stored state, IDs, forces, cosmology, mesh, split and clock settings
before replacing history. Omitting the restore switch still begins
without previous history. The [instructions](REPLAY.md) include a
complete example and the limits of the checksum.

## What was measured?

The [protocol](PROTOCOL.md) was fixed at `5bc5e7cdf` before the code.
Each case uses 262,144 collisionless particles in a periodic box
100 comoving Mpc/h across. Keep the 512³ direct Gaussian TSC force,
0.02 comoving Mpc/h softening, η = 0.00125, maximum bin 12 and
binary64. Start from the original coarse snapshots at a =
0.3535533905932738 and 0.5946035575013605. Advance four PM intervals
of width 0.00125 in ln a, writing a snapshot and a clock file each time.

All [nine control workflows](controls.json) passed before the two
[continuous replays](continuous.json). Tests include one-ULP changes
in mass, position or momentum, full particle ID changes, incompatible
settings, truncated and corrupted payloads, and malformed records
inside valid outer checksums. Rejection left the previous clock intact.

Both continuous histories reproduced the earlier [first output](../approaches/RESULTS.md)
and [second output](../crossing-clock/RESULTS.md) exactly, including
the earlier work and sparse records. Two 19,136,640-byte transfers
paired each first particle output with its sidecar. Independent
inspection matched every stored opening position and proposed bin
to the archived inputs and earlier bin inventory. One pre-start upload
was interrupted and resumed in its original workspace. All workflow
run numbers are one.

## Do repeated decisions match?

The [resumed runs](resumed.json) begin from output one in new REANA
workspaces. Each then takes three further PM steps. The first step
after restoring matters because the previous opening is required
to detect the 10 and 23 qualifying pairs in that interval.

| Start | Original interval | Entering pairs | Departing pairs | Held particles | Scheduled pair kicks |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0.354 | 2 | 6 | 4 | 14 | 18,405,429 |
| 0.354 | 3 | 3 | 1 | 4 | 18,478,146 |
| 0.354 | 4 | 2 | 2 | 4 | 18,554,057 |
| 0.595 | 2 | 18 | 5 | 25 | 75,847,232 |
| 0.595 | 3 | 19 | 6 | 27 | 76,071,109 |
| 0.595 | 4 | 22 | 12 | 36 | 76,241,290 |

The [full decision table](decisions.tsv) includes every bin population
and the two initial intervals. All six decisions are nonempty. The 70
inward and 30 outward crossings cause 110 particle holds because tied
fastest members may both retain their bins. Every retained particle
kept bin 3 after proposing bin 2. No ID was held twice within either
history. The [later repeated-crossing tests](../repeated-crossings/RESULTS.md)
exercise consecutive holds on a single ID in small deterministic fixtures.

In addition to the six matched particle outputs and six matched
clock files, both restart input copies agree. The work counters, bins,
held IDs and proposed and applied bins, 114 sampled states and 456
per-bin impulse rows match. Comparison rebases the output and step
ordinals and omits preparation times. All 19 sparse IDs in every
step close their short-impulse sums exactly in the recorded arithmetic.
Every snapshot preserves the IDs and masses. The largest normalized
net canonical momentum drift over all four processes is
7.8045 × 10⁻¹⁸, below the registered 10⁻¹⁰.

## Resource observations and limits

| Start | Process | PM intervals | Solver wall (s) | Solver CPU (s) | Peak RSS (MiB) |
| ---: | --- | ---: | ---: | ---: | ---: |
| 0.354 | Continuous | 4 | 53.67 | 270.34 | 4,381 |
| 0.354 | Resumed | 3 | 43.96 | 224.74 | 4,367 |
| 0.595 | Continuous | 4 | 63.80 | 292.24 | 4,401 |
| 0.595 | Resumed | 3 | 51.89 | 243.04 | 4,398 |

Each trajectory requested eight CPUs, eight Rayon workers and 20 GiB.
Wall time includes solver startup, direct force reconstruction and
writing all snapshots and companions. CPU time combines user and system
time. These processes span different numbers of intervals and ran
once each. Their times do not establish restart overhead or parallel
efficiency. The [small archive](summary.json.gz) includes the observed
costs, steps, per-particle changes, momentum and impulse checks.

This verifies continuation with the same direct binary, assignment,
cosmology, step policy and requested output times in two short windows.
It does not establish exact replay across architectures, TreePM or
MPI restart support, or long-time halo convergence. No new long run
was launched.
