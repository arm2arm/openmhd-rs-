# Which disc methods belong in OpenMHD-RS?

**13 December 2026 UTC · source and code review at `7cb8b2f6f0`**

**Update on 26 December.** The [magnetic shearing box](../../benchmarks/discs/magnetic-shear/README.md)
implements the radial map of [Gressel & Ziegler](https://arxiv.org/pdf/astro-ph/0701903)
on a regular moving Voronoi lattice. It passes the smooth controls for
items 1 and 3 of the M6a sequence below. Its residual vector potential
and imposed mean field have separate updates. The [coupled solver](../../benchmarks/discs/magnetic-disc/README.md)
also passes the force and work controls for a thin sheet and a vertically
periodic volume. The [stratified gas](../../benchmarks/discs/stratified-magnetic/README.md)
uses vacuum gravity and reflecting vertical-field walls. It passes
equilibrium, linear growth and short 3D cooling checks. The [M6a checklist](../DEVELOPMENT_STATUS.md#m6a-progress-on-the-two-dimensional-sheet)
distinguishes these tests from the remaining sheet calculations.
The original review follows.

[M6](../ROADMAP.md#m6--self-gravitating-disc-physics-future-unscheduled)
was unscheduled when this review was written. On 25 December work on the gas and dust
part began, and the [results are here](../../benchmarks/discs/shearing-box/README.md).
At the time of the review, neither disc stage had run. The useful first test is
a single shearing density wave with a known force. It can expose a wrong
boundary phase, force sign or gravity kernel before a turbulent flow hides
the error. A second independent test is the vertical force of a uniform
horizontal layer. It would fail if we removed the horizontal zero mode.

## Which papers answer which question?

| Question | Source and implementation consequence |
| --- | --- |
| Can a magnetised razor-thin sheet sustain gravitoturbulence? | [Riols & Latter 2016, §§2.2–2.4 and Appendix A](https://arxiv.org/pdf/1605.01873). M6a uses a shearing sheet and the unsmoothed sheet potential in Eq. 11. |
| How do gas and dust support their own vertical weight? | [Rendon Restrepo, Ziegler, Villenave & Gressel 2025, §§2–3 and Appendix D](https://arxiv.org/html/2503.13136v1). Use the limiting profiles as M6b references. The general stratification formula is approximate. |
| How do we solve Poisson with an open vertical direction? | [Rendon Restrepo & Gressel 2026, §§2–3](https://arxiv.org/html/2510.10070v2). The SASHA and VGF-HybridBC solvers address this boundary problem. Their performance and convergence refer to NIRVANA-III. |
| Does vertical averaging change the 2D force? | [Rendon Restrepo et al., thin discs I](https://arxiv.org/abs/2506.10812) and [Rendon Restrepo, thin discs 2](https://arxiv.org/abs/2605.13461) concern finite-thickness gravity. Keep this model separate from the M6a razor-thin comparison. |
| What about global spirals? | [Van den Bossche & Gressel 2026](https://arxiv.org/abs/2603.23317) is related science. A local box cannot establish global spiral morphology. |

The conclusion of [bi-fluid paper I](https://arxiv.org/html/2503.13136v1)
announces a 3D gas and dust simulation study. I could not verify a separate
identifier for that follow-up in arXiv or the [AIP publication list](https://www.aip.de/en/research/mhd/publications/).
Leave the comparison open. The 2026 Poisson paper supplies a method.
The numbered thin-disc sequel is a different series.

## What about Gressel’s magnetised disc winds?

There is another plausible interpretation of the disc goal. The
[Gressel et al. 2015 global wind models](https://arxiv.org/abs/1501.05431)
include Ohmic and ambipolar diffusion. Their global geometry matters
for the wind. [Gressel et al. 2020](https://arxiv.org/abs/2005.03431)
also model stellar irradiation, radiation transport and thermochemistry
in axisymmetry.

These are outside the current local self-gravity milestones. No global
wind driver or ambipolar, irradiation or thermochemical model was found
in the Rust workspace. If this direction is chosen later, qualify
ambipolar and Ohmic decay with heat recovery first. Then test vertical
flux transport and angular momentum loss through the disc surface,
vary the radial and vertical boundaries and measure the mass flux on
both sides. A local stress or dust scale height comparison alone cannot
validate a global wind. No new milestone is implied here.

## Where the Rust code stops

| Code reviewed | Reusable part | Missing for M6 |
| --- | --- | --- |
| [Moving geometry](../../crates/moving-mesh/src/) and [3D images](../../crates/moving-mesh/src/three_d/types.rs) | Ownership, periodic images, shared faces, volume checks | Time-dependent radial image offsets, corresponding velocity jumps, remap times, restart through an image change |
| [Vector potential](../../crates/mhd-vector-pot/src/gauge.rs) and [auxiliary grid](../../crates/mhd-vector-pot/src/auxiliary.rs) | Mean field and point sources including the resistive term −ηJ | Coupled shear remap of potential, cleaning scalar, mean field and grid. A point source alone cannot reproduce a resistive heating budget. |
| [Particle mesh](../../crates/cosmology/src/mesh.rs) | FFT planning and periodic deposition machinery | The planar reduction keeps the 3D periodic inverse-square wavenumber kernel at zero vertical wavenumber. Both disc kernels below need separate operators. |
| [Gas and particle control](../../crates/cosmology/examples/coupled/mod.rs) and [work measurements](../../crates/cosmology/examples/coupled/budget.rs) | Total source mass, separate momentum and work accounting | Drag, dust fluxes, vertical tides, prescribed diffusion and shear work. Collisionless matter has no stopping time. |
| [MPI example](../../apps/openmhd-mpi/examples/coupled-box-mpi.rs) | Rank-owned face and short-force work, cross-layout comparison | Sheared halos, scalable distributed fields and padded vertical transforms |

## M6a implementation order

1. **Set the frame and boundary map.** Specify the background shear
   $u_y=-Sx$, the velocity variable carried by fluxes and the epoch
   of the last periodic alignment. Carry Coriolis and tidal terms together.
   For a radial wrap, map positions, velocities, momentum and energy
   consistently at both flux stages. Measure the external shear work.
   Start with hydrodynamic shear and an epicycle. Repeat across a remap,
   a checkpoint and a change of rank layout.
2. **Verify the sheet force before coupling it.** In the convention of
   [§2.3](https://arxiv.org/pdf/1605.01873), shift each density row in
   Fourier space by the phase $\exp[-i S k_y x (t-t_p)]$. Transform
   the periodic field, apply
   $\Phi_{\boldsymbol k}=-2\pi G\Sigma_{\boldsymbol k}/|\boldsymbol k|$
   for nonzero modes, compute the acceleration $-\nabla\Phi$ in the
   physical frame and undo the shift. The uniform sheet has no horizontal
   acceleration. Test an analytic cosine first, then an oblique shearing
   mode at fractional and integer offsets. Separate transform error from
   cell-to-grid transfer. Require constant preservation, mass conservation
   and measured self-force and net impulse. Document the time-dependent
   wavevector and transform signs in the implementation.
3. **Check the shear seam magnetically.** Transport the imposed toroidal
   mean field separately. Specify how periodic residual A, the gauge,
   cleaning scalar and auxiliary origin transform. Check physical B on
   both sides, mean flux, a constant state and a magnetised shearing wave.
   Record the exact curl and independent divergence stencils. The target
   paper uses PLUTO. It does not prescribe a moving-Voronoi gauge remap.
   This derivation and a deforming-mesh qualification remain open.
4. **Turn on the thermal and dissipative terms separately.** Test cooling
   of internal energy at fixed density, viscous and resistive decay with
   heat recovery, then conduction. Keep the cooling time, plasma pressure
   ratio and numerical energy corrections separate. Test stable and
   unstable axisymmetric modes at matched thermodynamic closure. Use
   Eq. 9 for the stress normalization, including the Reynolds, Maxwell,
   gravitational and viscous terms. Compare saturation only after these
   controls and a resolution study.

## M6b implementation order

1. **Test vacuum gravity independently.** Use the sum of the gas and dust
   densities. For a horizontal mode of magnitude $k$, the Green function
   at vertical separation $s$ is $|s|/2$ at $k=0$ and
   $-\exp(-k|s|)/(2k)$ otherwise. Convolve with density and multiply
   by $4\pi G$ ([Eqs. 9–11](https://arxiv.org/html/2510.10070v2)).
   Preserve the physical mean layer even when fixing a potential offset.
   First compare direct 1D quadrature to the centred and displaced Gaussian
   in Eq. 16 and the horizontal cosine product in Eq. 20. Check forces as
   well as potentials, including both boundary layers. Then compare a
   truncated-kernel implementation of Eqs. 12–15 against that reference.
   Budget four times the vertical extent for the direct VGF-HybridBC
   implementation. Padding is scratch space. Define force ghost cells and
   the gas and dust surface conditions separately. Repeat with shear.
2. **Test drag and advection independently.** For uniform densities and
   dust drag acceleration $-(v_d-v_g)/t_s$, conserve barycentric momentum
   and compare the relative velocity against
   $w_0\exp[-(1+\rho_d/\rho_g)t/t_s]$. Check small and large stopping
   times, non-negligible backreaction, relative advection across a moving
   face and kinetic energy lost to drag. Specify where that energy goes
   for each EOS. Include terminal settling under differential forcing.
3. **Match the closure of paper I.** [Eqs. 4–10](https://arxiv.org/html/2503.13136v1)
   balance settling against diffusion of the **dust-to-gas ratio**.
   The effective dust support involves diffusivity divided by stopping
   time. Pressureless drag alone cannot produce that equilibrium. Start
   with the constant-stopping-time limits of Appendix D. Compare normalized
   column densities and profiles for weak self-gravity (Eq. 65) and a
   gas-dominated self-gravitating slab (Eq. 68). Separate external stellar
   gravity, disc gravity and turbulent support. Measure turbulent diffusion
   independently before using it to predict a scale height.
4. **Couple only after the prerequisites in M6 pass.** First compare
   stratified hydro and dust settling with the [2017](https://arxiv.org/abs/1706.06537)
   and [2020](https://arxiv.org/abs/2003.01167) controls. Magnetised
   stratified runs need their own vertical magnetic boundary prescription.

This is a test design. Before execution, freeze the EOS, units, initial
conditions, box size, resolutions, clocks, error norms, restart points,
tolerances, sample windows and failure stops. No disc result or runtime
estimate follows from the periodic cosmology tests.
