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
