//! Sidecar for the fixed, magnetized blob. No interpolation from snapshots.
use super::{DT, DX, SIDE, STEPS, Spin, centroid};
use cosmology::Vec3;
use mhd_vector_pot::moving3::{PeriodicMhd3, Result, StepReport3, ledger::HeunFaceLedger3};
use moving_mesh::three_d::FaceKey3;
use std::fs::File;
use std::io::{BufWriter, Write};

pub(super) struct Record(BufWriter<File>);

fn header(gravity: bool, spin: Option<Spin>) -> String {
    let case = if gravity { "gravity" } else { "control" };
    let prefix = match spin {
        None => "BLOB_SURFACE_V1 ",
        Some(Spin::Plus) => "BLOB_SPIN_V1 plus-",
        Some(Spin::Minus) => "BLOB_SPIN_V1 minus-",
    };
    format!("{prefix}{case} {SIDE} {STEPS} {DT:.17e}")
}

impl Record {
    pub(super) fn create(
        path: &str,
        gravity: bool,
        spin: Option<Spin>,
        gas: &PeriodicMhd3,
        acceleration: &[Vec3],
    ) -> Result<Self> {
        let mut record = Self(BufWriter::new(File::create_new(path)?));
        writeln!(record.0, "{}", header(gravity, spin))?;
        record.frame(0, gas, acceleration)?;
        Ok(record)
    }

    /// The closing acceleration is reused on the next opening kick.
    pub(super) fn frame(
        &mut self,
        step: usize,
        gas: &PeriodicMhd3,
        acceleration: &[Vec3],
    ) -> Result<()> {
        writeln!(self.0, "FRAME {step} {:.17e}", gas.time())?;
        for (i, cell) in gas.geometry().cells().iter().enumerate() {
            let g = if acceleration.is_empty() {
                [0.; 3]
            } else {
                acceleration[i]
            };
            write!(self.0, "C {}", cell.generator.id.entity().counter())?;
            for q in centroid(cell)
                .into_iter()
                .chain([cell.volume])
                .chain(gas.cells()[i].conserved)
                .chain(gas.field()[i])
                .chain(g)
            {
                write!(self.0, " {q:.17e}")?;
            }
            writeln!(self.0)?;
        }
        Ok(())
    }

    /// Canonical rates include area and point out of lo. On this fixed grid
    /// the GCL contribution is exactly zero, including on periodic faces.
    pub(super) fn faces(
        &mut self,
        step: usize,
        report: &StepReport3,
        ledger: &HeunFaceLedger3,
    ) -> Result<()> {
        let [start, end] = ledger.interval();
        if ledger.faces().len() != 3 * SIDE.pow(3)
            || report.corrector.exchanges.len() != ledger.faces().len()
            || start != (step - 1) as f64 * DT
            || end != step as f64 * DT
        {
            return Err("invalid static face inventory or clock".into());
        }
        writeln!(self.0, "STEP {step}")?;
        for (&key, row) in ledger.faces() {
            let FaceKey3::Interior { lo, hi, hi_image } = key else {
                return Err("wall in periodic blob".into());
            };
            if row.old.area != DX * DX
                || row.predictor.area != DX * DX
                || row.raw_swept_volume != 0.
                || row.swept_volume_correction != 0.
                || row.gcl_exchange != [0.; 8]
            {
                return Err("surface record requires fixed cubic cells".into());
            }
            let exchange = report
                .corrector
                .exchanges
                .get(&key)
                .ok_or("missing exchange")?;
            let absolute_mass = ledger.exposure(key, start, end)?.absolute_net[0];
            let [x, y, z] = hi_image.0;
            write!(
                self.0,
                "F {} {} {x} {y} {z}",
                lo.entity().counter(),
                hi.entity().counter()
            )?;
            for q in row.old.rate[..5]
                .iter()
                .chain(&row.predictor.rate[..5])
                .chain(&exchange[..5])
                .chain([&absolute_mass])
            {
                write!(self.0, " {q:.17e}")?;
            }
            writeln!(self.0)?;
        }
        Ok(())
    }

    pub(super) fn finish(mut self) -> Result<()> {
        writeln!(self.0, "END {STEPS}")?;
        self.0.flush()?;
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{GUIDE, forces, gas};
    use cosmology::ParticleMesh;

    #[test]
    fn spin_headers_keep_legacy_baseline() {
        for (gravity, case) in [(true, "gravity"), (false, "control")] {
            let suffix = format!("{case} 8 16 7.81250000000000000e-3");
            assert_eq!(header(gravity, None), format!("BLOB_SURFACE_V1 {suffix}"));
            assert_eq!(
                header(gravity, Some(Spin::Plus)),
                format!("BLOB_SPIN_V1 plus-{suffix}")
            );
            assert_eq!(
                header(gravity, Some(Spin::Minus)),
                format!("BLOB_SPIN_V1 minus-{suffix}")
            );
        }
    }

    #[test]
    fn ledger_preserves_the_kicked_magnetic_step() -> Result<()> {
        let mut plain = gas(GUIDE, [0.; 3])?;
        let mut observed = gas(GUIDE, [0.; 3])?;
        let pm = ParticleMesh::new(SIDE, 1.)?;
        let field = forces(&pm, &plain, false)?;
        plain.kick_fixed_mhd(&field, DT / 2.)?;
        observed.kick_fixed_mhd(&field, DT / 2.)?;
        let (expected, first) = plain.step_with_predictor(DT)?;
        let (actual, second, ledger) = observed.step_with_face_ledger_and_predictor(DT)?;
        assert_eq!(
            plain.checkpoint_bytes(b"")?,
            observed.checkpoint_bytes(b"")?
        );
        assert_eq!(first.field, second.field);
        assert_eq!(expected.corrector.exchanges, actual.corrector.exchanges);
        assert_eq!(ledger.faces().len(), 3 * SIDE.pow(3));
        assert!(ledger.faces().values().any(|r| r.old.rate[0] != 0.));
        Ok(())
    }
}
