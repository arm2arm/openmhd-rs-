# Evidence index for C1 #66 and item 10

30 December 2026 UTC · Local branch arm2arm/c1-halo-clock-a from
f9f670a61. This index covers only the C1 diagnostics, parent matches
and galaxy observers. **C1 still fails its frozen halo count.** The
data below grant no new C2 or C3 qualification. No production galaxy
or zoom evolution was performed.

## Reading order and results

| Scope | Registration → evidence commits | Report and machine-readable data | Reproduction |
| --- | --- | --- | --- |
| C1 count and identity | 065b84078 → 84baaa9aa, including 58adf426b | [Seven entries](../nonlinear-clock/softening/histories/overlap/RESULTS.md), [edges and unmatched IDs](../nonlinear-clock/softening/histories/overlap/events.tsv), [ledger](../nonlinear-clock/softening/histories/overlap/ledger.json.gz) | [13 archived histories](../nonlinear-clock/softening/histories/overlap/REPLAY.md) |
| Fixed cohorts and common starts | 2e5fdc45d → 3781b9690 | [Sensitivity and cost](../nonlinear-clock/softening/histories/overlap/cohorts/RESULTS.md), [samples](../nonlinear-clock/softening/histories/overlap/cohorts/summary.tsv) | [Six late controls](../nonlinear-clock/softening/histories/overlap/cohorts/REPLAY.md) |
| Parent and contamination diagnostics | d0aa78ab7 → 34762b2a8 | [Definitions and tests](../parent-halo/README.md), [targets](../parent-halo/targets.tsv), [catalogues](../parent-halo/report.json.gz) | [Original C1 inputs](../parent-halo/REPLAY.md) |
| Galaxy observer and earlier archives | d88acc72d → 198c1198f, amendment 8a3d0a3df | [Measurements](README.md), [interface](INTERFACE.md), [results](report.json) | [Gas, K08, missing stars](REPLAY.md) |
| Native source integration | 602478561 → 80d955462, supplement d60904881 → 0b0dbbe52 | [Live transfers](native/README.md), [results](native/report.json), [packets](native/controls/) | [Dense control replay](native/REPLAY.md) |
| Populated isolated endpoint | c5a2e0230 → a55815737 | [Apertures and IDs](isolated/README.md), [all groups](isolated/report.json) | [Four archived restarts](isolated/README.md#exact-replay) |

* **C1.** The [frozen matrix](../nonlinear-clock/softening/histories/PROTOCOL.md)
  gives 144/144 power comparisons and 23/24 halo comparisons passing.
  The original full-reader output with exit 1 reproduced byte for byte.
  At ε = 0.02 comoving Mpc/h, counts in [256,512) are 35 coarse, 41
  fine, 42 local and 41 joint. Seven exceeds max(0.15 × 42, √42) =
  6.4807406984. All 35 coarse occupants remain in the local bin.
  Particle matches find five entries near the lower cut and two
  two-group joins. No unmatched target-bin object or upper-edge crossing
  contributes to this failed comparison. Joint has a 512-member object.
  The paired octant SE of 1.81 is diagnostic and leaves the limit intact.
  All 27 ledgers balanced. An independent REANA periodic cell list
  recovered the four affected partitions.
* **Attribution.** The seven selected groups contain 1,669 fixed
  coarse IDs. Common-start a = 1 to 1.0048 controls reduce the seven's
  internal velocity discrepancy versus 123 shared intervals from 28.97
  to 7.23 m/s under local refinement. The other 68 groups also improve
  by about 75%. This later interval cannot establish the causes of the
  earlier crossings. The only other mesh at ε = 0.01 changes the force
  split too. Neither a force interaction at ε = 0.02 nor a replacement
  schedule or selective correction is established. The recorded cost
  estimate for a full twelve-history retest is 855.21 requested core
  hours, without prerequisite runs. No such retest was launched.
* **Parent.** At a = 1 the median target 39454 keeps 88.15%–93.06%
  of parent mass in reciprocal matches across the other three clocks.
  The mass map, periodic tracing and contamination calculations also
  handle unequal masses in manufactured controls. Real C1 inputs all
  have one particle mass. Their coarse-contamination fractions are
  unknown. They have no live stars.
* **Observers.** The archived nonradiative gas histories reproduce the
  endpoint mass drifts at 32³, 64³ and 128³. K08 logs alone contain
  aperture stars and hole growth. Four short single-process dense runs
  then supplied native histories and coeval carriers. The 576 verified
  births and five restarts give a maximum live fractional baryon
  residual of 1.74e-16. Counting 64 forced wind events as a separate
  inventory would nearly triple that case's mass. No DM group in
  those fixtures met the 64-member floor.
* **Isolated check.** The 500 Myr stellar-winds endpoints have real
  populated DM groups from isolated galaxy simulations. At two
  samplings and two feedback settings, 3,388,557 live names reconcile
  within their respective catalogues. Exclusive stellar and gas masses
  in all 29 retained groups agree with direct Euclidean reductions.
  The isolated host apertures contain 5.506–5.542 × 10¹⁰ solar masses
  of stars. These are four states of one model. They cannot be joined
  to the C1 dark volumes or to the manufactured G3 histories.

## Reproducing the audit

Run from this directory. Use CPython 3.12.13, NumPy 2.6.0, SciPy 1.18.1
and h5py 3.16.0. Keep the historical Git objects for the original
scripts at dafcb31e9 and e6356ba28. A fresh clone without this branch's
history needs those objects to verify the historical source bytes.

```sh
set -eu
shasum -a 256 -c HANDOFF.sha256
PYTHON=python3.12 bash audit-branch.sh
```

This verifies the scoped inventories, reconstructs the receipt index and
replays the archived tables, observer results and native packets from
tracked files. [receipts.tsv](receipts.tsv) lists all 63 branch REANA jobs
by exact name, progress hash and underlying record. There are 41 current
synthetic methods (10 overlap and connectivity, 7 cohorts, 10 parent and
14 observer), four current preflights, one independent FoF reconstruction
and four native cases. All completed successfully. The remaining 13 are
the original preflight and 12 superseded decimal-ID fixtures. Their
passing results did not establish the real hexadecimal identity format.
The amended cases and native runs check that format. Source history
workflows and pre-existing galaxy archives are referenced in the reports
separately. A successful reduction is not a new physics verdict.

For the full replay follow the linked archive retrieval steps. Keep the
C1 native tree with its full/ and middle/ folders, the cohorts late/
tree, and the isolated directory containing original-thermal through
fivefold-kinetic. With absolute paths set in the corresponding variables,

```sh
PYTHON=python3.12 bash audit-branch.sh "$C1_NATIVE" "$C1_LATE"
python3.12 -B isolated/isolated.py "$ISOLATED" | cmp - isolated/report.json
```

The extended replay checks the original full-reader exit and exact bytes,
overlap ledger, both connectivity cases, fixed cohorts, reference histories
and parent catalogue. The isolated command requires the four final
checkpoints and frames, their receipts, manifests and histories.
All of these are archive reads. The linked protocols describe the
original independent REANA jobs if fresh controls are needed.

## Outstanding observations and dependencies

1. **Time and force accuracy.** The original count still fails and there
   is no authorized waiver or validated replacement clock. A future
   comparison would need a separate prior registration, an independently
   justified numerical change and all frozen conditions including coarse.
   No early-time common-state error history or second matched force
   resolution at the failing softening was available here.
2. **Cosmic measurements.** Later approved volumes need complete proper
   time and gross, returned, expected and sampled histories, initial
   baryons, live coeval DM, star, gas and BH catalogues, mass completeness
   cuts and independent realisations at matched resolutions. Neither
   the isolated pair nor the short homogeneous fixture supplies cosmic
   star formation density, a resolved stellar-to-halo population,
   its scatter, or baryon retention over a cosmological history. Actual
   escape requires fluxes or material tracking. Launch records alone
   cannot measure it.
3. **Zoom comparison.** A qualified parent volume, an independently
   selected target, refinement ancestry and buffer choices, evolved
   target recovery and a measured radial coarse-particle census remain
   absent. No measured contamination, feedback convergence or magnetic
   qualification follows from these controls.
