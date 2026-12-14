# Where the energy changes during the moving contact

14 December 2026 UTC · [Plan](PLAN.md) · [Trajectories](../README.md) · [Measurements and hashes](../../../../../../../../tests/reference/m4_face_work/69a4a39255/checks.json)

**The gas side of the gas–particle interaction accounts for 94.27% of
the remaining energy change with direct particle forces at H/4.**
The gas receives +1.22439e-4 of kick work from the particles. Changing
gas cell masses contributes −8.40397e-5 to the interaction potential
and changing volume weights contributes −1.18973e-6. Their sum leaves
+3.72093e-5 of the +3.94691e-5 total. Including the particle response
to gas brings the cross contribution to 95.55%.

These twelve replays use the same motion of 27 magnetized Voronoi
cells and 64 particles as the parent experiment. It spans 2H with
H = 1/256, a periodic unit cube, G = a = magnetic permeability = 1,
ideal gas with γ = 5/3 and binary64 arithmetic. The gas field and
both sides of the cross interaction use volume-integrated gas and
point-particle CIC on an 8³ grid. Only particle–particle gravity
changes between methods. The TSC TreePM runs use fully opened trees.
The numbers 32 and 64 refer to force mesh widths.

## Signed energy changes in code units

Each column includes the work on the named component and the part of
the potential change due to that component's redistribution. The two
cross columns split one interaction energy. All entries use the
particles' own trajectory for the indicated method and timestep.

| Particle method | Step | Gas self | Gas due to particles | Particles due to gas | Particle pairs | Total |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| direct | H | 1.7409e-6 | 3.7301e-5 | 5.1171e-7 | 2.2941e-7 | 3.9783e-5 |
| tsc32 | H | 1.7409e-6 | 3.7301e-5 | 5.1168e-7 | 1.0273e-6 | 4.0581e-5 |
| tsc64 | H | 1.7409e-6 | 3.7301e-5 | 5.1175e-7 | 5.7752e-7 | 4.0131e-5 |
| cic | H | 1.7409e-6 | 3.7325e-5 | 7.0602e-7 | 4.2692e-4 | 4.6669e-4 |
| direct | H/2 | 1.7413e-6 | 3.7261e-5 | 5.0556e-7 | 5.7360e-8 | 3.9565e-5 |
| tsc32 | H/2 | 1.7413e-6 | 3.7261e-5 | 5.0553e-7 | 8.5532e-7 | 4.0363e-5 |
| tsc64 | H/2 | 1.7413e-6 | 3.7261e-5 | 5.0560e-7 | 4.0553e-7 | 3.9913e-5 |
| cic | H/2 | 1.7413e-6 | 3.7280e-5 | 6.9880e-7 | 4.2661e-4 | 4.6633e-4 |
| direct | H/4 | 1.7414e-6 | 3.7209e-5 | 5.0401e-7 | 1.4341e-8 | 3.9469e-5 |
| tsc32 | H/4 | 1.7414e-6 | 3.7209e-5 | 5.0398e-7 | 8.1231e-7 | 4.0267e-5 |
| tsc64 | H/4 | 1.7414e-6 | 3.7209e-5 | 5.0405e-7 | 3.6252e-7 | 3.9817e-5 |
| cic | H/4 | 1.7414e-6 | 3.7228e-5 | 6.9699e-7 | 4.2653e-4 | 4.6620e-4 |

With direct particle forces, quartering the step reduces the particle
pair term by a factor of 16. The gas response to the particles changes
by only 0.25%. In the 8³ point CIC case the particle pair term dominates
instead. Neither a smaller gravity timestep nor the much better TSC
particle force resolves the cross term on these trajectories.

## Accounting and checks

* [The Rust diagnostic](../../../../../../../../crates/cosmology/src/mesh/volume.rs)
  solves twice at each kick epoch. Each solve deposits one component
  and samples both target sets. Gas self energy keeps the finite cell
  contribution. Point self energy excludes the assignment diagonal.
  Both evaluations of the cross potential must agree.
* Charge each force its impulse dotted into the average of the pre-
  and post-kick velocities for the **combined** kick. This allocates
  the mixed kinetic term without applying the forces in an arbitrary
  order. The [parent pair residual](../README.md) instead used mean
  force dotted into particle drift. For direct H/4 the kick timing
  difference of +1.43382e-8 explains the gap between +2.7835e-12
  there and +1.43410e-8 here.
* For a symmetric linear potential operator, the change in self
  energy is the change in deposited mass dotted into the mean
  endpoint potential. For the cross energy use each mass change
  with the **other** mean potential. For a gas cell of mass m
  and CIC weights w, use Δ(mw) = Δm × mean(w) + mean(m) × Δw.
  This is an exact endpoint identity. It makes no assumption about
  the flux history within a step.
* The [independent Fourier calculation](spectral.py) rebuilds the
  periodic CIC fields. The [replay](budget.py) checks the source
  seals, gas weights at 0, H and 2H, both cross evaluations,
  accelerations, work and total energy. The largest absolute
  discrepancy across the checks was 3.56e-15 or less, below 1e-10.
  Jobs 2241–2252 ran separately on nnewl2. Jobs 2239 and 2240 passed
  913 workspace tests (10 ignored) and 35 release tests. Job 2255
  passed all five archive tests, including corrupt inputs.

## Reproduce

From the repository root, replay all archived cases with Python 3.11
or later. To regenerate one case, use the example from `69a4a39255`
with the scripts and sealed parent data in this directory's revision.

```sh
dir=benchmarks/m4/adaptation/volume/work/force/live/budget
python3 -B "$dir/test_budget.py" -v
cargo build --release --locked -p cosmology --example volume-gravity-audit
python3 -B "$dir/budget.py" target/release/examples/volume-gravity-audit direct 4 direct-4 --threads 1
```

**Next check.** Compare the gas kick work with the potential change
from the actual mass transported across each moving face, especially
in the interval containing the contact. Resolve the local thermal
and momentum budgets before changing an energy update. These saved
orbits do not establish conservation in general collapse, adaptive
gravity clocks or an expanding domain. The solver update is unchanged.
