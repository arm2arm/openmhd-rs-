# Earlier scalar and auxiliary-grid history

15 December 2026 UTC. This registration extends the [two-fit review](CONTINUATION.md)
to the segment before W36 and keeps the [auxiliary frame checks](ORIGIN.md).
The [constant-gauge archive](../../../../tests/reference/m2c_oblique_wave/b01-gauge-w36-20261214/README.md)
already contains six histories from time zero. Earlier scalar and velocity
stages require separate verification.

## Inputs

Use the verified physical records of all 216 native cases through W36.
Each frame starts with the original 8³ catalogue. Check the original
clock, solver, frame, native digest, incoming review, checkpoint seal
and executable for every window. The transition into W10 uses the
[separately sealed W9 restart](../../../../tests/reference/m2c_oblique_wave/c02-b01-rounded-chart-restart-20261206/verification.json)
for the rounded periodic chart. Require byte identity outside the
two identities and trailing digest. The standalone W1 travelling
boost-2 job is 736. Standing boost 2 in W32 uses native job 1483 and
the separately recorded review 2011. The input review must see 210
matching parent links, six migrations and exactly one review recovery.

## First segment for replay

Begin at the reviewed W9 transition. Use the same W36 predictor
recorder on the archived W10–35 inputs. Each result must match
the corresponding complete native stream and endpoint under the
[two-link rule](PLAN.md) before interpreting the new predictor.
Check uninterrupted recorder checkpoint hashes from each W10
output to the W36 input. Preserve the two independent fits,
2e−13 maximum absolute scalar error, physical units, geometry,
stage clocks and omitted-term controls. Preserve the auxiliary
position words, winding checks and independent displacement bound.
Require each comparison on each frame to pass before continuing its
chain. Run six chains concurrently as capacity permits, with four
CPUs and 16 GiB per native job and one CPU and 4 GiB per auxiliary
review. Keep all BLAS libraries single-threaded.

W1–9 use a different build identity. W1 has no input checkpoint and
starts with a spatially constant scalar. Retain the strict controls
on the later windows. Do not count this earlier portion as covered
until its own tests have passed.

## Regenerate

Run the following from the repository root with Python 3.10+.

```sh
d=benchmarks/m2/alfven/cleaning
python3 -B "$d/test_early.py" -v
python3 -B "$d/early.py" cases
```

On an archive host, add `--root DIR --locations PATH` to the last
command. The locator contains a JSON array named `records` with
`label`, integer `window` and relative case directory `root` for
each frame and window. The verifier derives the job IDs and scientific
hashes independently from the published evidence. A successful input
check alone establishes no new scalar or displacement measurements.

## Verify the earlier rounded segment

The first segment begins at W10. Use a single folder for the two-fit
packets with one numbered subdirectory per window. Collect the matching
original checkpoints and S9 histories with `origin_archive.collect`,
using `after=9`. Check the compact records as follows, replacing 35
with the last contiguous window under review.

```sh
python3 -B "$d/prefix.py" records origins 35 decision.json --record
python3 -B "$d/prefix.py" records origins 35 decision.json
```

For each original checkpoint, verify the registered source, executable,
complete seal and digest. Independently hash the same stream with the
two recorder identities and the corresponding SHA-256 trailer. Compare
this digest to both ends of each replay. No replacement checkpoint is
written. Test the calculation against the twelve independently recorded
W36 incoming and outgoing digests. Require all six chains to join their
W36 incoming recorder states before claiming coverage through W35.
A partial segment reports its actual endpoint and leaves the join open.
