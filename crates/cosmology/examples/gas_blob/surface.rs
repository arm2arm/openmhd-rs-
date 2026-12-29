//! Sidecar for fixed MHD blobs and their zero-guide controls.
use super::{Grid, Seed, Spin, centroid};
use cosmology::Vec3;
use mhd_vector_pot::moving3::{PeriodicMhd3, Result, StepReport3, ledger::HeunFaceLedger3};
use moving_mesh::three_d::FaceKey3;
use std::fs::File;
use std::io::{BufWriter, Write};

pub(super) struct Record {
    out: BufWriter<File>,
    grid: Grid,
    gravity: bool,
}

fn header(grid: Grid, gravity: bool, spin: Option<Spin>, seed: Seed) -> String {
    let case = if gravity { "gravity" } else { "control" };
    let prefix = match spin {
        None => "BLOB_SURFACE_V1 ",
        Some(Spin::Plus) if seed == Seed::ZeroMhd => "BLOB_SPIN_ZERO_V1 plus-",
        Some(Spin::Minus) if seed == Seed::ZeroMhd => "BLOB_SPIN_ZERO_V1 minus-",
        Some(Spin::Plus) => "BLOB_SPIN_V1 plus-",
        Some(Spin::Minus) => "BLOB_SPIN_V1 minus-",
    };
    format!(
        "{prefix}{case} {} {} {:.17e}",
        grid.side,
        grid.steps,
        grid.dt()
    )
}

impl Record {
    pub(super) fn create(
        path: &str,
        grid: Grid,
        gravity: bool,
        spin: Option<Spin>,
        seed: Seed,
        gas: &PeriodicMhd3,
        acceleration: &[Vec3],
    ) -> Result<Self> {
        let mut record = Self {
            out: BufWriter::new(File::create_new(path)?),
            grid,
            gravity,
        };
        writeln!(record.out, "{}", header(grid, gravity, spin, seed))?;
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
        let cells = self.grid.side.pow(3);
        let force_count = if self.gravity { cells } else { 0 };
        if gas.geometry().cells().len() != cells
            || gas.cells().len() != cells
            || gas.field().len() != cells
            || acceleration.len() != force_count
            || gas.time() != step as f64 * self.grid.dt()
        {
            return Err("invalid static cell inventory or clock".into());
        }
        writeln!(self.out, "FRAME {step} {:.17e}", gas.time())?;
        for (i, cell) in gas.geometry().cells().iter().enumerate() {
            let g = if acceleration.is_empty() {
                [0.; 3]
            } else {
                acceleration[i]
            };
            write!(self.out, "C {}", cell.generator.id.entity().counter())?;
            for q in centroid(cell)
                .into_iter()
                .chain([cell.volume])
                .chain(gas.cells()[i].conserved)
                .chain(gas.field()[i])
                .chain(g)
            {
                write!(self.out, " {q:.17e}")?;
            }
            writeln!(self.out)?;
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
        let dx = self.grid.dx();
        let dt = self.grid.dt();
        if ledger.faces().len() != 3 * self.grid.side.pow(3)
            || report.corrector.exchanges.len() != ledger.faces().len()
            || start != (step - 1) as f64 * dt
            || end != step as f64 * dt
        {
            return Err("invalid static face inventory or clock".into());
        }
        writeln!(self.out, "STEP {step}")?;
        for (&key, row) in ledger.faces() {
            let FaceKey3::Interior { lo, hi, hi_image } = key else {
                return Err("wall in periodic blob".into());
            };
            if row.old.area != dx * dx
                || row.predictor.area != dx * dx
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
                self.out,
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
                write!(self.out, " {q:.17e}")?;
            }
            writeln!(self.out)?;
        }
        Ok(())
    }

    pub(super) fn finish(mut self) -> Result<()> {
        writeln!(self.out, "END {}", self.grid.steps)?;
        self.out.flush()?;
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{DT, GUIDE, LEGACY, SIDE, forces, gas};
    use cosmology::ParticleMesh;

    #[test]
    fn spin_headers_keep_legacy_baseline() {
        for (gravity, case) in [(true, "gravity"), (false, "control")] {
            let suffix = format!("{case} 8 16 7.81250000000000000e-3");
            assert_eq!(
                header(LEGACY, gravity, None, Seed::Guide),
                format!("BLOB_SURFACE_V1 {suffix}")
            );
            assert_eq!(
                header(LEGACY, gravity, Some(Spin::Plus), Seed::Guide),
                format!("BLOB_SPIN_V1 plus-{suffix}")
            );
            assert_eq!(
                header(LEGACY, gravity, Some(Spin::Minus), Seed::Guide),
                format!("BLOB_SPIN_V1 minus-{suffix}")
            );
        }
    }

    #[test]
    fn spin_grid_headers_follow_resolution_and_clock() {
        for side in [8, 16] {
            let grid = Grid { side, steps: 32 };
            assert_eq!(
                header(grid, false, Some(Spin::Minus), Seed::Guide),
                format!("BLOB_SPIN_V1 minus-control {side} 32 3.90625000000000000e-3")
            );
        }
    }

    #[test]
    fn spin_zero_headers_are_distinct() {
        for side in [8, 16] {
            let grid = Grid { side, steps: 32 };
            for (spin, sense) in [(Spin::Plus, "plus"), (Spin::Minus, "minus")] {
                for (gravity, case) in [(true, "gravity"), (false, "control")] {
                    let name = format!("{sense}-{case} {side} 32 3.90625000000000000e-3");
                    assert_eq!(
                        header(grid, gravity, Some(spin), Seed::ZeroMhd),
                        format!("BLOB_SPIN_ZERO_V1 {name}")
                    );
                    assert_eq!(
                        header(grid, gravity, Some(spin), Seed::Guide),
                        format!("BLOB_SPIN_V1 {name}")
                    );
                }
            }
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
