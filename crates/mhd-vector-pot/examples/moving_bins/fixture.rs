//! Periodic moving-volume controls. See benchmarks/m4/moving-bins.
use mhd_core::{IdealGas, Primitive};
use mhd_vector_pot::{
    benchmarks::oblique3::ObliqueWave3,
    moving3::{local_steps::MovingSteps3, *},
};
use moving_mesh::three_d::{fit::SampleKey3, *};
use std::f64::consts::TAU;

const BUDGET: usize = 100_000;

fn initial(problem: &str, n: usize, boost: Vec3) -> Result<(PeriodicMhd3, MeshMotion3)> {
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary: Boundary3::Periodic,
    };
    let irregular = problem == "irregular";
    if irregular && !matches!(n, 4 | 8) {
        return Err("the irregular control requires 4 or 8 cells per axis".into());
    }
    let sites = (0..n.pow(3))
        .map(|i| {
            let mut position =
                [i % n, (i / n) % n, i / (n * n)].map(|j| (j as f64 + 0.5) / n as f64);
            if irregular {
                for (k, x) in position.iter_mut().enumerate() {
                    *x +=
                        (0.108 / n as f64) * (123.456 * (i as f64 + 1.) + 34.567 * k as f64).sin();
                }
            }
            Generator3 {
                id: SampleKey3::from_words(40, i as u64, Image3::ZERO).owner,
                position,
                winding: Image3::ZERO,
            }
        })
        .collect::<Vec<_>>();
    let velocity = sites
        .iter()
        .map(|g| {
            let w = std::array::from_fn(|k| {
                boost[k] + (0.06 - 0.01 * k as f64) * (TAU * g.position[k]).sin()
            });
            (g.id, if irregular { [0.; 3] } else { w })
        })
        .collect();
    if problem == "wave" {
        let wave = ObliqueWave3::Travelling;
        let mut model = wave.model()?;
        model.reference_velocity = boost;
        let sim = PeriodicMhd3::from_conserved_integrals_with_projected_field(
            domain,
            &sites,
            velocity,
            model,
            CoupledMethods3 {
                face: FaceReconstruction3::CompactCellAverages,
                correction: InductionCorrection3::MeshScaledResidual,
                ..CoupledMethods3::default()
            },
            |g, i| {
                wave.sample_boosted(g, i, 0., boost)
                    .map(|w| (w.state, w.mean_field))
            },
        )?;
        return Ok((sim, MeshMotion3::Prescribed));
    }
    let motion = match problem {
        "gas" | "cfl" => MeshMotion3::Planes(LloydConfig3 {
            iterations: 1,
            sound_speed_fraction: Some(0.1),
        }),
        "irregular" => MeshMotion3::Fluid(LloydConfig3 {
            iterations: 1,
            sound_speed_fraction: Some(0.1),
        }),
        "free" => MeshMotion3::Prescribed,
        _ => return Err("expected wave, gas, cfl, irregular or free".into()),
    };
    let eos = IdealGas::new(5. / 3.)?;
    let mean_field = if problem == "free" || irregular {
        [0.125, -0.0625, 0.25]
    } else {
        [0.125, 0., 0.]
    };
    let model = Model3 {
        eos,
        mean_field,
        reference_velocity: boost,
        field_scale: 1.,
    };
    let sim = PeriodicMhd3::new(domain, &sites, velocity, model, |c| {
        let x = TAU * c.generator.position[0];
        let mut velocity = boost;
        if irregular {
            let p = c.generator.position;
            for k in 0..3 {
                velocity[k] += 0.08 * (TAU * p[(k + 1) % 3]).sin() + 0.04 * (TAU * p[k]).sin();
            }
        } else if problem != "free" {
            velocity[0] += 0.12 * x.sin();
        }
        let pressure = if problem == "cfl" {
            1. + 0.85 * x.cos()
        } else {
            1.
        };
        let gas = Primitive {
            velocity,
            density: 1.,
            pressure,
            magnetic: mean_field,
        };
        Ok(CellState3 {
            conserved: eos.conservative(gas)?.map(|x| x * c.volume),
            potential: [0.; 3],
            phi: 0.,
        })
    })?;
    Ok((sim, motion))
}

pub fn start(
    problem: &str,
    mode: &str,
    n: usize,
    end: f64,
    count: usize,
    boost: Vec3,
) -> Result<MovingSteps3> {
    let (sim, motion) = initial(problem, n, boost)?;
    let cap = end / count as f64;
    let mut run = MovingSteps3::new(sim, motion, end, cap, BUDGET)?;
    match mode {
        "mixed" | "resume" | "deep" => {
            let caps = run
                .synchronized()
                .geometry()
                .cells()
                .iter()
                .map(|c| {
                    let x = c.generator.position[0];
                    if mode == "deep" {
                        // Mirror about x=1/2. Adjacent clock exponents must
                        // differ by at most one, including across the seam.
                        let bin = (8. * x.min(1. - x)).floor().min(3.) as u32;
                        cap / f64::from(1u32 << bin)
                    } else if x < 0.5 {
                        cap / 2.
                    } else {
                        cap
                    }
                })
                .collect();
            run = run.with_cell_step_caps(caps)?;
        }
        "equal" | "auto" => (),
        _ => return Err("expected equal, mixed, resume, deep or auto".into()),
    }
    Ok(run)
}
