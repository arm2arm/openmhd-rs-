//! Planar density diagnostics on moving periodic 3D Voronoi products.
//! See benchmarks/m2/planar-motion/README.md for the two reference solutions.
use mhd_core::{Conservative, IdealGas, Primitive};
use mhd_vector_pot::moving3::{
    CellState3, CoupledMethods3, MagneticReconstruction3, Model3, PeriodicMhd3, Result,
    midpoint::MeshMotionLaw3,
};
use moving_mesh::three_d::{
    Boundary3, Domain3, Generator3, Image3, fit::SampleKey3, kinetic::clock::DyadicClock3,
};
use std::f64::consts::TAU;

const GAMMA: f64 = 1.4;
const GUIDE: [f64; 3] = [0.125, 0., 0.];
const SIDE: usize = 4;
const TOL: f64 = 1e-10;

#[derive(Clone, Copy, PartialEq)]
enum Problem {
    Wave,
    Sod,
}

impl Problem {
    fn state(self, x: f64) -> Primitive {
        let (density, pressure, u) = match self {
            Self::Wave => {
                let u = 0.1 * (TAU * x).sin();
                let c = 1. + 0.5 * (GAMMA - 1.) * u;
                let rho = c.powf(2. / (GAMMA - 1.));
                (rho, rho.powf(GAMMA) / GAMMA, u)
            }
            Self::Sod if (0.25..0.75).contains(&x) => (1., 1., 0.),
            Self::Sod => (0.125, 0.1, 0.),
        };
        Primitive {
            density,
            pressure,
            velocity: [u, 0., 0.],
            magnetic: GUIDE,
        }
    }

    fn duration(self) -> f64 {
        match self {
            Self::Wave => 0.125,
            Self::Sod => 0.0625,
        }
    }

    // Four-node Gauss-Legendre on the actual Voronoi interval. Initial
    // discontinuities align with faces even with the alternating offset.
    fn average(self, eos: IdealGas, center: f64, width: f64) -> Result<Conservative> {
        let mut mean = [0.; 5];
        for (node, weight) in [
            (0.3399810435848563, 0.6521451548625461),
            (0.8611363115940526, 0.34785484513745385),
        ] {
            for sign in [-1., 1.] {
                let point = self.state(center + sign * 0.5 * width * node);
                for (sum, value) in mean.iter_mut().zip(eos.conservative(point)?) {
                    *sum += 0.5 * weight * value;
                }
            }
        }
        Ok(mean)
    }
}

fn initial(problem: Problem, n: usize, magnetic: MagneticReconstruction3) -> Result<PeriodicMhd3> {
    let h = 1. / n as f64;
    let planes: Vec<_> = (0..n)
        .map(|id| {
            let dx = if id % 2 == 0 { 0.08 } else { -0.08 };
            (0.5 + id as f64 + dx) * h
        })
        .collect();
    with_planes(problem, &planes, magnetic)
}

fn with_planes(
    problem: Problem,
    planes: &[f64],
    magnetic: MagneticReconstruction3,
) -> Result<PeriodicMhd3> {
    let n = planes.len();
    let h = 1. / n as f64;
    let length = SIDE as f64 * h;
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1., length, length],
        boundary: Boundary3::Periodic,
    };
    let sites: Vec<_> = (0..n * SIDE * SIDE)
        .map(|id| Generator3 {
            id: SampleKey3::from_words(304, id as u64, Image3::ZERO).owner,
            position: [
                planes[id % n],
                (0.5 + (id / n % SIDE) as f64) * h,
                (0.5 + (id / n / SIDE) as f64) * h,
            ],
            winding: Image3::ZERO,
        })
        .collect();
    let model = Model3 {
        eos: IdealGas::new(GAMMA)?,
        mean_field: GUIDE,
        reference_velocity: [0.; 3],
        field_scale: 1.,
    };
    PeriodicMhd3::from_conserved_integrals_with_methods(
        domain,
        &sites,
        sites.iter().map(|g| (g.id, [0.; 3])).collect(),
        model,
        CoupledMethods3 {
            magnetic,
            ..CoupledMethods3::default()
        },
        |geometry, owner| {
            let c = geometry.cell(owner)?;
            let center = c.generator.position[0] + c.centroid_offset[0];
            let u = problem.average(model.eos, center, c.volume / (h * h))?;
            Ok(CellState3 {
                conserved: u.map(|q| q * c.volume),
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

// Emit one copy of each plane after checking the other transverse copies.
// Winding is measured in box lengths, and the x period is unity.
fn sample(sim: &PeriodicMhd3, n: usize, step: usize, emit: bool) -> Result<()> {
    for (j, (c, q)) in sim
        .geometry()
        .cells()
        .iter()
        .zip(sim.primitives())
        .enumerate()
    {
        let i = j % n;
        let copy = sim.primitives()[i];
        let g = c.generator;
        if g.id != SampleKey3::from_words(304, j as u64, Image3::ZERO).owner
            || g.position[0] != sim.geometry().cells()[i].generator.position[0]
            || (q.density - copy.density).abs() > TOL
            || (q.pressure - copy.pressure).abs() > TOL
            || (q.velocity[0] - copy.velocity[0]).abs() > TOL
            || q.velocity[1].abs().max(q.velocity[2].abs()) > TOL
            || q.magnetic
                .into_iter()
                .zip(GUIDE)
                .any(|(b, b0)| (b - b0).abs() > TOL)
        {
            return Err("lost planar symmetry or constant axial guide field".into());
        }
        if j < n && emit {
            let x = g.position[0] + g.winding.0[0] as f64;
            let center = x + c.centroid_offset[0];
            let width = c.volume * (n * n) as f64;
            println!(
                "cell {step} {} {i} {x} {center} {width} {} {} {}",
                sim.time(),
                q.density,
                q.pressure,
                q.velocity[0]
            );
        }
    }
    Ok(())
}

fn run(problem: Problem, n: usize, law: MeshMotionLaw3) -> Result<()> {
    let mut sim = initial(problem, n, MagneticReconstruction3::PeriodicMetricCubicWide)?;
    let start = totals(&sim);
    let steps = 8 * n;
    let dt = problem.duration() / steps as f64;
    sample(&sim, n, 0, true)?;
    for step in 1..=steps {
        let clock = DyadicClock3::new(sim.time(), dt, 1.)?;
        let (mid, update) = sim.step_planar_midpoint(clock, law)?;
        let mut rho = mid.min_density;
        let mut pressure = mid.min_pressure;
        let mut gcl = mid.max_gcl_residual;
        let mut solve = mid.solve.true_residual;
        for stage in [&update.predictor, &update.corrector] {
            rho = rho.min(stage.min_density);
            pressure = pressure.min(stage.min_pressure);
            gcl = gcl.max(stage.max_gcl_residual);
            solve = solve.max(stage.solve.true_residual);
        }
        audit(&sim, n, step, start, [rho, pressure, gcl, solve])?;
    }
    if sim.time() != problem.duration() {
        return Err("incorrect end time".into());
    }
    Ok(())
}

fn audit(
    sim: &PeriodicMhd3,
    n: usize,
    step: usize,
    start: Conservative,
    [rho, pressure, gcl, solve]: [f64; 4],
) -> Result<()> {
    let steps = 8 * n;
    let current = totals(sim);
    let budget: [f64; 5] =
        std::array::from_fn(|i| (current[i] - start[i]).abs() / start[if i == 4 { 4 } else { 0 }]);
    let momentum = budget[1].max(budget[2]).max(budget[3]);
    if budget.iter().any(|e| !e.is_finite() || *e > TOL) || rho <= 0. || pressure <= 0. || gcl > TOL
    {
        return Err("planar budget, positivity or geometry violation".into());
    }
    let field = sim
        .primitives()
        .iter()
        .flat_map(|q| q.magnetic.into_iter().zip(GUIDE))
        .map(|(b, b0)| (b - b0).abs())
        .fold(0., f64::max);
    println!(
        "audit {step} {} {rho} {pressure} {gcl} {solve} {} {momentum} {} {field}",
        sim.time(),
        budget[0],
        budget[4]
    );
    sample(sim, n, step, step.is_multiple_of(steps / 32))
}

#[path = "planar_motion/bins.rs"]
mod bins;

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    if args.len() != 4 {
        return Err("usage: m2c-planar-motion wave|sod N centroid|fluid|lloyd-equal|lloyd-mixed|lloyd-resume THREADS".into());
    }
    let problem = match args[0].as_str() {
        "wave" => Problem::Wave,
        "sod" => Problem::Sod,
        _ => return Err("unknown problem".into()),
    };
    let n: usize = args[1].parse()?;
    if !matches!(n, 8 | 16 | 32 | 64 | 128) {
        return Err("unsupported axial size".into());
    }
    if let Some(mode) = args[2].strip_prefix("lloyd-") {
        return moving_mesh::parallel::with_threads(args[3].parse()?, || {
            bins::run(problem, n, mode)
        })?;
    }
    let law = match args[2].as_str() {
        "centroid" => MeshMotionLaw3::CentroidRegularized,
        "fluid" => MeshMotionLaw3::FluidFollowingControl,
        _ => return Err("unknown motion".into()),
    };
    moving_mesh::parallel::with_threads(args[3].parse()?, || run(problem, n, law))?
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn four_widths_retain_transverse_cubic_information_in_compressed_cells() -> Result<()> {
        // With x width h/2 and transverse spacing h, 2.5 V^(1/3) < 2 h.
        // On the surviving transverse rows y^3 = h^2 y (and similarly z).
        let planes = [0.5, 1.5, 2.5, 3., 3.5, 4.5, 5.75, 7.].map(|x| x / 8.);
        let narrow = with_planes(
            Problem::Wave,
            &planes,
            MagneticReconstruction3::PeriodicMetricCubic,
        );
        let error = narrow.err().ok_or("lost cubic rank was not detected")?;
        use moving_mesh::three_d::fit::FitError3;
        assert!(
            matches!(
                error.downcast_ref::<FitError3>(),
                Some(
                    FitError3::RankDeficient
                        | FitError3::PeriodicFitDecisionUnresolved
                        | FitError3::IllConditioned
                )
            ),
            "{error}"
        );
        let mut sim = with_planes(
            Problem::Wave,
            &planes,
            MagneticReconstruction3::PeriodicMetricCubicWide,
        )?;
        sim.step_planar_midpoint(
            DyadicClock3::new(0., 1. / 2048., 1.)?,
            MeshMotionLaw3::CentroidRegularized,
        )?;
        let bytes = sim.checkpoint_bytes(b"compressed")?;
        let (resumed, tag) = PeriodicMhd3::from_checkpoint(&bytes)?;
        assert_eq!(
            resumed.magnetic_reconstruction(),
            MagneticReconstruction3::PeriodicMetricCubicWide
        );
        assert_eq!(tag, b"compressed");
        assert_eq!(bytes, resumed.checkpoint_bytes(&tag)?);
        Ok(())
    }

    #[test]
    fn changing_quadratic_support_rejects_the_step_without_moving_cells() -> Result<()> {
        let mut sim = initial(Problem::Sod, 8, MagneticReconstruction3::PeriodicMetric)?;
        let before = sim.checkpoint_bytes(b"planar quadratic")?;
        let clock = DyadicClock3::new(0., Problem::Sod.duration() / 64., 1.)?;
        let failure = sim
            .step_planar_midpoint(clock, MeshMotionLaw3::CentroidRegularized)
            .unwrap_err();
        assert_eq!(
            failure.to_string(),
            "quadratic fit support changed on smooth path"
        );
        assert_eq!(sim.checkpoint_bytes(b"planar quadratic")?, before);
        Ok(())
    }

    #[test]
    fn displaced_sites_keep_sod_faces_and_respond_to_the_pressure_jump() -> Result<()> {
        let mut sim = initial(
            Problem::Sod,
            8,
            MagneticReconstruction3::PeriodicMetricCubicWide,
        )?;
        for (i, (c, q)) in sim
            .geometry()
            .cells()
            .iter()
            .zip(sim.primitives())
            .take(8)
            .enumerate()
        {
            assert!(
                (c.generator.position[0] + c.centroid_offset[0] - (i as f64 + 0.5) / 8.).abs()
                    < 1e-14
            );
            assert!((q.density - Problem::Sod.state((i as f64 + 0.5) / 8.).density).abs() < 1e-14);
        }
        let dt = Problem::Sod.duration() / 64.;
        let (mid, _) = sim.step_planar_midpoint(
            DyadicClock3::new(0., dt, 1.)?,
            MeshMotionLaw3::CentroidRegularized,
        )?;
        assert!(mid.initial_velocity.values().any(|v| v[0].abs() > 1e-3));
        assert!(sim.primitives().iter().any(|q| q.velocity[0] > 1e-4));
        sample(&sim, 8, 1, false)
    }
}
