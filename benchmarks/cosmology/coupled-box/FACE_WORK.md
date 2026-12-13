# Fixed-grid work from face transport

Register before evolution on `787eb7e4e3`. Use the original
[control specification](README.md) and [sheet problem](CROSSING.md)
with the same periodic boundaries, EOS, fields, clocks, tree settings
and initial conditions. The default retains velocity work. The
`--face-work` experiment uses the fixed-site limit of the potential
form of [Springel (2010), §5.4, eq. 96](https://arxiv.org/pdf/0901.4107#page=28).
The time centering and expansion factors here are project choices.

For positive transported mass m from cell i to j use

    V_i = (a_start Φ_i,start + a_end Φ_i,end) / 2
    W_ij = m (V_i − V_j).

Each neighbour receives half of W_ij. Advected fluid energy remains
equal and opposite at every shared face. The two gravity contributions
to gas energy have the same sign. The first impulse predicts the
hydro step with its usual kinetic work. Deduct that exact increment
per cell from the integrated face work supplied in the final impulse.
Pressure and rates are recomputed before committing a source. Stop
on nonpositive pressure. There is no global energy adjustment, floor,
change to momentum integrals, or change to the dark matter kicks.
Record the choice in the checkpoint. Moving volumes need additional
work and are outside this experiment.

## Comparison

After release tests, use one REANA workflow per case with eight cores
and 10 GiB. Keep every accepted history and failed attempt. Repeat the
8³ and 16³ default 192-step histories byte for byte. Run the new
source on the homogeneous static and expanding controls, static
offset, cold and warm 8³ modes and the four crossing configurations.
Repeat the same midpoint restarts as in their original protocols.

Require every applicable original check, including the two comparisons
under time refinement. For the new source require the sum of absolute
per-step differences between gas energy gain and transported work below
10⁻¹¹ code energy units in each run. For each crossing require the peak
expansion-adjusted energy error below one tenth of the corresponding
original error. Report the central entropy before the cold fold, the
peak density, reversal and remaining defect. Keep spatial convergence
and shock accuracy independent. A failed trial stops promotion of the
source. No run with this switch changes the original verdict.
