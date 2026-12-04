use mhd_vector_pot::moving3::{
    PeriodicMhd3, PredictorState3, Result, StepReport3, ledger::HeunFaceLedger3,
};
use moving_mesh::three_d::FaceKey3;
use std::io::{self, Write};

pub fn words(out: &mut impl Write, values: impl IntoIterator<Item = f64>) -> io::Result<()> {
    for x in values {
        write!(out, " {:016x}", x.to_bits())?;
    }
    writeln!(out)
}

/// Record both accepted stages and all owner/image exchanges on one interval.
pub fn write_stages(
    out: &mut impl Write,
    [left, right]: [u32; 2],
    state: &PeriodicMhd3,
    report: &StepReport3,
    predictor: &PredictorState3,
    ledger: &HeunFaceLedger3,
) -> Result<()> {
    for (tag, stage, origin, gauge) in [
        (
            "P",
            &report.predictor,
            predictor.origin,
            predictor.gauge_offset,
        ),
        ("H", &report.corrector, state.origin(), state.gauge_offset()),
    ] {
        let [x, y, z] = origin.winding.0;
        write!(
            out,
            "STAGE {right} {tag} {} {} {x} {y} {z}",
            stage.solve.iterations, stage.auxiliary_intervals
        )?;
        words(
            out,
            [
                stage.solve.rhs_norm,
                stage.solve.true_residual,
                stage.max_gcl_residual,
                stage.min_density,
                stage.min_pressure,
            ]
            .into_iter()
            .chain(stage.mean_field)
            .chain(origin.position)
            .chain(gauge),
        )?;
    }
    for (i, c) in state.geometry().cells().iter().enumerate() {
        let [x, y, z] = c.generator.winding.0;
        write!(out, "CELL {right} {} {x} {y} {z}", c.generator.id.entity())?;
        let p = predictor.cells[i];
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
                .chain(predictor.field[i])
                .chain(h.conserved)
                .chain(h.potential)
                .chain([h.phi])
                .chain(state.field()[i])
                .chain(report.predictor.target_field[i])
                .chain(report.corrector.target_field[i])
                .chain(report.predictor.magnetic_transfers[i])
                .chain(report.corrector.magnetic_transfers[i]),
        )?;
    }
    for (&key, row) in ledger.faces() {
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
            .chain(report.predictor.exchanges[&key])
            .chain(report.corrector.exchanges[&key]),
        )?;
    }
    Ok(())
}
