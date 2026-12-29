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

## Through Ωt = 18

**The [eighteen-unit group](through-18.json) failed the energy
requirement.** The 32 transport comparisons passed. All eight
leading histories passed every numerical window at both finer
sampling rates, but the four radial controls failed 22 of their
92 windows. The whole group requires the controls. No subsequent
length was released.

All twelve processes completed and reproduced their earlier
histories through 12 byte for byte. They recorded 152,720 accepted
steps, 18 rejected attempts, 13,836 full stress samples and
36 checkpoints. The smallest accepted step was 1/1024 in every
run. The peak conservative budget discrepancy was below
1.43 × 10⁻¹⁴ per area and the gravity work discrepancy below
1.87 × 10⁻⁸. These checks use different quantities from the
finite-window stress balance.

### Radial controls

The same 22 of the 276 windows failed at 32 and 64 intervals per
unit. The table shows signed energy residual divided by cooling at
64 intervals per unit. Both starting steps agreed to the displayed
precision except where a range is shown. The absolute limit is 0.1.

| γ | [12,13] | [13,14] | [14,15] | [15,16] | [16,17] | [17,18] | [12,18] | [0,18] |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 0.0545 | 0.0620 | 0.0780 | 0.1218 | 0.1969 | 0.2775 | 0.1408 | 0.0693 |
| 5/3 | 0.0026 | 0.3461 | 0.5282 | 0.8456 | 1.5992 | 3.4979 to 3.4984 | 1.3783 to 1.3784 | 0.6311 to 0.6312 |

For γ = 5/3 with the 1/256 start in [17,18], storage was −0.081272,
cooling was 0.0334845 and shear power was −0.164929 per area.
Storage plus cooling minus shear power was 0.117141. Mixing in
the low-order flux contributed signed work at 2.4380 times the
cooling rate. For γ = 2 at the same start the corresponding
contribution was 0.03947 times cooling. Both full residuals remain
in the decision. At 32 samples the worst ratio was 3.49894,
at 64 it was 3.49836. The largest change across all windows was
0.00321 or less. Finer sampling alone did not remove the failures.

The pressure discrepancy passed on all 276 windows at both finer
rates and on the accepted steps, where its peak was below 4.88 × 10⁻⁸.
At 16 intervals per unit the 22 energy failures and the four earlier
pressure failures were present. The cumulative list also includes
those four pressure failures in each shorter group.

### Leading perturbations

Both late segments met all four [transport conditions](PROTOCOL.md#numerical-and-physical-decisions)
at both finer sampling rates. In [12,18] at 64 intervals per unit
the sum of Reynolds and gravitational stress was 0.005930 to
0.005939 for γ = 2 and 0.020657 to 0.020761 for γ = 5/3.
The [energy decomposition](DRIFT.md) finds continued drift and a
substantial contribution from stored energy. These histories span
0.9 cooling times. They cannot establish saturated transport.

Run `python3 -B extended.py rows --through 18` from this directory.
The archived decision prints the full report and returns status 1.
Invalid inputs return status 2. Run `python3 -B drift.py` for the
separate diagnostic.
