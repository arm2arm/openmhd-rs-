# Where the inclined tube loses magnetic energy

## First cell crossing

Compact and Screened lose 2.64% and 2.54% of the initial magnetic
energy respectively. **The two losses occur in different updates.**
Compact loses 99.99% of that energy in the finite-volume induction
target. Screened loses 99.42% of its decrease between that target
and the field recovered from the vector potential. The mean absolute
axial field is 31.5 times larger with Compact.

![Energy changes and axial field on the first cell crossing](short.png)

All six 64-step histories ran independently on REANA at fixed
16 × 16 × 32 through t = 1/16. Each signed entry below is a percentage
of the initial discrete magnetic energy. The first two columns sum
to the net change. The last two columns give a second accounting of
the **same** change. Geometry contributed zero on this fixed mesh.
Rounding can affect the final digit.

| Profile | Face induction | Target to curl | Net | Raw potential | Correction |
| --- | ---: | ---: | ---: | ---: | ---: |
| Drift | −0.021658 | −0.000047 | −0.021705 | −9.279163 | +9.257458 |
| Resolved | −0.021658 | −0.000047 | −0.021705 | −9.279163 | +9.257458 |
| Cold | −0.090193 | −0.000049 | −0.090242 | −9.222056 | +9.131814 |
| Compact | −2.642640 | −0.000296 | −2.642935 | −8.417788 | +5.774853 |
| Screened | −0.014863 | −2.526333 | −2.541196 | −8.586072 | +6.044876 |
| Limited linear | −4.645525 | −0.002032 | −4.647557 | −9.043192 | +4.395635 |

## Half a box crossing

**The first-crossing pattern holds through 512 steps.** Compact loses
14.50% of the initial energy, almost all in the face update. Screened
loses 15.43%, and 99.69% of that appears between the target and the
recovered field. Each entry is a percentage of the initial energy at
t = 1/2, with the same columns as above.

| Profile | Face induction | Target to curl | Net | Raw potential | Correction |
| --- | ---: | ---: | ---: | ---: | ---: |
| Drift | −0.1245 | −0.0002 | −0.1247 | −74.3694 | +74.2447 |
| Resolved | −0.1245 | −0.0002 | −0.1247 | −74.3694 | +74.2447 |
| Cold | −0.4493 | −0.0002 | −0.4495 | −70.7825 | +70.3330 |
| Compact | −14.4977 | −0.0007 | −14.4984 | −48.8704 | +34.3720 |
| Screened | −0.0484 | −15.3840 | −15.4324 | −51.3520 | +35.9196 |
| Limited linear | −23.3757 | −0.0107 | −23.3864 | −48.4965 | +25.1101 |

The net changes match the [energies of the original half crossing](../RESULTS.md#half-a-box-crossing).
Compact and Screened end with similar energies and very different mean
axial fields, 0.006216 and 0.000235 of the initial RMS. Losing energy in
one update or the other therefore does not decide on its own whether a
profile resembles Figure 15. Neither agrees with both printed curves.

The [six receipts](steps-512/provenance.json) and the [complete measurements](results.json)
are in this folder. The six T records are [raw outputs](../../../../RAW_OUTPUTS.md).
After fetching them, replay with

    python3 -B induction.py . --through 512 | cmp - results.json

### The first difference between Drift and Screened

At the first predictor the two runs have identical hashes for the
opening field, all face exchanges, the target and the geometry and
raw potential transfers. Both targets have energy 1.000231918 in
initial units. The first recovered fields differ, with energies
1.000231908 and 0.999761909. The corrector already sees different
exchanges and targets. Every subsequent target starts from the actual
accepted state. Adding up its changes cannot predict a separate
trajectory without field recovery. Screening changes both weights
and pass count, so this comparison cannot separate their effects.

Drift and Resolved have identical diagnostic records throughout.
All six profiles still miss the [two printed ranges](../RESULTS.md#first-cell-crossing).
These results describe the OpenMHD-RS methods. They do not identify
the cause of a difference from the paper's implementation.

### Verification and replay

The [observer](../../../../../crates/mhd-vector-pot/examples/inclined_tube/induction.rs)
at `c43b318d22` checked 8,192 cells and 24,576 faces per stage.
The largest normalized field and local energy residuals were
2.17 × 10⁻¹⁶ and 5.17 × 10⁻²⁰. The [external reader](induction.py)
checks the recorded maxima, both aggregate identities, field hashes
between stages and the saved frames. It cannot recompute individual
face exchanges from the summaries. The largest stage and accumulated
energy errors were below 1.97 × 10⁻¹⁶ and 1.13 × 10⁻¹⁶ of the initial
energy. Only correctors contribute to the cumulative values.

All [11 Rust](rust-controls/provenance.json) and
[eight reader](controls/provenance.json) controls passed separately.
The [six receipts](steps-64/provenance.json) preserve the combined
output hashes. Each packet stores only the 128 new T lines. Inserting
each predictor and corrector pair before the original step's first
S line reconstructs the native stdout byte for byte. The original
histories are pinned in the [protocol and reader](PROTOCOL.md).

From this directory, replay the [complete measurements](short.json)
with Python. The plot additionally needs Matplotlib.

    python3 -B induction.py . --through 64 | cmp - short.json
    python3 -B plot_budget.py
