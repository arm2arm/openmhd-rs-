# Paired frame-zero screen for the 100 × 100 × 5 pc disc

Registered 27 December 2026 after the [site proposal](VOLUME_GRADE.md).
The [independent review](VOLUME_GRADE_REVIEW.md) requires a separately
reviewed, preflighted diagnostic. The two jobs are non-evolving. A
failure leaves the previous and proposed starts intact. Do not repair
or relabel an unmeasured or failed cell.

## Input and identities

Use separate workflows for thermal feedback and the original kinetic
model (fraction 0.25, loading 2). Reproduce the original 5× frame zero
using the sealed executable in [the atmosphere-only test](GRADED.md).
Require the corresponding original checkpoint SHA-256, round trip and
body digest after translation. Keep every stellar and dark matter
record, the old stellar target and settings. Use `Galaxy::barred()`,
seed 2, the [layered sample](LAYERED_DISC.md) and the independently
checked volume-envelope rule. Before allocating the revised mesh,
require its 1,275,000 centred body records, 2,181,464 centred gas tuples
and 403,775 translated atmosphere points to match their registered
ordered digests. Check the translation of all disc sites and exact
conversion of their masses, momenta, energies and metals. Require all
2,585,239 final cell identifiers in original insertion order after
the body identifiers. Compare all physical digests between modes.

## Measurements

Use the original closed 500 kpc cube, flow motion, γ = 5/3, density
10⁻⁹ and specific heat 21,000 for the atmosphere, with zero atmospheric
momentum and tracers. Check finite positive gas primitives, finite
phase budgets, nonempty wall and transition faces and relative volume
closure ≤ 10⁻⁹. Report maximum adjacent h ratio across the transition.
Record the [pre-conflict adaptation counts](REDESIGN.md) and the share
of analytic field energy on those cells. No split or merge is executed.
The new geometry is fixed during this diagnostic.

Apply [the complete first support census](SUPPORT.md) to all real
owners, also when A is zero. Reject a support above 256, a singular
gradient, opposite walls, or a cell with diameter above 8h. Unresolved
diameter bounds prevent a positive decision. Apply the same compact
toroidal potential, H = 125 pc, R = 9 kpc, zero cleaning scalar and
0.1 μG peak at the volume centroids. Check directly that every analytic
atmospheric field vanishes. Keep the [registered curl screen](RESOLUTION.md)
with both peaks within 1%, no failed fits, vector L1 ≤ 0.1, integrated
energy ratio between 0.9 and 1.1, both analytic and fitted magnetic
pressure below thermal everywhere, fitted atmospheric leakage below
1% of reference energy, and fitted integrated divergence ≤ 0.1 for
each of the weighted gradient trace and shared arithmetic face flux.
Report partial measurements on failed fits, using the existing zero
substitution for diagnostics alone. A mesh construction failure has
no field verdict. These tests do not establish bounded map, adjoint,
motion, adaptation or coupled acceptance.

## Resources and stop conditions

Use the same pinned x86_64 image as the site proposal. Compile the
ignored library diagnostics in release mode. Preflight both executables,
test names and source and runner hashes. Repeat the six atmosphere,
three layer library and three magnetic algebra controls on the new
build, one independent workflow per case with one CPU and 4 GiB.
Require all of these before the two independent frame checks.

Budget four CPUs, four Rayon workers, one thread per native library
and 16 GiB per frame. With 16 faces per cell on average, about
20.7 million shared faces at 96 bytes need 1.85 GiB, with about twice
that during the block join. The two body populations are processed
in sequence, dropping the original system before the revised one is
constructed. Allow room for the search, cells, gravity, gradient and
fit buffers. This is a planning estimate, not a memory guarantee.
The original frame cost about 18 seconds and the serial volume-site
proposal 28 seconds. A full tessellation and reconstruction on a
20:1 mesh have no measured runtime. Limit the original preparation to
240 s and the revised diagnostic to 1,800 s. Stop on a resource failure,
preserve all output and do not start an evolution.

## Preflight and controls

The [source review](LAYERED_FRAME_REVIEW.md) covers the registered
[diagnostic](../../../../crates/galaxy-sim/src/models/graded/readiness/frame.rs)
and [runner](layered-frame.sh) at `7f01c6e9`. The [preflight](layered/frame-preflight.sh)
bound the source archive, both test executables, original driver, runner,
the twelve control names and the two ignored frame names. The
[individual receipts](layered/frame-controls.json) include one selected
test per control, with six atmosphere and three layer cases in the library
and three algebra cases in the magnetic integration test binary.

<!-- replay: python3 frame_controls.py -->

The layered frame preflight and all 12 individual controls passed.

## Submitted pair

The two jobs are `oc3-lfrpair7f01c6e-thermal.1` and
`oc3-lfrpair7f01c6e-kinetic.1`. The thermal upload was interrupted.
Only missing files were transferred, on the same workflow, with all
sizes checked before starting. The remote wrapper verifies the contents
of each executable and runner by SHA-256 before invocation. Both requests
use the declared four CPUs and 16 GiB. Allocation requests alone cannot
establish actual execution.

The [paired report](frame_report.py) takes the private workflow download
root as its argument at first collection. It requires the two original
checkpoint hashes, the sample and placement pins, one selected test per
mode, the time-zero save, final file comparison, named diagnostics, and
consistent verdicts and exit codes. The nine physical digests and the
two sets of diagnostic values must agree. Run `python3 -B frame_report.py`
without arguments to read a sealed pair. An absent archive, incomplete
output or timeout cannot qualify the mesh.

### Observation on 27 December 2026 at 12:09 UTC

REANA listed the thermal workflow as running and the kinetic workflow
as pending. For both, the file names and sizes matched the submitted
inputs. Neither workspace contained any additional files or job log
text. A workflow start time cannot establish when the timed command
began. There is no mesh or field verdict from this observation.

Collect the two original runs before deciding on the new gas mesh.
Preserve any partial output if a command fails. Even a passing pair
would still need a check that adaptation preserves the resolved layer,
matched hydrodynamic controls on this gas sample, and the independent
[bounded magnetic solver checks](../../bounded-mhd/README.md) before
either magnetic galaxy can evolve.

### Scheduling recovery on 27 December 2026

The original thermal job remained at its input files for over 87 minutes.
REANA confirmed it stopped. The kinetic job had no start time and REANA
declined to stop it. A single retry per mode used byte-identical workflow
files and payloads under the separate prefix `oc3-lfrretry7f01c6e-`.
Both showed a start time without any additional files.

Small jobs reading only cgroup settings completed at four CPUs and
8 GiB and at two CPUs and 12 GiB. One CPU with 16 GiB still showed no
output. This suggests testing the memory reservation. It cannot identify
a scheduler fault or the memory required for the tessellation.

For the resource preflight reserve 12 GiB explicitly and retain the
16 GiB hard limit, four CPUs and all original payload bytes. Check
the release executables, runner and test list against the original
preflight. If that configuration cannot start, try a separate preflight
with a 12 GiB hard limit. Use a single passing configuration for both
diagnostics, only after confirming the preceding two retries are stopped
with no outputs. A late original result stays separate. Keep every
scientific threshold, cgroup observation and timeout. A memory failure
ends this attempt before any evolution.

The four-CPU preflights had no files beyond their inputs by 12:28 UTC.
The two unsuccessful full-size retries were stopped and checked for
outputs. A third preflight uses exactly the two-CPU, 12 GiB layout
of the successful scheduling check, with no separate memory request.
The sole change to the runner is reducing the Rayon pool from four
threads to two. Verify that substitution byte for byte and require
the preflight output to differ only in its runner digest. Reuse the
12 passed single-thread controls on the unchanged executable. Require
12 GiB in memory.max, all input pins, the original one-test selections
and both modes under one layout. Keep the 240 and 1,800 second limits.
Run at most one pair on a passing configuration.

The two-CPU 12 GiB scheduling check ran in nine seconds, but its
preflight still had no output after 110 seconds. A small job starting
once does not guarantee capacity. The remaining measured layout is
four CPUs and 8 GiB. Keep the original four-thread runner and change
only the memory limit. At 16 faces per cell, the joined array needs
1.85 GiB and even twice that amount for source blocks with spare
capacity gives 5.55 GiB combined. Shapes, bodies, gas, search and
other buffers still have to fit. This is an estimate, with neither a
face-count bound nor a memory guarantee. Check the original preflight
bytes and 8 GiB cgroup value. Use the same hard stop on a resource
failure and preserve the original scientific criteria.

The [recovery record](layered/scheduling.json) contains the observations
before and after the stop requests, input hashes, receipts and the three
successful resource preflights. The smaller jobs began executing within
seconds of one another around 12:33 UTC despite different workflow
start times. Queue delays therefore also affected the probes. The
four-CPU jobs at 8 and 12 GiB passed with the original runner, as did
the two-CPU alternative with the registered thread change. The preflight
with a 16 GiB limit and 12 GiB request was stopped with no additional files.

Only the four-CPU **12 GiB** configuration was selected for the two
diagnostics. The workflow names are `oc3-lftwelvepair7f01c6e-thermal.1`
and `oc3-lftwelvepair7f01c6e-kinetic.1`. Collect both using
`python3 -B frame_report.py DOWNLOAD_ROOT --twelve`. This checks the
unchanged payloads against the original local submissions and enforces
the new cgroup limit, keeping every physical comparison intact.

<!-- replay: python3 frame_report.py --scheduling -->

The 12 GiB preflight reproduced the original inventory. Both frame requests retain every input file.

## Both layered starts failed on 27 December 2026

Both 12 GiB workflows reached the scientific decision at time zero. Each
selected one test, returned status 101 for the rejected frame and verified
that its original checkpoint was unchanged. The [paired archive](layered/frames.json)
includes the successful preflight, both receipts and both full measurement logs.
Run `python3 -B frame_report.py` here to check that evidence without a simulation.
The minimum, median and maximum below count real owners in the two-ring
support within four local cell lengths. The split and merge columns count
candidates before conflicts. Neither operation took place.

<!-- replay: python3 frame_report.py -->

Both original checkpoints are distinct. All nine physical digests and both reports agree.

| Population | Cells | Minimum | Median | Maximum | Above 256 | Merge candidates | Split candidates |
|:---|---:|---:|---:|---:|---:|---:|---:|
| disc | 2,181,464 | 20 | 60 | 237 | 0 | 2,140,571 | 32 |
| atmosphere | 403,775 | 18 | 85 | 315 | 849 | 308,814 | 12,421 |

The relative box volume error is 3.35e-14. The largest h ratio across the disc boundary is 2.849.
The adaptation candidates contain 99.558% of the analytic magnetic energy.
There are 0 diameter violations and 0 unresolved diameter bounds.
Failed curl fits total 7.
- stencil exceeds capacity (7)

| Field | Peak (μG) | Max magnetic / thermal pressure | Max in atmosphere | Gradient divergence | Face divergence |
|:---|---:|---:|---:|---:|---:|
| analytic | 0.0999653 | 0.000821828 | 0 | 0.00750717 | 0.000167416 |
| fit | 0.14392 | 1.324 | 1.324 | 0.0797297 | 0.0261977 |

Vector L1 is 0.109573, energy ratio 1.01934 and atmospheric energy relative to the analytic total 0.00437678.
Both frame-zero checks FAIL on `atmosphere_over`, `failed_fits`, `fit_peak_uG`, `fit_pressure_ratio`, `vector_l1`.

The sampled peak is within 1% of the requested 0.1 μG. The recovered
peak is 44% high. The largest ratio of magnetic to thermal pressure
occurs in the atmosphere, where the analytic field vanishes. It exceeds
unity even though the total spurious magnetic energy there is below
the 1% limit. The two divergence columns give the integrated, volume-
weighted absolute gradient trace and the flux of a shared arithmetic
face field, each scaled locally by the cube root of the cell volume
and normalized by the volume integral of field magnitude.

**Filling seven missing curls alone cannot rescue this field.** The
[owner census](../../../../crates/galaxy-sim/src/magnetic/resolution/support.rs)
and [diagnostic curl](../../../../crates/galaxy-sim/src/magnetic/resolution.rs)
use the same two rings, physical centroids and radius. All capacity
failures must be in the atmosphere because the disc maximum is 237.
The seven missing values are set to zero solely for this failed report.
Zero is the analytic value at each of those sites, so each already
contributes zero to the vector error. Its denominator uses the analytic
field alone. Holding the successful fits fixed, any replacement leaves
the relative L1 at least 0.109573, above the 0.1 limit. The peak and
maximum pressure ratio also cannot decrease. The divergence and energy
figures describe the partial field only.

The full geometry check includes zero-potential neighbourhoods that
the curl calculation can skip. The two failure counts therefore answer
different questions. The archive has counts, without positions of the
largest errors or a separate active-support census. It cannot identify
the cause from those counts alone. Locate the excessive supports, peak
and pressure offenders and partition the vector error by radius, height
and population before choosing another spacing. Also check how the
layer could survive adaptation given its energy overlap with candidates.
Keep the same field, support capacity and thresholds. Neither matched
hydrodynamic control nor magnetic evolution advanced on this mesh.

The [independent review](LOCATIONS_REVIEW.md) confirms the lower
bound on the vector error and checks the [follow-up diagnostic](LOCATIONS.md)
on one copy of the rejected sample.
