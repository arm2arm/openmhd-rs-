//! First hydro interval only, between the two gravity kicks. Plane i owns
//! the right interface at x=(i+1)/N. All rates here point in positive x.
use super::{FaceReconstruction3, PeriodicMhd3, Result, StepReport3};
use mhd_vector_pot::moving3::CellState3;
use moving_mesh::three_d::{FaceKey3, Image3};
use std::fs::File;
use std::io::{BufWriter, Write};
use std::path::Path;

#[derive(Clone, Copy, Default)]
struct Sum {
    total: f64,
    lost: f64,
}

impl Sum {
    fn add(&mut self, value: f64) {
        let y = value - self.lost;
        let next = self.total + y;
        self.lost = (next - self.total) - y;
        self.total = next;
    }
}

pub(super) fn plane_states(
    n: usize,
    cells: &[CellState3],
    field: &[[f64; 3]],
) -> Result<Vec<[f64; 5]>> {
    if cells.len() != n.pow(3) || field.len() != cells.len() {
        return Err("missing plane state".into());
    }
    let mut planes = Vec::with_capacity(n);
    for i in 0..n {
        let mut sums = [Sum::default(); 5];
        for j in (i..cells.len()).step_by(n) {
            if field[j] != [0.; 3] {
                return Err("nonzero magnetic field in plane audit".into());
            }
            for (s, v) in sums.iter_mut().zip(cells[j].conserved) {
                s.add(v);
            }
        }
        planes.push(sums.map(|s| s.total));
    }
    Ok(planes)
}

fn states(
    out: &mut impl Write,
    tag: &str,
    n: usize,
    cells: &[CellState3],
    field: &[[f64; 3]],
) -> Result<()> {
    for (i, plane) in plane_states(n, cells, field)?.iter().enumerate() {
        write!(out, "{tag} {i}")?;
        for s in plane {
            write!(out, " {s:.17e}")?;
        }
        writeln!(out)?;
    }
    Ok(())
}

pub(super) fn right_edge(
    n: usize,
    lo: usize,
    hi: usize,
    image: Image3,
) -> Result<Option<(usize, f64)>> {
    if lo >= hi || hi >= n.pow(3) {
        return Err("unexpected layer face owners".into());
    }
    let i = lo % n;
    if i == hi % n {
        return Ok(None); // A transverse pair cancels inside the same plane.
    }
    if lo / n == hi / n {
        if hi == lo + 1 && image == Image3::ZERO {
            return Ok(Some((i, 1.)));
        }
        if i == 0 && hi == lo + n - 1 && image == Image3([-1, 0, 0]) {
            return Ok(Some((n - 1, -1.)));
        }
    }
    Err("nonadjacent or misoriented layer face".into())
}

pub(super) fn advance(
    path: &Path,
    n: usize,
    method: FaceReconstruction3,
    gas: &mut PeriodicMhd3,
    dt: f64,
) -> Result<StepReport3> {
    let policy = match method {
        FaceReconstruction3::LimitedLinear => "linear",
        FaceReconstruction3::CartesianDriftHlld => "drift",
        _ => return Err("unregistered layer method".into()),
    };
    if gas.time() != 0. || gas.face_reconstruction() != method {
        return Err("expected the first registered fluid step".into());
    }
    for (i, cell) in gas.geometry().cells().iter().enumerate() {
        if cell.generator.id.entity().counter() != i as u64
            || cell.volume != (n as f64).powi(-3)
            || cell.centroid_offset != [0.; 3]
            || cell.generator.position[0] != (i % n) as f64 / n as f64 + 0.5 / n as f64
        {
            return Err("incompatible layer geometry".into());
        }
    }
    let mut out = BufWriter::new(File::create_new(path)?);
    writeln!(out, "C2_FACE_AUDIT_V1 {policy} {n} {dt:.17e}")?;
    states(&mut out, "OPEN", n, gas.cells(), gas.field())?;
    let (report, predictor, ledger) = gas.step_with_face_ledger_and_predictor(dt)?;
    states(&mut out, "PREDICT", n, &predictor.cells, &predictor.field)?;
    states(&mut out, "ACCEPT", n, gas.cells(), gas.field())?;
    if ledger.interval() != [0., dt] || ledger.faces().len() != 3 * n.pow(3) {
        return Err("incomplete first-step ledger".into());
    }
    let mut sums = vec![[[Sum::default(); 5]; 4]; n];
    let mut counts = vec![0; n];
    for (&key, face) in ledger.faces() {
        let FaceKey3::Interior { lo, hi, hi_image } = key else {
            return Err("wall in a periodic layer".into());
        };
        if face.old.area != (n as f64).powi(-2)
            || face.predictor.area != face.old.area
            || face.predictor_gcl_exchange != [0.; 8]
            || face.gcl_exchange != [0.; 8]
        {
            return Err("nonstatic gas face".into());
        }
        let Some((i, sign)) = right_edge(
            n,
            usize::try_from(lo.entity().counter())?,
            usize::try_from(hi.entity().counter())?,
            hi_image,
        )?
        else {
            continue;
        };
        counts[i] += 1;
        let samples = [
            &face.old.rate,
            &face.predictor.rate,
            report
                .predictor
                .exchanges
                .get(&key)
                .ok_or("missing Euler face")?,
            report
                .corrector
                .exchanges
                .get(&key)
                .ok_or("missing Heun face")?,
        ];
        for (sum, sample) in sums[i].iter_mut().zip(samples) {
            for (s, value) in sum.iter_mut().zip(sample) {
                s.add(sign * value);
            }
        }
    }
    for (i, face) in sums.iter().enumerate() {
        if counts[i] != n * n {
            return Err("incomplete layer interface".into());
        }
        write!(out, "RIGHT {i} {}", counts[i])?;
        for s in face.iter().flatten() {
            write!(out, " {:.17e}", s.total)?;
        }
        writeln!(out)?;
    }
    writeln!(out, "END {n}")?;
    out.flush()?;
    Ok(report)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::coupled;
    use std::fs;

    #[test]
    fn periodic_layer_flux_has_the_physical_sign() -> Result<()> {
        assert_eq!(right_edge(8, 24, 25, Image3::ZERO)?, Some((0, 1.)));
        assert_eq!(right_edge(8, 24, 31, Image3([-1, 0, 0]))?, Some((7, -1.)));
        assert_eq!(right_edge(8, 25, 33, Image3::ZERO)?, None);
        assert!(right_edge(8, 24, 31, Image3::ZERO).is_err());
        assert!(right_edge(8, 24, 27, Image3::ZERO).is_err());
        Ok(())
    }

    #[test]
    fn audit_preserves_the_paired_trace_and_checkpoint() -> Result<()> {
        let root = std::env::temp_dir().join(format!("c2-face-audit-{}", std::process::id()));
        fs::create_dir(&root)?;
        let file = root.join("observed.flux");
        let run = |tag: &str, audit: Option<std::path::PathBuf>| -> Result<_> {
            let model = super::super::Slabs {
                paired: true,
                trial: audit.map(super::super::Trial::Audit),
                n: 8,
                eps: 1. / 16.,
                face: FaceReconstruction3::CartesianDriftHlld,
            };
            let args = [
                "crossing",
                "8",
                "64",
                "192",
                "0",
                "--face-work",
                "--stop-at-step",
                "1",
            ]
            .map(str::to_owned);
            let dir = root.join(tag);
            fs::create_dir(&dir)?;
            let mut trace = Vec::new();
            coupled::run_in(&args, &model, &dir, &mut trace)?;
            Ok((trace, fs::read(dir.join("restart.chk"))?))
        };
        let plain = run("plain", None)?;
        assert_eq!(plain, run("observed", Some(file.clone()))?);
        assert_eq!(fs::read_to_string(file)?.lines().count(), 4 * 8 + 2);
        fs::remove_dir_all(&root)?;
        Ok(())
    }
}
