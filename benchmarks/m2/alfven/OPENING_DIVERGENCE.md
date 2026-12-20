# Can the B01 opening keep the compact field error and the earlier divergence?

20 December 2026 UTC. Register this diagnostic before evaluating it.
Retain the [four-width opening](PROJECTED_SPLIT.md) and
[compact comparison](COMPACT_SPLIT.md), with all previous decisions.
Use their 8³ Cartesian initial cells, both waves, three frames, periodic
unit cube, binary64, ideal gas γ = 5/3, permeability one, guide field
$k/\sqrt{14}$ and perturbation amplitude $a=0.1$ for $k=(1,2,3)$.
The catalog prescribes shear. Its initial cells are cubes.

1. Reuse the [quadratic shared-face symbol](SPLIT_SYMBOL.md) to obtain the
   analytic cell averages and three numerical fields. Compare the sampled
   and twice-corrected four-width potentials and the twice-corrected
   2.5-width potential. Reconstruct the signed linear-fit, arithmetic-face
   and limited-face divergence independently of the Rust executable.
   Read both sets of twelve digest-bound native traces. Six projected
   traces are repeated. Require agreement in each initial cell for all
   three signed values, in all three RMS values and in magnetic vector
   L1 divided by $a$, to 2e−11 absolute. Stop on mismatch.
2. On $N=8,16,32,64$ predict the same quantities on regular opening
   meshes. Keep the raw RMS and report the RMS difference from applying
   each operator to the analytic averages. Evaluate the limiter again on
   each field. It is nonlinear. Check signed periodic closure, the
   centered Fourier response and the squared-norm decomposition to
   2e−11. Finer grids are predictions only.
3. For the arithmetic-face divergence $D$, take the analytic averages
   $T$ and test function $\phi=DT/\|DT\|_2$. With means taken over all
   cells, periodic summation by parts gives

   $$\|DT\|_2 - \|DB\|_2 \le
   \langle D^*\phi,T-B\rangle \le
   \|D^*\phi\|_\infty\,\|T-B\|_1.$$

   Use the twice-corrected four-width RMS as a comparison value at each
   resolution. Report the resulting necessary lower bound on field L1
   divided by $a$, and the converse bound on RMS at the compact L1.
   Check the adjoint and a field saturating the corresponding Cauchy
   bound for L2. These bounds apply to every field on the periodic cubic
   cells, including fields with more than one Fourier mode. They do
   not apply to a nonlinear limiter or deformed cells.

Use one CPU and 2 GiB per replay on Slurm. Run the independent controls
first. Keep solver defaults, raw divergences, failure history and every
validation criterion. This comparison sets no new physical tolerance
and cannot qualify moving evolution or spatial convergence.
