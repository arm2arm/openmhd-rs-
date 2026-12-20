mod reopen;
mod routed;
use super::*;
use mhd_core::Primitive;
use moving_mesh::three_d::fit::SampleKey3;

#[test]
fn streamed_face_cursors_follow_the_immutable_curve_order() -> Result<()> {
    use parallel::partition::Curve;
    use std::num::NonZeroUsize;

    for irregular in [false, true] {
        let sim = cloud(irregular, false)?;
        let mesh = sim.epoch.magnetic.samples().mesh();
        for curve in [Curve::Morton, Curve::PeanoHilbert] {
            for size in [1, 64, 65, 96, 129] {
                let ranks = NonZeroUsize::new(size).unwrap();
                let expected = stage::distributed::moment_owners(sim.geometry(), ranks, curve)?;
                let initial = stage::distributed::face_owners(mesh, ranks, curve)?;
                let mut partial = initial.clone();
                let split = expected.len() / 3;
                assert!(
                    partial
                        .by_ref()
                        .take(split)
                        .eq(expected[..split].iter().copied())
                );
                assert!(initial.eq(expected.iter().copied()));
                assert!(partial.eq(expected[split..].iter().copied()));
            }
        }
    }
    Ok(())
}

#[test]
fn streamed_gas_samples_match_full_receivers_on_empty_and_wide_ranks() -> Result<()> {
    use parallel::{layout::Layout, partition::Curve};
    use stage::stencil::Stencil;
    use std::{num::NonZeroUsize, result::Result as StdResult};

    struct Mock(usize, NonZeroUsize, Curve);
    impl Layout for Mock {
        fn rank(&self) -> usize {
            self.0
        }
        fn ranks(&self) -> NonZeroUsize {
            self.1
        }
        fn partition_curve(&self) -> Curve {
            self.2
        }
        fn packets<F>(&self, _: &[usize], _: F) -> StdResult<Vec<Vec<u8>>, String>
        where
            F: Fn(usize) -> StdResult<Vec<u8>, String> + Send + Sync,
        {
            panic!("planning must not use a communicator")
        }
    }

    for irregular in [false, true] {
        let sim = cloud(irregular, false)?;
        for (size, curve) in [
            (1, Curve::Morton),
            (4, Curve::PeanoHilbert),
            (67, Curve::PeanoHilbert),
            (96, Curve::PeanoHilbert),
            (129, Curve::Morton),
        ] {
            let owners: Vec<usize> = (0..64).map(|i| (i * 7 + 1) % size).collect();
            for rank in [0, 1, 3, 63, 64, 65, 66, 95, 127, 128]
                .into_iter()
                .filter(|&r| r < size)
            {
                let layout = Mock(rank, NonZeroUsize::new(size).unwrap(), curve);
                let (full, global) = Stencil::for_rank(&sim.epoch, &owners, &layout, rank)?;
                let mut words = 0;
                let (direct, cut) = Stencil::mixed(&sim.epoch, &owners, &layout, |word, bits| {
                    assert_eq!(word, words);
                    words += 1;
                    for (i, &mask) in bits.iter().enumerate() {
                        for r in word * 64..((word + 1) * 64).min(size) {
                            assert_eq!(mask & (1u64 << (r % 64)) != 0, global.wanted(i, r));
                        }
                    }
                })?;
                assert_eq!(words, size.div_ceil(64));
                let signer = Mock((rank + 1) % size, layout.1, curve);
                let (witness, rows) =
                    Stencil::peer_for_rank(&sim.epoch, &owners, &signer, rank, |_, _| {})?;
                assert_eq!(full.gas, witness.gas);
                assert_eq!(full.trace_ids(), witness.trace_ids());
                assert_eq!(rows.kept(), cut.kept());
                assert_eq!(rows.recv(), cut.recv());
                assert_eq!(rows.send(), cut.send());
                assert_eq!(full.gas, direct.gas);
                assert_eq!(full.index_storage(), direct.index_storage());
                for i in 0..owners.len() {
                    let k = full.gas.binary_search(&i).unwrap_or(usize::MAX);
                    assert_eq!(direct.slot(i), k);
                }
                let [gas, traces, g, t] = direct.index_storage();
                for (n, bytes) in [(gas, g), (traces, t)] {
                    assert!(bytes <= (4 * n).min(8 * owners.len().div_ceil(32)));
                    if n == owners.len() {
                        assert_eq!(bytes, 0);
                    }
                }
                assert_eq!(full.trace_ids(), direct.trace_ids());
                for (other, sent) in cut.send().iter().enumerate() {
                    let expected = (0..64)
                        .filter(|&i| other != rank && owners[i] == rank && global.wanted(i, other))
                        .collect::<Vec<_>>();
                    assert_eq!(*sent, expected);
                }
            }
        }
    }
    Ok(())
}

const DT: f64 = 1. / 512.;
const LIMIT: usize = 100_000;
const LLOYD: LloydConfig3 = LloydConfig3 {
    iterations: 1,
    sound_speed_fraction: Some(0.1),
};

pub(super) fn cloud(irregular: bool, compression: bool) -> Result<PeriodicMhd3> {
    let mean_field = if compression {
        [0.125, 0., 0.]
    } else {
        [0.125, -0.0625, 0.25]
    };
    cloud_with_field(irregular, compression, mean_field)
}

fn cloud_with_field(irregular: bool, compression: bool, mean_field: Vec3) -> Result<PeriodicMhd3> {
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary: Boundary3::Periodic,
    };
    let n = 4;
    let sites = (0..n * n * n)
        .map(|i| {
            let mut p =
                [i % n, (i / n) % n, i / (n * n)].map(|j| (f64::from(j) + 0.5) / f64::from(n));
            if irregular {
                for (k, x) in p.iter_mut().enumerate() {
                    *x += 0.027 * (123.456 * (f64::from(i) + 1.) + 34.567 * k as f64).sin();
                }
            }
            Generator3 {
                id: SampleKey3::from_words(40, i as u64, Image3::ZERO).owner,
                position: p,
                winding: Image3::ZERO,
            }
        })
        .collect::<Vec<_>>();
    let velocity = sites
        .iter()
        .map(|g| {
            (
                g.id,
                g.position.map(|x| 0.08 * (std::f64::consts::TAU * x).sin()),
            )
        })
        .collect();
    let eos = IdealGas::new(5. / 3.)?;
    let v = if compression {
        [0.; 3]
    } else {
        [0.25, -0.125, 0.0625]
    };
    PeriodicMhd3::new(
        domain,
        &sites,
        velocity,
        Model3 {
            eos,
            mean_field,
            reference_velocity: v,
            field_scale: 1.,
        },
        |c| {
            let velocity = if compression {
                [
                    0.07 * (std::f64::consts::TAU * c.generator.position[0]).sin(),
                    0.,
                    0.,
                ]
            } else {
                v
            };
            let gas = Primitive {
                velocity,
                density: 1.,
                pressure: 1.,
                magnetic: mean_field,
            };
            Ok(CellState3 {
                conserved: eos.conservative(gas)?.map(|x| x * c.volume),
                potential: [0.; 3],
                phi: 0.,
            })
        },
    )
}

fn mixed(sim: PeriodicMhd3, motion: MeshMotion3, dt: f64) -> Result<MovingSteps3> {
    let caps = sim
        .geometry()
        .cells()
        .iter()
        .map(|c| {
            if c.generator.position[0] < 0.5 {
                0.5 * dt
            } else {
                dt
            }
        })
        .collect();
    MovingSteps3::new(sim, motion, dt, dt, LIMIT)?.with_cell_step_caps(caps)
}

fn free_stream(sim: &PeriodicMhd3) {
    for q in sim.primitives() {
        assert!(
            (q.density - 1.).abs() < 1e-11 && (q.pressure - 1.).abs() < 1e-11,
            "{q:?}"
        );
        for v in sub(q.velocity, sim.model.reference_velocity)
            .into_iter()
            .chain(sub(q.magnetic, sim.model.mean_field))
        {
            assert!(v.abs() < 1e-11, "{q:?}");
        }
    }
}

#[test]
fn stationary_mixed_drift_matches_rebuilt_epochs_and_pending_restart() -> Result<()> {
    use parallel::layout::LocalLayout;

    let layout = LocalLayout(NonZeroUsize::new(2).unwrap());
    for irregular in [false, true] {
        let start = cloud(irregular, true)?;
        let still = start.restage_motion(start.velocity.keys().map(|&k| (k, [0.; 3])).collect())?;
        let epoch = Arc::clone(&still.epoch);
        let mut serial = mixed(still, MeshMotion3::Prescribed, DT)?;
        let (mut reference, _) = MovingSteps3::from_checkpoint(&serial.checkpoint_bytes(b"")?)?;
        let original = Arc::clone(&reference.synchronized().epoch);
        let mut resumed = None::<MovingSteps3>;
        while !serial.is_finished() {
            let accepted = serial.advance()?;
            assert_eq!(accepted, reference.advance_with_distributed_faces(&layout)?);
            let native = serial.checkpoint_bytes(b"stationary")?;
            assert_eq!(native, reference.checkpoint_bytes(b"stationary")?);
            if let Some(other) = &mut resumed {
                assert_eq!(accepted, other.advance()?);
                assert_eq!(native, other.checkpoint_bytes(b"stationary")?);
            } else if serial.pending_cells() > 0 {
                let (restart, meta) = MovingSteps3::from_checkpoint(&native)?;
                assert_eq!(meta, b"stationary");
                resumed = Some(restart);
            }
        }
        assert!(resumed.is_some_and(|r| r.is_finished()));
        assert!(Arc::ptr_eq(&epoch, &serial.synchronized().epoch));
        assert!(!Arc::ptr_eq(&original, &reference.synchronized().epoch));
    }
    Ok(())
}

#[test]
fn stationary_epoch_requires_exact_lifted_sites_and_zero_velocity() -> Result<()> {
    let sim = cloud(false, false)?;
    let epoch = Arc::clone(&sim.epoch);
    let mut sites = GeneratorPath3::new(sim.geometry()).sites().to_vec();
    assert!(epoch.same_generators(&sites));
    assert!(!epoch.same_generators(&sites[1..]));
    sites.swap(0, 1);
    assert!(!epoch.same_generators(&sites));
    sites.swap(0, 1);
    sites[0].winding = Image3([1, 0, 0]);
    assert!(!epoch.same_generators(&sites));
    sites[0].winding = Image3::ZERO;
    let x = sites[0].position[0];
    sites[0].position[0] = f64::from_bits(x.to_bits() + 1);
    assert!(!epoch.same_generators(&sites));

    // A real velocity can round to no measured displacement over a tick.
    let tiny = sim.restage_motion(sim.velocity.keys().map(|&k| (k, [1e-30; 3])).collect())?;
    let epoch = Arc::clone(&tiny.epoch);
    let mut steps = mixed(tiny, MeshMotion3::Prescribed, DT)?;
    while !steps.is_finished() {
        steps.advance()?;
    }
    assert!(!Arc::ptr_eq(&epoch, &steps.synchronized().epoch));
    Ok(())
}

#[test]
fn deformation_preserves_uniform_mhd_and_restarts_pending_exchanges() -> Result<()> {
    let mut run = mixed(cloud(false, false)?, MeshMotion3::Prescribed, DT)?;
    let parent = run.synchronized().checkpoint_bytes(b"pending")?;
    let mut cells = 0;
    let mut faces = 0;
    let mut mixed_faces = 0;
    for _ in 0..2 {
        let r = run.advance()?;
        assert!(r.max_gcl < 1e-12);
        let e = r.event;
        assert_eq!(e.cells_per_bin, [32, 32, 0, 0]);
        assert!(!e.synchronized);
        cells += e.committed_cells;
        faces += e.committed_faces;
        mixed_faces += e.committed_mixed_faces;
    }
    assert!(run.pending_cells() > 0);
    assert!(run.set_step_cap(0.5 * DT).is_err());
    assert_eq!(parent, run.synchronized().checkpoint_bytes(b"pending")?);
    let bytes = run.checkpoint_bytes(b"moving")?;
    let (mut resumed, meta) = MovingSteps3::from_checkpoint(&bytes)?;
    assert_eq!(meta, b"moving");
    assert_eq!(resumed.pending_cells(), run.pending_cells());
    assert!(MovingSteps3::from_checkpoint(&bytes[..bytes.len() - 1]).is_err());
    let mut broken = bytes.clone();
    broken[42] ^= 1;
    assert!(MovingSteps3::from_checkpoint(&broken).is_err());
    // A valid envelope with an altered geometric witness must fail replay.
    let mut body = mhd_io::unseal(&bytes, moving::FORMAT)?.to_vec();
    *body.last_mut().unwrap() ^= 1;
    let forged = mhd_io::seal(moving::FORMAT, &body);
    assert!(MovingSteps3::from_checkpoint(&forged).is_err());
    while !run.is_finished() {
        let r = run.advance()?;
        assert_eq!(r, resumed.advance()?);
        assert!(r.max_gcl < 1e-12);
        cells += r.event.committed_cells;
        faces += r.event.committed_faces;
        mixed_faces += r.event.committed_mixed_faces;
    }
    assert_eq!((cells, faces, mixed_faces), (96, 304, 64));
    assert_eq!(run.pending_cells(), 0);
    assert_eq!(run.checkpoint_bytes(b"x")?, resumed.checkpoint_bytes(b"x")?);
    let s = run.synchronized();
    free_stream(s);
    assert!(
        s.geometry()
            .cells()
            .iter()
            .any(|c| (c.volume - 1. / 64.).abs() > 1e-6)
    );
    Ok(())
}

#[test]
fn one_clock_matches_the_synchronized_lloyd_step() -> Result<()> {
    let mut expected = cloud(false, true)?;
    let motion = MeshMotion3::Planes(LLOYD);
    let mut run = MovingSteps3::new(cloud(false, true)?, motion, DT, DT, LIMIT)?;
    expected.step_with_motion(motion, DT, LIMIT)?;
    let e = run.advance()?;
    assert_eq!(e.event.cells_per_bin, [64, 0, 0, 0]);
    assert!(run.is_finished());
    assert_eq!(
        run.synchronized().checkpoint_bytes(b"")?,
        expected.checkpoint_bytes(b"")?
    );
    Ok(())
}

#[test]
fn mixed_lloyd_motion_uses_the_accepted_flow_and_reselects_velocities() -> Result<()> {
    let motion = MeshMotion3::Planes(LLOYD);
    let s = cloud(false, true)?;
    let mut run = MovingSteps3::new(s, motion, 2. * DT, DT, LIMIT)?.with_cell_step_caps(
        (0..64)
            .map(|i| if i < 32 { DT } else { DT * 0.5 })
            .collect(),
    )?;
    let mut first = None;
    let mut n = 0;
    while !run.is_finished() {
        let r = run.advance()?;
        assert_eq!(r.event.cells_per_bin, [32, 32, 0, 0]);
        if r.event.synchronized {
            n += 1;
            let s = run.synchronized();
            assert!(s.primitives().iter().any(|q| (q.density - 1.).abs() > 1e-5));
            let w = s.generator_velocities();
            assert!(w.values().any(|v| v[0].abs() > 1e-3));
            assert!(w.values().all(|v| v[1].abs() < 1e-11 && v[2].abs() < 1e-11));
            if let Some(old) = first.take() {
                assert_ne!(w, &old);
            } else {
                first = Some(w.clone());
            }
        }
    }
    assert_eq!(n, 2);
    Ok(())
}

#[test]
fn irregular_lloyd_cloud_moves_in_three_dimensions() -> Result<()> {
    let s = cloud(true, false)?;
    let start = s
        .geometry()
        .cells()
        .iter()
        .map(|c| c.volume)
        .collect::<Vec<_>>();
    let mut run = mixed(s, MeshMotion3::Fluid(LLOYD), 2_f64.powi(-20))?;
    while !run.is_finished() {
        let r = run.advance()?;
        assert_eq!(r.event.cells_per_bin, [32, 32, 0, 0]);
        assert!(r.max_gcl < 1e-11);
    }
    let s = run.synchronized();
    free_stream(s);
    assert!(
        s.geometry()
            .cells()
            .iter()
            .zip(start)
            .any(|(c, v)| (c.volume - v).abs() > 1e-12)
    );
    for v in s.generator_velocities().values() {
        let dw = sub(*v, s.model.reference_velocity);
        assert!(dot(dw, dw).sqrt() <= 0.1 * (5_f64 / 3.).sqrt() + 1e-12);
    }
    Ok(())
}

#[test]
fn moving_rejection_does_not_modify_the_parent() -> Result<()> {
    let sim = cloud(true, true)?;
    let parent = sim.checkpoint_bytes(b"keep")?;
    let mut run = mixed(sim, MeshMotion3::Planes(LLOYD), DT)?;
    assert!(run.advance().is_err());
    assert_eq!(run.pending_cells(), 0);
    assert_eq!(parent, run.synchronized().checkpoint_bytes(b"keep")?);
    assert!(run.set_step_cap(f64::NAN).is_err());
    assert!(run.with_cell_step_caps(vec![DT; 63]).is_err());
    Ok(())
}

#[test]
fn moving_collectives_reproduce_pending_serial_bytes_and_reject_a_bad_exchange() -> Result<()> {
    use parallel::{
        layout::{Exchange, LocalLayout},
        partition::Curve,
    };
    struct Corrupt;
    impl Exchange for Corrupt {
        fn rank_count(&self) -> NonZeroUsize {
            NonZeroUsize::new(4).unwrap()
        }
        fn rank_curve(&self) -> Curve {
            Curve::PeanoHilbert
        }
        fn agree_bytes(&self, state: &[u8]) -> std::result::Result<(), String> {
            assert_eq!(state.len(), 32);
            Ok(())
        }
        fn exchange(
            &self,
            owners: &[usize],
            compute: &(dyn Fn(usize) -> std::result::Result<Vec<u8>, String> + Send + Sync),
        ) -> std::result::Result<Vec<Vec<u8>>, String> {
            let mut rows = vec![vec![]; owners.len()];
            for rank in (0..4).rev() {
                assert!(owners.contains(&rank));
                for (j, &r) in owners.iter().enumerate() {
                    if r == rank {
                        rows[j] = compute(j)?;
                    }
                }
            }
            rows.swap(0, 1);
            Ok(rows)
        }
    }
    let mut serial = mixed(cloud(false, true)?, MeshMotion3::Planes(LLOYD), DT)?;
    let parent = serial.checkpoint_bytes(b"rank")?;
    let (mut distributed, _) = MovingSteps3::from_checkpoint(&parent)?;
    let l = LocalLayout(NonZeroUsize::new(2).unwrap());
    for _ in 0..2 {
        assert_eq!(
            serial.advance()?,
            distributed.advance_with_distributed_faces(&l)?
        );
        assert_eq!(
            serial.checkpoint_bytes(b"rank")?,
            distributed.checkpoint_bytes(b"rank")?
        );
    }
    assert!(distributed.pending_cells() > 0);
    let late = distributed.checkpoint_bytes(b"rank")?;
    let error = distributed
        .advance_with_distributed_faces(&Corrupt)
        .unwrap_err();
    assert!(error.to_string().contains("face index mismatch"), "{error}");
    assert_eq!(parent, distributed.checkpoint_bytes(b"rank")?);
    let (mut next, _) = MovingSteps3::from_checkpoint(&late)?;
    while !serial.is_finished() {
        assert_eq!(serial.advance()?, next.advance_with_distributed_faces(&l)?);
    }
    assert_eq!(
        serial.checkpoint_bytes(b"rank")?,
        next.checkpoint_bytes(b"rank")?
    );
    Ok(())
}

#[test]
fn owner_local_moving_clocks_match_serial_at_every_tick_and_after_restart() -> Result<()> {
    use parallel::layout::LocalLayout;
    let layout = LocalLayout(NonZeroUsize::new(2).unwrap());
    let mut serial = mixed(cloud(false, true)?, MeshMotion3::Planes(LLOYD), DT)?;
    let start = serial.checkpoint_bytes(b"owners")?;
    let mut owned = MovingSteps3::from_checkpoint(&start)?
        .0
        .distribute(&layout)?;
    assert!(owned.rebalance().is_err());
    let mut restarted = false;
    while !serial.is_finished() {
        let event = serial.advance()?;
        assert_eq!(owned.advance()?, event);
        assert_eq!(
            owned.local_cells(),
            if event.event.synchronized { 0 } else { 64 }
        );
        assert_eq!(owned.local_pending_cells(), serial.pending_cells());
        let bytes = serial.checkpoint_bytes(b"owners")?;
        assert_eq!(owned.checkpoint_bytes(b"owners")?, bytes);
        if serial.pending_cells() > 0 {
            assert_eq!(owned.rebalance()?, Migration3::default());
            assert_eq!(owned.checkpoint_bytes(b"owners")?, bytes);
            owned = MovingSteps3::from_checkpoint(&bytes)?
                .0
                .distribute(&layout)?;
            restarted = true;
        }
    }
    assert!(restarted && owned.is_finished());
    Ok(())
}

#[test]
fn incident_sweeps_survive_pending_restart_with_and_without_profiling() -> Result<()> {
    use parallel::layout::LocalLayout;
    let layout = LocalLayout(NonZeroUsize::new(1).unwrap());
    let mut serial = mixed(cloud(false, true)?, MeshMotion3::Planes(LLOYD), DT)?;
    let start = serial.checkpoint_bytes(b"sweeps")?;
    let mut owned = MovingSteps3::from_checkpoint(&start)?
        .0
        .distribute_local_sweeps(&layout, None)?;
    let mut resumed = false;
    let mut unprofiled = false;
    while !serial.is_finished() {
        let expected = serial.advance()?;
        if resumed {
            assert_eq!(owned.advance()?, expected);
            unprofiled = true;
        } else {
            let (step, p) = owned.advance_profiled(None)?;
            assert_eq!(step, expected);
            assert_eq!(p.sweep_global, 192);
            assert_eq!(p.sweep_faces, p.sweep_global);
            assert_eq!(p.sweep_producers, p.sweep_global);
        }
        let bytes = serial.checkpoint_bytes(b"sweeps")?;
        assert_eq!(owned.checkpoint_bytes(b"sweeps")?, bytes);
        if !resumed && serial.pending_cells() > 0 {
            owned = MovingSteps3::from_checkpoint(&bytes)?
                .0
                .distribute_local_sweeps(&layout, None)?;
            resumed = true;
        }
    }
    assert!(unprofiled && owned.is_finished());
    Ok(())
}

#[test]
fn routed_columns_match_serial_through_close_and_restart() -> Result<()> {
    use parallel::layout::LocalLayout;
    let layout = LocalLayout(NonZeroUsize::MIN);
    let mut serial = mixed(cloud(false, true)?, MeshMotion3::Planes(LLOYD), DT)?;
    let start = serial.checkpoint_bytes(b"columns")?;
    let mut owned = MovingSteps3::from_checkpoint(&start)?
        .0
        .distribute_owner_columns(&layout, None)?;
    let mut resumed = false;
    let mut closed = false;
    while !serial.is_finished() {
        let expected = serial.advance()?;
        let (step, p) = owned.advance_profiled(None)?;
        assert_eq!(step, expected);
        assert_eq!(p.column_exchange, [0; 3]);
        assert_eq!(p.moment_faces, p.support_faces);
        assert_eq!(p.incident_supports, !step.event.synchronized);
        let b = owned.checkpoint_bytes(b"columns")?;
        assert_eq!(b, serial.checkpoint_bytes(b"columns")?);
        if !resumed && serial.pending_cells() > 0 {
            owned = MovingSteps3::from_checkpoint(&b)?
                .0
                .distribute_owner_columns(&layout, None)?;
            resumed = true;
        }
        closed |= step.event.synchronized;
    }
    assert!(resumed && closed && owned.is_finished());
    Ok(())
}

#[test]
fn incident_supports_match_serial_through_close_and_restart() -> Result<()> {
    use parallel::layout::LocalLayout;
    let layout = LocalLayout(NonZeroUsize::MIN);
    let mut serial = mixed(cloud(false, true)?, MeshMotion3::Planes(LLOYD), DT)?;
    let start = serial.checkpoint_bytes(b"supports")?;
    let mut owned = MovingSteps3::from_checkpoint(&start)?
        .0
        .distribute_incident_supports(&layout, None)?;
    let mut resumed = false;
    let mut closed = false;
    while !serial.is_finished() {
        let expected = serial.advance()?;
        let (step, p) = owned.advance_profiled(None)?;
        assert_eq!(step, expected);
        assert_eq!(p.incident_supports, !step.event.synchronized);
        assert_eq!((p.support_faces, p.polygon_rates), (192, 192));
        assert_eq!(p.moment_faces, 192);
        assert_eq!(p.support_vertices, 4 * 192);
        assert_eq!(p.support_planes, 7 * 4 * 192);
        let b = serial.checkpoint_bytes(b"supports")?;
        assert_eq!(owned.checkpoint_bytes(b"supports")?, b);
        if !resumed && serial.pending_cells() > 0 {
            owned = MovingSteps3::from_checkpoint(&b)?
                .0
                .distribute_incident_supports(&layout, None)?;
            resumed = true;
        }
        closed |= step.event.synchronized;
    }
    assert!(resumed && closed && owned.is_finished());
    let mut direct = MovingSteps3::from_checkpoint(&start)?
        .0
        .distribute_incident_supports(&layout, None)?;
    while !direct.is_finished() {
        direct.advance()?;
    }
    assert_eq!(
        direct.checkpoint_bytes(b"supports")?,
        serial.checkpoint_bytes(b"supports")?
    );
    Ok(())
}

#[test]
fn retained_cuts_follow_complete_windows_and_restart_without_rank_state() -> Result<()> {
    use parallel::layout::LocalLayout;
    let layout = LocalLayout(NonZeroUsize::new(2).unwrap());
    let policy = BalancePolicy3 {
        imbalance_percent: 15,
        change_cost: 0,
    };
    let sim = cloud(false, true)?;
    let caps: Vec<_> = (0..64)
        .map(|i| if i % 4 < 2 { DT / 2. } else { DT })
        .collect();
    let mut serial = MovingSteps3::new(sim, MeshMotion3::Planes(LLOYD), 2. * DT, DT, LIMIT)?
        .with_cell_step_caps(caps.clone())?;
    let initial = serial.checkpoint_bytes(b"cuts")?;
    let mut run = MovingSteps3::from_checkpoint(&initial)?
        .0
        .distribute_balanced(&layout, policy)?;
    assert!(run.balance_report().is_none());
    assert!(run.set_cell_step_caps(vec![DT; 63]).is_err());
    assert!(run.set_cell_step_caps(vec![f64::NAN; 64]).is_err());
    assert_eq!(run.checkpoint_bytes(b"cuts")?, initial);
    for window in 0..2 {
        if window == 1 {
            let mut other = caps.clone();
            other.reverse();
            run.set_cell_step_caps(other.clone())?;
            serial = serial.with_cell_step_caps(other)?;
        }
        let mut closed = 0;
        for tick in 1..=4 {
            let e = serial.advance()?;
            assert_eq!(run.advance()?, e);
            assert_eq!(run.local_commits(), e.event.committed_cells);
            closed += run.local_commits();
            let bytes = serial.checkpoint_bytes(b"cuts")?;
            assert_eq!(run.checkpoint_bytes(b"cuts")?, bytes);
            if tick < 4 {
                let r = run.balance_report().unwrap();
                assert_eq!((r.total, r.peak, r.local), (96, 96, 96));
                assert_eq!(r.previous_peak, (window == 1).then_some(96));
                assert_eq!((r.candidate_peak, r.changed), (None, 0));
            } else {
                assert!(e.event.synchronized && run.balance_report().is_none());
            }
            if tick == 2 {
                assert!(run.set_cell_step_caps(caps.clone()).is_err());
                assert_eq!(run.checkpoint_bytes(b"cuts")?, bytes);
                let mut resume = MovingSteps3::from_checkpoint(&bytes)?
                    .0
                    .distribute_balanced(&layout, policy)?;
                assert_eq!(resume.balance_report().unwrap().previous_peak, None);
                assert!(resume.local_pending_cells() > 0);
                assert_eq!(resume.checkpoint_bytes(b"cuts")?, bytes);
                for _ in 0..2 {
                    resume.advance()?;
                }
                let mut check = MovingSteps3::from_checkpoint(&bytes)?.0;
                check.advance()?;
                check.advance()?;
                assert_eq!(
                    resume.checkpoint_bytes(b"cuts")?,
                    check.checkpoint_bytes(b"cuts")?
                );
            }
        }
        assert_eq!(closed, 96);
    }
    assert!(run.is_finished());
    Ok(())
}

#[test]
fn corrupt_cell_migrations_leave_the_pending_window_unchanged() -> Result<()> {
    use parallel::{
        halo::{HaloPlan, HaloRows},
        layout::{Layout, LocalLayout},
    };
    use std::{cell::Cell, result::Result as StdResult};
    struct Fault(Cell<usize>);
    impl Layout for Fault {
        fn rank(&self) -> usize {
            0
        }
        fn ranks(&self) -> NonZeroUsize {
            NonZeroUsize::MIN
        }
        fn packets<F>(&self, owners: &[usize], compute: F) -> StdResult<Vec<Vec<u8>>, String>
        where
            F: Fn(usize) -> StdResult<Vec<u8>, String> + Send + Sync,
        {
            LocalLayout(self.ranks()).packets(owners, compute)
        }
        fn halo_rows<const N: usize, F>(
            &self,
            stage: &str,
            plan: &HaloPlan,
            compute: F,
        ) -> StdResult<HaloRows<N>, String>
        where
            F: Fn(usize) -> StdResult<[f64; N], String> + Send + Sync,
        {
            let mut rows = LocalLayout(self.ranks()).halo_rows(stage, plan, compute)?;
            match self.0.get() {
                0 => {
                    rows.remove(&0);
                }
                k @ 1..=3 => rows.get_mut(&0).unwrap()[k - 1] += 1.,
                k => rows.get_mut(&0).unwrap()[k] = f64::NAN,
            }
            Ok(rows)
        }
    }
    let layout = Fault(Cell::new(0));
    let mut run = mixed(cloud(false, false)?, MeshMotion3::Prescribed, DT)?.distribute(&layout)?;
    run.advance()?;
    run.advance()?;
    assert!(run.local_pending_cells() > 0);
    let pending = run.checkpoint_bytes(&[])?;
    for column in [0, 1, 2, 3, 7, 10, 11, 12, 16, 18, 21] {
        layout.0.set(column);
        assert!(run.rebalance().is_err());
        assert_eq!(run.checkpoint_bytes(&[])?, pending);
    }
    let mut serial = MovingSteps3::from_checkpoint(&pending)?.0;
    while !run.is_finished() {
        assert_eq!(run.advance()?, serial.advance()?);
    }
    assert_eq!(run.checkpoint_bytes(&[])?, serial.checkpoint_bytes(&[])?);
    Ok(())
}

#[test]
fn committed_transfers_close_mixed_and_equal_cells_without_changing_the_step() -> Result<()> {
    for local in [true, false] {
        let sim = cloud(false, false)?;
        let make = if local {
            mixed(sim, MeshMotion3::Prescribed, DT)?
        } else {
            MovingSteps3::new(sim, MeshMotion3::Prescribed, DT, DT, LIMIT)?
        };
        let mut run = AdaptiveSteps3::new(make, 77, 1326)?;
        let parent = run.checkpoint_bytes(&[])?;
        let (mut original, _) = AdaptiveSteps3::from_checkpoint(&parent)?;
        let force = |s: &PeriodicMhd3| Ok(vec![[0.; 3]; s.cells().len()]);
        let initial = run.synchronized();
        let mut u: Vec<_> = initial.cells().iter().map(|c| c.conserved).collect();
        let mut v: Vec<_> = initial
            .geometry()
            .cells()
            .iter()
            .map(|c| c.volume)
            .collect();
        let (report, book) = run.advance_kdk_with_transfers(DT, force)?;
        assert_eq!(report, original.advance_kdk(DT, force)?);
        assert_eq!(run.checkpoint_bytes(&[])?, original.checkpoint_bytes(&[])?);
        let end = run.synchronized();
        assert_eq!(book.len(), end.geometry().faces().len());
        assert_eq!(
            book.values().map(|t| t.posts).sum::<usize>(),
            if local { 304 } else { 192 }
        );
        assert!(book.values().any(|t| t.swept_volume.abs() > 1e-7));
        for f in end.geometry().faces() {
            let t = &book[&f.key];
            let (i, j) = (f.left as usize, f.right.unwrap() as usize);
            u[i] = sub(u[i], t.conserved);
            u[j] = add(u[j], t.conserved);
            v[i] += t.swept_volume;
            v[j] -= t.swept_volume;
        }
        for (i, c) in end.cells().iter().enumerate() {
            assert!(sub(u[i], c.conserved).iter().all(|x| x.abs() < 1e-13));
            assert!((v[i] - end.geometry().cells()[i].volume).abs() < 1e-13);
        }
    }
    Ok(())
}

#[test]
fn committed_transfers_are_atomic_over_multiple_hydro_windows() -> Result<()> {
    let mut run = mixed(cloud(false, false)?, MeshMotion3::Prescribed, DT)?;
    run.set_step_cap(DT / 2.)?;
    let start = run.checkpoint_bytes(&[])?;
    let mut evaluations = 0;
    let bad = run.advance_kdk_with_transfers(DT, |s| {
        evaluations += 1;
        if s.time() == DT {
            return Err("closing force failed".into());
        }
        Ok(vec![[0.; 3]; s.cells().len()])
    });
    assert!(bad.is_err());
    assert_eq!(evaluations, 2);
    assert_eq!(start, run.checkpoint_bytes(&[])?);
    let (report, book) =
        run.advance_kdk_with_transfers(DT, |s| Ok(vec![[0.; 3]; s.cells().len()]))?;
    assert_eq!(
        report
            .events
            .iter()
            .filter(|e| e.event.synchronized)
            .count(),
        2
    );
    assert!(book.values().all(|v| v.posts == 2));
    assert_eq!(
        book.values().map(|t| t.posts).sum::<usize>(),
        report
            .events
            .iter()
            .map(|e| e.event.committed_faces)
            .sum::<usize>()
    );
    Ok(())
}

#[test]
fn moving_kick_drift_kick_recomputes_acceleration_and_rolls_back_late_failure() -> Result<()> {
    let mut run = mixed(cloud(false, true)?, MeshMotion3::Planes(LLOYD), DT)?;
    let parent = run.checkpoint_bytes(b"gas")?;
    let mut times = vec![];
    let result = run.advance_kdk(DT, |s| {
        times.push(s.time());
        let mut a = vec![[0.25, 0., 0.]; 64];
        if s.time() > 0. {
            a[63][2] = f64::NAN;
        }
        Ok(a)
    });
    assert!(result.is_err());
    assert_eq!(times, [0., DT]);
    assert_eq!(parent, run.checkpoint_bytes(b"gas")?);
    let initial = totals(run.synchronized().cells());
    let mut samples = vec![];
    let r = run.advance_kdk(DT, |s| {
        samples.push(s.geometry().cells()[0].volume);
        Ok(vec![[0.25, 0., 0.]; 64])
    })?;
    assert_eq!(samples.len(), 2);
    assert_ne!(samples[0], samples[1]);
    assert_eq!(r.events.len(), 4);
    let after = totals(run.synchronized().cells());
    assert!((after[1] - initial[1] - DT * 0.25).abs() < 1e-12);
    assert!((after[4] - initial[4] - r.opening.work - r.closing.work).abs() < 1e-12);
    assert!(run.is_finished());
    let bytes = run.checkpoint_bytes(b"gas")?;
    assert_eq!(
        bytes,
        MovingSteps3::from_checkpoint(&bytes)?
            .0
            .checkpoint_bytes(b"gas")?
    );
    Ok(())
}

#[test]
fn gravity_block_reuses_each_boundary_and_rejects_late_failure() -> Result<()> {
    let path = || mixed(cloud(false, true)?, MeshMotion3::Planes(LLOYD), DT);
    let mut run = path()?;
    let original = run.checkpoint_bytes(b"block")?;
    let acceleration = |s: &PeriodicMhd3| vec![[s.time(), 0.25, 0.]; s.cells().len()];
    for (width, depth) in [(DT, 17), (2. * DT, 0), (f64::from_bits(1), 1)] {
        assert!(
            run.advance_kdk_block(width, depth, |_, _| panic!("invalid schedule"))
                .is_err()
        );
    }
    let mut times = vec![];
    assert!(
        run.advance_kdk_block(DT, 1, |s, i| {
            times.push((s.time(), i));
            let mut field = acceleration(s);
            if i == 2 {
                field[0][1] = f64::NAN;
            }
            Ok(field)
        })
        .is_err()
    );
    assert_eq!(times, [(0., 0), (DT / 2., 1), (DT, 2)]);
    assert_eq!(run.checkpoint_bytes(b"block")?, original);
    let mut shared = path()?;
    let mut visits = vec![];
    let reports = run.advance_kdk_block(DT, 1, |s, i| {
        visits.push((s.time(), i));
        Ok(acceleration(s))
    })?;
    assert_eq!(visits, times);
    assert_eq!(reports.len(), 2);
    for report in reports {
        assert_eq!(
            report,
            shared.advance_kdk(DT / 2., |s| Ok(acceleration(s)))?
        );
    }
    assert_eq!(
        run.checkpoint_bytes(b"block")?,
        shared.checkpoint_bytes(b"block")?
    );
    Ok(())
}

fn transfer_limits() -> crate::moving3::event::CertifiedEventLimits3 {
    use crate::moving3::event::CertifiedEventLimits3;
    use moving_mesh::three_d::kinetic::contact::topology::FaceTopologyLimits3;
    CertifiedEventLimits3 {
        max_owner_images: LIMIT,
        topology: FaceTopologyLimits3 {
            fraction_bits: 60,
            max_minors: 120_000,
            max_root_occurrences: 100_000,
            max_basis_checks: 50_000_000,
        },
        max_candidate_clouds: 64,
    }
}

#[test]
fn event_transfers_preserve_multiple_smooth_windows_and_reject_a_late_kick() -> Result<()> {
    let mut run = mixed(cloud(false, false)?, MeshMotion3::Prescribed, DT)?;
    run.set_step_cap(DT / 2.)?;
    let mut gas = AdaptiveSteps3::new(run, 77, 1326)?;
    let parent = gas.checkpoint_bytes(&[])?;
    let (mut original, _) = AdaptiveSteps3::from_checkpoint(&parent)?;
    let force = |s: &PeriodicMhd3| Ok(vec![[0.25, 0., -0.5]; s.cells().len()]);
    let mut calls = 0;
    let failed = gas.advance_kdk_with_event_transfers(
        DT,
        transfer_limits(),
        |s| {
            calls += 1;
            if calls == 2 {
                return Err("failed closing kick".into());
            }
            force(s)
        },
        |_, _, _| panic!("unexpected event"),
        |_, _| panic!("unexpected review"),
    );
    assert_eq!(failed.unwrap_err().to_string(), "failed closing kick");
    assert_eq!(calls, 2);
    assert_eq!(parent, gas.checkpoint_bytes(&[])?);
    let (report, book) = gas.advance_kdk_with_event_transfers(
        DT,
        transfer_limits(),
        force,
        |_, _, _| panic!("unexpected event"),
        |_, _| panic!("unexpected review"),
    )?;
    let (other, smooth) = original.advance_kdk_with_transfers(DT, force)?;
    assert_eq!(report.opening, other.opening);
    assert_eq!(report.closing, other.closing);
    assert_eq!(report.events.len(), other.events.len());
    for (event, tick) in report.events.iter().zip(&other.events) {
        assert!(matches!(event, MovingAdvance3::Tick(actual) if **actual == *tick));
    }
    assert_eq!(book, smooth);
    assert_eq!(gas.checkpoint_bytes(&[])?, original.checkpoint_bytes(&[])?);
    Ok(())
}

#[test]
fn source_and_topology_do_not_interrupt_inflight_faces() -> Result<()> {
    let mut run = mixed(cloud(false, false)?, MeshMotion3::Prescribed, DT)?;
    run.advance()?;
    run.advance()?;
    let bytes = run.checkpoint_bytes(&[])?;
    assert!(run.pending_cells() > 0);
    assert!(run.advance_kdk(DT, |_| panic!("unexpected force")).is_err());
    let limits = transfer_limits();
    assert!(
        run.advance_kdk_resolving_events(
            DT,
            limits,
            |_| panic!("unexpected opening force"),
            |_, _, _| panic!("unexpected event record"),
            |_, _| panic!("unexpected review")
        )
        .is_err()
    );
    assert!(
        run.advance_kdk_with_event_transfers(
            DT,
            limits,
            |_| panic!("unexpected opening force"),
            |_, _, _| panic!("unexpected event record"),
            |_, _| panic!("unexpected review"),
        )
        .is_err()
    );
    assert!(
        run.advance_reviewed_local_event(
            DT,
            limits,
            |_, _, _| panic!("unexpected clocked step"),
            |_, _| panic!("unexpected clocked review")
        )
        .is_err()
    );
    assert!(
        run.advance_reviewed_event(
            DT,
            limits,
            |_, _, _| panic!("unexpected step"),
            |_, _| panic!("unexpected review")
        )
        .is_err()
    );
    assert_eq!(bytes, run.checkpoint_bytes(&[])?);
    Ok(())
}

#[test]
fn irregular_compressive_flow_changes_the_lloyd_path_and_stays_conservative() -> Result<()> {
    let sim = cloud(true, true)?;
    let dt = 2_f64.powi(-20);
    let initial = sim.primitives().to_vec();
    let mut run = mixed(sim, MeshMotion3::Fluid(LLOYD), dt)?;
    let mut commits = 0;
    while !run.is_finished() {
        let r = run.advance()?;
        commits += r.event.committed_cells;
        assert!(r.max_gcl <= 1e-12 && r.event.budget.into_iter().all(|e| e.abs() <= 1e-10));
        assert!(r.event.min_density > 0. && r.event.min_pressure > 0.);
    }
    assert_eq!(commits, 96);
    let end = run.synchronized();
    let mut corrected = 0;
    for ((c, q), gas) in end
        .geometry()
        .cells()
        .iter()
        .zip(initial)
        .zip(end.primitives())
    {
        let w = end.generator_velocities()[&c.generator.id];
        let dv = sub(w, q.velocity);
        let speed = dot(dv, dv).sqrt();
        assert!(speed <= 0.1 * (5. * q.pressure / (3. * q.density)).sqrt() + 1e-12);
        if speed > 1e-4 && (gas.density - q.density).abs() > 1e-10 {
            corrected += 1;
        }
    }
    assert!(corrected > 32);
    Ok(())
}

#[test]
fn hydro_midpoints_skip_only_unsampled_faces_and_match_every_full_checkpoint() -> Result<()> {
    use parallel::layout::LocalLayout;
    let layout = LocalLayout(NonZeroUsize::new(2).unwrap());
    for (motion, expected) in [
        (MeshMotion3::Prescribed, 304),
        (MeshMotion3::Planes(LLOYD), 384),
    ] {
        let mut sparse = mixed(cloud_with_field(false, true, [0.; 3])?, motion, DT)?;
        let bytes = sparse.checkpoint_bytes(b"hydro")?;
        let (mut full, _) = MovingSteps3::from_checkpoint(&bytes)?;
        let mut recorded = [0; 4];
        while !sparse.is_finished() {
            let mut a = sparse.advance()?;
            let b = full.advance_with_distributed_faces(&layout)?;
            recorded[0] += a.event.riemann_solves - a.restaging_solves;
            recorded[1] += b.event.riemann_solves - b.restaging_solves;
            recorded[2] += a.event.projections;
            recorded[3] += b.event.projections;
            a.event.riemann_solves = b.event.riemann_solves;
            a.event.projections = b.event.projections;
            assert_eq!(a, b);
            let checkpoint = sparse.checkpoint_bytes(b"hydro")?;
            assert_eq!(checkpoint, full.checkpoint_bytes(b"hydro")?);
            if sparse.pending_cells() > 0 {
                sparse = MovingSteps3::from_checkpoint(&checkpoint)?.0;
            }
        }
        // Three midpoint evaluations plus the full synchronized stage.
        assert_eq!(recorded, [expected + 192, 4 * 192, 1, 4]);
    }
    Ok(())
}

#[test]
fn distributed_kdk_agrees_with_serial_and_discards_a_failed_closing_force() -> Result<()> {
    use parallel::layout::LocalLayout;
    let layout = LocalLayout(NonZeroUsize::new(4).unwrap());
    let mut run = mixed(cloud(false, true)?, MeshMotion3::Planes(LLOYD), DT)?;
    let parent = run.checkpoint_bytes(b"joint")?;
    let (mut serial, _) = MovingSteps3::from_checkpoint(&parent)?;
    let gravity = |s: &PeriodicMhd3| -> Result<Vec<Vec3>> {
        Ok(s.geometry()
            .cells()
            .iter()
            .map(|c| [c.volume, -s.time(), 0.25])
            .collect())
    };
    let failed = run.advance_kdk_with_distributed_faces(DT, &layout, |s| {
        if s.time() > 0. {
            return Err("unavailable closing force".into());
        }
        gravity(s)
    });
    assert!(failed.unwrap_err().to_string().contains("closing force"));
    assert_eq!(parent, run.checkpoint_bytes(b"joint")?);
    assert_eq!(
        serial.advance_kdk(DT, gravity)?,
        run.advance_kdk_with_distributed_faces(DT, &layout, gravity)?
    );
    assert_eq!(
        serial.checkpoint_bytes(b"joint")?,
        run.checkpoint_bytes(b"joint")?
    );
    Ok(())
}

#[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
enum ClosingCut {
    Incident,
    Parent,
    Stencil,
    Columns,
    Writer,
    Gas,
    Matrix,
    Field,
    Inputs,
    Curl,
    Tensors,
    RankMetrics,
    OwnerIncidences,
    TransportAdjacency,
    SparseSetup,
    FirstRingKeys,
    AuditFaces,
    OwnerSlopes,
    CapClock,
}
#[test]
fn incident_close_refreshes_on_the_old_cut_and_resumes_a_common_clock() -> Result<()> {
    check_closing_cut(ClosingCut::Incident)
}

#[test]
fn owner_parent_matches_every_tick_and_resumes_a_common_clock() -> Result<()> {
    check_closing_cut(ClosingCut::Parent)
}

#[test]
fn stencil_open_matches_every_tick_and_resumes_a_common_clock() -> Result<()> {
    check_closing_cut(ClosingCut::Stencil)
}

#[test]
fn compact_columns_resume_a_common_clock_after_exact_mixed_reopen() -> Result<()> {
    check_closing_cut(ClosingCut::Columns)
}

#[test]
fn writer_rates_match_serial_clocks_reopen_and_resume_common() -> Result<()> {
    check_closing_cut(ClosingCut::Writer)
}

#[test]
fn owner_gas_close_matches_serial_clocks_and_common_transition() -> Result<()> {
    check_closing_cut(ClosingCut::Gas)
}

#[test]
fn closing_matrix_matches_serial_clocks_and_common_transition() -> Result<()> {
    check_closing_cut(ClosingCut::Matrix)
}

#[test]
fn closing_field_matches_serial_and_collects_only_on_request() -> Result<()> {
    check_closing_cut(ClosingCut::Field)
}

#[test]
fn split_inputs_match_serial_clocks_restart_and_common_transition() -> Result<()> {
    check_closing_cut(ClosingCut::Inputs)
}

#[test]
fn closing_curl_matches_every_tick_and_resumes_a_common_clock() -> Result<()> {
    check_closing_cut(ClosingCut::Curl)
}

#[test]
fn closing_tensors_reopen_and_rebuild_a_common_clock() -> Result<()> {
    check_closing_cut(ClosingCut::Tensors)
}

#[test]
fn rank_drift_blocks_preserve_mixed_and_common_clocks() -> Result<()> {
    check_closing_cut(ClosingCut::RankMetrics)
}

#[test]
fn owner_incidences_preserve_mixed_and_common_clocks() -> Result<()> {
    check_closing_cut(ClosingCut::OwnerIncidences)
}

#[test]
fn transport_adjacency_preserves_mixed_reopen_and_common_clocks() -> Result<()> {
    check_closing_cut(ClosingCut::TransportAdjacency)
}

#[test]
fn sparse_setup_preserves_mixed_reopen_and_common_clocks() -> Result<()> {
    check_closing_cut(ClosingCut::SparseSetup)
}

#[test]
fn first_ring_keys_preserve_reopen_restart_and_common_clocks() -> Result<()> {
    check_closing_cut(ClosingCut::FirstRingKeys)
}

#[test]
fn owner_slopes_survive_mixed_restart_rollback_and_reopening() -> Result<()> {
    check_closing_cut(ClosingCut::OwnerSlopes)
}

#[test]
fn voted_clock_reopens_a_mixed_lloyd_window_and_preserves_every_checkpoint() -> Result<()> {
    check_closing_cut(ClosingCut::CapClock)
}

#[test]
fn shared_operator_faces_survive_accepted_rows_and_pending_restart() -> Result<()> {
    check_closing_cut(ClosingCut::AuditFaces)
}

// Each cut starts from its own restored parent. Only the serial expectations
// are shared, generated from the current solver once per test process.
struct ClosingTick {
    step: MovingEvent3,
    image: Vec<u8>,
    field: Option<Vec<Vec3>>,
}

struct ClosingReference {
    initial: Vec<u8>,
    mixed: Vec<ClosingTick>,
    end_time: f64,
    final_image: Vec<u8>,
}

const CLOSE_DT: f64 = 1. / 1_048_576.;
const CLOSE_TAG: &[u8] = b"incident-close";

fn closing_reference() -> Result<ClosingReference> {
    let dt = CLOSE_DT;
    let mut serial = MovingSteps3::new(
        cloud(true, true)?,
        MeshMotion3::Fluid(LLOYD),
        dt * 3.,
        dt,
        LIMIT,
    )?
    .with_cell_step_caps(
        (0..64)
            .map(|i| if i % 3 == 0 { dt / 2. } else { dt })
            .collect(),
    )?;
    let initial = serial.checkpoint_bytes(CLOSE_TAG)?;
    let mut mixed = Vec::new();
    let mut windows = 0;
    while windows < 2 {
        let step = serial.advance()?;
        let field = step.event.synchronized.then(|| {
            windows += 1;
            assert_eq!(serial.synchronized().time(), step.event.time);
            serial.synchronized().field().to_vec()
        });
        mixed.push(ClosingTick {
            step,
            image: serial.checkpoint_bytes(CLOSE_TAG)?,
            field,
        });
    }
    serial = serial.with_cell_step_caps(vec![dt; 64])?;
    let last = serial.advance()?;
    assert!(last.event.synchronized && serial.is_finished());
    Ok(ClosingReference {
        initial,
        mixed,
        end_time: last.event.time,
        final_image: serial.checkpoint_bytes(CLOSE_TAG)?,
    })
}

static REFERENCE: std::sync::LazyLock<ClosingReference> =
    std::sync::LazyLock::new(|| closing_reference().expect("serial closing reference"));

#[test]
fn collective_restart_rebuilds_pending_rows_and_rolls_back() -> Result<()> {
    use parallel::layout::LocalLayout;
    let layout = LocalLayout(NonZeroUsize::MIN);
    let team = parallel::RankTeam::new(NonZeroUsize::new(2).unwrap())?;
    let restore = |image: &[u8]| {
        DistributedMovingSteps3::from_checkpoint_on_rank(
            &layout,
            0,
            || Ok(image.to_vec()),
            |parent| {
                let mut run = parent
                    .distribute_partitioned_gas(&layout, None)?
                    .with_owner_rollback::<true>()?;
                assert!(run.enable_first_ring_keys()?);
                Ok(run)
            },
            Some(&team),
        )
    };
    let (fresh, tag, info) = restore(&REFERENCE.initial)?;
    assert_eq!(tag, CLOSE_TAG);
    assert_eq!(info.ticks, 0);
    assert_eq!(fresh.checkpoint_bytes(&tag)?, REFERENCE.initial);
    let pending = &REFERENCE.mixed[1].image;
    let (mut resumed, meta, info) = restore(pending)?;
    assert_eq!(info.ticks, 2);
    assert!(info.parent_bytes + info.clock_bytes < pending.len());
    assert_eq!(meta, CLOSE_TAG);
    assert!(resumed.local_pending_cells() > 0);
    assert_eq!(resumed.checkpoint_bytes(&meta)?, *pending);
    assert_eq!(resumed.advance()?, REFERENCE.mixed[2].step);
    assert_eq!(resumed.checkpoint_bytes(&meta)?, REFERENCE.mixed[2].image);
    resumed.rollback_window()?;
    assert_eq!(resumed.local_pending_cells(), 0);
    assert_eq!(resumed.checkpoint_bytes(&meta)?, REFERENCE.initial);
    Ok(())
}

#[test]
fn collective_restart_assigns_parent_clips_and_fluxes_and_restores_rollback() -> Result<()> {
    use parallel::layout::LocalLayout;
    let layout = LocalLayout(NonZeroUsize::MIN);
    let team = parallel::RankTeam::new(NonZeroUsize::new(2).unwrap())?;
    let image = &REFERENCE.mixed[1].image;
    let (mut run, meta, summary) = DistributedMovingSteps3::from_checkpoint_with_assembly(
        &layout,
        0,
        || Ok(image.clone()),
        |parent| {
            let mut session = parent
                .distribute_partitioned_gas(&layout, None)?
                .with_owner_rollback::<true>()?;
            assert!(session.enable_first_ring_keys()?);
            Ok(session)
        },
        Some(&team),
        ParentAssembly3::Audit,
    )?;
    let work = summary.work.unwrap();
    assert_eq!(work.local_clips, 64);
    assert_eq!(work.clips.owners, 64);
    assert_eq!(work.local_solves, work.faces);
    assert!(work.faces > 64 && work.clips.bytes > 0);
    assert_eq!(run.checkpoint_bytes(&meta)?, *image);
    assert_eq!(run.advance()?, REFERENCE.mixed[2].step);
    let restored = run
        .rollback_with_assembly(ParentAssembly3::Distributed, Some(&team))?
        .unwrap();
    assert_eq!(restored.clips, work.clips);
    assert_eq!(restored.local_solves, work.faces);
    assert_eq!(run.checkpoint_bytes(&meta)?, REFERENCE.initial);
    assert!(
        run.rollback_with_assembly(ParentAssembly3::Distributed, None)?
            .is_none()
    );
    Ok(())
}

#[test]
fn collective_restart_product_has_no_irregular_clips() -> Result<()> {
    use parallel::layout::LocalLayout;
    let layout = LocalLayout(NonZeroUsize::MIN);
    let sim = cloud(false, false)?;
    let image = sim.checkpoint_bytes(CLOSE_TAG)?;
    let (restored, tag, profile) =
        PeriodicMhd3::restore_parent(&image, &layout, None, ParentAssembly3::Audit)?;
    let work = profile.unwrap();
    assert_eq!(work.clips, ClipCensus3::default());
    assert_eq!(work.local_clips, 0);
    assert_eq!(work.local_solves, sim.geometry().faces().len());
    assert_eq!(restored.checkpoint_bytes(&tag)?, image);
    Ok(())
}

#[test]
fn collective_restart_rejects_misrouted_clips_and_missing_faces_before_retry() -> Result<()> {
    use parallel::layout::{Layout, LocalLayout};
    use std::cell::Cell;
    struct Fault(Cell<usize>);
    impl Layout for Fault {
        fn rank(&self) -> usize {
            0
        }
        fn ranks(&self) -> NonZeroUsize {
            NonZeroUsize::MIN
        }
        fn packets<F>(
            &self,
            owners: &[usize],
            compute: F,
        ) -> std::result::Result<Vec<Vec<u8>>, String>
        where
            F: Fn(usize) -> std::result::Result<Vec<u8>, String> + Send + Sync,
        {
            let mut rows = LocalLayout(NonZeroUsize::MIN).packets(owners, compute)?;
            if self.0.get() == owners.len() {
                self.0.set(0);
                if owners.len() == 64 {
                    rows.swap(0, 1);
                } else {
                    rows.pop();
                }
            }
            Ok(rows)
        }
    }
    let layout = Fault(Cell::new(0));
    let image = &REFERENCE.initial;
    let restore = || {
        DistributedMovingSteps3::from_checkpoint_with_assembly(
            &layout,
            0,
            || Ok(image.clone()),
            |parent| parent.distribute(&layout),
            None,
            ParentAssembly3::Distributed,
        )
    };
    let (run, tag, report) = restore()?;
    assert_eq!(run.checkpoint_bytes(&tag)?, *image);
    for jobs in [64, report.work.unwrap().faces] {
        layout.0.set(jobs);
        assert!(restore().is_err());
        assert_eq!(layout.0.get(), 0);
    }
    let (run, tag, _) = restore()?;
    assert_eq!(run.checkpoint_bytes(&tag)?, *image);
    Ok(())
}

#[test]
fn collective_restart_rejects_bad_reader_and_resealed_witness() -> Result<()> {
    use parallel::layout::LocalLayout;
    let layout = LocalLayout(NonZeroUsize::MIN);
    let restore = |reader: usize, bytes: Option<Vec<u8>>| {
        DistributedMovingSteps3::from_checkpoint_on_rank(
            &layout,
            reader,
            || {
                assert_eq!(reader, 0);
                bytes.ok_or_else(|| "read failed".into())
            },
            |parent| parent.distribute(&layout),
            None,
        )
    };
    assert!(restore(1, None).is_err());
    assert!(restore(0, None).is_err());
    let saved = &REFERENCE.mixed[1].image;
    assert!(restore(0, Some(saved[1..].to_vec())).is_err());
    let mut payload = mhd_io::unseal(saved, moving::FORMAT)?.to_vec();
    *payload.last_mut().unwrap() ^= 1;
    let rejected = restore(0, Some(mhd_io::seal(moving::FORMAT, &payload)));
    assert!(
        matches!(rejected, Err(e) if e.to_string().contains("disagrees with distributed replay"))
    );
    payload.push(0);
    assert!(restore(0, Some(mhd_io::seal(moving::FORMAT, &payload))).is_err());
    let (mut good, tag, _) = restore(0, Some(saved.clone()))?;
    assert_eq!(good.advance()?, REFERENCE.mixed[2].step);
    assert_eq!(good.checkpoint_bytes(&tag)?, REFERENCE.mixed[2].image);
    Ok(())
}

fn check_closing_cut(cut: ClosingCut) -> Result<()> {
    let owner_parent = cut >= ClosingCut::Parent;
    let stencil_open = cut >= ClosingCut::Stencil;
    let compact = cut >= ClosingCut::Columns;
    let writer = cut >= ClosingCut::Writer;
    let owner_gas = cut >= ClosingCut::Gas;
    let close_matrix = cut >= ClosingCut::Matrix;
    let close_field = cut >= ClosingCut::Field;
    let inputs = cut >= ClosingCut::Inputs;
    let curl = cut >= ClosingCut::Curl;
    let tensors = cut >= ClosingCut::Tensors;
    use parallel::layout::LocalLayout;
    let layout = LocalLayout(NonZeroUsize::MIN);
    let tag = CLOSE_TAG;
    let (parent, metadata) = MovingSteps3::from_checkpoint(&REFERENCE.initial)?;
    assert_eq!(metadata, tag);
    let mut run = parent
        .distribute_partitioned_gas(&layout, None)?
        .with_owner_rollback::<true>()?;
    // A window rollback preserves the configured execution options.
    // Probe the missing prerequisite only on the unconfigured runner.
    if cut == ClosingCut::CapClock {
        assert!(run.enable_cap_clock().is_err());
    }
    let enable = |run: &mut DistributedMovingSteps3<'_, LocalLayout, true>| match cut {
        ClosingCut::Incident => run.enable_incident_close(),
        ClosingCut::Parent => run.enable_owner_parent(),
        ClosingCut::Stencil => run.enable_stencil_open(),
        ClosingCut::Columns => run.enable_compact_columns(),
        ClosingCut::Writer => run.enable_writer_rates(),
        ClosingCut::Gas => run.enable_owner_gas_close(),
        ClosingCut::Matrix => run.enable_owner_close_matrix(),
        ClosingCut::Field => run.enable_owner_close_field(),
        ClosingCut::Inputs => run.enable_owner_close_inputs(),
        ClosingCut::Curl => run.enable_owner_close_curl(),
        ClosingCut::Tensors => run.enable_owner_close_tensors(),
        ClosingCut::RankMetrics => run.enable_rank_drift_metrics(),
        ClosingCut::OwnerIncidences => run.enable_owner_incidences(),
        ClosingCut::TransportAdjacency => run.enable_transport_adjacency(),
        ClosingCut::SparseSetup => run.enable_sparse_setup(),
        ClosingCut::FirstRingKeys => run.enable_first_ring_keys(),
        ClosingCut::AuditFaces => run.enable_shared_operator_faces(true),
        ClosingCut::OwnerSlopes => run.enable_owner_slopes(),
        ClosingCut::CapClock => {
            let enabled = run.enable_owner_slopes()?;
            run.enable_cap_clock()?;
            Ok(enabled)
        }
    };
    assert!(enable(&mut run)?);
    let mut windows = 0;
    let mut refreshed = 0;
    let mut restarted = false;
    for expected in &REFERENCE.mixed {
        let (step, p) = run.advance_profiled(None)?;
        assert_eq!(step, expected.step);
        assert_eq!(
            p.drift_assembly.as_ref().and_then(|a| a.metric_blocks),
            (cut >= ClosingCut::RankMetrics).then_some([1, 0, 0, 0])
        );
        if cut >= ClosingCut::SparseSetup {
            if cut >= ClosingCut::OwnerSlopes {
                let [stored, bytes] = p
                    .drift_assembly
                    .as_ref()
                    .unwrap()
                    .owner_cell_moments
                    .ok_or("missing local second moment inventory")?;
                assert_eq!(stored, 64);
                assert!((49 * stored..=73 * stored).contains(&bytes));
                assert_eq!(p.reused_flux_jobs, Some(p.sweep_global));
                assert_eq!(p.limited_slopes, Some([64, 64, 0, 0]));
                assert_eq!(p.reopening_slopes, p.opening_rows.map(|_| [64, 64, 0, 0]));
                assert_eq!(p.reused_fits, p.opening_rows.map(|_| 64));
                assert_eq!(p.reopening_sample_work.is_some(), p.opening_rows.is_some());
                for [faces, uses, prepared, samples, built, peak] in
                    std::iter::once(p.sample_work.unwrap()).chain(p.reopening_sample_work)
                {
                    assert_eq!(faces, p.sweep_global);
                    assert_eq!(uses, 2 * faces);
                    assert!(prepared < uses && peak <= built && built < samples);
                }
                assert_eq!(p.operator_faces.unwrap()[1], 0);
                let resident = [
                    64,
                    0,
                    size_of::<moving_mesh::three_d::operator_mesh::OperatorCell3>(),
                    1,
                ];
                assert_eq!(p.operator_cells, Some(resident));
                assert_eq!(p.reopened_operator_cells, p.opening_rows.map(|_| resident));
            }
            if cut < ClosingCut::OwnerSlopes {
                assert_eq!(p.reused_flux_jobs, None);
                assert_eq!(p.reused_fits, None);
                assert_eq!(p.sample_work, None);
                assert_eq!(p.reopening_sample_work, None);
            }
            if cut == ClosingCut::AuditFaces {
                assert_eq!(
                    p.opening_rows.is_some(),
                    p.reopened_operator_faces.is_some()
                );
                for [faces, slots, width, shared, used] in
                    std::iter::once(p.operator_faces.unwrap()).chain(p.reopened_operator_faces)
                {
                    assert_eq!(
                        (faces, slots, shared, used),
                        (p.sweep_global, 0, 1, p.sweep_global)
                    );
                    assert!(width > 0);
                }
            }
            let setup = p.fit_setup.unwrap();
            assert_eq!(setup[..5], p.operator_incidences.unwrap());
            assert_eq!(setup[5], 4 * p.cells);
            assert_eq!(setup[6] * 3, setup[7]);
            if cut >= ClosingCut::FirstRingKeys {
                assert_eq!((setup[6], setup[8]), (2 * p.sweep_global, 0));
                if let Some(reopen) = p.reopen_setup {
                    assert_eq!(&reopen[6..], &setup[6..]);
                }
            } else {
                assert_eq!(setup[8], 2 * p.sweep_global);
            }
            assert_eq!(p.opening_rows.is_some(), p.reopen_setup.is_some());
        }
        if cut >= ClosingCut::TransportAdjacency {
            let [cells, sides, slots, _, restored] = p.operator_incidences.unwrap();
            assert_eq!(cells, p.cells);
            assert_eq!(sides, 2 * p.sweep_global);
            assert_eq!(slots, sides);
            assert_eq!(restored, 0);
            assert_eq!(p.opening_rows.is_some(), p.reopened_incidences.is_some());
            if let Some([rows, _, _, _, fallback]) = p.reopened_incidences {
                assert_eq!((rows, fallback), (cells, 0));
            }
        }
        assert!(p.incident_supports);
        assert_eq!(p.support_faces, p.sweep_faces);
        assert_eq!(run.checkpoint_bytes(tag)?, expected.image);
        assert_eq!(
            p.close_matrix_key.is_some(),
            owner_gas && step.event.synchronized
        );
        if step.event.synchronized {
            assert_eq!(p.local_matrix, close_matrix);
            assert_eq!(p.local_linear, close_matrix);
            assert!(p.matrix_rows > 0);
            assert_eq!(p.matrix_rows, p.matrix_columns);
        }
        assert_eq!(
            p.magnetic_inputs,
            (inputs && (step.event.synchronized || p.opening_rows.is_some())).then_some([64; 7])
        );
        assert_eq!(p.close_curl.is_some(), curl && step.event.synchronized);
        if let Some([global, stored, sent, received]) = p.close_curl {
            assert!(p.local_fits && p.synchronized_rows);
            let stock = p.drift_assembly.as_ref().unwrap().flux_moments;
            assert_eq!(stock, tensors.then_some([p.sweep_global, 0, 0, 0]));
            assert!(p.motion_rows.is_some());
            assert_eq!(global, stored);
            assert!(global > 64);
            assert_eq!([sent, received], [0, 0]);
        }
        let partitioned = close_field && step.event.synchronized;
        assert_eq!(
            p.close_cell_blocks,
            (cut >= ClosingCut::OwnerSlopes && partitioned).then_some([2, 32, 128 + 32 * 88, 0])
        );
        assert_eq!(p.close_field, partitioned.then_some([64; 5]));
        assert_eq!(run.closed_field_storage(), partitioned.then_some([64, 64]));
        assert_eq!(
            p.close_gas,
            (owner_gas && step.event.synchronized).then_some([64; 6])
        );
        assert_eq!(
            p.close_rates,
            (writer && step.event.synchronized).then_some([64, 64, 64, 0, 0])
        );
        assert_eq!(
            p.parent_exchange,
            (owner_parent && !stencil_open && p.reopened_faces.is_some()).then_some([64, 64, 0])
        );
        assert_eq!(
            p.opening_matrix.is_some(),
            stencil_open && p.reopened_faces.is_some()
        );
        if let Some([cached, rows, cols, remote, peers, sent, received, bytes]) = p.opening_matrix {
            assert_eq!(cached, usize::from(compact));
            assert_eq!(rows, cols);
            assert!(rows > 0);
            assert_eq!([remote, peers, sent, received, bytes], [0; 5]);
        }
        assert_eq!(
            p.clock_caps_certified,
            (cut == ClosingCut::CapClock && p.opening_rows.is_some()).then_some(true)
        );
        assert_eq!(
            p.opening_rows,
            (stencil_open && p.reopened_faces.is_some()).then_some([64, 64, 64, 64, 0])
        );
        assert_eq!(
            run.accepted_storage().is_some(),
            owner_parent && step.event.synchronized
        );
        assert_eq!(run.rollback_storage().is_some(), !step.event.synchronized);
        if cut >= ClosingCut::FirstRingKeys && !restarted {
            assert!(!step.event.synchronized);
            let fresh = MovingSteps3::from_checkpoint(&expected.image)?.0;
            run = fresh
                .distribute_partitioned_gas(&layout, None)?
                .with_owner_rollback::<true>()?;
            assert!(enable(&mut run)?);
            assert_eq!(run.checkpoint_bytes(tag)?, expected.image);
            restarted = true;
        }
        if let Some([old, new, moved, total]) = p.reopened_faces {
            assert_eq!(windows, 1);
            assert_eq!([old, new, moved], [total, total, 0]);
            assert!(!step.event.synchronized);
            refreshed += 1;
        }
        if step.event.synchronized {
            windows += 1;
            assert!(run.resident_parent().is_none());
            assert!(p.close_fluxes.is_some());
            assert_eq!(p.moment_faces, p.sweep_global);
            if owner_parent {
                assert_eq!(run.closed_field().is_some(), !close_field);
                let (time, g, b) = run.collect_closed_field()?.unwrap();
                assert_eq!(time, expected.step.event.time);
                assert_eq!(g.cells().len(), 64);
                assert_eq!(Some(&b), expected.field.as_ref());
                assert_eq!(run.accepted_storage().unwrap()[..2], [64, 64]);
                run.rollback_window()?;
                assert!(enable(&mut run)?);
            }
            let image = run.checkpoint_on_rank(tag, 0)?.unwrap();
            let (replay, metadata) = MovingSteps3::from_checkpoint(&image)?;
            assert_eq!(metadata, tag);
            assert_eq!(replay.checkpoint_bytes(tag)?, image);
        }
    }
    assert_eq!((windows, refreshed), (2, 1));
    run.set_cell_step_caps(vec![CLOSE_DT; 64])?;
    let got = run.advance()?;
    assert_eq!(got.event.time, REFERENCE.end_time);
    assert!(got.event.synchronized && run.is_finished());
    assert!(run.resident_parent().is_some());
    assert_eq!(run.checkpoint_bytes(tag)?, REFERENCE.final_image);
    Ok(())
}

#[test]
fn owner_lloyd_bounds_motion_and_matches_every_serial_checkpoint() -> Result<()> {
    use parallel::layout::LocalLayout;
    let layout = LocalLayout(NonZeroUsize::MIN);
    let mut serial = mixed(
        cloud(true, true)?,
        MeshMotion3::Fluid(LLOYD),
        2_f64.powi(-20),
    )?;
    let start = serial.checkpoint_bytes(b"owner-lloyd")?;
    let mut owned = MovingSteps3::from_checkpoint(&start)?
        .0
        .distribute_owner_lloyd(&layout, None)?;
    let mut resumed = false;
    let mut builds = 0;
    while !serial.is_finished() {
        let reference = serial.advance()?;
        let (step, p) = owned.advance_profiled(None)?;
        assert_eq!(step, reference);
        assert_eq!(p.drift_sites, Some(64));
        assert_eq!(
            p.motion_rows,
            (!step.event.synchronized).then_some([64, 0, 0, p.sweep_global])
        );
        builds += p.owner_rebuilds;
        assert_eq!(p.local_predictions, p.owner_rebuilds * 64);
        assert_eq!(p.prediction_retries, 0);
        if p.owner_rebuilds > 0 {
            assert_eq!(p.peak_prediction_sites, 64);
        }
        let b = serial.checkpoint_bytes(b"owner-lloyd")?;
        assert_eq!(owned.checkpoint_bytes(b"owner-lloyd")?, b);
        if !resumed && serial.pending_cells() > 0 {
            owned = MovingSteps3::from_checkpoint(&b)?
                .0
                .distribute_owner_lloyd(&layout, None)?;
            resumed = true;
        }
    }
    assert!(owned.is_finished() && resumed);
    assert_eq!(builds, 2);
    Ok(())
}

#[test]
fn owner_lloyd_checks_cut_and_wrapped_centroid_corrections() -> Result<()> {
    use parallel::layout::LocalLayout;
    let layout = LocalLayout(NonZeroUsize::MIN);
    let sim = cloud(true, false)?;
    let g = sim.geometry();
    let flow: BTreeMap<_, _> = g
        .cells()
        .iter()
        .map(|c| {
            (
                c.generator.id,
                GasMotion3 {
                    velocity: [4., -3., 2.],
                    sound_speed: 0.25,
                },
            )
        })
        .collect();
    let owners = vec![0; flow.len()];
    let team = parallel::RankTeam::new(NonZeroUsize::new(2).unwrap())?;
    for (cap, iterations) in [(None, 0), (Some(0.), 4), (Some(0.125), 2), (None, 2)] {
        let config = LloydConfig3 {
            iterations,
            sound_speed_fraction: cap,
        };
        let expect = predict_lloyd_velocities3(g, &flow, 1., config, |domain, sites| {
            Ok(Epoch::support_at(domain, sites)?.geometry().into())
        })?;
        let found =
            predict_owner_lloyd_velocities3(g, &flow, 1., config, &owners, &layout, Some(&team))?;
        for (id, v) in expect {
            assert_eq!(found.velocities[&id].map(f64::to_bits), v.map(f64::to_bits));
        }
        if iterations == 0 || cap == Some(0.) {
            assert_eq!(found.rebuilds.len(), 1);
        }
        assert_eq!(found.peak_sites, flow.len());
    }
    let before = sim.checkpoint_bytes(&[])?;
    assert!(
        predict_owner_lloyd_velocities3(g, &flow, 1., LLOYD, &owners[1..], &layout, None).is_err()
    );
    let mut wrong = owners;
    wrong[0] = 1;
    assert!(predict_owner_lloyd_velocities3(g, &flow, 1., LLOYD, &wrong, &layout, None).is_err());
    assert_eq!(before, sim.checkpoint_bytes(&[])?);
    Ok(())
}

#[test]
fn partitioned_mean_matches_the_serial_clock_and_checkpoint() -> Result<()> {
    compare_ordered_clock(false)
}

#[test]
fn partitioned_gas_matches_the_serial_clock_and_checkpoint() -> Result<()> {
    compare_ordered_clock(true)
}

fn compare_ordered_clock(split_gas: bool) -> Result<()> {
    use parallel::layout::LocalLayout;
    let layout = LocalLayout(NonZeroUsize::MIN);
    let open = |bytes: &[u8]| {
        let run = MovingSteps3::from_checkpoint(bytes)?.0;
        if split_gas {
            run.distribute_partitioned_gas(&layout, None)
        } else {
            run.distribute_partitioned_mean(&layout, None)
        }
    };
    let mut serial = mixed(cloud(false, true)?, MeshMotion3::Planes(LLOYD), DT)?;
    let start = serial.checkpoint_bytes(b"ordered-mean")?;
    let mut owned = open(&start)?;
    let mut resumed = false;
    let mut closed = false;
    while !serial.is_finished() {
        let expected = serial.advance()?;
        let (step, p) = owned.advance_profiled(None)?;
        assert_eq!(step, expected);
        assert_eq!(
            p.mean_rows,
            if step.event.synchronized {
                [0, 0]
            } else {
                [64, 0]
            }
        );
        assert_eq!(p.moment_faces, p.support_faces);
        assert_eq!(p.incident_supports, !step.event.synchronized);
        assert_eq!(p.local_clips, 0);
        assert_eq!(p.clipping.owners, 0);
        assert_eq!(
            p.motion_rows,
            (!step.event.synchronized).then_some([64, 0, 0, 192])
        );
        if let Some([rows, ..]) = p.motion_rows {
            assert_eq!(rows, p.field_rows);
            assert_eq!(rows, p.derivative_rows);
        }
        assert_eq!(
            owned.retained_sweep_storage(),
            (!step.event.synchronized).then_some([64, 192])
        );
        let b = owned.checkpoint_bytes(b"ordered-mean")?;
        assert_eq!(b, serial.checkpoint_bytes(b"ordered-mean")?);
        if !resumed && serial.pending_cells() > 0 {
            owned = open(&b)?;
            resumed = true;
        }
        closed |= step.event.synchronized;
    }
    assert!(resumed && closed && owned.is_finished());
    Ok(())
}

#[test]
fn moving_window_replaces_opening_rows_with_the_new_epoch() -> Result<()> {
    // An independent prescribed Heun step provides a different epoch, gauge,
    // closure and rates. A stale input row can also change the following step.
    let old = cloud(false, false)?;
    let (mut reference, _) = PeriodicMhd3::from_checkpoint(&old.checkpoint_bytes(b"before")?)?;
    let previous = Arc::downgrade(&old.epoch);
    let stencils = Arc::downgrade(old.epoch.magnetic.shared_samples());
    let support = Arc::downgrade(&old.epoch.support);
    let opening = window::Start::take(old, false)?;
    assert!(previous.upgrade().is_none());
    assert!(stencils.upgrade().is_none());
    let keys = Arc::downgrade(&opening.origin.keys);
    assert!(
        opening
            .origin
            .keys
            .matches(reference.epoch.magnetic.samples(), false)
    );
    assert!(support.upgrade().is_none());
    assert!(
        opening.origin.path.sites().iter().copied().eq(reference
            .geometry()
            .cells()
            .iter()
            .map(|c| c.generator))
    );
    assert!(opening.input().stage(None).is_err());
    assert!(window::Input::from(&reference).origin().is_err());
    let dt = DT / 4.;
    reference.step(dt)?;
    let end = window::Close {
        epoch: Arc::clone(&reference.epoch),
        state: reference.state.clone(),
        closure: reference.closure.clone(),
        staged: reference.staged.clone(),
        time: reference.time,
        origin: reference.origin,
        gauge: reference.gauge_offset,
    };
    assert_ne!(end.gauge, [0.; 3]);
    let mut rebuilt = opening.finish(end);
    assert!(keys.upgrade().is_none());
    assert!(support.upgrade().is_none());
    assert_eq!(
        rebuilt.checkpoint_bytes(b"end")?,
        reference.checkpoint_bytes(b"end")?
    );
    rebuilt.step(dt)?;
    reference.step(dt)?;
    assert_eq!(
        rebuilt.checkpoint_bytes(b"next")?,
        reference.checkpoint_bytes(b"next")?
    );
    Ok(())
}

#[test]
fn opening_sites_keep_the_original_lift_across_multiple_wraps() -> Result<()> {
    let sim = cloud(false, false)?;
    let path = GeneratorPath3::new(sim.geometry());
    let mut velocity: BTreeMap<_, _> = path
        .sites()
        .iter()
        .map(|g| (g.id, [4.25, -5.5, 0.125]))
        .collect();
    let team = parallel::RankTeam::new(NonZeroUsize::new(2).unwrap())?;
    for dt in [0.125, 0.75, 1., 4.] {
        let expected = generator_endpoints3(sim.geometry(), &velocity, dt)?;
        let actual = team.install(|| path.endpoints(&velocity, dt))?;
        assert_eq!(actual, expected);
        if dt == 4. {
            assert_eq!(actual[0].winding, Image3([17, -22, 0]));
            assert_eq!(actual[0].position, [0.125, 0.125, 0.625]);
        }
    }
    assert_eq!(
        path.endpoints(&velocity, 0.),
        Err(MeshStepError3::InvalidTimestep)
    );
    let first = path.sites()[0].id;
    velocity.get_mut(&first).unwrap()[2] = f64::NAN;
    assert_eq!(
        path.endpoints(&velocity, 1.),
        Err(MeshStepError3::NonFiniteVelocity(first))
    );
    velocity.remove(&first);
    assert_eq!(
        path.endpoints(&velocity, 1.),
        Err(MeshStepError3::VelocityCatalogMismatch)
    );
    Ok(())
}

#[test]
fn retired_sweep_releases_geometry_and_operators() -> Result<()> {
    let old = cloud(false, true)?;
    let epoch = Arc::downgrade(&old.epoch);
    let support = Arc::downgrade(&old.epoch.support);
    let samples = Arc::downgrade(old.epoch.magnetic.shared_samples());
    let mut metric = MovingMetric::new(&old, true, false)?;
    let owners = vec![0; old.geometry().cells().len()];
    let counts = [owners.len(), old.geometry().faces().len()];
    drop(old);
    assert!(support.upgrade().is_some());
    metric.retire(&owners, 0)?;
    assert_eq!(metric.sweep_storage(), Some(counts));
    assert!(metric.live().is_err());
    assert!(epoch.upgrade().is_none());
    assert!(samples.upgrade().is_none());
    assert!(support.upgrade().is_none());
    Ok(())
}
