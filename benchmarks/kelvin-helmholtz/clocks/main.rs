//! Cost probe on an extruded periodic shear. Four equal-height layers.
use mhd_core::{IdealGas, Primitive};
use mhd_vector_pot::moving3::{
    local_steps::{AdaptiveSteps3, MovingSteps3},
    *,
};
use moving_mesh::three_d::{fit::SampleKey3, *};
use std::{collections::BTreeMap, f64::consts::TAU, time::Instant};

fn run(mode: &str, clock: &str) -> Result<()> {
    let n = 8;
    let h = 1. / n as f64;
    let step = h / 128.;
    let start = Instant::now();
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1., 1., 4. * h],
        boundary: Boundary3::Periodic,
    };
    let mut generators = Vec::new();
    let mut speeds = BTreeMap::new();
    let mut caps = Vec::new();
    for i in 0..n * n * 4 {
        let id = SampleKey3::from_words(7, i as u64, Image3::ZERO).owner;
        let pos = [i % n, i / n % n, i / (n * n)].map(|j| (j as f64 + 0.5) * h);
        generators.push(Generator3 {
            id,
            position: pos,
            winding: Image3::ZERO,
        });
        speeds.insert(id, [0.125, 0., 0.]);
        caps.push(if clock == "fine" || (clock == "mixed" && i / n % 3 == 1) {
            step / 2.
        } else {
            step
        });
    }
    let eos = IdealGas::new(5. / 3.)?;
    let sim = PeriodicMhd3::from_conserved_integrals_with_methods(
        domain,
        &generators,
        speeds,
        Model3 {
            eos,
            mean_field: [0.; 3],
            reference_velocity: [0.; 3],
            field_scale: 1.,
        },
        CoupledMethods3 {
            magnetic: MagneticReconstruction3::PeriodicMetric,
            ..CoupledMethods3::default()
        },
        |geometry, owner| {
            let c = geometry.cell(owner)?;
            let [x, y, _] = c.generator.position;
            let d = 0.25 - (y - 0.5).abs();
            let a = 0.5 * (-d.abs() / 0.025).exp();
            let f = if d < 0. { a } else { 1. - a };
            let q = Primitive {
                density: 1. + f,
                velocity: [0.5 - f, 0.01 * (2. * TAU * x).sin(), 0.],
                pressure: 2.5,
                magnetic: [0.; 3],
            };
            Ok(CellState3 {
                conserved: eos.conservative(q)?.map(|v| v * c.volume),
                potential: [0.; 3],
                phi: 0.,
            })
        },
    )?;
    let motion = if mode == "fluid" {
        MeshMotion3::Fluid(LloydConfig3 {
            iterations: 0,
            sound_speed_fraction: Some(0.01),
        })
    } else {
        MeshMotion3::Prescribed
    };
    let steps = MovingSteps3::new(sim, motion, step, step, 100_000)?.with_cell_step_caps(caps)?;
    let mut adaptive = AdaptiveSteps3::new(steps, 8, 17)?;
    let timer = Instant::now();
    println!("setup_s {:.6}", start.elapsed().as_secs_f64());
    let mut total = 0;
    while !adaptive.is_finished() {
        let event = adaptive.advance()?.event;
        total += event.committed_cells;
        println!(
            "t {} bins {:?} commits {} solves {}",
            event.time, event.cells_per_bin, event.committed_cells, event.riemann_solves
        );
    }
    let elapsed = timer.elapsed().as_secs_f64();
    let sim = adaptive.synchronized();
    let (mut sy, mut cy, mut w) = (0., 0., 0.);
    for (c, state) in sim.geometry().cells().iter().zip(sim.cells()) {
        let [x, y, _] = std::array::from_fn(|k| c.generator.position[k] + c.centroid_offset[k]);
        let wt = c.volume * (-2. * TAU * ((y - 0.5).abs() - 0.25).abs()).exp();
        let v = state.conserved[2] / state.conserved[0];
        let (s, co) = (2. * TAU * x).sin_cos();
        sy += wt * v * s;
        cy += wt * v * co;
        w += wt;
    }
    println!(
        "advance_s {elapsed:.6} updates {total} M {:.15}",
        2. * sy.hypot(cy) / w
    );
    Ok(())
}

fn main() -> Result<()> {
    let start = Instant::now();
    let args: Vec<_> = std::env::args().skip(1).collect();
    let result = run(&args[0], &args[1]);
    println!("wall_s {:.6}", start.elapsed().as_secs_f64());
    result
}
