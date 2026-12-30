# Replay the live shock trials

The [protocol](PROTOCOL.md) was fixed at `9b621ff7a` after the joint
screens. Test-only source
`2167086763f2314298d48d347a7a2f9bdd57b309` produced the measured
binary with SHA-256
`c7906d63b2482ba864a13eaf7011c9ecb43a1354adf6f4005856a3f4a3b127f6`.
The [driver](../../../../../../../crates/galaxy-sim/src/magnetic/carried/heat/tests/planar.rs)
advances the gas and the [shared flux calculation](../../../../../../../crates/galaxy-sim/src/gas/planar/exchange/subcell/live.rs)
operates on the two stage meshes. The [stream model](../METHOD.md)
and [case definitions](../../planar/PROTOCOL.md) specify inputs
and units. No analytic cuts or labels enter the flux replacement.

From the repository root with Python 3 and Matplotlib for the figure

```sh
l=benchmarks/galaxy/stellar-winds/magnetic/shock/subcell/live
python3 -B "$l/tracked.py" receipts
python3 -B "$l/outcome.py" --csv results/tracked-report
python3 -B "$l/evolution.py" results/tracked-report
```

[tracked.py](tracked.py) checks historical workflow identity, script,
binary, progress checksum, test name and completion for each
[packet](rows/). [outcome.py](outcome.py) recomputes eligibility from
the [previous rows](../rows/), verifies jump and observer controls,
checks identical initial geometry and restart bytes by digest and
replays the [conservative budgets](../../planar/REPRODUCE.md). Both
the unmodified and tracked runs contribute to the endpoint tables.

## Additional records

* TRACK gives the zero-based gas step, stage (old 0 or new 1),
  total and replaced face counts, maximum patch closure and
  reversal error, and largest absolute change from the native
  face row divided by h². Counts span the whole mesh.
* LIVE gives step, stage, class (upstream 0, cut 1 or downstream 2),
  boundary count, reference transfer and signed mass error into
  the central 128 labels. Then come the sums of absolute face
  errors in mass, vector momentum and energy. These include the
  half-step weight and division by 128 h³ in the incident units.
* CLOSE gives step, measured mass change of that group, measured
  boundary transfer and additional donor transfer in the same units.
  The two contributions must sum to the change. Summed reference
  transfer and signed mass errors must give the boundary transfer.

## Exports

* `cases.csv` contains global changes, extrema at the final outer
  endpoint, counts and residuals. `tracks.csv` gives the TRACK rows.
* `trajectory.csv` contains all accepted central group gas samples
  through the end of the last outer step. Select the **first** sample
  with travel s t / h ≥ 2 for comparison. `endpoints.csv` contains
  all four groups at that sample. `screens.csv` applies both original
  entropy limits separately per tile and flux.
* `stages.csv` gives the LIVE records, including empty selections.
  `windows.csv` pools the old and new evaluations for each class and
  across classes. Windows use the step's opening travel with the
  same inclusive lower and exclusive upper bounds as before.
* `errors.csv` further breaks down endpoint density and pressure.
  This is a follow-up diagnostic. For each cell divide every mass
  error by the **endpoint** reference mass and every thermal-energy
  error by the endpoint reference thermal energy. These are exactly
  the two fractional state errors because the measured and reference
  volumes are identical. Use the same denominators for the initial
  difference, sum of both stage contributions, donor correction,
  reference integration remainder and changes between steps.
  Compute signed and absolute means after division. The signed
  terms must recover each cell's final fractional error within 10⁻¹⁰.
  The common initial states have different endpoint denominators
  across trajectories. Only signed contributions add.

## Rebuild and prepare the independent workflows

Follow the [Rust build recipe](../../REPRODUCE.md#rebuild-and-prepare-independent-workflows)
at the measured source through creation of `results/shock-solver`.
Use the current scripts to stage the cases in new directories.

```sh
python3 -B "$l/tracked.py" controls results/shock-solver results/tracked-controls
python3 -B "$l/tracked.py" profiles results/shock-solver results/tracked-profiles
```

Submit all twelve controls concurrently to REANA in separate
workflows with fresh names and caching disabled. Check all twelve
outputs before submitting the twelve profiles concurrently in the
same way. Retrieve `progress` and `receipt` for each case. Keep fresh
results separate. Historical workflow names begin with
`om26-mst-c21670867-` for controls and `om26-mst-21670867-` for
profiles, followed by the case tag and `.1`.

Every job specified four CPUs, 4 GiB, four Rayon workers and one
thread for each of the Rust harness, BLAS and OpenMP. All receipts
reported nproc 1, CPU limit `max 100000` and 4294967296 bytes.
Uploads were interrupted before execution for eight controls
and three profiles. We restored missing or partial inputs,
downloaded both inputs for each of those workflows and verified
their digests before starting the same IDs. Regenerating the
inputs with the measured binary reproduced all 72 submitted files
byte for byte.
