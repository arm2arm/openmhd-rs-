//! Short and one-crossing 3D advection controls for Springel, Mayer & Pakmor §6.9, Eqs. 109–110.
//! See benchmarks/m2/inclined-tube/PROTOCOL.md for the project choices.
use mhd_core::{IdealGas, dot};
use mhd_vector_pot::moving3::{
    CellMaterial3, CoupledMethods3, FaceReconstruction3, InductionCorrection3, Model3,
    PeriodicMhd3, Result,
};
use mhd_vector_pot::operators3::independent_divergence;
use moving_mesh::three_d::{
    Boundary3, Domain3, Generator3, Image3, Vec3,
    fit::FitOrder3,
    operator_mesh::{CellId, OperatorMesh3},
};
use std::io::{self, Write};

#[path = "inclined_tube/faces.rs"]
mod faces;
#[path = "inclined_tube/induction.rs"]
mod induction;

const N: u32 = 16;
const SHORT: usize = 64;
const CROSSING: usize = 1024;
const FLOW: Vec3 = [1., 1., 2.];
const BOOST: Vec3 = [2., -1., 0.5];
const SCALE: f64 = 1e-3;
const GAMMA: f64 = 5. / 3.; // Project C03 EOS, unspecified in §6.9.
const BOX: Domain3 = Domain3 {
    anchor: [0.; 3],
    width: [1., 1., 2.],
    boundary: Boundary3::Periodic,
};

fn potential([x, y, z]: Vec3) -> Vec3 {
    // Inverse of Eq. 109. Reduce x' in units of its period 2/sqrt(5).
    let phase = x + 0.5 * z;
    let xp = 2. * (phase - phase.round()) / 5_f64.sqrt();
    let radius = xp.hypot(y - y.round());
    let a = SCALE * (0.3 - radius).max(0.) / 5_f64.sqrt();
    [-a, 0., 2. * a]
}

fn initialize(n: u32, motion: &str, methods: CoupledMethods3) -> Result<PeriodicMhd3> {
    let (mesh, velocity) = match motion {
        "seed" | "fixed" => ([0.; 3], FLOW),
        "comoving" => (FLOW, FLOW),
        "boost" => (BOOST, std::array::from_fn(|k| FLOW[k] + BOOST[k])),
        _ => return Err("select seed, fixed, comoving or boost".into()),
    };
    let sites = (0..2 * n.pow(3))
        .map(|i| {
            let entity = format!("{:016x}{i:016x}", 609_u64).parse()?;
            Ok(Generator3 {
                id: CellId::new(entity),
                position: [i % n, (i / n) % n, i / (n * n)]
                    .map(|j| (f64::from(j) + 0.5) / f64::from(n)),
                winding: Image3::ZERO,
            })
        })
        .collect::<Result<Vec<_>>>()?;
    let velocities = sites.iter().map(|g| (g.id, mesh)).collect();
    let model = Model3 {
        eos: IdealGas::new(GAMMA)?,
        mean_field: [0.; 3],
        reference_velocity: velocity,
        field_scale: SCALE,
    };
    let [u, v, w] = velocity;
    let energy = 1. / (GAMMA - 1.) + 0.5 * dot(velocity, velocity);
    PeriodicMhd3::from_material_integrals_with_methods(
        BOX,
        &sites,
        (velocities, None),
        model,
        methods,
        |g, owner| {
            let cell = g.cell(owner)?;
            if cell.volume != f64::from(n).powi(-3) || cell.centroid_offset != [0.; 3] {
                return Err("expected regular cubic Voronoi cells".into());
            }
            // The constructor adds the energy of the discrete curl once.
            Ok(CellMaterial3 {
                gas_conserved: [1., u, v, w, energy].map(|q| cell.volume * q),
                potential: potential(cell.generator.position),
                phi: 0.,
            })
        },
    )
}

fn snapshot(out: &mut impl Write, sim: &PeriodicMhd3, step: usize) -> Result<()> {
    let geometry = sim.geometry();
    let mesh = OperatorMesh3::from_validated(geometry)?;
    let fits = (0..geometry.cells().len())
        .map(|i| mesh.fit(i, FitOrder3::Linear))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let div = independent_divergence(&mesh, sim.field(), &fits)?;
    writeln!(out, "FRAME {step} {:.17e}", sim.time())?;
    for (i, c) in geometry.cells().iter().enumerate() {
        let state = sim.cells()[i];
        let site = &c.generator;
        let center: Vec3 = std::array::from_fn(|k| {
            site.position[k] + c.centroid_offset[k] + BOX.width[k] * site.winding.0[k] as f64
        });
        write!(out, "C {}", site.id.entity().counter())?;
        for q in center
            .into_iter()
            .chain([c.volume])
            .chain(state.conserved)
            .chain(state.potential)
            .chain(sim.field()[i])
            .chain([div.cell_ls[i], div.face_mean[i], div.face_limited[i]])
            .chain([sim.primitives()[i].pressure])
        {
            write!(out, " {q:.17e}")?;
        }
        writeln!(out)?;
    }
    Ok(())
}

fn save_frame(step: usize, cadence: usize, full_rectangle: bool) -> bool {
    // At N = 32 keep the entire short history, then save at quarter crossings.
    step.is_multiple_of(cadence) || (full_rectangle && matches!(step, 64 | 128))
}

fn run(
    motion: &str,
    crossing: bool,
    experiment: Option<faces::Case>,
    rectangular: Option<u32>,
) -> Result<()> {
    let n = rectangular.unwrap_or(N);
    let mut methods = experiment.map_or_else(faces::baseline, |case| case.methods);
    if rectangular.is_some() {
        methods.correction = InductionCorrection3::RectangularResidual;
    }
    let mut sim = initialize(n, motion, methods)?;
    if sim.face_reconstruction() != methods.face || sim.induction_correction() != methods.correction
    {
        return Err("unmatched tube method".into());
    }
    let mut out = io::BufWriter::new(io::stdout().lock());
    let dt = 1. / (64. * f64::from(n));
    let (steps, cadence) = match (motion, crossing, experiment) {
        (_, _, None) if rectangular.is_some() => {
            if !sim.has_fourier_candidate() {
                return Err("missing rectangular Fourier plan".into());
            }
            if crossing {
                (64 * n as usize, 16 * n as usize)
            } else {
                (
                    if motion == "seed" { 0 } else { 4 * n as usize },
                    if n == 16 { 8 } else { 64 },
                )
            }
        }
        ("fixed", false, Some(case)) => (case.steps, SHORT),
        (_, _, Some(_)) => return Err("face comparison requires fixed generators".into()),
        ("seed", false, None) => (0, 8),
        ("seed", true, None) => return Err("seed has no crossing".into()),
        (_, false, None) => (SHORT, 8),
        (_, true, None) => (CROSSING, SHORT),
    };
    if rectangular.is_some() {
        writeln!(
            out,
            "INCLINED_RECTANGULAR_V1 {motion} {n} {steps} {dt:.17e}"
        )?;
    } else if let Some(case) = experiment {
        writeln!(out, "INCLINED_FACES_V1 {} {N} {steps} {dt:.17e}", case.name)?;
    } else {
        writeln!(out, "INCLINED_TUBE_V1 {motion} {N} {steps} {dt:.17e}")?;
    }
    snapshot(&mut out, &sim, 0)?;
    for step in 1..=steps {
        if dt > sim.timestep_limit() {
            return Err("registered step exceeds CFL limit".into());
        }
        let (report, jumps) = if let Some(case) = experiment {
            let first = faces::measure(sim.primitives())?;
            let old = case.audit.then(|| sim.field().to_vec());
            let (report, predictor) = sim.step_with_predictor(dt)?;
            if let Some(old) = old {
                induction::write(&mut out, step, 0, &old, &predictor.field, &report.predictor)?;
                induction::write(&mut out, step, 1, &old, sim.field(), &report.corrector)?;
            }
            (report, Some([first, faces::predicted(&predictor)?]))
        } else {
            (sim.step(dt)?, None)
        };
        for (stage, row) in [report.predictor, report.corrector].iter().enumerate() {
            writeln!(
                out,
                "S {step} {stage} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e}",
                row.min_density,
                row.min_pressure,
                dot(row.mean_field, row.mean_field).sqrt() / SCALE,
                row.max_gcl_residual,
                row.solve.true_residual
            )?;
            if rectangular.is_some() {
                writeln!(
                    out,
                    "F {step} {stage} {} {:.17e}",
                    row.solve.iterations, row.solve.rhs_norm
                )?;
            }
            if let Some(pair) = &jumps {
                let (jump, weight, count) = pair[stage];
                let fallback = report.face_reconstruction_fallbacks[stage];
                writeln!(
                    out,
                    "J {step} {stage} {jump:.17e} {weight:.17e} {count} {fallback}"
                )?;
            }
        }
        if save_frame(step, cadence, crossing && rectangular.is_some()) {
            snapshot(&mut out, &sim, step)?;
        }
    }
    writeln!(out, "END {steps}")?;
    out.flush()?;
    Ok(())
}

fn rectangle(motion: &str, n: &str) -> Result<u32> {
    match (motion, n) {
        ("fixed" | "comoving" | "boost" | "seed", "16" | "32") => {
            let n: u32 = n.parse()?;
            if 2 * (n as usize).pow(3)
                > moving_mesh::three_d::HalfSpaceOracle3::MAX_PRODUCT_GENERATORS
            {
                return Err(
                    "rebuild with --features moving-mesh/large-geometry-budget for this tube"
                        .into(),
                );
            }
            Ok(n)
        }
        _ => Err("expected rectangular seed|fixed|comoving|boost 16|32 THREADS".into()),
    }
}

fn crossing_grid(motion: &str, n: &str, threads: &str) -> Result<u32> {
    if !matches!(motion, "fixed" | "comoving" | "boost") || n != "32" || threads != "4" {
        return Err("expected rectangular-crossing fixed|comoving|boost 32 4".into());
    }
    rectangle(motion, n)
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    if let [verb, motion, n, threads] = args.as_slice()
        && matches!(verb.as_str(), "rectangular" | "rectangular-crossing")
    {
        let crossing = verb == "rectangular-crossing";
        let n = if crossing {
            crossing_grid(motion, n, threads)?
        } else {
            rectangle(motion, n)?
        };
        return moving_mesh::parallel::with_threads(threads.parse()?, || {
            run(motion, crossing, None, Some(n))
        })?;
    }
    if let [verb, name, steps, threads] = args.as_slice()
        && matches!(verb.as_str(), "faces" | "faces-audit")
    {
        let mut case = faces::Case::parse(name, steps)?;
        case.audit = verb == "faces-audit";
        return moving_mesh::parallel::with_threads(threads.parse()?, || {
            run("fixed", false, Some(case), None)
        })?;
    }
    let (motion, threads, crossing) = match args.as_slice() {
        [motion, threads] => (motion, threads, false),
        [motion, threads, flag] if flag == "--crossing" => (motion, threads, true),
        _ => return Err("expected seed|fixed|comoving|boost THREADS [--crossing] or faces|faces-audit PROFILE 64|512 THREADS".into()),
    };
    moving_mesh::parallel::with_threads(threads.parse()?, || run(motion, crossing, None, None))?
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn full_rectangular_output_times() {
        let frames: Vec<_> = (0..=2048).filter(|&j| save_frame(j, 512, true)).collect();
        assert_eq!(frames, [0, 64, 128, 512, 1024, 1536, 2048]);
        for cadence in [8, 64] {
            for step in 0..=1024 {
                assert_eq!(save_frame(step, cadence, false), step % cadence == 0);
            }
        }
    }

    #[test]
    fn full_rectangular_crossing_inputs() {
        let large = moving_mesh::three_d::HalfSpaceOracle3::MAX_PRODUCT_GENERATORS >= 65_536;
        for motion in ["fixed", "comoving", "boost"] {
            assert_eq!(crossing_grid(motion, "32", "4").is_ok(), large);
        }
        for (motion, n, threads) in [
            ("seed", "32", "4"),
            ("fixed", "16", "4"),
            ("boost", "32", "1"),
            ("moving", "32", "4"),
        ] {
            assert!(crossing_grid(motion, n, threads).is_err());
        }
    }

    #[test]
    fn registered_rectangular_inputs() {
        for motion in ["fixed", "comoving", "boost", "seed"] {
            assert_eq!(rectangle(motion, "16").unwrap(), 16);
        }
        for (motion, n) in [
            ("fixed", "8"),
            ("moving", "16"),
            ("seed", "64"),
            ("boost", "016"),
        ] {
            assert!(rectangle(motion, n).is_err());
        }
    }

    #[test]
    fn tube_checks_compiled_geometry_capacity() {
        let large = moving_mesh::three_d::HalfSpaceOracle3::MAX_PRODUCT_GENERATORS >= 65_536;
        for motion in ["fixed", "comoving", "boost", "seed"] {
            let result = rectangle(motion, "32");
            if large {
                assert_eq!(result.unwrap(), 32);
            } else {
                assert!(
                    result
                        .unwrap_err()
                        .to_string()
                        .contains("large-geometry-budget")
                );
            }
        }
    }

    #[test]
    fn tube_periods_axis_and_return() {
        let x = [0.125, 0.0625, 0.25];
        let a = potential(x);
        assert!(a[0] < 0.);
        assert_eq!(a[2], -2. * a[0]);
        for offset in [
            [1., 0., 0.],
            [0., 1., 0.],
            [0., 0., 2.],
            [-0.125, 0., 0.25],
            FLOW,
        ] {
            assert_eq!(potential(std::array::from_fn(|k| x[k] + offset[k])), a);
        }
        assert_eq!(potential([0., 0.5, 0.]), [0.; 3]);
    }

    #[test]
    fn tube_curl_has_azimuthal_orientation() {
        let dx = 1e-6;
        let slope = |i, j, x: Vec3| {
            let mut plus = x;
            let mut minus = x;
            plus[i] += dx;
            minus[i] -= dx;
            (potential(plus)[j] - potential(minus)[j]) / (2. * dx)
        };
        // At y'=0 and positive x' the curl points in +y.
        let x = [0.125, 0., 0.];
        assert!((slope(2, 0, x) - slope(0, 2, x) - SCALE).abs() < 1e-12);
    }
}
