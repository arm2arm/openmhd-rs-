# Separate translation from deformation of the gas deposit

This follow-up to the [assignment measurement](ASSIGNMENT.md) uses
only the eight saved histories. It compares the work of translating
a normalized cell assignment through a fixed potential with that of
gathering its spectral force. The archived total field also includes
short forces. No solver changes or new evolutions follow from this
comparison.

## Two paths

Let c and w denote the comoving x centroid and width. Verify that
the product cells retain their y and z centres and widths to 10⁻¹⁴.
Hold those transverse assignments fixed. Use periodic displacements
strictly shorter than half the box. For each gas ID set

    H(c,w) = −ā m̄ W(c,w)ᵀ Φ̄

with separate arithmetic means for scale factor, gas mass and
deposited PM potential. Compare changing c first, then w, with
changing w first, then c. The translation term is the mean of
H(c₁,w) − H(c₀,w) at w₀ and w₁. The shape term is the mean of
H(c,w₁) − H(c,w₀) at c₀ and c₁. Retain the signed difference
between translation at the new and old widths and its absolute
sum over IDs. Intermediate rectangles need not tile the box.
Only the sum of the two terms is unique.

At each boundary independently compute the x acceleration on the
PM nodes. Multiply the [potential kernel](ASSIGNMENT.md) by −i kₓ,
setting just this derivative to zero on the even-side x Nyquist
plane. The other modes, including transverse Nyquist modes, enter
the full kernel. Gather using the original assignment. Keep the
signed gas and particle forces and check their cancellation.
There is no particle self correction to the odd force kernel.

For each width integrate ā m̄ W(c,w)ᵀ ḡₓ dc along the same translation.
Use the same mean weights and potential as above. Independently
integrate −ā m̄ (∂W/∂c)ᵀ Φ̄ dc. The derivative of the averaged hat
in x is the difference of the point hats at the two ends divided by
the width. Split when either end crosses a PM node. The two
integrands are piecewise quadratic and linear respectively, so
two-point Gauss quadrature is exact in real arithmetic. Average
both widths as for H. Keep the signed work, sums of magnitudes and
the difference between the spectral and differentiated weight
results. Separately compare the actual two-endpoint trapezoid of
a m Wᵀgₓ with this integrated spectral work. Its weights vary in
time. Report total centroid work from the [path record](WORK.md)
minus that PM trapezoid as an inferred remainder including all
reconstruction errors.

## Checks and execution

Authenticate the original trajectory and recompute the PM energy
and work identities. Compare all step sums of translation plus
shape to the [previous gas motion term](assignment.json). Check
the integrated assignment derivative against both endpoint
differences by ID. Report absolute arithmetic errors above 10⁻¹⁴.
No bound on the physical force discrepancy is inferred from this.
Use the 30³ and 33³ cases separately because the Gaussian length
and cutoff change with the grid.

Run each method of Shape in a separate concurrent REANA workflow
with one CPU, one thread and 1 GiB. Stage review.py, assignment.py,
shape.py and test_shape.py. Require all standard-library controls
before reducing the stored trajectories with NumPy. Use

```sh
python3 -B test_shape.py Shape.test_NAME -v
python3 -B shape.py rows
```

## Correction to the path-order control before reduction

In the [first attempt](shape-attempt/provenance.json) four controls
passed and `test_path_order` failed. It expected a nonzero interaction
for a path from −0.05 to +0.05 through the periodic origin. In this
example the interpolated potential is 2 + 5x − 20 max(x,0) throughout
both intervals. Its even part contributes identically at opposite
centres for either width. The odd part is linear, so its average
does not depend on width. Zero is the correct interaction.

Keep the symmetric case with an explicit zero check. For a second
case change only the final centre to +0.075. Integrating the same
linear pieces at widths 0.125 and 0.25 gives translation terms
0.8625 and 0.75, hence an interaction of −0.1125. Require each
value to 10⁻¹⁴. Repeat all five controls with the same reader and
the corrected test before any reduction. No trajectory or physical
limit changed.
