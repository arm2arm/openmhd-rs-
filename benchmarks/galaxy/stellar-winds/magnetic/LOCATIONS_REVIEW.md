# Review of the rejected pair and the location diagnostic

27 December 2026 UTC · Codex worker · source and receipt review only.
I reviewed `9ccb726d23ed95dd2c1b0e2730651bbf4b4203c9` and its parent
`42e600bc414f87fada14ba65dda84660c6ff6cba`. I inspected Git blobs,
checksums and archived logs. I ran no project code, builds, tests or jobs.
This review covers attribution on the existing sample. I contributed to
the earlier gas sampling work and rely on its separate reviews and pins.

**Proceed with the 14 independent controls after a matching immutable
release preflight. If all 14 pass, proceed with one thermal location
diagnostic.** I found no blocking discrepancy for this measurement.
External selection, digest and completeness checks below are essential.
Both [layered starts](LAYERED_FRAME.md) remain rejected regardless of
the diagnostic outcome. This decision covers no new geometry, parameter
change, adaptation, hydrodynamic control or magnetic evolution.

## Which pair failed

I matched the [archive](layered/frames.json) to the [scheduling record](layered/scheduling.json),
[controls](layered/frame-controls.json), [collection rules](frame_report.py)
and the source at `7f01c6e9c02cc052b012fe304c5d28d71892bece`. The
galaxy-sim sources and old runner were unchanged through the parent.

| Reviewed object | SHA-256 |
| --- | --- |
| `layered/frames.json` | `08a3f30ef6c547a7544c0fd08214659b1346b519aea9bced2d446b9199418dee` |
| `layered/scheduling.json` | `b08aed0a7119c2e01caa4c6adad3ece7ca4fe808c0756f9df7fbbd7319069c71` |
| 12 GiB preflight receipt | `a1883a420679eca4b307a0a8fc7fb61dfc90695b034fb6bd624b22b61bce805e` |
| Original fivefold executable | `1808b01b2d0a69d1426feb697ded8cd4169859f994375d6bd171f3d300f21ae3` |
| Old release library harness | `393ff2f6f07fc4a6705fa5182104250388bd3e92c40dc9a7269123e516a4cca4` |
| Old runner | `8171792f0e266e5b8eeb188a1f1d3bab33be3e134d82286b86dabf40f01f7bf6` |
| [New runner](locate-frame.sh) | `92f5ce2fa11cd920a55f2768d7a17f2e1ebef8667329de90f71a4a3154250241` |

The twelve prior controls each show the named test passing alone with
the corresponding executable. The preflight `oc3-lftwelvepre7f01c6e-build.1`
reproduced the original inventory and its outputs match the scheduling
record. Both earlier retries had stopped without extra files before this
preflight ended at 12:33:14 UTC. Both final workflows were created at
12:33:39. Their per-mode input hashes match the earlier payloads apart
from the resource specification. Keep the stopped thermal original and
last-observed pending kinetic original separate, including any late output.

Only `oc3-lftwelvepair7f01c6e-{thermal,kinetic}.1` supply these results.
Both record the pinned image and four CPUs requested and limited, with
12 GiB requested and limited. Each log reports 12,884,901,888 bytes.
The CPU cgroup line `max 100000` cannot attest a four-CPU quota. Both
logs show the expected binaries, save at time zero, one matching test,
the final `rejected frame zero` assertion, one failure, `frame unchanged`
and status 101. Neither failure is a timeout. The distinct restart
digests match the first [thermal](../fivefold/movie_rows/thermal.jsonl)
and [kinetic](../fivefold/movie_rows/kinetic.jsonl) rows. The centred
sample, placed bodies and atmosphere match the earlier sample, graded
and volume records. From `centred_bodies_sha256` through `leakage`,
including final LF, the logs are byte-identical with SHA-256
`6661a1489727357a4d0c38bd67f7bde088e03828c75e17081b9250c4273a9258`.
This agreement justifies one thermal attribution at frame zero.

## Why changing capacity alone cannot repair the field

The [survey](../../../../crates/galaxy-sim/src/magnetic/resolution/support.rs)
and [reconstruction](../../../../crates/galaxy-sim/src/magnetic/resolution.rs)
both collect self and two complete real face rings, deduplicate, then
apply the inclusive centroid distance cut of 4 V^(1/3). The survey counts
every support. Reconstruction returns zero for all-zero A before testing
walls and then capacity. The disc maximum is 237. All 849 counts above
256 are atmospheric, with maximum 315. The only seven errors were
`stencil exceeds capacity`. All seven therefore had active supports,
and all atmospheric targets had zero analytic field.

With geometry, reference and successful fits fixed, replacing the seven
diagnostic zeros by vectors Cᵢ adds Σ Vᵢ |Cᵢ| to the error numerator.
The positive denominator Σ Vᵢ |Bᵢ,ref| is fixed. The reported relative
vector L1 of 0.1095733776755472 is already above 0.1. The recovered
peak of 0.1439201065608593 μG and maximum magnetic/thermal pressure
ratio of 1.323998352905980 also cannot decrease, against 0.101 μG and
strictly below unity. Keep all five failures including capacity and
missing fits. This bound says nothing about changing successful fits.
The energy ratio, atmospheric leakage, weighted gradient trace and
shared arithmetic face flux divergence are partial-field diagnostics.
No claim of preserved resolution under adaptation follows from the
99.558% analytic energy share on pre-conflict candidates.

## Instrumentation and controls

The [frame harness](../../../../crates/galaxy-sim/src/models/graded/readiness/frame.rs)
factors the unchanged setup into `initial`. The ignored `locate` calls
`initial(false)` and checks zero time and steps. The original two screens
retain their failure assertion. The [new module](../../../../crates/galaxy-sim/src/magnetic/resolution/locations.rs)
is test-only and borrows the system. It reuses the 500 kpc closed cube,
0.1 μG toroidal seed with R = 9 kpc and H = 125 pc, thermal energy floor,
support survey and curl. Every missing value must be an active overfull
atmospheric capacity error with exactly zero analytic field before the
diagnostic substitutes zero. No support is truncated.

The indexed parallel collection preserves cell order. Strict comparisons
select the first maximum of field, pressure ratio and V |Bfit − Bref|.
The printed ID is the counter in fixed namespace 1. Both endpoints of
each real cross-population face are flagged. The upper-bin convention,
absolute height in kpc, volume weighting, μG conversion and pressure
ratio agree with [the registration](LOCATIONS.md). Direct contact is a
bin label. It cannot establish causation or exclude second-ring effects.

1. Bind the reviewed source archive, locked Linux release build, pinned
   x86_64 image, linked libraries, original driver, new runner and both
   new harness hashes. Verify the inventories including the exact ignored
   `models::graded::readiness::frame::locate`. The previous preflight
   and [control verifier](frame_controls.py) pin the old build and names.
   Use their twelve control names on the new binaries.
2. Run six graded and three layered tests plus
   `magnetic::resolution::locations::bin_edges` and
   `magnetic::resolution::locations::count_boundaries` in `galaxy_sim`.
   Use `magnetic_start` for irregular quadratic curl, planar rejection
   and linear divergence. Submit ready cases concurrently, one REANA
   workflow each, one CPU, 4 GiB and one harness, Rayon and native thread.
   Require one exact named pass and status zero per workflow. The new
   tests exercise edge assignment, active versus inactive counts, the
   256/257 boundary, strict field excess, pressure equality and sums.
   They do not exercise a real missing fit or the output collector.
3. Only then run `locate-frame.sh thermal` in a fresh workflow with four
   CPUs, four Rayon workers, single harness and native threads, 12 GiB
   request and limit. Keep the 240 s preparation and 1,800 s diagnostic
   timeouts. The wrapper prints hashes, checks memory, compares snapshot
   and restart before and after the test, and propagates the test status.
   Check the executable hashes against preflight externally. Require the
   registered thermal restart, exact single selection and pass, diagnostic
   rejection reminder, final file comparison and status zero. A zero-test
   filter can exit successfully.

## Checks on the returned evidence

The harness prints all nine physical hashes but asserts only some against
prior constants. Require exact agreement with the archived centred bodies,
centred gas, atmosphere, sites, placed bodies, gas with volumes, IDs,
potential with scalar, and support counts. The last hash covers ordered
counter/count pairs. Neither full neighbour membership nor every centroid
is individually hashed. Also require zero analytic atmospheric contamination
and compare the geometry and budget diagnostics common to both reports.

Require 849 distinct ordered atmospheric `OVER` rows, seven active and
missing, and one each of `PEAK`, `PRESSURE`, `ERROR` and `TOTAL`.
Reconcile nonempty bin counts to 2,181,464 disc and 403,775 atmospheric
cells, 2,585,239 total. Check both integrals and maxima against the total
allowing for printed precision and summation order. Keep the in-harness
absolute differences below 10⁻¹³ for peak and relative vector error and
10⁻¹² for pressure ratio. Preserve incomplete logs, mismatches and failed
controls. Stop on any such result. A successful diagnostic only locates
errors in this rejected sample.
