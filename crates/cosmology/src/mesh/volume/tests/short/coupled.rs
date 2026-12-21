use super::*;
use mhd_core::{IdealGas, Primitive};
use mhd_vector_pot::moving3::{
    CellAction3, CellState3, MeshMotion3, Model3, PeriodicMhd3, Result,
    local_steps::{AdaptiveSteps3, MovingSteps3},
};

const MEAN: Vec3 = [0.125, -0.0625, 0.25];
const WORK: usize = 500_000_000;
const NODES: usize = 1_000_000;

fn particles() -> Result<Vec<ComovingParticle>> {
    [
        (0.1, [1.94, 0.50, 1.8], [0.25, 0., -0.125]),
        (0.2, [0.01, 0.47, 1.83], [0., 0.125, 0.25]),
        (0.3, [0.61, 1.34, 1.68], [-0.5, 0.25, 0.]),
    ]
    .into_iter()
    .enumerate()
    .map(|(i, (m, x, q))| {
        Ok(ComovingParticle::from_canonical_momentum(
            ParticleId::new(EntityId::new(98, i as u64)),
            m,
            x,
            q,
        )?)
    })
    .collect()
}

fn setup() -> Result<AdaptiveSteps3> {
    let (domain, sites) = fixture(2, 0., [0.; 3]);
    let velocity = sites.iter().map(|g| (g.id, [0.; 3])).collect();
    let eos = IdealGas::new(5. / 3.)?;
    let model = Model3 {
        eos,
        mean_field: MEAN,
        reference_velocity: [0.; 3],
        field_scale: 1.,
    };
    let gas = PeriodicMhd3::new(domain, &sites, velocity, model, |c| {
        let gas = Primitive {
            velocity: [0.; 3],
            density: 1.,
            pressure: 1.,
            magnetic: MEAN,
        };
        Ok(CellState3 {
            conserved: eos.conservative(gas)?.map(|x| x * c.volume),
            potential: [0.; 3],
            phi: 0.,
        })
    })?;
    let cap = 1. / 1_048_576.;
    AdaptiveSteps3::new(
        MovingSteps3::new(gas, MeshMotion3::Prescribed, cap, cap, 100_000)?,
        42,
        0,
    )
}

fn masses(s: &PeriodicMhd3) -> Vec<f64> {
    s.cells().iter().map(|x| x.conserved[0]).collect()
}

#[test]
fn rollback_preserves_the_allocator_and_rejoin() -> Result<()> {
    let pm = mesh();
    let p = particles()?;
    let mut run = setup()?;
    let checkpoint = run.checkpoint_bytes(&[])?;
    let mut prepared = false;
    let trial = run.adapt_mass_coupled(0., 0.95, 1, |old, next| {
        assert_eq!((old.cells().len(), next.cells().len()), (8, 9));
        let g = next.geometry();
        let map = pm.treepm_volume_long(g, NODES)?;
        let failed = map.treepm_reference(g, &masses(next), &p, G, 0, 1);
        assert_eq!(failed, Err(Error::Allocation));
        prepared = true;
        Ok(failed?)
    });
    assert!(prepared && trial.is_err());
    assert_eq!(run.checkpoint_bytes(&[])?, checkpoint);
    let mut inserted = None;
    for (low, high, action, n) in [
        (0., 0.95, CellAction3::Split, 9),
        (0.7, f64::INFINITY, CellAction3::Merge, 8),
    ] {
        let (edits, companion) = run.adapt_mass_coupled(low, high, 1, |old, next| {
            assert_eq!(old.time(), next.time());
            Ok(next.cells().len())
        })?;
        assert_eq!(companion, Some(n));
        assert_eq!(edits.len(), 1);
        let edit = &edits[0];
        assert_eq!(edit.action, action);
        assert_eq!(edit.overlaps.transfers.len(), 8);
        for t in &edit.overlaps.transfers {
            check(t.volume, 9. / 128.);
        }
        if let Some(id) = inserted {
            assert_eq!(edit.site.id, id);
        } else {
            inserted = Some(edit.site.id);
        }
        eprintln!(
            "MIXED_REMAP {action:?} {n} {} {:.16e} {:.16e}",
            edit.site.id.entity(),
            edit.overlaps.relative_residual,
            edit.min_pressure
        );
    }
    assert_eq!(p, particles()?);
    Ok(())
}

#[test]
fn rejects_stale_maps_bad_inputs_and_unaffordable_pairs() -> Result<()> {
    let g = geometry(2, 0., [0.; 3]);
    let other = geometry(2, 0.04, [0.; 3]);
    let pm = mesh();
    let map = pm.treepm_volume_long(&g, NODES)?;
    let plain = ParticleMesh::new(4, 2.)?;
    let wrong = plain.volume_cic(&g, NODES)?;
    let p = particles()?;
    assert!(wrong.treepm_reference(&g, &MASS, &p, G, 0, WORK).is_err());
    assert!(map.treepm_reference(&other, &MASS, &p, G, 0, WORK).is_err());
    assert!(
        map.treepm_reference(&g, &MASS[..7], &p, G, 0, WORK)
            .is_err()
    );
    assert!(map.treepm_reference(&g, &[0.; 8], &p, G, 0, WORK).is_err());
    assert!(
        map.treepm_reference(&g, &MASS, &p, f64::NAN, 0, WORK)
            .is_err()
    );
    assert_eq!(
        map.treepm_reference(&g, &MASS, &[p[0], p[0]], G, 0, WORK),
        Err(Error::DuplicateParticle(p[0].id()))
    );
    for (depth, budget) in [(0, 0), (0, 600), (0, 20_000), (u32::MAX, WORK)] {
        assert_eq!(
            map.treepm_reference(&g, &MASS, &p, G, depth, budget),
            Err(Error::Allocation)
        );
    }
    let heavy = [point(0, 1e160, [0.; 3]), point(1, 1e160, [0.01; 3])];
    assert!(matches!(
        map.treepm_reference(&g, &MASS, &heavy, G, 0, WORK),
        Err(Error::Nonrepresentable(_))
    ));
    Ok(())
}

#[test]
#[ignore = "repeated double integrals for the two derivatives and exact work limit"]
fn binding_derivatives_and_retry() -> Result<()> {
    let g = geometry(1, 0., [0.; 3]);
    let pm = ParticleMesh::gaussian_split(32, 2., 0.01)?;
    let map = pm.treepm_volume_long(&g, NODES)?;
    let mut p = particles()?;
    let sample = |m: f64, points: &[ComovingParticle], n: usize| {
        map.treepm_reference(&g, &[m], points, G, 0, n)
    };
    let v = sample(8., &p, WORK)?;
    let n = v.evaluations;
    assert_eq!(sample(8., &p, n - 1), Err(Error::Allocation));
    assert_eq!(sample(8., &p, n)?, v);
    let h = 1e-5;
    let gas = (sample(8. + h, &p, n)?.energy() - sample(8. - h, &p, n)?.energy()) / (2. * h);
    let a = p[0];
    let vary = |d: f64| {
        ComovingParticle::from_canonical_momentum(
            a.id(),
            a.mass() + d,
            a.position(),
            a.canonical_momentum(),
        )
    };
    p[0] = vary(h)?;
    let plus = sample(8., &p, n)?.energy();
    p[0] = vary(-h)?;
    let dark = (plus - sample(8., &p, n)?.energy()) / (2. * h);
    let errors = [
        (gas - v.gas_potential[0]).abs(),
        (dark - v.particle_potential[0]).abs(),
    ];
    eprintln!(
        "MIXED_DERIVATIVES {n} {errors:?} {:.16e} {:.16e}",
        v.particle_diagonal, v.short_points
    );
    assert!(v.particle_diagonal < 0. && v.short_points < 0.);
    assert!(errors.iter().all(|x| *x < 2e-7));
    let only = sample(8., &[], WORK)?;
    check(only.energy(), only.short_gas);
    assert!(only.acceleration.particles.is_empty() && only.particle_potential.is_empty());
    assert_eq!((only.short_cross, only.short_points), (0., 0.));
    Ok(())
}

struct Frame {
    field: crate::VolumeTreePm,
    nodes: Vec<f64>,
    cells: Vec<Generator3>,
    state: Vec<[f64; 5]>,
    integrals: [f64; 5],
    reaction: Vec3,
}

fn max_abs(xs: impl IntoIterator<Item = f64>) -> f64 {
    xs.into_iter()
        .map(|x| {
            assert!(x.is_finite());
            x.abs()
        })
        .fold(0., f64::max)
}

fn difference(a: &[f64], b: &[f64]) -> f64 {
    assert_eq!(a.len(), b.len());
    max_abs(a.iter().zip(b).map(|(x, y)| x - y))
}

fn components(v: &crate::VolumeTreePm) -> [f64; 6] {
    [
        v.deposited,
        v.particle_diagonal,
        v.short_gas,
        v.short_cross,
        v.short_points,
        v.energy(),
    ]
}

fn frame(pm: &ParticleMesh, s: &PeriodicMhd3, p: &[ComovingParticle]) -> Result<Frame> {
    use mhd_vector_pot::operators3::independent_divergence;
    use moving_mesh::three_d::{fit::FitOrder3, operator_mesh::OperatorMesh3};
    let g = s.geometry();
    let m = masses(s);
    let count = m.len();
    let map = pm.treepm_volume_long(g, NODES)?;
    let nodes = map.gas_nodes(g, &m)?;
    assert!(nodes.iter().all(|v| (v - 8. / 32768.).abs() < 1e-10));
    assert_eq!(s.time(), 0.);
    let state: Vec<_> = s.cells().iter().map(|c| c.conserved).collect();
    let integrals = from_fn(|k| state.iter().map(|u| u[k]).sum());
    let cells = g.cells().iter().map(|c| c.generator).collect();
    let mut mean = [0.; 3];
    let mut pressure = f64::INFINITY;
    for (q, c) in s.primitives().iter().zip(g.cells()) {
        assert!(q.pressure > 0. && q.pressure.is_finite());
        assert!((q.density - 1.).abs() < 1e-10);
        pressure = pressure.min(q.pressure);
        for (x, b) in mean.iter_mut().zip(q.magnetic) {
            *x += c.volume * b / 8.;
        }
    }
    let mean_error = difference(&mean, &MEAN);
    assert!(mean_error < 1e-9);
    let operators = OperatorMesh3::from_validated(g)?;
    let fits = (0..count)
        .map(|i| operators.fit(i, FitOrder3::Linear))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let div = independent_divergence(&operators, s.field(), &fits)?;
    let divergence = [
        max_abs(div.cell_ls),
        max_abs(div.face_mean),
        max_abs(div.face_limited),
    ];
    eprintln!("MIXED_GAS {count} {integrals:?} {pressure:.16e} {mean_error:.16e} {divergence:?}");

    let field = map.treepm_reference(g, &m, p, G, 0, WORK)?;
    let a = &field.acceleration;
    assert_eq!((a.gas.len(), a.particles.len()), (count, p.len()));
    assert_eq!(
        (field.gas_potential.len(), field.particle_potential.len()),
        (count, p.len())
    );
    let reaction: Vec3 = from_fn(|k| m.iter().zip(&a.gas).map(|(m, a)| m * a[k]).sum());
    let other: Vec3 = from_fn(|k| {
        p.iter()
            .zip(&a.particles)
            .map(|(p, a)| p.mass() * a[k])
            .sum()
    });
    let net = max_abs(reaction.into_iter().zip(other).map(|(x, y)| x + y));
    let phi = field.gas_potential.iter().chain(&field.particle_potential);
    let mass = m
        .iter()
        .copied()
        .chain(p.iter().map(ComovingParticle::mass));
    let residual = field.energy() - 0.5 * mass.zip(phi).map(|(x, y)| x * y).sum::<f64>();
    eprintln!(
        "MIXED_BINDING {count} {} {} {:?} {net:.16e} {residual:.16e}",
        map.node_bound(),
        field.evaluations,
        components(&field)
    );
    assert!(net < 2e-11 && residual.abs() < 2e-11);
    assert!(max_abs(a.gas.iter().flatten().copied()) > 1e-4);
    // Uniform gas contributes only a constant potential to the points.
    // The point-only force uses the independent direct bucket solver.
    let other = ParticleMesh::gaussian_split(32, 2., 0.01)?;
    let direct = other.forces(p, G)?;
    let long = other.mesh_energy(p, G)?;
    let short = pm.tree_short(p, G)?;
    assert_eq!(short.exact_pairs, 1);
    let uniform = -4. * G * PI * moment(2) / 3.;
    let cross = uniform * p.iter().map(ComovingParticle::mass).sum::<f64>();
    let expected = [
        long.deposited,
        long.diagonal,
        4. * uniform,
        cross,
        short.energy,
        long.pairs() + 4. * uniform + cross + short.energy,
    ];
    let errors = difference(&components(&field), &expected);
    let mut point_error = 0_f64;
    for (i, d) in direct.iter().enumerate() {
        let potential = long.potential[i] + short.potential[i] + uniform;
        point_error = point_error
            .max(difference(&a.particles[i], d))
            .max((field.particle_potential[i] - potential).abs());
    }
    eprintln!("MIXED_CONTROL {count} {errors:.16e} {point_error:.16e}");
    assert!(errors < 1e-10 && point_error < 1e-10);
    Ok(Frame {
        field,
        nodes,
        cells,
        state,
        integrals,
        reaction,
    })
}

fn compare(a: &Frame, b: &Frame) {
    let x = &a.field;
    let y = &b.field;
    let error = [
        difference(&a.integrals, &b.integrals),
        difference(&a.nodes, &b.nodes),
        difference(&components(x), &components(y)),
        difference(&a.reaction, &b.reaction),
        difference(&x.particle_potential, &y.particle_potential),
        max_abs(
            x.acceleration
                .particles
                .iter()
                .zip(&y.acceleration.particles)
                .map(|(u, v)| difference(u, v)),
        ),
    ];
    let delta = (b.integrals[4] - a.integrals[4]) + (y.energy() - x.energy());
    eprintln!(
        "MIXED_EDIT {} {} {error:?} {delta:.16e}",
        a.cells.len(),
        b.cells.len()
    );
    assert!(error.iter().all(|v| *v < 1e-10));
    assert!(delta.abs() < 1e-10);
}

#[test]
#[ignore = "zero-time split and rejoin with all three reciprocal short integrals"]
fn split_and_rejoin() -> Result<()> {
    let pm = mesh();
    let p = particles()?;
    let mut run = setup()?;
    let old = frame(&pm, run.synchronized(), &p)?;
    let prepare = |before: &PeriodicMhd3, next: &PeriodicMhd3| {
        assert_eq!(before.time(), next.time());
        frame(&pm, next, &p)
    };
    let (split, middle) = run.adapt_mass_coupled(0., 0.95, 1, prepare)?;
    let middle = middle.ok_or("missing split companion")?;
    assert_eq!(middle.cells.len(), 9);
    assert_eq!(split.len(), 1);
    assert_eq!(split[0].action, CellAction3::Split);
    compare(&old, &middle);
    let (merged, end) = run.adapt_mass_coupled(0.7, f64::INFINITY, 1, prepare)?;
    let end = end.ok_or("missing rejoin companion")?;
    assert_eq!(merged.len(), 1);
    assert_eq!(merged[0].action, CellAction3::Merge);
    assert_eq!(merged[0].site, split[0].site);
    assert_eq!(old.cells, end.cells);
    assert_eq!(p, particles()?);
    compare(&middle, &end);
    let error = [
        max_abs(
            old.state
                .iter()
                .zip(&end.state)
                .map(|(x, y)| difference(x, y)),
        ),
        difference(&old.field.gas_potential, &end.field.gas_potential),
        max_abs(
            old.field
                .acceleration
                .gas
                .iter()
                .zip(&end.field.acceleration.gas)
                .map(|(x, y)| difference(x, y)),
        ),
    ];
    eprintln!("MIXED_REJOIN {error:?}");
    assert!(error.iter().all(|v| *v < 1e-10));
    Ok(())
}

mod kicks;

mod evolve;
