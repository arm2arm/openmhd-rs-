# Repeating the sheet histories before measuring later transport

## Through Ωt = 6

All twelve [registered histories](PROTOCOL.md) passed their first
stage on 27 December 2026 UTC. The Linux release at `63bb8eed2e`
reproduced the [earlier trajectories](../cadence/RESULTS.md)
including the attempted steps, stability records, thermal samples,
stress samples and final cells. Native rollback and checkpoint
digests were checked within each build. The physical comparison
excluded only the identifiers that depend on the build.

The [six-unit record](through-6.json) contains 32,894 attempts,
32,882 accepted steps, 4,620 full stress samples and twelve terminal
checkpoints. The smallest accepted step was 1/1024. The pressure
check at 16 intervals per unit once again failed on the four γ = 2
leading histories over [4,5]. The largest absolute discrepancy was
0.00110824. All 84 windows passed at both 32 and 64 intervals per
unit, with maximum discrepancies of 0.00027693 and 0.00006833.
The maximum accepted-step discrepancy was below 3.23 × 10⁻⁸.
The largest absolute energy residual at 64 intervals per unit was
7.158% of cooling or less.

For the leading perturbations over [0,6], the energy storage
rate divided by the cooling rate was 4.871 for γ = 2 and 3.174
for γ = 5/3, to three decimals. The sheet is still changing rapidly.
The numerical checks release the next group. They do not measure
a saturated mean stress.

The [workflow records](rows/provenance.json) include twelve exact
Rust controls and six reader controls. The [first reader attempt](first-controls/README.md)
is archived separately. From this directory use
`python3 -B extended.py rows --through 6` to verify the first stage.

## Through Ωt = 12

Every [twelve-unit history](through-12.json) repeated its shorter
prefix byte for byte through the checkpoint. The twelve longer
runs include 91,250 accepted steps, twelve rejected attempts,
9,228 full stress samples and 24 checkpoints. The 180 windows
passed at 32 and 64 intervals per unit and passed the pressure
check on every accepted step. At 16 intervals per unit the same
four pressure failures recurred in [4,5]. The cumulative report
lists them once for each length. At 64 the largest energy residual
over all windows was still 7.158% of cooling or less.

Over [6,12] the leading waves had positive gravitational stress.
Their combined gravitational and Reynolds stress exceeded both
the viscous stress and the corresponding radial control. The
azimuthal fraction of integrated density variance exceeded 0.10.
All 16 comparisons at the two finer sampling rates satisfied
the four diagnostic conditions. The table uses 64 samples per
unit and shows both phases and both initial step limits.

| γ | Reynolds + gravity | Viscous | Azimuthal fraction | Storage / cooling |
| --- | ---: | ---: | ---: | ---: |
| 2 | 0.019548 to 0.019556 | 0.001500 | 0.8630 | −0.1171 to −0.1169 |
| 5/3 | 0.025454 to 0.025459 | 0.001466 | 0.8071 to 0.8074 | −0.0873 to −0.0871 |

Storage changed sign between the first two segments. Part of the
cooling now comes from stored energy. The [registered screen](PROTOCOL.md)
also requires [12,18] before assigning a transport verdict. Replay
this stage with `python3 -B extended.py rows --through 12`.
