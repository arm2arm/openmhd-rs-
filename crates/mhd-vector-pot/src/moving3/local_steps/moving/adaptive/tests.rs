use super::*;
use mhd_core::Primitive;

const DT: f64 = 1. / 1024.;
const MEAN: Vec3 = [0.125, -0.0625, 0.25];
const BULK: Vec3 = [0.25, -0.125, 0.0625];

fn id(i: u64) -> CellId {
    CellId::new(EntityId::new(40, i))
}

fn potentials(p: Vec3) -> [f64; 4] {
    let [x, y, z] = p;
    [
        0.02 * y - 0.01 * z,
        0.013 * z + 0.002 * x,
        0.011 * x - 0.009 * y,
        0.017 * (x + y - z),
    ]
}

fn fixture(n: u64, affine: bool, reverse: bool) -> Result<MovingSteps3> {
    sample(n, affine, reverse, false, DT)
}

fn sample(n: u64, affine: bool, reverse: bool, jitter: bool, width: f64) -> Result<MovingSteps3> {
    let d = Domain3 {
        anchor: [0.; 3],
        width: [n as f64 / 4.; 3],
        boundary: Boundary3::Periodic,
    };
    let mut sites = (0..n.pow(3))
        .map(|i| Generator3 {
            id: id(i),
            position: [i % n, (i / n) % n, i / (n * n)].map(|j| (j as f64 + 0.5) / 4.),
            winding: Image3::ZERO,
        })
        .collect::<Vec<_>>();
    if jitter {
        // Use the same irregular 4³ sites as the live adaptive benchmark.
        for (i, site) in sites.iter_mut().enumerate() {
            for (k, x) in site.position.iter_mut().enumerate() {
                *x += 0.027 * (123.456 * (i as f64 + 1.) + 34.567 * k as f64).sin();
            }
        }
    }
    if reverse {
        sites.reverse();
    }
    let velocity = sites.iter().map(|g| (g.id, BULK)).collect();
    let eos = IdealGas::new(5. / 3.)?;
    let sim = PeriodicMhd3::new(
        d,
        &sites,
        velocity,
        Model3 {
            eos,
            mean_field: MEAN,
            reference_velocity: BULK,
            field_scale: 1.,
        },
        |c| {
            let p = add(c.generator.position, c.centroid_offset);
            let q = if affine {
                potentials(p)
            } else {
                [0.125, -0.0625, 0.25, 0.]
            };
            let gas = Primitive {
                density: if affine {
                    1. + 0.2 * p[0] + 0.3 * p[1]
                } else {
                    1.
                },
                pressure: 1.,
                velocity: BULK,
                magnetic: MEAN,
            };
            Ok(CellState3 {
                conserved: eos.conservative(gas)?.map(|x| x * c.volume),
                potential: [q[0], q[1], q[2]],
                phi: q[3],
            })
        },
    )?;
    let caps = sim
        .geometry()
        .cells()
        .iter()
        .map(|c| {
            if c.generator.id == id(0) {
                width / 2.
            } else {
                width
            }
        })
        .collect();
    MovingSteps3::new(sim, MeshMotion3::Prescribed, width, width, 100_000)?
        .with_cell_step_caps(caps)
}

fn split(target: u64) -> impl Fn(&CellGeometry3, &CellState3, &Primitive) -> CellAction3 {
    move |c, _, _| {
        if c.generator.id == id(target) {
            CellAction3::Split
        } else {
            CellAction3::Keep
        }
    }
}

#[test]
fn rejected_companion_preserves_caps_allocator_and_next_selection() -> Result<()> {
    let mut gas = AdaptiveSteps3::new(fixture(4, false, false)?, 42, 0)?;
    let before = gas.checkpoint_bytes(&[])?;
    let (mut reference, _) = AdaptiveSteps3::from_checkpoint(&before)?;
    let failure = gas.adapt_mass_coupled(0., 0.01, 2, |old, new| -> Result<()> {
        assert_eq!((old.cells().len(), new.cells().len()), (64, 66));
        assert_eq!(old.time(), new.time());
        Err("rejected gravity fit".into())
    });
    assert_eq!(failure.unwrap_err().to_string(), "rejected gravity fit");
    assert_eq!(gas.checkpoint_bytes(&[])?, before);
    let (edits, count) = gas.adapt_mass_coupled(0., 0.01, 2, |_, new| Ok(new.cells().len()))?;
    assert_eq!(count, Some(66));
    assert_eq!(edits, reference.adapt_mass(0., 0.01, 2)?);
    assert_eq!(gas.checkpoint_bytes(&[])?, reference.checkpoint_bytes(&[])?);
    let (edits, untouched) = gas.adapt_mass_coupled::<()>(0., f64::INFINITY, 1, |_, _| {
        panic!("no edit should not reset the gravity origin")
    })?;
    assert!(edits.is_empty() && untouched.is_none());
    Ok(())
}

#[test]
fn owner_kdk_block_reuses_fields_and_restores_the_post_split_parent() -> Result<()> {
    let layout = parallel::layout::LocalLayout(std::num::NonZeroUsize::new(2).unwrap());
    let mut solver = fixture(4, false, false)?;
    solver.cap = DT / 4.;
    for cap in &mut solver.cell_caps {
        *cap *= 0.25;
    }
    let mut gas = AdaptiveSteps3::new(solver, 12, 7)?;
    assert_eq!(gas.adapt_with(1, split(0))?.len(), 1);
    let start = gas.checkpoint_bytes(b"split")?;
    let (mut reference, _) = AdaptiveSteps3::from_checkpoint(&start)?;
    let acceleration = |s: &PeriodicMhd3, i: u32| -> Result<Vec<Vec3>> {
        assert_eq!(s.time(), f64::from(i) * DT / 4.);
        assert_eq!(s.cells().len(), 65);
        Ok(vec![[0.25, s.time(), -0.5]; s.cells().len()])
    };
    let mut calls = Vec::new();
    let rejected = gas.advance_kdk_block_with_owners(DT, 2, &layout, true, |s, i| {
        calls.push(i);
        if i == 4 {
            return Err("unavailable last force".into());
        }
        acceleration(s, i)
    });
    assert!(rejected.unwrap_err().to_string().contains("last force"));
    assert_eq!(calls, [0, 1, 2, 3, 4]);
    assert_eq!(gas.checkpoint_bytes(b"split")?, start);
    let expected = reference.advance_kdk_block(DT, 2, acceleration)?;
    let reports = gas.advance_kdk_block_with_owners(DT, 2, &layout, true, acceleration)?;
    assert_eq!(reports.len(), 4);
    for (a, b) in reports.iter().zip(&expected) {
        assert_eq!(a.opening, b.opening);
        assert_eq!(a.closing, b.closing);
        assert_eq!(a.events.len(), 4);
        assert_eq!(a.events.iter().filter(|e| e.migration.is_some()).count(), 1);
        assert!(a.events.iter().map(|e| &e.tick).eq(b.events.iter()));
    }
    assert_eq!(gas.checkpoint_bytes(&[])?, reference.checkpoint_bytes(&[])?);
    Ok(())
}

#[test]
fn local_lloyd_gravity_preserves_the_parent_at_a_non_simple_vertex() -> Result<()> {
    let layout = parallel::layout::LocalLayout(std::num::NonZeroUsize::new(2).unwrap());
    let mut solver = fixture(4, false, false)?;
    solver.motion = MeshMotion3::Fluid(LloydConfig3 {
        iterations: 1,
        sound_speed_fraction: Some(0.1),
    });
    let mut gas = AdaptiveSteps3::new(solver, 12, 7)?;
    assert_eq!(gas.adapt_with(1, split(0))?.len(), 1);
    let start = gas.checkpoint_bytes(b"edited")?;
    let error = gas
        .advance_kdk_block_with_local_geometry(DT, 0, &layout, true, |s, i| {
            assert_eq!(i, 0);
            Ok(vec![[0.25, s.time(), -0.5]; s.cells().len()])
        })
        .unwrap_err();
    assert!(
        matches!(
            error.downcast_ref::<GeometryError3>(),
            Some(GeometryError3::InvalidTopology(
                "non-simple moving periodic vertex"
            ))
        ),
        "{error}"
    );
    assert_eq!(gas.checkpoint_bytes(b"edited")?, start);
    Ok(())
}

#[test]
fn local_lloyd_gravity_retries_after_the_last_force_and_matches_serial() -> Result<()> {
    let layout = parallel::layout::LocalLayout(std::num::NonZeroUsize::new(2).unwrap());
    const WIDTH: f64 = 1. / 1_048_576.;
    let mut solver = sample(4, false, false, true, WIDTH)?;
    solver.motion = MeshMotion3::Fluid(LloydConfig3 {
        iterations: 1,
        sound_speed_fraction: Some(0.1),
    });
    let mut gas = AdaptiveSteps3::new(solver, 12, 7)?;
    assert_eq!(gas.adapt_with(1, split(0))?.len(), 1);
    let start = gas.checkpoint_bytes(b"edited")?;
    let (mut reference, _) = AdaptiveSteps3::from_checkpoint(&start)?;
    let force = |s: &PeriodicMhd3, tick: u32| -> Result<Vec<Vec3>> {
        assert_eq!(s.time(), f64::from(tick) * WIDTH);
        Ok(vec![[0.25, s.time(), -0.5]; s.cells().len()])
    };
    let rejected = gas.advance_kdk_block_with_local_geometry(WIDTH, 0, &layout, true, |s, i| {
        if i == 1 {
            return Err("unavailable closing force".into());
        }
        force(s, i)
    });
    let error = rejected.unwrap_err();
    assert!(error.to_string().contains("closing force"), "{error}");
    assert_eq!(gas.checkpoint_bytes(b"edited")?, start);
    let expected = reference.advance_kdk_block(WIDTH, 0, force)?;
    let reports = gas.advance_kdk_block_with_local_geometry(WIDTH, 0, &layout, true, force)?;
    assert_eq!(reports.len(), 1);
    assert_eq!(reports[0].opening, expected[0].opening);
    assert_eq!(reports[0].closing, expected[0].closing);
    assert!(
        reports[0]
            .events
            .iter()
            .map(|e| &e.tick)
            .eq(expected[0].events.iter())
    );
    assert_eq!(
        gas.checkpoint_bytes(b"edited")?,
        reference.checkpoint_bytes(b"edited")?
    );
    Ok(())
}

#[test]
fn plane_path_matches_post_kick_reference_and_restart() -> Result<()> {
    let motion = MeshMotion3::Planes(LloydConfig3 {
        iterations: 1,
        sound_speed_fraction: Some(0.1),
    });
    let mut solver = fixture(4, false, false)?;
    solver.motion = motion;
    solver.cell_caps.fill(DT / 2.);
    let mut run = AdaptiveSteps3::new(solver, 12, 7)?;
    let g: Vec<Vec3> = run
        .synchronized()
        .geometry()
        .cells()
        .iter()
        .map(|c| [c.generator.position[0] - 0.5, 0.125, -0.5])
        .collect();
    let start = run.checkpoint_bytes(&[])?;
    let (mut restart, _) = AdaptiveSteps3::from_checkpoint(&start)?;
    let mut sim = run
        .synchronized()
        .motion_trial(MeshMotion3::Prescribed, DT)?;
    sim.kick_instantaneous(&g, DT / 2., None)?;
    let selected = sim.motion_trial(motion, DT)?;
    assert_ne!(
        selected.generator_velocities(),
        run.synchronized().generator_velocities()
    );
    let solves = selected.staged.riemann_solves;
    assert!(solves > 0);
    let mut reference = MovingSteps3::new(selected, MeshMotion3::Prescribed, DT, DT / 2., 100_000)?;
    let first = reference.advance()?;
    let second = reference.advance()?;
    let mut expected = reference.into_synchronized()?;
    expected.kick_instantaneous(&g, DT / 2., None)?;
    let report = run.advance_kdk_on_plane_path(DT, 1, |_| Ok(g.clone()))?;
    assert_eq!(report.events.len(), 2);
    assert_eq!(report.events[0].restaging_solves, solves);
    assert_eq!(
        report.events[0].event.riemann_solves,
        first.event.riemann_solves + solves
    );
    assert_eq!(report.events[1], second);
    assert_eq!(
        expected.checkpoint_bytes(&[])?,
        run.synchronized().checkpoint_bytes(&[])?
    );
    assert_eq!(run.inner.motion, motion);
    assert_eq!(
        report,
        restart.advance_kdk_on_plane_path(DT, 1, |_| Ok(g.clone()))?
    );
    assert_eq!(run.checkpoint_bytes(&[])?, restart.checkpoint_bytes(&[])?);
    Ok(())
}

#[test]
fn plane_path_rejects_bad_clock_and_rolls_back_closing_failure() -> Result<()> {
    let mut run = AdaptiveSteps3::new(fixture(4, false, false)?, 12, 7)?;
    assert!(
        run.advance_kdk_on_plane_path(DT, 1, |_| unreachable!())
            .is_err()
    );
    run.inner.motion = MeshMotion3::Planes(LloydConfig3 {
        iterations: 0,
        sound_speed_fraction: None,
    });
    let start = run.checkpoint_bytes(&[])?;
    for depth in [0, MAX_BIN + 1] {
        assert!(
            run.advance_kdk_on_plane_path(DT, depth, |_| unreachable!())
                .is_err()
        );
    }
    let mut visits = Vec::new();
    let failed = run.advance_kdk_on_plane_path(DT, 2, |s| {
        visits.push(s.time());
        if s.time() == DT {
            return Err("declined closing kick".into());
        }
        Ok(vec![[0.; 3]; s.cells().len()])
    });
    assert!(failed.is_err());
    assert_eq!(visits, [0., DT]);
    assert_eq!(start, run.checkpoint_bytes(&[])?);
    Ok(())
}

#[test]
fn planes_checkpoint_without_allowing_single_site_edits() -> Result<()> {
    let motion = MeshMotion3::Planes(LloydConfig3 {
        iterations: 1,
        sound_speed_fraction: Some(0.1),
    });
    let mut solver = fixture(4, false, false)?;
    solver.motion = motion;
    let mut run = AdaptiveSteps3::new(solver, 12, 7)?;
    let start = run.checkpoint_bytes(b"planes")?;
    assert!(run.adapt_with(1, split(0)).is_err());
    assert!(run.adapt_mass(1., 2., 1).is_err());
    assert_eq!(start, run.checkpoint_bytes(b"planes")?);
    run.advance()?;
    let pending = run.checkpoint_bytes(b"planes")?;
    let (mut restart, metadata) = AdaptiveSteps3::from_checkpoint(&pending)?;
    assert_eq!(metadata, b"planes");
    while !run.is_finished() {
        run.advance()?;
        restart.advance()?;
    }
    assert!(restart.is_finished());
    assert_eq!(run.checkpoint_bytes(&[])?, restart.checkpoint_bytes(&[])?);
    assert!(restart.adapt_with(1, split(1)).is_err());

    // Even a valid seal cannot authorize a fictitious plane edit history.
    for (round, next) in [(0, 1), (1, 0)] {
        restart.round = round;
        restart.next = next;
        assert!(AdaptiveSteps3::from_checkpoint(&restart.checkpoint_bytes(&[])?).is_err());
    }
    let mut edited = AdaptiveSteps3::new(fixture(4, false, false)?, 12, 7)?;
    assert_eq!(edited.adapt_with(1, split(0))?.len(), 1);
    edited.inner.motion = motion;
    assert!(AdaptiveSteps3::new(edited.inner, 13, 7).is_err());
    Ok(())
}

fn near<const N: usize>(a: [f64; N], b: [f64; N]) {
    for (x, y) in a.into_iter().zip(b) {
        assert!((x - y).abs() < 2e-12, "{x} vs {y}");
    }
}

fn free_stream(sim: &PeriodicMhd3) {
    for p in sim.primitives() {
        near([p.density, p.pressure], [1.; 2]);
        near(p.velocity, BULK);
        near(p.magnetic, MEAN);
    }
}

#[test]
fn corner_split_mass_merge_restart_and_no_id_reuse() -> Result<()> {
    let mut run = AdaptiveSteps3::new(fixture(4, false, false)?, 12, 7)?;
    let first = run.adapt_with(1, split(63))?.remove(0);
    assert_eq!(first.site.position, [0.; 3]);
    assert_eq!(first.site.winding, Image3([1; 3]));
    assert_eq!(first.site.id, CellId::new(EntityId::new(12, 0)));
    assert_eq!(first.overlaps.transfers.len(), 8);
    near(first.budget, [0.; 5]);
    near(first.mean_field, MEAN);
    free_stream(run.synchronized());
    assert_eq!(run.inner.cell_caps[0], DT / 2.);
    assert_eq!(run.inner.cell_caps[1], DT / 2.);
    let merge = run.adapt_mass(0.01, f64::INFINITY, 2)?;
    assert_eq!(merge.len(), 1);
    assert_eq!(merge[0].action, CellAction3::Merge);
    assert_eq!(merge[0].site, first.site);
    assert_eq!(merge[0].overlaps, first.overlaps);
    assert_eq!(run.synchronized().cells().len(), 64);
    free_stream(run.synchronized());
    let bytes = run.checkpoint_bytes(b"retired")?;
    let (mut resumed, m) = AdaptiveSteps3::from_checkpoint(&bytes)?;
    assert_eq!(m, b"retired");
    let second = resumed.adapt_with(1, split(63))?.remove(0);
    assert_eq!(second.site.id, CellId::new(EntityId::new(12, 1)));
    assert_eq!(run.adapt_with(1, split(63))?, [second]);
    assert_eq!(run.checkpoint_bytes(&[])?, resumed.checkpoint_bytes(&[])?);
    Ok(())
}

#[test]
fn affine_centroids_and_distinct_conserved_donors() -> Result<()> {
    // At the centre of six cells per side the old two-ring stencil stays
    // inside one periodic chart. Only the interior is affine.
    let mut run = AdaptiveSteps3::new(fixture(6, true, false)?, 87, 12)?;
    let total = run.synchronized().initial_totals;
    let edit = run.adapt_with(1, split(86))?.remove(0);
    assert_eq!(edit.site.position, [0.75; 3]);
    let sim = run.synchronized();
    let mut expected = 0.;
    let increment = (3_f64 / 16.).powi(3) / 6.;
    for row in &edit.overlaps.transfers {
        let r = sim.geometry().cell_by_id(row.owner).unwrap();
        let c = sim.geometry().cell(r)?;
        let p = c.generator.position;
        let rho = 1. + 0.2 * p[0] + 0.3 * p[1];
        expected += rho * increment;
        near(
            [sim.state[r.index() as usize].conserved[0]],
            [rho * (1. / 64. - increment)],
        );
    }
    near([sim.state.last().unwrap().conserved[0]], [expected]);
    near(total, totals(sim.cells()));
    for (c, s) in sim.geometry().cells().iter().zip(sim.cells()) {
        if c.generator
            .position
            .iter()
            .all(|x| (x - 0.75).abs() <= 0.125)
        {
            let [x, y, z] = s.potential;
            near(
                [x, y, z, s.phi],
                potentials(add(c.generator.position, c.centroid_offset)),
            );
        }
    }
    assert!(edit.magnetic_energy_change.is_finite() && edit.min_pressure > 0.);
    let merge = run.adapt_with(1, |c, _, _| {
        if c.generator.id == edit.site.id {
            CellAction3::Merge
        } else {
            CellAction3::Keep
        }
    })?;
    assert_eq!(merge.len(), 1);
    near(total, totals(run.synchronized().cells()));
    for row in &merge[0].overlaps.transfers {
        let sim = run.synchronized();
        let r = sim.geometry().cell_by_id(row.owner).unwrap();
        let p = sim.geometry().cell(r)?.generator.position;
        let rho = 1. + 0.2 * p[0] + 0.3 * p[1];
        near(
            [sim.state[r.index() as usize].conserved[0]],
            [rho * (1. / 64. - increment) + expected / 8.],
        );
    }
    Ok(())
}

#[test]
fn seeded_neighbour_conflict_and_removal_priority() -> Result<()> {
    let mut a = AdaptiveSteps3::new(fixture(4, false, false)?, 50, 321)?;
    let mut b = AdaptiveSteps3::new(fixture(4, false, true)?, 50, 321)?;
    let adjacent = |c: &CellGeometry3, _: &CellState3, _: &Primitive| {
        if c.generator.id.entity().counter() < 2 {
            CellAction3::Split
        } else {
            CellAction3::Keep
        }
    };
    let edits = a.adapt_with(8, adjacent)?;
    assert_eq!(edits.len(), 1);
    assert_eq!(edits, b.adapt_with(8, adjacent)?);
    let merge = a.adapt_mass(0.01, 0.014, 1)?;
    assert_eq!(merge[0].action, CellAction3::Merge);
    assert_eq!(merge[0].target, edits[0].site.id);
    assert_eq!(a.adapt_mass(0., 0.015, 1)?[0].action, CellAction3::Split);
    Ok(())
}

#[test]
fn mixed_ticks_reject_adaptation_and_replay_after_edit() -> Result<()> {
    let mut run = AdaptiveSteps3::new(fixture(4, false, false)?, 93, 7)?;
    run.adapt_with(1, split(63))?;
    run.advance()?;
    assert!(!run.is_synchronized());
    let mut bytes = run.checkpoint_bytes(b"mixed")?;
    assert!(run.adapt_mass(0., 0.01, 1).is_err());
    assert_eq!(run.checkpoint_bytes(b"mixed")?, bytes);
    let (mut copy, metadata) = AdaptiveSteps3::from_checkpoint(&bytes)?;
    assert_eq!(metadata, b"mixed");
    bytes[10] ^= 1;
    assert!(AdaptiveSteps3::from_checkpoint(&bytes).is_err());
    while !run.is_finished() {
        assert_eq!(run.advance()?, copy.advance()?);
    }
    free_stream(run.synchronized());
    assert_eq!(run.adapt_mass(0.01, 1., 1)?, copy.adapt_mass(0.01, 1., 1)?);
    assert_eq!(run.checkpoint_bytes(&[])?, copy.checkpoint_bytes(&[])?);
    assert_eq!(run.synchronized().cells().len(), 64);
    assert_eq!(run.synchronized().time(), DT);
    free_stream(run.synchronized());
    Ok(())
}

#[test]
fn second_failure_rolls_back_first_edit_and_id_reservation() -> Result<()> {
    assert!(AdaptiveSteps3::new(fixture(4, false, false)?, 40, 0).is_err());
    let mut run = AdaptiveSteps3::new(fixture(4, false, false)?, 42, 0)?;
    run.next = u64::MAX - 1;
    let before = run.checkpoint_bytes(&[])?;
    assert!(run.adapt_mass(f64::NAN, 0.01, 1).is_err());
    assert!(run.adapt_mass(1., 1., 1).is_err());
    assert!(run.adapt_mass(0., 0.01, 0)?.is_empty());
    let err = run.adapt_mass(0., 0.01, 2).unwrap_err();
    assert_eq!(err.to_string(), "adaptive ID range exhausted");
    assert_eq!(run.checkpoint_bytes(&[])?, before);
    assert_eq!(
        run.adapt_mass(0., 0.01, 1)?[0].site.id.entity().counter(),
        u64::MAX - 1
    );
    run.next = 0;
    assert!(AdaptiveSteps3::from_checkpoint(&run.checkpoint_bytes(&[])?).is_err());
    Ok(())
}
