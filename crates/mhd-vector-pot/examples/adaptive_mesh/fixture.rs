//! Shared serial and MPI data for the adaptive comparison.
use mhd_core::{IdealGas, Primitive};
use mhd_vector_pot::moving3::{local_steps::*, *};
use moving_mesh::three_d::{fit::SampleKey3, *};
use std::f64::consts::{PI, TAU};

pub const DT: f64 = 1. / 1_048_576.;
const FIELD: Vec3 = [0.125, -0.0625, 0.25];

pub fn setup(n: usize, mode: &str, boost: Vec3) -> Result<AdaptiveSteps3> {
    setup_with_cap(n, mode, boost, DT)
}

pub fn setup_with_cap(n: usize, mode: &str, boost: Vec3, cap: f64) -> Result<AdaptiveSteps3> {
    let patch = matches!(mode, "patch" | "field" | "uniform");
    let nonlinear = matches!(mode, "nonlinear" | "nonlinear-quarter");
    let fast_edge = if mode == "nonlinear-quarter" {
        0.25
    } else {
        0.5
    };
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary: Boundary3::Periodic,
    };
    let h = 1. / n as f64;
    let sites = (0..n.pow(3))
        .map(|i| {
            let mut position = [i % n, (i / n) % n, i / (n * n)].map(|j| (j as f64 + 0.5) * h);
            if !patch {
                for (k, x) in position.iter_mut().enumerate() {
                    *x += 0.027 * (123.456 * (i as f64 + 1.) + 34.567 * k as f64).sin();
                }
            }
            Generator3 {
                id: SampleKey3::from_words(40, i as u64, Image3::ZERO).owner,
                position,
                winding: Image3::ZERO,
            }
        })
        .collect::<Vec<_>>();
    let motion = if patch {
        MeshMotion3::Prescribed
    } else {
        MeshMotion3::Fluid(LloydConfig3 {
            iterations: 1,
            sound_speed_fraction: Some(0.1),
        })
    };
    let eos = IdealGas::new(5. / 3.)?;
    let sim = PeriodicMhd3::new(
        domain,
        &sites,
        sites.iter().map(|g| (g.id, boost)).collect(),
        Model3 {
            eos,
            mean_field: FIELD,
            reference_velocity: boost,
            field_scale: 1.,
        },
        |c| {
            let p: Vec3 =
                std::array::from_fn(|k| TAU * (c.generator.position[k] + c.centroid_offset[k]));
            let density = if matches!(mode, "field" | "uniform") {
                1.
            } else if nonlinear {
                1. + 0.68 * p[0].sin() + 0.16 * p[1].cos() + 0.08 * p[2].sin()
            } else if patch {
                1. + 0.25 * p[0].sin() * (PI * h).sin() / (PI * h)
            } else {
                1. + 0.18 * p[0].sin() * p[1].cos() + 0.09 * p[2].sin()
            };
            let mut velocity = boost;
            let mut potential = [0.; 3];
            if mode == "field" {
                potential[2] = 0.003 * p[0].sin();
            }
            if !patch {
                for k in 0..3 {
                    velocity[k] += 0.08 * p[(k + 1) % 3].sin() + 0.04 * p[k].sin();
                    potential[k] = 0.003 * p[(k + 1) % 3].cos();
                }
            }
            let gas = Primitive {
                velocity,
                density,
                pressure: 1.,
                magnetic: FIELD,
            };
            Ok(CellState3 {
                conserved: eos.conservative(gas)?.map(|x| x * c.volume),
                potential,
                phi: 0.,
            })
        },
    )?;
    let caps = sim
        .geometry()
        .cells()
        .iter()
        .map(|c| {
            if mode != "equal" && c.generator.position[0] < fast_edge {
                cap / 2.
            } else {
                cap
            }
        })
        .collect();
    let end = if patch {
        0.
    } else if nonlinear {
        16. * DT
    } else {
        4. * DT
    };
    let run = MovingSteps3::new(sim, motion, end, cap, 100_000)?.with_cell_step_caps(caps)?;
    AdaptiveSteps3::new(run, 77, 1326)
}

pub fn edit(run: &mut AdaptiveSteps3, window: usize) -> Result<Vec<CellEdit3>> {
    let mut masses = run
        .synchronized()
        .cells()
        .iter()
        .map(|s| s.conserved[0])
        .collect::<Vec<_>>();
    masses.sort_by(f64::total_cmp);
    let last = masses.len() - 1;
    // Each pair tests a mass-based refinement followed by coarsening
    // on the moved geometry. Thresholds deliberately isolate one cell.
    if window % 2 == 0 {
        run.adapt_mass(0., 0.5 * (masses[last - 1] + masses[last]), 1)
    } else {
        run.adapt_mass(0.5 * (masses[0] + masses[1]), f64::INFINITY, 1)
    }
}
