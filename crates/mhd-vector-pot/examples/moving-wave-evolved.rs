//! Output the changing control volumes and independent field diagnostics on
//! the same two-bin switch as the MPI scaling test. See scaling/evolved.
#[path = "moving_bins/fixture.rs"]
mod fixture;

use mhd_vector_pot::{
    benchmarks::oblique3::ObliqueWave3,
    moving3::{PeriodicMhd3, Result},
    operators3::independent_divergence,
};
use moving_mesh::three_d::{Vec3, fit::FitOrder3, operator_mesh::OperatorMesh3};
use std::fs::File;
use std::io::{BufWriter, Write};

const END: f64 = 1. / 512.;
const BOOST: Vec3 = [1., -0.5, 0.25];

fn chart(n: usize, windows: usize, frame: &str) -> Result<Vec3> {
    match (n, windows, frame) {
        (8 | 16 | 24 | 32, 4 | 8, "rest") => Ok([0.; 3]),
        (8 | 16, 4, "boost") => Ok(BOOST),
        _ => Err("unregistered moving-wave comparison".into()),
    }
}

fn reversed_caps(n: usize, windows: usize) -> Vec<f64> {
    let slow = END / windows as f64;
    (0..n.pow(3))
        .map(|i| if i % n < n / 2 { slow } else { slow / 2. })
        .collect()
}

fn snapshot(s: &PeriodicMhd3, output: &mut impl Write, boost: Vec3, n: usize) -> Result<()> {
    let g = s.geometry();
    let cells = g.cells();
    if cells.len() != n.pow(3) || s.field().len() != cells.len() {
        return Err("wrong number of wave cells".into());
    }
    let mesh = OperatorMesh3::from_validated(g)?;
    let fits = (0..cells.len())
        .map(|i| mesh.fit(i, FitOrder3::Linear))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let exact = moving_mesh::parallel::map(cells.len(), |i| -> Result<_> {
        Ok(ObliqueWave3::Travelling
            .sample_boosted(g, g.cell_ref(i)?, s.time(), boost)?
            .mean_field)
    })
    .into_iter()
    .collect::<Result<Vec<_>>>()?;
    let measured = independent_divergence(&mesh, s.field(), &fits)?;
    let target = independent_divergence(&mesh, &exact, &fits)?;
    for (i, c) in cells.iter().enumerate() {
        if c.generator.id.entity().counter() != i as u64
            || s.field()[i] != s.primitives()[i].magnetic
        {
            return Err("wave order or primitive magnetic field".into());
        }
        let x: Vec3 =
            std::array::from_fn(|j| c.generator.position[j] + c.generator.winding.0[j] as f64);
        let center: Vec3 = std::array::from_fn(|j| x[j] + c.centroid_offset[j]);
        // 26 binary64 values per cell, x fastest, in the unwrapped laboratory frame.
        for value in [i as f64]
            .into_iter()
            .chain(x)
            .chain(center)
            .chain([c.volume])
            .chain(s.cells()[i].conserved)
            .chain([s.primitives()[i].pressure])
            .chain(s.field()[i])
            .chain(exact[i])
            .chain([
                measured.cell_ls[i],
                measured.face_mean[i],
                measured.face_limited[i],
                target.cell_ls[i],
                target.face_mean[i],
                target.face_limited[i],
            ])
        {
            if !value.is_finite() {
                return Err("nonfinite wave snapshot".into());
            }
            output.write_all(&value.to_le_bytes())?;
        }
    }
    println!("STATE {:.17e} {}", s.time(), cells.len());
    Ok(())
}

fn execute(n: usize, windows: usize, frame: &str, path: &str) -> Result<()> {
    let boost = chart(n, windows, frame)?;
    let mut run = fixture::start("wave", "mixed", n, END, windows, boost)?;
    let mut output = BufWriter::new(File::create_new(path)?);
    println!("WAVE {n} {windows} {frame}");
    snapshot(run.synchronized(), &mut output, boost, n)?;
    let total = n.pow(3);
    for window in 0..windows {
        if window == windows / 2 {
            run = run.with_cell_step_caps(reversed_caps(n, windows))?;
        }
        for tick in 1..=4 {
            let advance = run.advance()?;
            let event = advance.event;
            let pending = run.pending_cells();
            let step = 4 * window + tick;
            let time = END * step as f64 / (4 * windows) as f64;
            if event.time != time
                || event.ticks == 0
                || u64::from(event.tick) * 4 != u64::from(event.ticks) * tick as u64
                || event.synchronized != (tick == 4)
                || event.cells_per_bin != [total / 2, total / 2, 0, 0]
                || event.committed_cells != [0, total / 2, 0, total][tick - 1]
                || (tick == 2 && pending == 0)
                || (tick == 4 && pending != 0)
                || event.rejected_trials != 0
            {
                return Err("unexpected clock, pending gas or rejected trial".into());
            }
            let [slow, fast, _, _] = event.cells_per_bin;
            print!(
                "TICK {step} {time:.17e} {slow} {fast} {} {} {} {pending}",
                event.committed_cells, event.committed_faces, event.committed_mixed_faces
            );
            for value in [
                event.min_density,
                event.min_pressure,
                advance.max_gcl,
                event.projection_residual,
            ]
            .into_iter()
            .chain(event.budget)
            {
                if !value.is_finite() {
                    return Err("nonfinite wave clock".into());
                }
                print!(" {value:.17e}");
            }
            println!();
            if event.min_density <= 0.
                || event.min_pressure <= 0.
                || advance.max_gcl.abs() > 1e-12
                || event.projection_residual.abs() > 1e-9
                || event.budget.iter().any(|b| b.abs() > 1e-10)
            {
                return Err("physical or budget check failed".into());
            }
        }
        if (window + 1) % (windows / 4) == 0 {
            snapshot(run.synchronized(), &mut output, boost, n)?;
        }
    }
    if !run.is_finished() || run.synchronized().time() != END {
        return Err("incomplete wave comparison".into());
    }
    output.flush()?;
    Ok(())
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [side, windows, frame, workers, path] = args.as_slice() else {
        return Err("expected N windows rest|boost workers output".into());
    };
    let n: usize = side.parse()?;
    let count = windows.parse()?;
    moving_mesh::parallel::with_threads(workers.parse()?, || execute(n, count, frame, path))?
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn switch_respects_every_layer_including_seams() {
        for n in [8, 16, 24, 32] {
            for windows in [4, 8] {
                assert_eq!(chart(n, windows, "rest").unwrap(), [0.; 3]);
                let caps = reversed_caps(n, windows);
                assert_eq!(caps.len(), n.pow(3));
                for layer in caps.chunks_exact(n) {
                    assert!(layer[..n / 2].iter().all(|&x| x == END / windows as f64));
                    assert!(
                        layer[n / 2..]
                            .iter()
                            .all(|&x| x == END / (2 * windows) as f64)
                    );
                }
            }
        }
    }

    #[test]
    fn unregistered_cases_are_rejected() {
        assert_eq!(chart(8, 4, "boost").unwrap(), BOOST);
        for case in [
            (0, 4, "rest"),
            (16, 0, "rest"),
            (24, 4, "boost"),
            (16, 8, "boost"),
            (8, 4, "fixed"),
        ] {
            assert!(chart(case.0, case.1, case.2).is_err());
        }
    }
}
