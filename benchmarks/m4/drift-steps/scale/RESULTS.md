# 64³ vortex with individual gas timesteps at t = 1

13 December 2026 UTC · [Registration](REGISTRATION.md) · [Restart tests](README.md) ·
[Archive index](../../../../tests/reference/m4_drift/0de1662a25/vortex-64/index.json) ·
[Fixed report](../../../../tests/reference/m4_drift/0de1662a25/vortex-64/fixed/comparison.json) ·
[Rigid-rest report](../../../../tests/reference/m4_drift/0de1662a25/vortex-64/rigid-rest/comparison.json)

**Both charts passed the unchanged accuracy and spectrum limits.**
The fixed run used mixed CFL bins in 2,660 of 2,661 synchronized
intervals. The rigid-rest run used them in 2,735 of 2,736 intervals.
Neither required a retry, an energy injection or an entropy repair.
This result covers regular periodic meshes with fixed neighbours.

## Accuracy at the registered endpoint

Each run used a periodic unit cube, 64³ cells, γ = 5/3, μ₀ = 1 and
binary64 arithmetic. The rigid-rest coordinates translate at
(0.5, −0.25, 0.125). Compare all results in the laboratory frame.
The local profile uses total energy and automatic dyadic CFL clocks
with a ceiling of 1/384 on Drift source `0de1662a25`. The synchronized
Drift control uses `bdeda42e1f` at 1/6144. The independent reference
is the registered Athena++ constrained-transport (CT) vortex at 128³,
cycle 1,467. Each comparison uses the [frozen C03 limits](../../../m2/c03/freeze_v1.json)
on a common 16³ grid.

| Chart | Pair | Passed | Magnetic vector L1 | Magnetic spectrum L1 |
| --- | --- | ---: | ---: | ---: |
| Fixed | Local vs CT128 | 13/13 | 0.03506475 | 0.00142311 |
| Fixed | Local vs synchronized | 13/13 | 1.00329e−5 | 5.06303e−7 |
| Fixed | Synchronized vs CT128 | 13/13 | 0.03506413 | 0.00142332 |
| Rigid-rest | Local vs CT128 | 13/13 | 0.04744159 | 0.00305929 |
| Rigid-rest | Local vs synchronized | 13/13 | 2.11945e−5 | 7.44454e−7 |
| Rigid-rest | Synchronized vs CT128 | 13/13 | 0.04743783 | 0.00305937 |
| Both | Limits | | 0.05387458 | 0.00333395 |

Each row covers twelve volume-weighted absolute L1 field differences
and one L1 error in the resolved magnetic spectrum. The 78 passing
checks include 26 repeated reference checks. The tightest local
comparison was x-momentum in rigid-rest coordinates after conversion
to the lab frame, 0.01468527 against 0.01496891, leaving 1.89% of
the limit. Density L1 against CT128 was 0.00756785 on the fixed chart
and 0.00951667 on the rigid-rest chart.

For each endpoint the conservative remap covered 262,144 source cells
and 4,096 comparison cells with exact volume coverage. The maximum
normalized transfer error for local runs was 2.12e−19. CT restriction
preserves the magnetic energy computed on the native reference mesh.
The comparison constrains the registered coarse observables. It cannot
establish agreement on every native mode.

## Clocks and conservation

The [pending-flux restart tests](README.md#restart-with-flux-pending)
were prerequisites for the two nnewl2 runs. Each continuation used one
process, 32 Rayon workers, one BLAS thread and 48 GiB. Keep a checkpoint
every 512 events after the verified first 16, including the final
shorter interval. The recorded totals below include the initial 16
events. The timings cover just the continued segments.

| Measurement | Fixed | Rigid-rest |
| --- | ---: | ---: |
| Segments after preflight | 21 | 22 |
| Wall time of continuation calls, hours | 2.84 | 2.95 |
| Events through t = 1 | 10,641 | 10,941 |
| Peak cells with pending flux | 41,068 | 41,740 |
| Cell updates | 1,126,771,768 | 1,151,485,477 |
| Committed face transfers | 3,435,135,878 | 3,518,624,263 |
| Transfers across different bins | 219,282,296 | 256,671,328 |
| Riemann solves | 8,369,209,344 | 8,605,138,944 |
| Projections | 10,642 | 10,942 |
| Minimum density | 0.02877585 | 0.02928129 |
| Minimum pressure | 0.00447557 | 0.00453141 |
| Maximum absolute normalized budget residual | 6.949e−12 | 6.945e−12 |
| Maximum projection residual | 9.591e−13 | 1.027e−12 |
| Endpoint cell least-squares divergence RMS | 0.02192522 | 0.02569954 |
| Endpoint face-mean divergence RMS | 0.02192522 | 0.02569954 |
| Endpoint limited-face divergence RMS | 0.02568550 | 0.02701295 |

Both registers closed at t = 1. The native mean field met the 1e−10
normalized bound. Each divergence value is the volume-weighted RMS
of the cell radius times the named discrete divergence divided by
the local field magnitude plus 1e−12 times the reference field
scale. Only limited-face RMS has the registered 0.1 endpoint gate.

The [older dual-energy comparison](../../mhd_local_steps/SCALE_RESULTS.md)
failed against CT128 with both clock choices. The [earlier solver
investigation](../../../../docs/SOLVER_REVIEW.md) and [full-weight
HLLD control](../../../m2/c03/HLLD_CONTROL.md) motivate the separate
Drift profile. The two successful profiles here have different
executables and step ceilings. The small local-to-synchronized
differences do not isolate one solver change, establish temporal order
or demonstrate a speedup. The original failures and defaults stand.
Cost at matched accuracy, changes in neighbours, asynchronous gravity
and MPI migration need other experiments.

## Replay the archive

The [verification record](../../../../tests/reference/m4_drift/0de1662a25/vortex-64/checks.json)
binds both replays to the same 41 input files. Each system used one
core and 2 GiB. Both nnewl2 and REANA reproduced all 78 scores and
rejected all 14 altered records.

Use Python 3.10 or later with NumPy. The archive verifies the exact
source of its geometry helper. Later revisions changed that helper.
From the repository root, extract the reviewed tree into a fresh
directory so that all input hashes can be checked together. The
commands leave the current checkout untouched.

```sh
set -eu
snapshot=$(mktemp -d)
git archive 133d538b2e7d57fec4410673f9a8e2d04cc0bf43 | tar -xf - -C "$snapshot"
cd "$snapshot"
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -B benchmarks/m4/drift-steps/scale/review_vortex.py
python3 -B benchmarks/m4/drift-steps/scale/test_vortex.py -v
```

[The reviewer](review_vortex.py) checks the source and freeze IDs,
preflight restart, command and checkpoint chain, cumulative clocks,
all three grid pairs and all 78 error values. Each negative-control
test changes one quantity at a time. The 14 trials cover ancestry,
missing or truncated histories, altered grids, changed spectrum or
threshold and an invalid coverage claim in each chart.

[The export](export_vortex.py) repeats the native remap independently
of the original [field comparison](compare_vortex.py). For each chart
it saves the three projected grids and all continuation events and
receipts. The [prefix archive](../../../../tests/reference/m4_drift/0de1662a25/vortex-64-prefix.json.gz)
supplies the initial events. The repository holds hashes for the large
binary checkpoints and native snapshots. Rechecking those bytes and
native divergence requires the original simulation output. For a fresh
export use the [same input directories](README.md#reproduction) and
a new output directory per chart.

```sh
python3 -B benchmarks/m4/drift-steps/scale/export_vortex.py fixed "$REFERENCE_DIR" "$FIXED_DIR" fixed
python3 -B benchmarks/m4/drift-steps/scale/export_vortex.py rigid-rest "$REFERENCE_DIR" "$RIGID_DIR" rigid-rest
```
