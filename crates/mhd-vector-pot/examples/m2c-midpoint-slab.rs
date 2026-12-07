//! A uniform periodic MHD slab with nonuniform, state-dependent mesh motion.
use mhd_core::{IdealGas, Primitive};
use mhd_vector_pot::moving3::{
    CellState3, CoupledMethods3, MagneticReconstruction3, Model3, PeriodicMhd3, Result,
    event::CertifiedEventLimits3,
    midpoint::{MeshMotionLaw3, MidpointObservation3, MidpointPath3},
};
use moving_mesh::three_d::{
    Boundary3, Domain3, Generator3, Image3,
    fit::SampleKey3,
    kinetic::{clock::DyadicClock3, contact::topology::FaceTopologyLimits3},
};
use std::io::{self, BufWriter, Write};

const END: f64 = 1. / 256.;
const PRIMITIVE_TOLERANCE: f64 = 1e-10;
const LIMITS: CertifiedEventLimits3 = CertifiedEventLimits3 {
    max_owner_images: 100_000,
    topology: FaceTopologyLimits3 {
        fraction_bits: 60,
        max_minors: 120_000,
        max_root_occurrences: 100_000,
        max_basis_checks: 50_000_000,
    },
    max_candidate_clouds: 64,
};

fn emit_state(out: &mut impl Write, macro_index: usize, state: &PeriodicMhd3) -> io::Result<()> {
    for (cell, gas) in state.geometry().cells().iter().zip(state.primitives()) {
        write!(
            out,
            "CELL {macro_index} {} {} {} {}",
            cell.generator.id.entity(),
            cell.generator.winding.0[0],
            cell.generator.winding.0[1],
            cell.generator.winding.0[2],
        )?;
        for value in [state.time()]
            .into_iter()
            .chain(cell.generator.position)
            .chain([cell.volume, gas.density, gas.pressure])
            .chain(gas.velocity)
            .chain(gas.magnetic)
        {
            write!(out, " {:016x}", value.to_bits())?;
        }
        writeln!(out)?;
    }
    Ok(())
}

fn emit_motion(
    out: &mut impl Write,
    macro_index: usize,
    observation: MidpointObservation3<'_>,
) -> io::Result<()> {
    match observation {
        MidpointObservation3::Prediction(prediction) => {
            for (i, generator) in prediction.generators.iter().enumerate() {
                write!(out, "MOTION {macro_index} {}", generator.id.entity())?;
                for value in generator
                    .position
                    .into_iter()
                    .chain([prediction.volumes[i]])
                    .chain(prediction.centroid_offsets[i])
                    .chain(prediction.initial_velocity[&generator.id])
                    .chain(prediction.frozen_velocity[&generator.id])
                {
                    write!(out, " {:016x}", value.to_bits())?;
                }
                writeln!(out)?;
                if let Some(velocity) = &prediction.endpoint_anchored_velocity {
                    write!(out, "CHORD {macro_index} {}", generator.id.entity())?;
                    for x in velocity[&generator.id] {
                        write!(out, " {:016x}", x.to_bits())?;
                    }
                    writeln!(out)?;
                }
            }
            out.flush()?;
        }
        MidpointObservation3::CertifiedPath(plan) => {
            writeln!(
                out,
                "CERTIFICATE {macro_index} {} {}",
                plan.witnesses().len(),
                plan.candidate_clouds()
            )?;
            out.flush()?;
        }
        MidpointObservation3::PhysicalStep { .. } => {}
    }
    Ok(())
}

fn run(steps: usize, diagnose_motion: bool, path: MidpointPath3) -> Result<()> {
    let columns = [1. / 16., 5. / 16., 11. / 16.];
    let transverse = [1. / 8., 3. / 8., 5. / 8.];
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1., 0.75, 0.75],
        boundary: Boundary3::Periodic,
    };
    let sites: Vec<_> = (0..27)
        .map(|i| Generator3 {
            id: SampleKey3::from_words(303, i as u64, Image3::ZERO).owner,
            position: [columns[i % 3], transverse[(i / 3) % 3], transverse[i / 9]],
            winding: Image3::ZERO,
        })
        .collect();
    let gas = Primitive {
        density: 1.,
        pressure: 0.5,
        velocity: [0.; 3],
        magnetic: [1.; 3],
    };
    let model = Model3 {
        eos: IdealGas::new(2.)?,
        mean_field: gas.magnetic,
        reference_velocity: gas.velocity,
        field_scale: 2.,
    };
    let mut sim = PeriodicMhd3::from_conserved_integrals_with_methods(
        domain,
        &sites,
        sites.iter().map(|g| (g.id, [0.; 3])).collect(),
        model,
        CoupledMethods3 {
            magnetic: MagneticReconstruction3::PeriodicMetric,
            ..CoupledMethods3::default()
        },
        |geometry, owner| {
            let volume = geometry.cell(owner)?.volume;
            Ok(CellState3 {
                conserved: model.eos.conservative(gas)?.map(|q| q * volume),
                potential: [0.; 3],
                phi: 0.,
            })
        },
    )?;
    let duration = END / steps as f64;
    let mut out = BufWriter::new(io::stdout().lock());
    writeln!(
        out,
        "m2c-midpoint-slab-v1 {} {steps} {:016x}",
        path.profile(),
        END.to_bits()
    )?;
    emit_state(&mut out, 0, &sim)?;
    for i in 1..=steps {
        let clock = DyadicClock3::new(sim.time(), duration, 1.)?;
        let report = sim.review_and_commit_midpoint_path(
            clock,
            LIMITS,
            MeshMotionLaw3::CentroidRegularized,
            path,
            |observation| {
                if diagnose_motion || path == MidpointPath3::RoundedEndpoint {
                    emit_motion(&mut out, i, observation)?;
                }
                Ok(())
            },
            |_, _, fine| {
                if fine.time() != i as f64 * duration
                    || !fine.primitives().iter().all(|q| {
                        q.magnetic
                            .into_iter()
                            .zip(gas.magnetic)
                            .chain(q.velocity.into_iter().zip(gas.velocity))
                            .chain([(q.pressure, gas.pressure), (q.density, gas.density)])
                            .all(|(value, expected)| {
                                (value - expected).abs() <= PRIMITIVE_TOLERANCE
                            })
                    })
                {
                    return Err("manufactured slab time or uniform state exceeded its gate".into());
                }
                Ok(())
            },
        )?;
        let [coarse, middle, fine] = report.physical.branches.map(|b| b.intervals);
        writeln!(out, "BRANCH {i} {coarse} {middle} {fine}")?;
        emit_state(&mut out, i, &sim)?;
        out.flush()?;
    }
    Ok(())
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let mut positional = args.as_slice();
    let diagnose_motion = positional
        .first()
        .is_some_and(|arg| arg == "--diagnose-motion");
    positional = &positional[usize::from(diagnose_motion)..];
    let path = if positional
        .first()
        .is_some_and(|arg| arg == "--rounded-endpoint-path")
    {
        positional = &positional[1..];
        MidpointPath3::RoundedEndpoint
    } else {
        MidpointPath3::PredictedVelocity
    };
    let [steps, threads] = positional else {
        return Err("usage: m2c-midpoint-slab [--diagnose-motion] [--rounded-endpoint-path] MACRO_STEPS THREADS".into());
    };
    let steps = steps.parse()?;
    if ![1, 2, 4, 8, 16].contains(&steps) {
        return Err("select one registered slab refinement".into());
    }
    moving_mesh::parallel::with_threads(threads.parse()?, || run(steps, diagnose_motion, path))?
}
