//! Periodic moving-volume controls. See benchmarks/m4/moving-bins.
use mhd_core::{IdealGas, Primitive};
use mhd_vector_pot::{
    benchmarks::oblique3::ObliqueWave3,
    moving3::{local_steps::MovingSteps3, *},
    operators3::independent_divergence,
};
use moving_mesh::three_d::{
    fit::{FitOrder3, SampleKey3},
    operator_mesh::OperatorMesh3,
    *,
};
use std::f64::consts::TAU;
use std::io::{BufWriter, Write};

const BUDGET: usize = 100_000;

fn initial(problem: &str, n: usize, boost: Vec3) -> Result<(PeriodicMhd3, MeshMotion3)> {
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary: Boundary3::Periodic,
    };
    let sites = (0..n.pow(3))
        .map(|i| {
            let position = [i % n, (i / n) % n, i / (n * n)].map(|j| (j as f64 + 0.5) / n as f64);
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
            (g.id, w)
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
        "free" => MeshMotion3::Prescribed,
        _ => return Err("expected wave, gas, cfl or free".into()),
    };
    let eos = IdealGas::new(5. / 3.)?;
    let mean_field = if problem == "free" {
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
        if problem != "free" {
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

fn snapshot(out: &mut impl Write, s: &PeriodicMhd3, boost: Vec3) -> Result<()> {
    let g = s.geometry();
    let mesh = OperatorMesh3::from_validated(g)?;
    let fits = (0..g.cells().len())
        .map(|i| mesh.fit(i, FitOrder3::Linear))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let div = independent_divergence(&mesh, s.field(), &fits)?;
    for (i, c) in g.cells().iter().enumerate() {
        let q = s.primitives()[i];
        let id = c.generator.id;
        let position = std::array::from_fn::<_, 3, _>(|k| {
            c.generator.position[k] + c.generator.winding.0[k] as f64 - s.time() * boost[k]
        });
        let velocity = std::array::from_fn::<_, 3, _>(|k| q.velocity[k] - boost[k]);
        write!(out, "CELL {}", id.entity())?;
        for x in position
            .into_iter()
            .chain([c.volume, q.density, q.pressure])
            .chain(velocity)
            .chain(q.magnetic)
            .chain([div.cell_ls[i], div.face_mean[i], div.face_limited[i]])
            .chain(c.centroid_offset)
            .chain(s.generator_velocities()[&id])
        {
            if !x.is_finite() {
                return Err("nonfinite moving snapshot".into());
            }
            write!(out, " {x:.17e}")?;
        }
        writeln!(out)?;
    }
    Ok(())
}

fn execute(problem: &str, mode: &str, n: usize, end: f64, count: usize, boost: Vec3) -> Result<()> {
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
                        cap / f64::from(1u32 << ((x * 4.) as u32))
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
    let mut out = BufWriter::new(std::io::stdout().lock());
    let mut resumed = false;
    let mut events = 0;
    while !run.is_finished() {
        let r = run.advance()?;
        let e = r.event;
        events += 1;
        if events > count * 256 {
            return Err("moving event count exceeded".into());
        }
        let pending = run.pending_cells();
        let [a, b, c, d] = e.cells_per_bin;
        let budget = e.budget.into_iter().map(f64::abs).fold(0., f64::max);
        writeln!(
            out,
            "TICK {:.17e} {} {} {a} {b} {c} {d} {} {} {} {} {} {} {} {} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e}",
            e.time,
            e.tick,
            e.ticks,
            e.committed_cells,
            e.committed_faces,
            e.committed_mixed_faces,
            e.sampled_faces,
            e.riemann_solves,
            r.restaging_solves,
            e.projections,
            pending,
            e.min_density,
            e.min_pressure,
            budget,
            e.projection_residual,
            r.max_gcl
        )?;
        if mode == "resume" && !resumed && pending > 0 {
            let bytes = run.checkpoint_bytes(b"moving-test")?;
            let (recovered, tag) = MovingSteps3::from_checkpoint(&bytes)?;
            if tag != b"moving-test" || bytes != recovered.checkpoint_bytes(&tag)? {
                return Err("moving record mismatch".into());
            }
            run = recovered;
            resumed = true;
        }
    }
    if mode == "resume" && !resumed {
        return Err("restart missed its pending ledger".into());
    }
    snapshot(&mut out, run.synchronized(), boost)?;
    out.flush()?;
    Ok(())
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [problem, mode, n, end, count, chart, threads] = args.as_slice() else {
        return Err("usage: moving-bins problem mode n end count rest|boost threads".into());
    };
    let n: usize = n.parse()?;
    let end: f64 = end.parse()?;
    let count: usize = count.parse()?;
    if !(4..=64).contains(&n) || count == 0 || count > 100_000 || end <= 0. {
        return Err("invalid moving sizes".into());
    }
    let boost = match chart.as_str() {
        "rest" => [0.; 3],
        "boost" => [1., -0.5, 0.25],
        _ => return Err("invalid chart".into()),
    };
    moving_mesh::parallel::with_threads(threads.parse()?, || {
        execute(problem, mode, n, end, count, boost)
    })?
}
