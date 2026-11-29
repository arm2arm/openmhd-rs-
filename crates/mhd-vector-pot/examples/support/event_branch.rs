//! One coupled S20 branch; the candidate selects its physical clock without oracle times.
use super::words;
use mhd_vector_pot::moving3::{PeriodicMhd3, Result};
use moving_mesh::three_d::{
    FaceKey3, Image3, Vec3,
    kinetic::{
        clock::{DyadicClock3, FaceSampling3},
        contact::{KineticCellPath3, OwnerConstraint3},
        frozen_periodic_cloud3,
    },
    operator_mesh::CellId,
};
use std::{collections::BTreeMap, io::Write};

pub struct BranchOutput {
    pub level: u8,
    pub steps: String,
    pub sampling: FaceSampling3,
    pub exposure_bins: bool,
}

pub fn run(
    out: &mut impl Write,
    sim: &PeriodicMhd3,
    velocity: &BTreeMap<CellId, Vec3>,
    duration: f64,
    config: BranchOutput,
) -> Result<()> {
    let BranchOutput {
        level,
        steps,
        sampling,
        exposure_bins,
    } = config;
    let g = sim.geometry();
    let sites = g.cells().iter().map(|c| c.generator).collect::<Vec<_>>();
    if sites.len() != 69
        || !sites
            .iter()
            .take(5)
            .enumerate()
            .all(|(i, s)| s.id.entity().namespace() == 1 && s.id.entity().counter() == i as u64 + 1)
    {
        return Err("invalid S20 core IDs".into());
    }
    let speeds = sites.iter().map(|s| velocity[&s.id]).collect::<Vec<_>>();
    let rows = |i: usize| {
        KineticCellPath3::new(
            g.domain(),
            [0.; 3],
            &sites,
            &speeds,
            sites[i].id,
            duration,
            100_000,
        )?
        .predicate_rows(1.)
    };
    let constraint = |i: usize| OwnerConstraint3::Neighbour(sites[i].id, Image3::ZERO);
    let sides = [0, 1, 2].map(constraint);
    let (d, e) = (rows(3)?, rows(4)?);
    let a = d.transient_triangle(constraint(4), sides, 48)?;
    let b = e.transient_triangle(constraint(3), sides, 48)?;
    for i in 0..2 {
        if a.contact_polynomial
            .sign_at_root(&b.contact_polynomial, i, 48)?
            != 0
            || b.contact_polynomial
                .sign_at_root(&a.contact_polynomial, i, 48)?
                != 0
        {
            return Err("opposite S20 roots disagree".into());
        }
    }
    let clock = DyadicClock3::new(sim.time(), duration, 1.)?;
    let zero = vec![[0.; 3]; sites.len()];
    let chosen = a.choose_clock_stage(clock, |tag| {
        let cloud = frozen_periodic_cloud3(g, velocity, tag.elapsed_arg)?;
        let positive = |lo: usize,
                        hi: usize|
         -> std::result::Result<_, moving_mesh::three_d::GeometryError3> {
            Ok(KineticCellPath3::new(
                g.domain(),
                [0.; 3],
                &cloud,
                &zero,
                sites[lo].id,
                duration,
                100_000,
            )?
            .at(0, 0)?
            .contact(constraint(hi))?
            .dimension()
                == Some(2))
        };
        let first = positive(3, 4)?;
        if first != positive(4, 3)? {
            return Err(moving_mesh::three_d::GeometryError3::InvalidTopology(
                "different opposite stage faces",
            ));
        }
        Ok(first.then_some(()))
    })?;
    let tick = chosen.chosen.ok_or("no positive S20 cloud tick")?.0.tick;
    let compulsory = a.compulsory_ticks(clock, level, tick, sampling)?;
    let mut branch = sim.event_branch(clock, level, &compulsory)?;
    let total = branch.knots().len() - 1;
    let count = if steps == "full" {
        total
    } else {
        steps.parse()?
    };
    if count == 0 || count > total {
        return Err("invalid requested branch interval count".into());
    }
    let de = FaceKey3::Interior {
        lo: sites[3].id,
        hi: sites[4].id,
        hi_image: Image3::ZERO,
    };
    writeln!(
        out,
        "BRANCH {} {level} {tick} {} {count} {total} {} {} {} {} {}",
        clock.fraction_bits(),
        sampling as u8,
        a.fraction_bits,
        a.roots[0].lower,
        a.roots[0].upper,
        a.roots[1].lower,
        a.roots[1].upper
    )?;
    for (t, reason) in chosen.rejected {
        writeln!(out, "REJECTED_CLOCK {} {reason:?}", t.tick)?;
    }
    let mut visits = 0usize;
    let mut selected = 0usize;
    let mut last = 0;
    for _ in 0..count {
        let old_epoch = branch.state().geometry().epoch();
        let step = branch
            .advance()?
            .ok_or("trial ended before requested interval")?;
        let span = step.interval;
        let (left, right) = (span.begin.tick, span.end.tick);
        last = right;
        let state = branch.state();
        write!(
            out,
            "INTERVAL {left} {right} {} {}",
            old_epoch.value(),
            state.geometry().epoch().value()
        )?;
        words(
            out,
            [
                span.begin.elapsed_arg,
                span.end.elapsed_arg,
                span.begin.time_arg,
                span.end.time_arg,
                span.step_arg,
                span.endpoint_weight,
            ],
        )?;
        for (tag, report, origin, gauge) in [
            (
                "P",
                &step.report.predictor,
                step.predictor.origin,
                step.predictor.gauge_offset,
            ),
            (
                "H",
                &step.report.corrector,
                state.origin(),
                state.gauge_offset(),
            ),
        ] {
            let [x, y, z] = origin.winding.0;
            write!(
                out,
                "STAGE {right} {tag} {} {} {x} {y} {z}",
                report.solve.iterations, report.auxiliary_intervals
            )?;
            words(
                out,
                [
                    report.solve.rhs_norm,
                    report.solve.true_residual,
                    report.max_gcl_residual,
                    report.min_density,
                    report.min_pressure,
                ]
                .into_iter()
                .chain(report.mean_field)
                .chain(origin.position)
                .chain(gauge),
            )?;
        }
        for (i, c) in state.geometry().cells().iter().enumerate() {
            let [x, y, z] = c.generator.winding.0;
            write!(out, "CELL {right} {} {x} {y} {z}", c.generator.id.entity())?;
            let p = step.predictor.cells[i];
            let h = state.cells()[i];
            words(
                out,
                c.generator
                    .position
                    .into_iter()
                    .chain(c.centroid_offset)
                    .chain([c.volume])
                    .chain(p.conserved)
                    .chain(p.potential)
                    .chain([p.phi])
                    .chain(step.predictor.field[i])
                    .chain(h.conserved)
                    .chain(h.potential)
                    .chain([h.phi])
                    .chain(state.field()[i])
                    .chain(step.report.predictor.target_field[i])
                    .chain(step.report.corrector.target_field[i])
                    .chain(step.report.predictor.magnetic_transfers[i])
                    .chain(step.report.corrector.magnetic_transfers[i]),
            )?;
        }
        for (&key, row) in step.ledger.faces() {
            let FaceKey3::Interior { lo, hi, hi_image } = key else {
                return Err("unexpected physical boundary".into());
            };
            let [x, y, z] = hi_image.0;
            write!(
                out,
                "FACE {left} {right} {} {} {x} {y} {z}",
                lo.entity(),
                hi.entity()
            )?;
            words(
                out,
                [
                    row.old.area,
                    row.predictor.area,
                    row.predictor_raw_swept_volume,
                    row.predictor_swept_volume_correction,
                    row.raw_swept_volume,
                    row.swept_volume_correction,
                ]
                .into_iter()
                .chain(row.old.rate)
                .chain(row.predictor.rate)
                .chain(row.predictor_gcl_exchange)
                .chain(row.gcl_exchange)
                .chain(step.report.predictor.exchanges[&key])
                .chain(step.report.corrector.exchanges[&key]),
            )?;
            if key == de {
                for (k, s) in [(left, row.old), (right, row.predictor)] {
                    if s.area > 0. {
                        visits += 1;
                        if k == tick {
                            selected += 1;
                        }
                    }
                }
            }
        }
        if exposure_bins {
            // Split at an actual interior tick where available. A one-tick
            // interval has one bin; its accepted weights are never duplicated.
            let middle = left + (right - left) / 2;
            for (begin, end) in [(left, middle), (middle, right)] {
                if begin < end {
                    let bin = step.ledger.exposure_ticks(de, begin, end)?;
                    write!(out, "DE_BIN {left} {right} {begin} {end}")?;
                    words(
                        out,
                        bin.step_roundoff
                            .into_iter()
                            .chain([bin.physical.area_time, bin.area_clock_bound])
                            .chain(bin.physical.signed)
                            .chain(bin.physical.absolute_net)
                            .chain(bin.gcl_exchange)
                            .chain(bin.flux_clock_bound),
                    )?;
                }
            }
        }
        out.flush()?;
    }
    if sampling != FaceSampling3::Uniform && last >= tick && selected == 0 {
        return Err("compulsory positive face absent from actual Heun stages".into());
    }
    writeln!(
        out,
        "COVERAGE {last} {visits} {selected} {}",
        u8::from(count == total)
    )?;
    out.flush()?;
    Ok(())
}
