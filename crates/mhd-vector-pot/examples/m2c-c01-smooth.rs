//! Registered C01 material on a smooth deforming periodic product mesh.
#[path = "support/coupled_trace.rs"]
mod coupled_trace;
use coupled_trace::{words, write_stages};
use mhd_core::{IdealGas, dot};
use mhd_vector_pot::{
    moving3::{CellMaterial3, Model3, PeriodicMhd3, Result},
    operators3::independent_divergence,
};
use moving_mesh::three_d::{
    Boundary3, Domain3, Generator3, Image3, Vec3,
    fit::{FitOrder3, SampleKey3},
    operator_mesh::OperatorMesh3,
};
use std::{
    collections::BTreeMap,
    io::{self, Write},
};

const VELOCITY: Vec3 = [0.3, -0.2, 0.4];
const FIELD: Vec3 = [0.2, 0.1, -0.3];
const GAMMA: f64 = 5. / 3.;

fn plane(axis: usize, j: usize, n: usize) -> [f64; 2] {
    let phase = (j + axis) % 4;
    let center = (j as f64 + 0.5 + [-0.125, 0., 0.125, 0.][phase]) / n as f64;
    let speed = [-0.03125, 0.0625, -0.015625][axis] + [-0.125, 0.09375, 0.03125, 0.][phase];
    [center, speed]
}

fn cfl_ladder_steps(requested: u32, limit: f64) -> Result<u32> {
    if !limit.is_finite() || limit <= 0. {
        return Err("invalid initial C01 CFL limit".into());
    }
    let mut factor = 1_u32;
    while 1. / (100. * f64::from(factor)) > 0.5 * limit {
        factor = factor
            .checked_mul(2)
            .ok_or("C01 subdivision factor overflow")?;
    }
    requested
        .checked_mul(factor)
        .ok_or_else(|| "C01 interval count overflow".into())
}

fn run(n: usize, requested: u32, cfl_ladder: bool) -> Result<()> {
    let mut sites = Vec::with_capacity(n.pow(3));
    let mut motion = BTreeMap::new();
    for i in 0..n.pow(3) {
        let id = SampleKey3::from_words(0x433031, i as u64, Image3::ZERO).owner;
        let index = [i % n, (i / n) % n, i / (n * n)];
        let planes: [[f64; 2]; 3] = std::array::from_fn(|axis| plane(axis, index[axis], n));
        sites.push(Generator3 {
            id,
            position: planes.map(|p| p[0]),
            winding: Image3::ZERO,
        });
        motion.insert(id, planes.map(|p| p[1]));
    }
    let model = Model3 {
        eos: IdealGas::new(GAMMA)?,
        mean_field: FIELD,
        reference_velocity: VELOCITY,
        field_scale: dot(FIELD, FIELD).sqrt(),
    };
    let gas_energy = 1. / (GAMMA - 1.) + 0.5 * dot(VELOCITY, VELOCITY);
    let mut sim = PeriodicMhd3::from_material_integrals(
        Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        },
        &sites,
        motion.clone(),
        model,
        |geometry, owner| {
            let volume = geometry.cell(owner)?.volume;
            Ok(CellMaterial3 {
                gas_conserved: [1., VELOCITY[0], VELOCITY[1], VELOCITY[2], gas_energy]
                    .map(|x| volume * x),
                potential: [0.; 3],
                phi: 0.,
            })
        },
    )?;
    let initial_limit = sim.timestep_limit();
    let steps = if cfl_ladder {
        cfl_ladder_steps(requested, initial_limit)?
    } else {
        requested
    };
    let clock_denominator = steps
        .checked_mul(10)
        .ok_or("C01 clock denominator overflow")?;
    let mut out = io::BufWriter::new(io::stdout().lock());
    if cfl_ladder {
        write!(out, "m2c-c01-smooth-cfl-v2 {n} {requested} {steps}")?;
        words(&mut out, [initial_limit])?;
    } else {
        writeln!(out, "m2c-c01-smooth-v1 {n} {steps}")?;
    }
    let origin = sim.origin();
    let [x, y, z] = origin.winding.0;
    write!(out, "ORIGIN {x} {y} {z}")?;
    words(
        &mut out,
        origin.position.into_iter().chain(sim.gauge_offset()),
    )?;
    for (i, cell) in sim.geometry().cells().iter().enumerate() {
        let site = cell.generator;
        let state = sim.cells()[i];
        write!(out, "INITIAL {}", site.id.entity())?;
        words(
            &mut out,
            site.position
                .into_iter()
                .chain(motion[&site.id])
                .chain(cell.centroid_offset)
                .chain([cell.volume])
                .chain(state.conserved)
                .chain(state.potential)
                .chain([state.phi])
                .chain(sim.field()[i]),
        )?;
    }
    out.flush()?;
    for right in 1..=steps {
        let left = right - 1;
        let old_time = sim.time();
        let start = sim.geometry().epoch();
        let want = f64::from(right) / f64::from(clock_denominator);
        let dt = want - old_time;
        let (report, predictor, ledger) = sim.step_with_face_ledger_and_predictor(dt)?;
        if sim.time() != want || ledger.interval() != [old_time, want] {
            return Err("C01 smooth step did not reach its declared knot".into());
        }
        write!(
            out,
            "INTERVAL {left} {right} {} {}",
            start.value(),
            sim.geometry().epoch().value()
        )?;
        words(&mut out, [old_time, sim.time(), dt])?;
        write_stages(&mut out, [left, right], &sim, &report, &predictor, &ledger)?;
        out.flush()?;
    }
    let mesh = OperatorMesh3::from_validated(sim.geometry())?;
    let linear = (0..mesh.cells().len())
        .map(|i| mesh.fit(i, FitOrder3::Linear))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let d = independent_divergence(&mesh, sim.field(), &linear)?;
    for (i, c) in sim.geometry().cells().iter().enumerate() {
        write!(out, "DIVERGENCE {}", c.generator.id.entity())?;
        words(&mut out, [d.cell_ls[i], d.face_mean[i], d.face_limited[i]])?;
    }
    write!(out, "COMPLETE {steps}")?;
    words(&mut out, [sim.time()])?;
    out.flush()?;
    Ok(())
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let (n, steps, threads, cfl_ladder) = match args.as_slice() {
        [n, steps, threads] => (n, steps, threads, false),
        [mode, n, steps, threads] if mode == "--cfl-ladder" => (n, steps, threads, true),
        _ => return Err("usage: m2c-c01-smooth [--cfl-ladder] N STEPS THREADS".into()),
    };
    let n: usize = n.parse()?;
    let steps: u32 = steps.parse()?;
    let threads: usize = threads.parse()?;
    if !matches!(n, 4 | 8) || !matches!(steps, 10 | 20 | 40) || threads != 2 {
        return Err("expected the registered C01 grid, timestep count and threads".into());
    }
    moving_mesh::parallel::with_threads(threads, || run(n, steps, cfl_ladder))??;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::cfl_ladder_steps;

    #[test]
    fn dyadic_cfl_refinement_preserves_nominal_step_ratios() {
        assert_eq!(cfl_ladder_steps(10, 0.003).unwrap(), 80);
        assert_eq!(cfl_ladder_steps(20, 0.003).unwrap(), 160);
        assert_eq!(cfl_ladder_steps(40, 0.003).unwrap(), 320);
        assert_eq!(cfl_ladder_steps(10, 0.005).unwrap(), 40);
        assert!(cfl_ladder_steps(10, 0.).is_err());
        assert!(cfl_ladder_steps(10, f64::NAN).is_err());
    }
}
