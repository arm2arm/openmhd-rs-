# References and technical resources

Every work cited anywhere in the repository, with where and how often it is used, is collected in the [knowledge graph](KNOWLEDGE_GRAPH.md). This page keeps the starting references.

## Primary method

Springel, V., Mayer, A. C. & Pakmor, R. (2026), *Divergence-free magnetohydrodynamics on a moving mesh*, [arXiv:2609.35989](https://arxiv.org/abs/2609.35989). The implementation must be traced to the **full text**, its version, equation numbers and appendices. This project is independent and does not claim an official AREPO affiliation.

## Earlier moving-mesh MHD literature

The [implementation review for #73](MHD_METHOD_COMPARISON.md) compares
the 2011 GLM system with the 2026 vector-potential equations, follows
one Rust timestep and identifies which benchmarks distinguish the methods.

- Pakmor, R., Bauer, A. & Springel, V. (2011), *Magnetohydrodynamics on an unstructured moving grid*, [arXiv:1108.1792](https://arxiv.org/abs/1108.1792).
- Mocz, P. et al. (2016), *A moving mesh unstaggered constrained transport scheme for magnetohydrodynamics*, [arXiv:1606.02310](https://arxiv.org/abs/1606.02310). **Do not assume it is numerically equivalent to the 2026 gauge.**

## Future disc physics

Targets for the unscheduled [M6 milestones](ROADMAP.md#m6--self-gravitating-disc-physics-future-unscheduled), added on 10 December 2026. See the [source review and proposed verification sequence](galaxy/M6_DISC_METHODS.md).

- Riols, A. & Latter, H. (2016), *Gravitoturbulence in magnetised protostellar discs*, MNRAS 460, 2223, [arXiv:1605.01873](https://arxiv.org/abs/1605.01873). M6a target.
- Rendon Restrepo, S., Ziegler, U., Villenave, M. & Gressel, O. (2025), *Gravito-turbulent bi-fluid protoplanetary discs I. An analytical perspective to stratification*, A&A 697, A126, [doi:10.1051/0004-6361/202453434](https://doi.org/10.1051/0004-6361/202453434), [arXiv:2503.13136](https://arxiv.org/abs/2503.13136). M6b target.
- The announced paper II of the same series, which paper I describes as 3D shearing-box simulations. A second search on 13 December 2026 did not establish an identifier. M6b target.
- Rendon Restrepo, S. & Gressel, O. (2026), *An efficient spectral Poisson solver for the nirvana-III code: the shearing-box case with vertical vacuum boundary conditions*, A&A 706, A65, [doi:10.1051/0004-6361/202557659](https://doi.org/10.1051/0004-6361/202557659), [arXiv:2510.10070](https://arxiv.org/abs/2510.10070). Method for the M6b Poisson solve.
- Riols, A., Latter, H. & Paardekooper, S.-J. (2017), *Gravito-turbulence and the excitation of small-scale parametric instability in astrophysical discs*, MNRAS, [doi:10.1093/mnras/stx1548](https://doi.org/10.1093/mnras/stx1548), [arXiv:1706.06537](https://arxiv.org/abs/1706.06537). M6b background.
- Riols, A., Roux, B., Latter, H. & Lesur, G. (2020), *Dust dynamics and vertical settling in gravitoturbulent protoplanetary discs*, MNRAS, [doi:10.1093/mnras/staa567](https://doi.org/10.1093/mnras/staa567), [arXiv:2003.01167](https://arxiv.org/abs/2003.01167). M6b background.

Related science outside the registered targets

- Gressel, O., Turner, N. J., Nelson, R. P. & McNally, C. P. (2015), *Global simulations of protoplanetary disks with ohmic resistivity and ambipolar diffusion*, [doi:10.1088/0004-637X/801/2/84](https://doi.org/10.1088/0004-637X/801/2/84), [arXiv:1501.05431](https://arxiv.org/abs/1501.05431).
- Gressel, O., Ramsey, J. P., Brinch, C., Nelson, R. P., Turner, N. J. & Bruderer, S. (2020), *Global Hydromagnetic Simulations of Protoplanetary Disks with Stellar Irradiation and Simplified Thermochemistry*, [arXiv:2005.03431](https://arxiv.org/abs/2005.03431).
- Rendon Restrepo, S., Rometsch, T., Ziegler, U. & Gressel, O., *Self-gravity in thin protoplanetary discs. I. The smoothing-length approximation versus the exact self-gravity kernel*, [doi:10.1051/0004-6361/202555989](https://doi.org/10.1051/0004-6361/202555989), [arXiv:2506.10812](https://arxiv.org/abs/2506.10812). Finite vertical thickness in a reduced model.
- Rendon Restrepo, S. (2026), [*Self-gravity in thin protoplanetary discs*, part 2](https://arxiv.org/abs/2605.13461). Convergence and the effect of softening on planet masses. This sequel belongs to the thin-disc series.
- Van den Bossche, M. & Gressel, O. (2026), *Formation of spirals in early stage protoplanetary discs*, [arXiv:2603.23317](https://arxiv.org/abs/2603.23317).

Earlier moving-mesh shearing-box work with AREPO (prior work, not targets; **no equivalence is assumed**):

- Zier, O. & Springel, V. (2022), *Simulating cold shear flows on a moving mesh*, [doi:10.1093/mnras/stac1783](https://doi.org/10.1093/mnras/stac1783), [arXiv:2205.07916](https://arxiv.org/abs/2205.07916).
- Zier, O. & Springel, V. (2022), *Simulating the magnetorotational instability on a moving mesh with the shearing box approximation*, [doi:10.1093/mnras/stac2831](https://doi.org/10.1093/mnras/stac2831), [arXiv:2208.01065](https://arxiv.org/abs/2208.01065).
- Zier, O. & Springel, V. (2023), *Gravito-turbulence in local disk simulations with an adaptive moving mesh*, [doi:10.1093/mnras/stad319](https://doi.org/10.1093/mnras/stad319), [arXiv:2212.02526](https://arxiv.org/abs/2212.02526).

## Engineering candidates

- Rust MPI / rsmpi: <https://crates.io/crates/mpi>.
- Rayon: <https://crates.io/crates/rayon>.
- Meshless Voronoi candidate: <https://crates.io/crates/meshless_voronoi>.
- HDF5: <https://www.hdfgroup.org/solutions/hdf5/>.
- Slurm: <https://slurm.schedmd.com/>.

Every imported algorithm must have recorded assumptions, version and any relevant upstream license restrictions.
