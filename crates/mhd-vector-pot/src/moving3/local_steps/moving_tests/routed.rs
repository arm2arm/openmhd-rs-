//! Exercise collective errors without requiring a multi-process unit harness.
use super::*;
use parallel::{
    halo::{HaloPlan, HaloRows},
    layout::{Layout, LocalLayout},
};
use std::{cell::Cell, result::Result as StdResult};

struct Fault(Cell<&'static str>);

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
        let mut rows = LocalLayout(self.ranks()).packets(owners, compute)?;
        if self.0.get() == "bad peak" && rows.len() == 1 && rows[0].len() == 8 {
            rows[0] = f64::NAN.to_le_bytes().to_vec();
        }
        // A non-keyed rate is two indices, eight f64s and two counts.
        if rows.first().is_some_and(|p| p.len() == 96) {
            match self.0.get() {
                "cell identity" => rows.swap(0, 1),
                "cell finite" => rows[0][16..24].copy_from_slice(&f64::NAN.to_le_bytes()),
                "cell count" => rows[0][80..88].copy_from_slice(&u64::MAX.to_le_bytes()),
                _ => (),
            }
        }
        if owners.len() == 1 && rows[0].starts_with(b"OPENMHD-RESTART") {
            let code = rows[0][16];
            if matches!(
                (self.0.get(), code),
                ("field checksum", 1)
                    | ("fold checksum", 2)
                    | ("parent checksum", 3)
                    | ("summary checksum", 4)
            ) {
                rows[0][32] ^= 1;
            }
        }
        Ok(rows)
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
        match (stage, self.0.get()) {
            ("screen-row", "bad action") | ("screen-products", "bad product") => {
                rows.pop_first();
            }
            ("screen-column", "bad transpose") | ("screen-sum", "bad sum") => {
                rows.first_entry().unwrap().get_mut()[0] = f64::NAN;
            }
            ("moving-potential", "potential clock") => rows.get_mut(&0).unwrap()[1] += 1.,
            ("moving-potential", "potential id") => rows.get_mut(&0).unwrap()[0] += 1.,
            ("moving-potential", "potential nan") => rows.get_mut(&0).unwrap()[2] = f64::NAN,
            ("moving-potential", "scalar nan") => rows.get_mut(&0).unwrap()[5] = f64::NAN,
            ("moving-potential", "potential missing") => {
                rows.pop_first();
            }
            ("moving-field", "late field") => rows.get_mut(&0).unwrap()[1] += 1.,
            ("moving-field", "bad mean") => rows.get_mut(&0).unwrap()[2] += 1.,
            ("moving-field", "missing field") => {
                rows.pop_first();
            }
            ("moving-gas", "gas clock") => rows.get_mut(&0).unwrap()[1] += 1.,
            ("moving-gas", "gas energy") => rows.get_mut(&0).unwrap()[6] = f64::NAN,
            ("moving-fold", "bad pressure") => rows.get_mut(&0).unwrap()[11] = -1.,
            ("moving-fold", "bad order") => rows.get_mut(&0).unwrap()[0] = 2.,
            ("moving-fold", "missing reduction") | ("moving-gas", "missing gas") => {
                rows.remove(&0);
            }
            ("output-cells", "writer mass") => rows.get_mut(&0).unwrap()[3] = 0.,
            ("output-faces", "writer tensor") => rows.get_mut(&0).unwrap()[N - 1] = f64::NAN,
            ("output-cells", "writer cell")
            | ("output-faces", "writer face")
            | ("moving-face", "missing")
            | ("moving-history", "lost") => {
                rows.remove(&0);
            }
            ("moving-face", "clock") | ("moving-history", "late") => {
                rows.get_mut(&0).unwrap()[1] += 1.
            }
            ("moving-history", "flux") => rows.get_mut(&0).unwrap()[5] += 0.5,
            ("moving-history", "metric") => rows.get_mut(&0).unwrap()[14] = f64::NAN,
            _ => (),
        }
        Ok(rows)
    }
}

#[test]
fn routed_history_migrates_both_metrics_and_flux_and_restarts() -> Result<()> {
    let layout = LocalLayout(NonZeroUsize::new(2).unwrap());
    for motion in [MeshMotion3::Prescribed, MeshMotion3::Planes(LLOYD)] {
        let mut serial = mixed(cloud(false, true)?, motion, DT)?;
        let start = serial.checkpoint_bytes(b"faces")?;
        let mut run = MovingSteps3::from_checkpoint(&start)?
            .0
            .distribute_routed(&layout, None)?;
        while !serial.is_finished() {
            let event = serial.advance()?;
            assert_eq!(run.advance()?, event);
            let bytes = serial.checkpoint_bytes(b"faces")?;
            assert_eq!(run.checkpoint_bytes(b"faces")?, bytes);
            if !event.event.synchronized {
                assert_eq!(run.local_face_samples(), 192);
                run.rebalance()?;
                assert_eq!(run.checkpoint_bytes(b"faces")?, bytes);
                run = MovingSteps3::from_checkpoint(&bytes)?
                    .0
                    .distribute_routed(&layout, None)?;
            } else {
                assert_eq!(run.local_face_samples(), 0);
            }
        }
    }
    Ok(())
}

#[test]
fn fitted_advance_recovers_after_corruption_and_restarts_pending_gas() -> Result<()> {
    check_fitted_recovery(false, false)
}

#[test]
fn linear_fits_recover_after_corruption_and_restart_pending_gas() -> Result<()> {
    check_fitted_recovery(true, false)
}

#[test]
fn potential_halo_rolls_back_bad_predictions_and_restarts_pending_gas() -> Result<()> {
    check_fitted_recovery(true, true)
}

fn check_fitted_recovery(linear: bool, potential: bool) -> Result<()> {
    let layout = Fault(Cell::new(""));
    let mut serial = mixed(cloud(false, true)?, MeshMotion3::Prescribed, DT)?;
    let parent = serial.checkpoint_bytes(&[])?;
    let restore = |bytes: &[u8]| {
        let start = MovingSteps3::from_checkpoint(bytes)?.0;
        if potential {
            start.distribute_potential_halo(&layout, None)
        } else if linear {
            start.distribute_linear_fits(&layout, None)
        } else {
            start.distribute_fits(&layout, None)
        }
    };
    let mut run = restore(&parent)?;
    let mut faults = vec!["missing field", "bad transpose", "bad sum"];
    if potential {
        faults.extend([
            "potential clock",
            "potential id",
            "potential nan",
            "scalar nan",
            "potential missing",
        ]);
    }
    for fault in faults {
        layout.0.set(fault);
        assert!(run.advance().is_err(), "{fault}");
        assert_eq!(run.checkpoint_bytes(&[])?, parent);
    }
    layout.0.set("");
    let mut resumed = false;
    while !serial.is_finished() {
        let (report, profile) = run.advance_profiled(None)?;
        assert_eq!(report, serial.advance()?);
        assert_eq!(profile.local_fits, !report.event.synchronized);
        assert_eq!(profile.quadratic_fits, 64);
        assert_eq!(profile.local_linear, linear && !report.event.synchronized);
        assert_eq!(profile.linear_fits, 64);
        let bytes = run.checkpoint_bytes(&[])?;
        assert_eq!(bytes, serial.checkpoint_bytes(&[])?);
        if run.local_pending_cells() > 0 && !resumed {
            run = restore(&bytes)?;
            resumed = true;
        }
    }
    assert!(resumed);
    Ok(())
}

#[test]
fn owner_kdk_rejects_lost_history_and_late_force_without_publication() -> Result<()> {
    let layout = Fault(Cell::new("lost"));
    let mut run = mixed(cloud(false, false)?, MeshMotion3::Prescribed, DT)?;
    let before = run.checkpoint_bytes(b"kdk")?;
    let force = |s: &PeriodicMhd3| -> Result<Vec<Vec3>> {
        Ok(s.geometry()
            .cells()
            .iter()
            .map(|c| [c.volume, -s.time(), 0.25])
            .collect())
    };
    let mut visits = Vec::new();
    assert!(
        run.advance_kdk_with_owners(DT, &layout, true, |s| {
            visits.push(s.time());
            force(s)
        })
        .is_err()
    );
    assert_eq!(visits, [0.]);
    assert_eq!(before, run.checkpoint_bytes(b"kdk")?);
    layout.0.set("");
    let failed = run.advance_kdk_with_owners(DT, &layout, true, |s| {
        if s.time() > 0. {
            return Err("unavailable closing force".into());
        }
        force(s)
    });
    assert!(failed.unwrap_err().to_string().contains("closing force"));
    assert_eq!(before, run.checkpoint_bytes(b"kdk")?);
    let (mut serial, _) = MovingSteps3::from_checkpoint(&before)?;
    let expected = serial.advance_kdk(DT, force)?;
    for migrate in [false, true] {
        let (mut candidate, _) = MovingSteps3::from_checkpoint(&before)?;
        let report = candidate.advance_kdk_with_owners(DT, &layout, migrate, force)?;
        assert_eq!(expected.opening, report.opening);
        assert_eq!(expected.closing, report.closing);
        assert_eq!(expected.events.len(), report.events.len());
        assert_eq!(
            report
                .events
                .iter()
                .filter(|e| e.migration.is_some())
                .count(),
            usize::from(migrate)
        );
        for (row, tick) in report.events.iter().zip(&expected.events) {
            assert_eq!(row.tick, *tick);
            assert_eq!(row.local_commits, tick.event.committed_cells);
            if row.migration.is_some() {
                assert!(row.local_pending > 0);
            }
        }
        assert_eq!(
            serial.checkpoint_bytes(b"kdk")?,
            candidate.checkpoint_bytes(b"kdk")?
        );
    }
    Ok(())
}

#[test]
fn bad_routed_advance_and_history_preserve_the_right_checkpoint() -> Result<()> {
    let layout = Fault(Cell::new(""));
    let make = mixed(cloud(false, false)?, MeshMotion3::Prescribed, DT)?;
    let parent = make.checkpoint_bytes(&[])?;
    let mut run = make.distribute_routed(&layout, None)?;
    for fault in [
        "missing",
        "clock",
        "cell identity",
        "cell finite",
        "cell count",
    ] {
        layout.0.set(fault);
        assert!(run.advance().is_err(), "{fault}");
        assert_eq!(run.checkpoint_bytes(&[])?, parent);
    }
    layout.0.set("");
    run.advance()?;
    run.advance()?;
    let pending = run.checkpoint_bytes(&[])?;
    assert!(run.local_pending_cells() > 0);
    for fault in ["lost", "late", "flux", "metric"] {
        layout.0.set(fault);
        assert!(run.rebalance().is_err(), "{fault}");
        assert_eq!(run.checkpoint_bytes(&[])?, pending);
    }
    layout.0.set("");
    let mut serial = MovingSteps3::from_checkpoint(&pending)?.0;
    while !run.is_finished() {
        assert_eq!(run.advance()?, serial.advance()?);
    }
    assert_eq!(run.checkpoint_bytes(&[])?, serial.checkpoint_bytes(&[])?);
    Ok(())
}

#[test]
fn single_writer_rejects_bad_rows_and_matches_the_native_image() -> Result<()> {
    let layout = Fault(Cell::new(""));
    for routed in [false, true] {
        let mut serial = mixed(cloud(false, true)?, MeshMotion3::Planes(LLOYD), DT)?;
        let start = serial.checkpoint_bytes(b"output")?;
        let source = MovingSteps3::from_checkpoint(&start)?.0;
        let mut run = if routed {
            source.distribute_routed(&layout, None)?
        } else {
            source.distribute(&layout)?
        };
        assert_eq!(run.checkpoint_on_rank(b"output", 0)?.unwrap(), start);
        assert!(run.checkpoint_on_rank(b"output", 1).is_err());
        while !serial.is_finished() {
            let event = serial.advance()?;
            assert_eq!(event, run.advance()?);
            if !event.event.synchronized {
                let errors = if routed {
                    &["writer cell", "writer mass", "writer face", "writer tensor"][..]
                } else {
                    &["writer cell", "writer mass"][..]
                };
                for &bad in errors {
                    layout.0.set(bad);
                    assert!(run.checkpoint_on_rank(b"output", 0).is_err(), "{bad}");
                }
                layout.0.set("");
                run.rebalance()?;
            }
            let bytes = serial.checkpoint_bytes(b"changed metadata")?;
            assert_eq!(
                run.checkpoint_on_rank(b"changed metadata", 0)?.unwrap(),
                bytes
            );
            assert_eq!(run.checkpoint_bytes(b"changed metadata")?, bytes);
        }
    }
    Ok(())
}

#[test]
fn stencil_predictor_validates_received_rows_and_rolls_back() -> Result<()> {
    let layout = Fault(Cell::new(""));
    let source = mixed(cloud(false, false)?, MeshMotion3::Prescribed, DT)?;
    let parent = source.checkpoint_bytes(&[])?;
    let mut run = source.distribute_stencils(&layout, None)?;
    for fault in [
        "missing gas",
        "gas clock",
        "gas energy",
        "missing reduction",
        "bad pressure",
        "bad order",
        "field checksum",
        "fold checksum",
    ] {
        layout.0.set(fault);
        assert!(run.advance().is_err(), "{fault}");
        assert_eq!(run.checkpoint_bytes(&[])?, parent);
    }
    layout.0.set("parent checksum");
    run.advance()?;
    run.advance()?;
    run.advance()?;
    assert!(run.advance().is_err());
    assert_eq!(run.checkpoint_bytes(&[])?, parent);
    layout.0.set("");
    let mut serial = MovingSteps3::from_checkpoint(&parent)?.0;
    while !serial.is_finished() {
        assert_eq!(run.advance()?, serial.advance()?);
        assert_eq!(
            run.checkpoint_on_rank(&[], 0)?.unwrap(),
            serial.checkpoint_bytes(&[])?
        );
    }
    Ok(())
}

#[test]
fn compact_gas_stencil_matches_lloyd_with_pending_restart() -> Result<()> {
    let layout = LocalLayout(NonZeroUsize::new(2).unwrap());
    let mut serial = mixed(cloud(false, true)?, MeshMotion3::Planes(LLOYD), DT)?;
    let mut run = MovingSteps3::from_checkpoint(&serial.checkpoint_bytes(&[])?)?
        .0
        .distribute_stencils(&layout, None)?;
    while !serial.is_finished() {
        let event = serial.advance()?;
        assert_eq!(run.advance()?, event);
        if !event.event.synchronized {
            run.rebalance()?;
        }
        let data = run.checkpoint_bytes(&[])?;
        assert_eq!(data, serial.checkpoint_bytes(&[])?);
        if run.local_pending_cells() > 0 {
            run = MovingSteps3::from_checkpoint(&data)?
                .0
                .distribute_stencils(&layout, None)?;
        }
    }
    Ok(())
}

#[test]
fn clipped_drifts_preserve_the_cartesian_product_and_pending_clock() -> Result<()> {
    let layout = LocalLayout(NonZeroUsize::new(2).unwrap());
    let mut serial = mixed(cloud(false, true)?, MeshMotion3::Planes(LLOYD), DT)?;
    let policy = Some(BalancePolicy3 {
        imbalance_percent: 15,
        change_cost: 0,
    });
    let enter = |data: &[u8]| {
        MovingSteps3::from_checkpoint(data)?
            .0
            .distribute_clipped(&layout, policy)
    };
    let mut run = enter(&serial.checkpoint_bytes(&[])?)?;
    let mut resumed = false;
    while !serial.is_finished() {
        let (report, profile) = run.advance_profiled(None)?;
        assert_eq!(report, serial.advance()?);
        assert!(profile.tessellation <= profile.geometry);
        assert!(profile.flux + profile.induction <= profile.rates);
        assert_eq!(run.synchronized().time(), serial.synchronized().time());
        assert_eq!(run.synchronized().field(), serial.synchronized().field());
        if report.event.synchronized {
            assert_eq!(run.synchronized().time(), report.event.time);
        } else {
            assert!(run.synchronized().time() < report.event.time);
        }
        assert_eq!(profile.clipping, ClipCensus3::default());
        assert_eq!(profile.local_clips, 0);
        let bytes = serial.checkpoint_bytes(&[])?;
        assert_eq!(run.checkpoint_bytes(&[])?, bytes);
        if !resumed && serial.pending_cells() > 0 {
            run = enter(&bytes)?;
            resumed = true;
        }
    }
    assert!(resumed && run.is_finished());
    Ok(())
}

#[test]
fn assembled_projection_rolls_back_bad_peak_and_retries_with_the_same_owners() -> Result<()> {
    let layout = Fault(Cell::new(""));
    let mut serial = mixed(cloud(false, true)?, MeshMotion3::Planes(LLOYD), DT)?;
    let parent = serial.checkpoint_bytes(&[])?;
    let mut run = MovingSteps3::from_checkpoint(&parent)?
        .0
        .distribute_assembly(&layout, None)?;
    for fault in ["bad peak", "bad transpose", "bad action", "late field"] {
        layout.0.set(fault);
        assert!(run.advance().is_err(), "{fault}");
        assert_eq!(run.checkpoint_bytes(&[])?, parent);
    }
    layout.0.set("");
    while !serial.is_finished() {
        let (report, profile) = run.advance_profiled(None)?;
        assert_eq!(report, serial.advance()?);
        assert_eq!(profile.local_matrix, !report.event.synchronized);
        assert_eq!(profile.matrix_rows, profile.matrix_columns);
        assert!(profile.matrix_rows > 0);
        assert_eq!(run.checkpoint_bytes(&[])?, serial.checkpoint_bytes(&[])?);
    }
    Ok(())
}

#[test]
fn predicted_owner_work_matches_local_closes_and_rows_across_restart() -> Result<()> {
    let layout = Fault(Cell::new(""));
    let policy = BalancePolicy3 {
        imbalance_percent: 15,
        change_cost: 0,
    };
    let mut serial = mixed(cloud(false, true)?, MeshMotion3::Planes(LLOYD), DT)?;
    let parent = serial.checkpoint_bytes(&[])?;
    let mut run = MovingSteps3::from_checkpoint(&parent)?
        .0
        .distribute_assembly_work(&layout, policy)?;
    let mut forecast = None;
    let mut counted = 0;
    let mut resumed = false;
    while !serial.is_finished() {
        let (report, profile) = run.advance_profiled(None)?;
        assert_eq!(report, serial.advance()?);
        counted += run.local_commits();
        if !report.event.synchronized {
            counted += profile.field_rows + profile.derivative_rows;
            let plan = run.balance_report().unwrap();
            assert_eq!(plan.total, plan.local);
            assert_eq!(*forecast.get_or_insert(plan.total), plan.total);
        }
        let bytes = serial.checkpoint_bytes(&[])?;
        assert_eq!(run.checkpoint_bytes(&[])?, bytes);
        if run.local_pending_cells() > 0 && !resumed {
            run.rebalance()?;
            assert_eq!(run.checkpoint_bytes(&[])?, bytes);
            run = MovingSteps3::from_checkpoint(&bytes)?
                .0
                .distribute_assembly_work(&layout, policy)?;
            assert_eq!(run.balance_report().unwrap().previous_peak, None);
            assert_eq!(run.balance_report().unwrap().total, forecast.unwrap());
            resumed = true;
        }
    }
    assert!(resumed);
    assert_eq!(forecast, Some(counted as u64));
    Ok(())
}

#[test]
fn partitioned_projection_rejects_bad_actions_and_recovers() -> Result<()> {
    let layout = Fault(Cell::new(""));
    let mut serial = mixed(cloud(false, false)?, MeshMotion3::Prescribed, DT)?;
    let parent = serial.checkpoint_bytes(&[])?;
    let mut run = MovingSteps3::from_checkpoint(&parent)?
        .0
        .distribute_projection(&layout, None)?;
    for fault in [
        "summary checksum",
        "bad action",
        "bad product",
        "bad transpose",
        "bad sum",
    ] {
        layout.0.set(fault);
        assert!(run.advance().is_err(), "{fault}");
        assert_eq!(run.checkpoint_bytes(&[])?, parent);
    }
    layout.0.set("");
    while !serial.is_finished() {
        assert_eq!(run.advance()?, serial.advance()?);
        assert_eq!(run.checkpoint_bytes(&[])?, serial.checkpoint_bytes(&[])?);
    }
    Ok(())
}

#[test]
fn owner_projection_restarts_with_pending_ledger() -> Result<()> {
    let layout = LocalLayout(NonZeroUsize::new(2).unwrap());
    let mut serial = mixed(cloud(false, true)?, MeshMotion3::Planes(LLOYD), DT)?;
    let mut run = MovingSteps3::from_checkpoint(&serial.checkpoint_bytes(&[])?)?
        .0
        .distribute_projection(&layout, None)?;
    let mut resumed = false;
    while !serial.is_finished() {
        assert_eq!(run.advance()?, serial.advance()?);
        let bytes = run.checkpoint_on_rank(&[], 0)?.unwrap();
        assert_eq!(bytes, serial.checkpoint_bytes(&[])?);
        if run.local_pending_cells() > 0 {
            run = MovingSteps3::from_checkpoint(&bytes)?
                .0
                .distribute_projection(&layout, None)?;
            resumed = true;
        }
    }
    assert!(resumed);
    Ok(())
}

#[test]
fn synchronized_owner_rows_have_an_independent_dense_action() -> Result<()> {
    let sim = cloud(true, false)?;
    let support = &sim.epoch.support;
    let sites = sim.geometry().cells();
    let a: Vec<Vec3> = sites
        .iter()
        .map(|c| c.generator.position.map(|x| (4.1 * x).sin()))
        .collect();
    let expected = sim.epoch.magnetic.rate(support, &sim.velocity, &a)?;
    let words = |v: Vec3| v.map(f64::to_bits);
    assert!(expected.iter().flatten().any(|v| v.abs() > 1e-8));
    for ids in [&[0, 3, 5, 28, 63][..], &[], &[1]] {
        let stage = MagneticStage::synchronized(support, &sim.velocity, ids)?;
        let op = stage.synchronized_rows().unwrap();
        assert_eq!(stage.restricted_rows(), Some(ids.len()));
        assert!(stage.samples().targets().is_none());
        let mut count = 0;
        for (j, f) in sim.geometry().faces().iter().enumerate() {
            let face = sim.geometry().face_ref(j)?;
            let local = stage.rates.face(face);
            if ids.contains(&(f.left as usize)) || ids.contains(&(f.right.unwrap() as usize)) {
                let reference = sim.epoch.magnetic.rates.face(face)?;
                let here = local?;
                assert_eq!(
                    words(here.area_vector_rate),
                    words(reference.area_vector_rate)
                );
                assert_eq!(
                    words(here.centroid_velocity),
                    words(reference.centroid_velocity)
                );
                assert_eq!(
                    here.covariance_rate.map(words),
                    reference.covariance_rate.map(words)
                );
                count += 1;
            } else {
                assert!(matches!(local, Err(GeometryError3::InvalidLocalIndex)));
            }
        }
        assert_eq!(stage.rates.stored_polygon_rates(), count);
        assert!(count < sim.geometry().faces().len());
        for &i in ids {
            assert_eq!(
                words(op.apply_owned_row(support, &stage.rates, &a, None, i)?),
                words(expected[i])
            );
        }
        assert!(
            op.apply_owned_row(support, &stage.rates, &a, None, 4)
                .is_err()
        );
        assert!(
            op.apply_owned_row(support, &stage.rates, &a[1..], None, 0)
                .is_err()
        );
        let reverse: Vec<_> = a.iter().rev().copied().collect();
        let slots: Vec<_> = (0..a.len()).rev().collect();
        // Exercise the same physical coefficients on irregular cuts, including
        // a rank with no cells and a non-identity input map.
        let incident = sim
            .geometry()
            .faces()
            .iter()
            .enumerate()
            .filter_map(|(j, f)| {
                (ids.contains(&(f.left as usize)) || ids.contains(&(f.right? as usize)))
                    .then_some(j)
            })
            .collect::<Vec<_>>();
        let full = stage.samples();
        let mut partial = SharedFaceCurl3::for_cells(
            full.mesh().clone(),
            sim.geometry(),
            full,
            ids,
            &[],
            Some(&incident),
            true,
        )?;
        // Derive the donor and slope sets from the dense reference.
        // An idle rank retains no rows, even for a global slope query.
        let mesh = full.mesh();
        let expand = |cells: &[usize]| -> Vec<usize> {
            (0..mesh.cells().len())
                .filter(|&i| {
                    cells.contains(&i)
                        || mesh.incidences(i).iter().any(|&(j, forward)| {
                            let face = &mesh.faces()[j];
                            cells.contains(&if forward {
                                face.right.unwrap()
                            } else {
                                face.left
                            })
                        })
                })
                .collect()
        };
        let donors = expand(ids);
        let slopes = expand(&donors);
        assert!(partial.retain_transport_incidences(&[usize::MAX]).is_err());
        assert!(partial.retain_transport_incidences(&[0, 0]).is_err());
        partial.retain_transport_incidences(&[])?;
        for i in 0..mesh.cells().len() {
            assert_eq!(partial.needs_slope(i), slopes.contains(&i));
            if donors.contains(&i) {
                assert_eq!(partial.mesh().incidences(i), mesh.incidences(i));
            }
        }
        let [rows, links, capacity, _, restored] = partial.mesh().incidence_storage();
        assert_eq!((rows, links, restored), (donors.len(), capacity, 0));
        assert_eq!(partial.moment_count(), count);
        assert!(partial.closing_keys(ids)?.matches(full, false));
        assert!(partial.closing_keys(&[4]).is_err());
        assert!(partial.stencil_keys().is_err());
        let local = crate::operators3::MovingSharedFaceCurl3::assemble_local(
            support,
            &stage.rates,
            ids,
            partial,
        )?;
        for &i in ids {
            assert_eq!(
                words(local.apply_owned_row(support, &stage.rates, &reverse, Some(&slots), i)?),
                words(expected[i])
            );
            assert!(
                local
                    .apply_owned_row(support, &stage.rates, &reverse, None, i)
                    .is_err()
            );
        }
        assert!(
            local
                .apply_owned_row(support, &stage.rates, &reverse, Some(&slots), 4)
                .is_err()
        );
        for &i in ids {
            assert_eq!(
                words(op.apply_owned_row(support, &stage.rates, &reverse, Some(&slots), i)?),
                words(expected[i])
            );
            assert!(
                op.apply_owned_row(support, &stage.rates, &reverse, Some(&slots[1..]), i)
                    .is_err()
            );
            assert!(
                op.apply_owned_row(support, &stage.rates, &[], Some(&slots), i)
                    .is_err()
            );
        }
        assert_eq!(
            stage
                .rate(support, &sim.velocity, &reverse)?
                .into_iter()
                .map(words)
                .collect::<Vec<_>>(),
            sim.epoch
                .magnetic
                .rate(support, &sim.velocity, &reverse)?
                .into_iter()
                .map(words)
                .collect::<Vec<_>>()
        );
    }
    Ok(())
}

#[test]
fn synchronized_rates_reject_stale_motion_and_invalid_cuts() -> Result<()> {
    let sim = cloud(true, false)?;
    let support = &sim.epoch.support;
    for ids in [&[0, 0][..], &[3, 1], &[sim.geometry().cells().len()]] {
        assert!(matches!(
            PrescribedPolygonRates3::build_for_cells(support, &sim.velocity, ids),
            Err(GeometryError3::InvalidLocalIndex)
        ));
    }
    let idle = MagneticStage::synchronized(support, &sim.velocity, &[])?;
    let a = vec![[0.; 3]; sim.geometry().cells().len()];
    let other = cloud(true, false)?;
    assert!(idle.rate(&other.epoch.support, &sim.velocity, &a).is_err());
    let frozen = sim.velocity.keys().map(|&id| (id, [0.; 3])).collect();
    let err = idle.rate(support, &frozen, &a).unwrap_err();
    assert_eq!(err.to_string(), "synchronized polygon trajectory mismatch");
    Ok(())
}

#[test]
fn synchronized_owner_routing_keeps_complete_parent_and_restart() -> Result<()> {
    let layout = Fault(Cell::new(""));
    let mut serial = mixed(cloud(false, true)?, MeshMotion3::Prescribed, DT)?;
    let mut run = MovingSteps3::from_checkpoint(&serial.checkpoint_bytes(&[])?)?
        .0
        .distribute_synchronized_rows(&layout, None)?;
    let mut synchronized = 0;
    while !serial.is_finished() {
        let (report, profile) = run.advance_profiled(None)?;
        assert_eq!(report, serial.advance()?);
        assert_eq!(profile.synchronized_rows, report.event.synchronized);
        if report.event.synchronized {
            synchronized += 1;
            assert_eq!(profile.field_rows, 64);
            assert_eq!(profile.derivative_rows, 64);
            assert!(!profile.local_fits && !profile.local_linear && !profile.local_matrix);
        }
        assert_eq!(run.checkpoint_bytes(&[])?, serial.checkpoint_bytes(&[])?);
    }
    assert!(synchronized > 0);
    Ok(())
}

#[test]
fn derivative_cut_rejects_wrong_owner_order_and_matches_both_sides() -> Result<()> {
    let sim = cloud(false, false)?;
    let support = &sim.epoch.support;
    let sites = sim.geometry().cells();
    let input: Vec<Vec3> = sites
        .iter()
        .map(|c| c.generator.position.map(|x| (x * 3.1).cos()))
        .collect();
    let stage = |ids: Option<&[usize]>| {
        MagneticStage::build(
            support,
            &sim.velocity,
            MagneticReconstruction3::PeriodicMetric,
            None,
            ids,
        )
    };
    let (full, past) = stage(None)?;
    for invalid in [&[0, 0][..], &[5, 1], &[64]] {
        assert!(stage(Some(invalid)).is_err());
    }
    for ids in [&[0, 3, 7, 10, 31, 52][..], &[], &[63]] {
        let (limited, older) = stage(Some(ids))?;
        assert_eq!(past.is_some(), older.is_some());
        for (reference, part) in
            std::iter::once((&full, &limited)).chain(past.iter().zip(older.as_ref()))
        {
            let expected = reference.rate(support, &sim.velocity, &input)?;
            assert_eq!(part.restricted_rows(), Some(ids.len()));
            assert!(part.rate(support, &sim.velocity, &input).is_err());
            assert!(
                part.local_rate(support, &sim.velocity, &input, None, &[2])
                    .is_err()
            );
            let reversed: Vec<_> = input.iter().rev().copied().collect();
            let slots: Vec<_> = (0..input.len()).rev().collect();
            assert_eq!(
                part.local_rate(support, &sim.velocity, &reversed, Some(&slots), ids)?,
                ids.iter().map(|&i| expected[i]).collect::<Vec<_>>()
            );
            assert!(
                part.local_rate(support, &sim.velocity, &reversed, Some(&slots[1..]), ids)
                    .is_err()
            );
            assert_eq!(
                part.local_rate(support, &sim.velocity, &input, None, ids)?,
                ids.iter().map(|&i| expected[i]).collect::<Vec<_>>()
            );
        }
    }
    Ok(())
}

#[test]
fn owned_metric_uses_rank_team_and_preserves_every_checkpoint() -> Result<()> {
    let layout = LocalLayout(NonZeroUsize::MIN);
    let team = parallel::RankTeam::new(NonZeroUsize::new(2).unwrap())?;
    let mut serial = mixed(cloud(false, true)?, MeshMotion3::Planes(LLOYD), DT)?;
    let mut owned = MovingSteps3::from_checkpoint(&serial.checkpoint_bytes(&[])?)?
        .0
        .distribute_metric(&layout, None)?;
    let mut pending = false;
    while !serial.is_finished() {
        let (event, profile) = owned.advance_profiled(Some(&team))?;
        assert_eq!(event, serial.advance()?);
        assert_eq!(
            (
                profile.workers,
                profile.cells,
                profile.field_rows,
                profile.derivative_rows
            ),
            (2, 64, 64, 64)
        );
        let image = owned.checkpoint_bytes(&[])?;
        assert_eq!(image, serial.checkpoint_bytes(&[])?);
        if owned.local_pending_cells() > 0 && !pending {
            owned.rebalance()?;
            assert_eq!(owned.checkpoint_bytes(&[])?, image);
            owned = MovingSteps3::from_checkpoint(&image)?
                .0
                .distribute_metric(&layout, None)?;
            pending = true;
        }
    }
    assert!(pending && owned.is_finished());
    Ok(())
}

#[test]
fn magnetic_prediction_rejects_incomplete_or_wrong_clock_and_mean() -> Result<()> {
    let layout = Fault(Cell::new(""));
    let mut serial = mixed(cloud(false, false)?, MeshMotion3::Prescribed, DT)?;
    let parent = serial.checkpoint_bytes(&[])?;
    let mut owned = MovingSteps3::from_checkpoint(&parent)?
        .0
        .distribute_metric(&layout, None)?;
    for fault in ["missing field", "late field", "bad mean", "bad transpose"] {
        layout.0.set(fault);
        assert!(owned.advance().is_err(), "{fault}");
        assert_eq!(owned.checkpoint_bytes(&[])?, parent);
    }
    layout.0.set("");
    assert_eq!(owned.advance()?, serial.advance()?);
    Ok(())
}
