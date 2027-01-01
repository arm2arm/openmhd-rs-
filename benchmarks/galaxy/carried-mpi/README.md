# Magnetic gas flow in a bounded galaxy on MPI

**All eight comparisons matched the original serial driver bit for bit
at both saved steps.** The seed and zero-field controls used one, two
and three MPICH processes. The remaining two comparisons restarted the
seeded run on three processes from two, and on two from three. Each
restart also matched the uninterrupted run on the receiving layout.
The [registered problem](PROTOCOL.md) has 4,096 gas cells and 64 live
dark particles. It uses one shared clock, two short steps and a fixed
cell count.

This is the second driver in [#561](https://github.com/arm2arm/openmhd-rs-/issues/561).
It uses the carried field in `galaxy-sim`. The two independent divergence
measures are large. The experiment establishes parallel agreement for
this driver only. Disc stability, the three [external box misses](../../cosmology/gas-box/magnetic/README.md)
and the separate moving-mesh solver in `mhd-vector-pot` remain independent
questions.

## What was measured

The first Hilbert sort transferred 2,048 gas IDs between owners with two
processes and 2,560 with three. Every gas and dark ID was present once.
The three-rank partition has twice as many gas cells on the last rank
as on either of the other two. The [saved states](comparison.json)
include both gas cells and particles, A, B, heat, momentum and the energy
and work accounts. The maximum difference from the matched reference
was zero against a limit of 1e-11 relative to max(1, |reference|).
The [separate audit](audit.py) recomputed mass, kinetic and thermal
energies, momentum and field norms from the rows. Its largest normalized
difference was 4.46e-15 or less. Gas mass, volume and internal energy
were positive at every sample.

| Seeded quantity in native units | After one step | After two steps |
|---|---:|---:|
| Magnetic energy | 3.444763e-9 | 3.446600e-9 |
| Cumulative magnetic work | −1.071178e-7 | −2.141932e-7 |
| Heat given | 1.071104e-7 | 2.141839e-7 |
| Total energy including unpaid work and magnetic energy | −10067.02165332 | −10067.02183375 |
| Linear-gradient divergence | 0.124662 | 0.124913 |
| Arithmetic-face divergence | 0.126386 | 0.126993 |

Each divergence measure is Σ V h |D| / Σ V |B| with h = V^(1/3).
The [first operator](../../../crates/galaxy-sim/src/magnetic/resolution.rs)
fits the gradient of B independently and takes its trace with an odd
normal wall reflection. The second sums the signed magnetic fluxes of
arithmetic face averages and divides by cell volume. The wall flux is
zero. The field reconstruction reported no failed fits. With zero seed both
ratios were undefined. The driver checks this before recording two zero
placeholders. All field, magnetic work, heat and magnetic energy values
stayed zero.

All nine negative cases stopped as intended. The tests damaged the field
file, paired it with a stale gas file, supplied a different file on one
rank, changed the in-memory potential on one rank, duplicated an ID,
enabled adaptation or stellar sources, exceeded the field strength limit,
or called the old multi-process entry point. The strong-field case
checked the serialized pair and totals after rejecting the trial.
The original `System::step` still refuses a carried field across ranks.

## What each process holds

The [opt-in interval](../../../crates/galaxy-sim/src/system/divided_field.rs)
keeps the previous complete state for rollback. The trial starts from
complete gas and field data. It sorts, kicks and then splits the gas,
potential and heat. The gas solve uses the [same face exchange](../../cosmology/gas-box/magnetic/divided/README.md)
as the periodic box. During this interval the first ring holds field
rows and the second supplies reconstruction samples. Only the left
owner evaluates each shared face. The solver reunites the field and
then the gas after the flow. The particle drift, empty source stages,
gravity and final kicks use the existing outer driver. Gravity distributes
the particle work and uses a complete gas catalogue. The boundary
checks reunite the bodies and compare the checkpoint and gas
accelerations. Checkpoint I/O also retains global data.

| Processes | Rank | Owned | Field rows | Two-ring rows | Peak RSS (bytes) | Sent words | Received words | Step time (ms) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0 | 4,096 | 4,096 | 4,096 | 47,935,488 | 0 | 0 | 308.727 |
| 2 | 0 | 2,048 | 2,304 | 2,560 | 40,493,056 | 799,027 | 648,730 | 180.767 |
| 2 | 1 | 2,048 | 2,304 | 2,560 | 37,728,256 | 648,730 | 799,027 | 230.841 |
| 3 | 0 | 1,024 | 1,296 | 1,599 | 35,307,520 | 849,785 | 841,410 | 165.756 |
| 3 | 1 | 1,024 | 1,293 | 1,595 | 35,344,384 | 770,069 | 906,933 | 226.859 |
| 3 | 2 | 2,048 | 2,304 | 2,560 | 40,992,768 | 969,543 | 841,054 | 227.391 |

The two seeded steps are combined. Field and two-ring counts are maxima
during the distributed fit, including owned rows. Peak RSS covers the
whole process. Words count logical binary64 payloads for the complete
step, with self copies excluded and reductions reported separately.
The original serial driver took 278.930 ms for the same two steps.
Step times include rollback and boundary checks but exclude output.

### Cost by phase

| Processes | Gas split | Field split | Divided flow | Field reunion | Gas reunion | Gravity | Full step |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 7.646 | 0.033 | 192.742 | 0.082 | 5.932 | 64.792 | 308.727 |
| 2 | 4.437 | 0.048 | 108.839 | 0.100 | 5.795 | 35.096 | 230.841 |
| 3 | 3.816 | 0.022 | 106.962 | 0.139 | 7.723 | 26.681 | 227.391 |

Each entry is the maximum across ranks in milliseconds for both steps.
The slowest rank can differ by phase. Full times also include sorting,
kicks and synchronization. One run per layout on one worker cannot
establish multi-node scaling. [Profiles](profiles.json) give the
remaining boundary costs, exchange volumes, peak row counts and
independent budget checks for every accepted case. The [case list](cases.json),
[builds and Rust controls](controls.json), [workflow receipts](receipts.json)
and [replay guide](REPLAY.md) identify the exact inputs.

REANA reported rustfmt differences at `139def708` and `c2458aea8`.
At the measured revision `d6fd1a0e0` both workspaces passed formatting
and all-target, all-feature Clippy. Both compiled the test programs.
All 16 selected Rust checks passed separately, including the stress,
potential and energy checks at shared faces. This run covered the
selected tests only.
