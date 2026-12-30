//! Perpendicular collision on actual 3D periodic Voronoi products.
//! The exact jump is a separate control and never enters the time update.
//! See benchmarks/m2/planar-motion/perpendicular/PROTOCOL.md.
use mhd_core::{Conservative, IdealGas, Primitive};
use mhd_vector_pot::{
    moving3::{
        CellState3, CoupledMethods3, MagneticReconstruction3, Model3, PeriodicMhd3, Result,
        midpoint::MeshMotionLaw3,
    },
    operators3::independent_divergences,
};
use moving_mesh::three_d::{
    Boundary3, Domain3, Generator3, Image3, fit::SampleKey3, kinetic::clock::DyadicClock3,
};

const SIDE: usize = 4;
const GAMMA: f64 = 5. / 3.;
const B: f64 = 0.8;
const TIME: f64 = 3. / 32.;
const TOL: f64 = 1e-10;

#[test]
fn jump() {
    // Bisect the specific energy flux difference in the right shock frame.
    let mut lo = 1.;
    let mut hi = 2.;
    let star = |s: f64| {
        let r = (1. + s) / s;
        let p = 0.6 + (1. + s) + 0.5 * B * B * (1. - r * r);
        [r, p, r * B]
    };
    let enthalpy = |r: f64, p: f64, b: f64, u: f64| u * u / 2. + (2.5 * p + b * b) / r;
    for _ in 0..64 {
        let s = 0.5 * (lo + hi);
        let [r, p, b] = star(s);
        if enthalpy(1., 0.6, B, 1. + s) > enthalpy(r, p, b, s) {
            lo = s;
        } else {
            hi = s;
        }
    }
    let s = (lo + hi) / 2.;
    let [r, p, b] = star(s);
    assert!(r > 1. && p > 0.6 * r.powf(GAMMA));
    assert!(1. + s > (GAMMA * 0.6 + B * B).sqrt() && s < ((GAMMA * p + b * b) / r).sqrt());
    let flux = |r: f64, p: f64, b: f64, u: f64| {
        [
            r * u,
            r * u * u + p + 0.5 * b * b,
            u * (0.5 * r * u * u + GAMMA * p / (GAMMA - 1.) + b * b),
            u * b,
        ]
    };
    let before = flux(1., 0.6, B, 1. + s);
    for (a, c) in before.into_iter().zip(flux(r, p, b, s)) {
        assert!((a - c).abs() < 1e-12);
    }
    println!("JUMP {s:.16e} {r:.16e} {p:.16e} {b:.16e}");
}

#[derive(Clone, Copy, Debug, PartialEq)]
enum Motion {
    Fixed,
    Moving,
}

#[derive(Clone, Copy, Debug, PartialEq)]
enum Trial {
    Uniform,
    Probe,
    Shock,
}

fn state(x: f64, trial: Trial) -> Primitive {
    let u = if trial == Trial::Uniform {
        0.25
    } else if x < 0.5 {
        1.
    } else {
        -1.
    };
    Primitive {
        density: 1.,
        pressure: 0.6,
        velocity: [u, 0., 0.],
        magnetic: [0., 0., B],
    }
}

fn collision(n: usize, trial: Trial) -> Result<PeriodicMhd3> {
    let h = 1. / n as f64;
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1., SIDE as f64 * h, SIDE as f64 * h],
        boundary: Boundary3::Periodic,
    };
    let sites: Vec<_> = (0..n * SIDE * SIDE)
        .map(|id| {
            let dx = if id % 2 == 0 { 0.08 } else { -0.08 };
            Generator3 {
                id: SampleKey3::from_words(612, id as u64, Image3::ZERO).owner,
                winding: Image3::ZERO,
                position: [
                    (0.5 + (id % n) as f64 + dx) * h,
                    (0.5 + (id / n % SIDE) as f64) * h,
                    (0.5 + (id / n / SIDE) as f64) * h,
                ],
            }
        })
        .collect();
    let model = Model3 {
        eos: IdealGas::new(GAMMA)?,
        mean_field: [0., 0., B],
        reference_velocity: [0.; 3],
        field_scale: B,
    };
    PeriodicMhd3::from_conserved_integrals_with_methods(
        domain,
        &sites,
        sites.iter().map(|g| (g.id, [0.; 3])).collect(),
        model,
        CoupledMethods3 {
            magnetic: MagneticReconstruction3::PeriodicMetricCubicWide,
            ..Default::default()
        },
        |g, owner| {
            let cell = g.cell(owner)?;
            let gas = state(cell.generator.position[0], trial);
            let u = model.eos.conservative(gas)?;
            Ok(CellState3 {
                conserved: u.map(|x| x * cell.volume),
                potential: [0.; 3],
                phi: 0.,
            })
        },
    )
}

fn totals(sim: &PeriodicMhd3) -> Conservative {
    sim.cells().iter().fold([0.; 5], |sum, c| {
        std::array::from_fn(|i| sum[i] + c.conserved[i])
    })
}

#[derive(Default)]
struct Stages {
    rho: f64,
    p: f64,
    gcl: f64,
    solve: f64,
}

impl Stages {
    fn include(&mut self, density: f64, pressure: f64, geometry: f64, solver: f64) -> Result<()> {
        if !(density > 0. && pressure > 0.)
            || ![density, pressure, geometry, solver]
                .into_iter()
                .all(f64::is_finite)
        {
            return Err("invalid stage minima or residuals".into());
        }
        self.rho = self.rho.min(density);
        self.p = self.p.min(pressure);
        self.gcl = self.gcl.max(geometry.abs());
        self.solve = self.solve.max(solver.abs());
        Ok(())
    }
}

fn advance(sim: &mut PeriodicMhd3, motion: Motion, dt: f64) -> Result<Stages> {
    let mut stages = Stages {
        rho: f64::INFINITY,
        p: f64::INFINITY,
        ..Default::default()
    };
    let update = match motion {
        Motion::Fixed => sim.step(dt)?,
        Motion::Moving => {
            let clock = DyadicClock3::new(sim.time(), dt, 1.)?;
            let (mid, update) =
                sim.step_planar_midpoint(clock, MeshMotionLaw3::CentroidRegularized)?;
            stages.include(
                mid.min_density,
                mid.min_pressure,
                mid.max_gcl_residual,
                mid.solve.true_residual,
            )?;
            update
        }
    };
    for s in [&update.predictor, &update.corrector] {
        stages.include(
            s.min_density,
            s.min_pressure,
            s.max_gcl_residual,
            s.solve.true_residual,
        )?;
    }
    Ok(stages)
}

fn components(q: Primitive) -> [f64; 8] {
    let [u, v, w] = q.velocity;
    let [x, y, z] = q.magnetic;
    [q.density, q.pressure, u, v, w, x, y, z]
}

fn audit(
    sim: &PeriodicMhd3,
    n: usize,
    trial: Trial,
    step: usize,
    initial: Conservative,
    mut stages: Stages,
    emit: bool,
) -> Result<()> {
    let h = 1. / n as f64;
    let geometry = sim.geometry();
    let divergence = independent_divergences(geometry, &[sim.field()])?
        .pop()
        .ok_or("missing divergence")?;
    let mut extrema = [0.0_f64; 3];
    let mut mean = [0.; 3];
    let mut symmetry = 0.0_f64;
    let mut peak = f64::NEG_INFINITY;
    let mut volume = 0.;
    let mut uniform = 0.0_f64;
    let mut faces = 0.0_f64;
    for (j, (c, q)) in geometry.cells().iter().zip(sim.primitives()).enumerate() {
        let i = j % n;
        let g = c.generator;
        if g.id != SampleKey3::from_words(612, j as u64, Image3::ZERO).owner
            || !(c.volume.is_finite() && c.volume > 0.)
        {
            return Err("lost owner or positive cell volume".into());
        }
        let x = g.position[0] + g.winding.0[0] as f64;
        let center = x + c.centroid_offset[0];
        let width = c.volume / (h * h);
        let first = &geometry.cells()[i];
        let x0 = first.generator.position[0] + first.generator.winding.0[0] as f64;
        symmetry = symmetry
            .max((x - x0).abs())
            .max((c.volume - first.volume).abs() / c.volume);
        for (k, (value, other)) in components(*q)
            .into_iter()
            .zip(components(sim.primitives()[i]))
            .enumerate()
        {
            if !value.is_finite() {
                return Err("nonfinite primitive".into());
            }
            symmetry = symmetry.max((value - other).abs());
            if (3..=6).contains(&k) {
                symmetry = symmetry.max(value.abs());
            }
            if step == 0 || trial == Trial::Uniform {
                uniform = uniform.max((value - components(state(x, trial))[k]).abs());
            }
        }
        if step == 0 {
            faces = faces
                .max((center - 0.5 * width - i as f64 * h).abs())
                .max((width - h).abs());
        }
        stages.include(q.density, q.pressure, 0., 0.)?;
        for (v, d) in extrema.iter_mut().zip([
            divergence.cell_ls[j],
            divergence.face_mean[j],
            divergence.face_limited[j],
        ]) {
            if !d.is_finite() {
                return Err("nonfinite divergence".into());
            }
            *v = v.max(c.volume.cbrt() * d.abs() / B);
        }
        for (a, field) in mean.iter_mut().zip(q.magnetic) {
            *a += field * c.volume;
        }
        volume += c.volume;
        peak = peak.max(q.magnetic[2]);
        if emit && j < n {
            let energy = sim.cells()[j].conserved[4] / c.volume;
            print!("CELL {step} {i}");
            for v in [x, center, width]
                .into_iter()
                .chain(components(*q))
                .chain([energy])
            {
                print!(" {v:.16e}");
            }
            println!();
        }
    }
    let field = mean
        .into_iter()
        .zip([0., 0., B])
        .map(|(a, b)| (a / volume - b).abs())
        .fold(0., f64::max);
    let box_error = (volume / (SIDE as f64 * h).powi(2) - 1.).abs();
    let current = totals(sim);
    let budget: [f64; 5] =
        std::array::from_fn(|k| (current[k] - initial[k]) / initial[if k == 4 { 4 } else { 0 }]);
    print!("AUDIT {step}");
    for x in [
        sim.time(),
        stages.rho,
        stages.p,
        stages.gcl,
        stages.solve,
        box_error,
        faces,
        uniform,
        symmetry,
        field,
        peak,
    ]
    .into_iter()
    .chain(budget)
    .chain(extrema)
    {
        print!(" {x:.16e}");
    }
    println!();
    if stages.solve > 1e-9
        || budget
            .into_iter()
            .chain(extrema)
            .chain([stages.gcl, box_error, faces, uniform, symmetry, field])
            .any(|v| !v.is_finite() || v.abs() > TOL)
    {
        return Err("perpendicular budget, symmetry, field or geometry gate".into());
    }
    if step == 4 && trial != Trial::Uniform && peak <= B + 1e-5 {
        return Err("no magnetic amplification at the collision".into());
    }
    Ok(())
}

fn execute(motion: Motion, trial: Trial, n: usize) -> Result<()> {
    let mut sim = collision(n, trial)?;
    let dt = TIME / (8 * n) as f64;
    let steps = if trial == Trial::Shock { 8 * n } else { 4 };
    let start = totals(&sim);
    let tag = b"perpendicular-shock";
    let mut replay = None;
    println!("START {trial:?} {motion:?} {n} {steps} {dt:.16e}");
    let first = Stages {
        rho: f64::INFINITY,
        p: f64::INFINITY,
        ..Default::default()
    };
    audit(&sim, n, trial, 0, start, first, true)?;
    for index in 1..=steps {
        let interval = advance(&mut sim, motion, dt).inspect_err(|error| {
            println!("STOP {index} {:.16e} {error}", sim.time());
        })?;
        let emit = trial != Trial::Shock || index.is_multiple_of(n);
        audit(&sim, n, trial, index, start, interval, emit)?;
        if trial == Trial::Probe {
            if index == 1 {
                let bytes = sim.checkpoint_bytes(tag)?;
                let (restart, label) = PeriodicMhd3::from_checkpoint(&bytes)?;
                assert_eq!(tag.as_slice(), label.as_slice());
                assert!(restart.checkpoint_bytes(tag)? == bytes);
                replay = Some(restart);
            } else {
                let restored = replay.as_mut().unwrap();
                advance(restored, motion, dt)?;
                assert!(sim.checkpoint_bytes(tag)? == restored.checkpoint_bytes(tag)?);
            }
            println!("RESTART {index}");
        }
    }
    assert_eq!(sim.time(), dt * steps as f64);
    Ok(())
}

#[test]
#[ignore = "independent REANA job per registered case"]
fn perpendicular() -> Result<()> {
    let motion = match std::env::var("MOTION")?.as_str() {
        "fixed" => Motion::Fixed,
        "moving" => Motion::Moving,
        _ => return Err("unregistered motion".into()),
    };
    let trial = match std::env::var("CASE")?.as_str() {
        "uniform" => Trial::Uniform,
        "probe" => Trial::Probe,
        "shock" => Trial::Shock,
        _ => return Err("unregistered trial".into()),
    };
    let n = std::env::var("PLANES")?.parse()?;
    assert!(n == 16 || (trial == Trial::Shock && matches!(n, 32 | 64)));
    moving_mesh::parallel::with_threads(4, || execute(motion, trial, n))?
}
