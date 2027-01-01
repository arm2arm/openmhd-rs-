# Ten measured steps locate a large curl response at row 15822

**The restarted driver reproduced all 25 printed physical columns of
8168 at step 140.** The ten accepted gas substeps each corresponded to
one outer step. Row 15822 (zero based) was the near driver's largest
field at the initial state and after every update. Switching the curl
readout had the largest effect there. Interpolation also mattered when
combined with the near curl. This is a local sensitivity measurement
on the common driver path. It does not establish which curl is more
accurate or explain the later pressure stop.

## What diverged first

At step 130, a = 1/8, both passive potentials equal the archived A.
The interpolation and interaction terms are zero. Changing the curl
alone already changes the vector at row 15822 by 2.23888 seed units
in norm. This is the maximum over the box. The earlier origin of
that sensitivity lies outside this window.

At the first accepted step, 131 (a = 0.12569528755), both interpolation
contrasts and their interaction exceed the registered roundoff scale.
With wide curl the largest interpolation difference is 0.00020118
seeds at row 15821. With near curl it is 0.00798131 at row 15822.
The largest interaction is 0.00789717 at row 15822. The driver peak
rises from 4.24354 to 4.35263 seeds on that first update. The
departure offset there is 0.00445 old cell widths.

## Step 140 at the same cell

W and N mean the original wide and rejected near weights. In each
pair the first letter selects the fit for value interpolation and
the second selects curl readout. Both gauge derivatives use near
weights on the corresponding potential. All four outputs share
the same physical forcing, geometry, motion, damping and clock.
WW here starts with 8168's potential and retains the near gauge
operator. It cannot stand in for the independently evolved original
box, whose peak was 2.55582 at this epoch.

At a = 0.1316333990 the driver peak reaches 5.26350 seeds. Row 15822
has density 21.49 times mean, departure 0.00816 old cell widths and
magnetic to thermal pressure ratio 5.36e-13. The global maximum
pressure ratio is 1.13e-6. A seed is 1e-14 comoving h gauss.

| Contrast | Volume RMS | Vector norm at 15822 | Signed projection along final NN |
|---|---:|---:|---:|
| Interpolation with W curl, NW − WW | 0.00007038 | 0.002383 | −0.000046 |
| Interpolation with N curl, NN − WN | 0.00053450 | 0.103698 | +0.102720 |
| Curl with W interpolation, WN − WW | 0.104609 | 2.954971 | +2.921383 |
| Curl with N interpolation, NN − NW | 0.104755 | 3.058030 | +3.024150 |
| Interaction, NN − WN − NW + WW | 0.00052541 | 0.103501 | +0.102767 |
| Total, NN − WW | 0.104760 | 3.058338 | +3.024104 |

The additive decomposition uses the two **wide-conditioned** terms
plus interaction. The large near-curl interpolation contribution is
almost entirely interaction. Summing all five contrasts would double
count. For the individual fields, magnitudes here are 2.28541 (WW),
5.16080 (WN), 2.28489 (NW) and 5.26350 (NN). The near readout remains
large when only interpolation is widened. Across the box the
wide-readout peak instead occurs at row 6761.

### Inherited contrast and subsequent growth

As a descriptive check after the registered comparison, project both
endpoints at row 15822 onto the **same final NN direction**. The
NN − WW gap starts at 2.215969 and ends at 3.024104. Its increase
of 0.808134 consists of +0.705414 from the change in the curl
contrast at wide interpolation, −0.000046 from interpolation at wide
curl, and +0.102767 from their interaction. WW itself rises by
0.215031 on this axis, giving a total projected NN increase of
1.023166. The NN **magnitude** increases by 1.019953 because the field
also turns. [change.py](change.py) reproduces [this calculation](change.txt)
from the printed peak vectors. No selection or threshold depends on it.

## Verification and uncertainty

The [original plan](../PLAN.md) and [execution record](RUN.md) were
frozen at 5399e1f96 and f867fa0b6 before measuring. The
[observer and staging hooks](REPLAY.md) used the historical serial
source 2b2b74b8087cd685b87c49c2ffe336d149a3d725 in a clean export.
The archived evidence and production solver remain unchanged.

* The state, sidecar, cell field, catalogue, reference and guard
  checks passed before stepping. The initial maximum cell field
  discrepancy was 1.04e-14 seeds. The old centre sequence matched
  exactly throughout. No sort falls between steps 130 and 140.
* The passive updates have read-only access to the live solver.
  The duplicate near potential and near field matched the live
  driver exactly at every accepted update. No linear fallback,
  omitted fit, limiter activation or rejected step occurred.
  Stationary constant A plus mean, zero slip and initial equality
  passed. The worst vector closure residual was 2.23e-16 seeds
  or less. See [substeps](substeps.txt) and [control review](review.txt).
* The [step 140 row](history.tsv) matches the [historical row](../../history-32.tsv)
  at its printed precision except for wall time. This is a newly
  measured restart sequence. Historical gas substeps and prior cached
  Courant pace were never saved. Matching summaries cannot prove
  identity of the intervening historical states. There is one
  deterministic segment and no statistical uncertainty estimate.
  The near gauge derivative, inherited A and driver feedback remain
  common conditions. There is no exact cellwise physical field here.
* The two previous pressure stops, original six internal passes and
  ten of thirteen AREPO passes remain on record. The original failures
  are 1.72 and 1.55 against 1.25 in the first two bins, and 2.04
  against 2.0 at 100–320. No candidate or endpoint verdict follows.
  The separate vector-potential roadmap question stays open.

## Resources and decision

1 January 2027, Berlin. Pilot was clear before both submissions.
Single-task CPU allocations and wall limits capped the total at
2.8 core hours. No requeue, repeat, larger grid or pending job.

| Job | Work | CPUs | GiB | Cap | Start–end CET | Core seconds |
|---:|---|---:|---:|---:|---|---:|
| 8183 | Verify and build | 12 | 32 | 6 min | 13:42:15–13:44:17 | 1,464 |
| 8184 | Recheck, replay and review | 48 | 48 | 2 min | 13:44:25–13:44:39 | 672 |

Total 2,136 allocated core seconds (0.593 hours). With the previous
61,240 seconds the cumulative cost is **63,376 seconds, 17.604 hours**.
[Build hashes](build.txt) include the observer before and after
formatting. The staging source was 06057d1cc and the formatted
observer and review were frozen at 12654c50d. The latter was compared
byte for byte with the compiled source before the replay.

**Smallest next step.** Inspect the two curl operators at fixed A
and fixed geometry on the archived step 130 stencil of row 15822,
with row 6761 as a comparison. Compute the derivative weights, noise
gain and per-neighbour contributions to the opposing curl estimates.
Test both on a known smooth periodic field and a curl-free potential
on those same centres. This requires no new evolution and could
distinguish excessive noise gain from loss of resolved gradient
before considering another transport change. No further work was launched.
