use super::{
    DualEnergy, EvolutionCase, Fixture, FluxProfile, InductionCorrection3, Motion,
    PATH_IMAGE_BUDGET, Result, Segment, Targets, checkpoint_digest, initialize_case,
    publish_checkpoint, words, write_endpoint,
};
use mhd_vector_pot::moving3::local_steps::{LocalQuadrature3, LocalSteps3};
use std::{fs, io::Write, time::Instant};

pub(super) const OPTION: &str = "--mhd-local-steps-v1";
pub(super) const SPLIT: &str = "--half-box-clocks-v1";

pub(super) fn quadrature(
    args: &[String],
    drift_local: bool,
) -> Result<(LocalQuadrature3, &[String])> {
    let rule = match args.first().map(String::as_str) {
        Some("--shared-stages-v1") => LocalQuadrature3::SharedStages,
        Some("--wide-shared-stages-v1") => LocalQuadrature3::SharedStagesWide,
        _ => return Ok((LocalQuadrature3::Midpoint, args)),
    };
    if !drift_local {
        return Err("shared stages require local Drift clocks".into());
    }
    Ok((rule, &args[1..]))
}

fn schema(case: &EvolutionCase<'_>, split: bool, rule: LocalQuadrature3) -> Result<&'static str> {
    if rule != LocalQuadrature3::Midpoint {
        if case.face != FluxProfile::Drift || case.dual {
            return Err("shared stages require total-energy Drift".into());
        }
        return match (rule, split) {
            (LocalQuadrature3::SharedStages, false) => Ok("openmhd-c03-drift-shared-stages-v1"),
            (LocalQuadrature3::SharedStages, true) => {
                Ok("openmhd-c03-drift-shared-stages-half-box-v1")
            }
            (LocalQuadrature3::SharedStagesWide, false) => {
                Ok("openmhd-c03-drift-wide-shared-stages-v1")
            }
            _ => Err("wide shared stages require automatic clocks".into()),
        };
    }
    match (case.face, case.dual, split) {
        (FluxProfile::Compact, _, false) => Ok("openmhd-c03-mhd-local-steps-v1"),
        (FluxProfile::Drift, false, false) => Ok("openmhd-c03-drift-local-steps-v1"),
        (FluxProfile::Drift, false, true) => Ok("openmhd-c03-drift-half-box-clocks-v1"),
        _ => Err("unsupported combination of face method, clock law and dual energy".into()),
    }
}

fn cell_cap(x: f64, cap: f64, split: bool) -> f64 {
    if !split {
        f64::INFINITY
    } else if x < 0.5 {
        0.5 * cap
    } else {
        cap
    }
}

pub(super) fn profile_timer() -> Option<Instant> {
    std::env::var_os("OPENMHD_M4_TIMING").map(|_| Instant::now())
}

pub(super) fn profile_elapsed(timer: Option<Instant>) {
    if let Some(start) = timer {
        eprintln!("M4_TIMING {:.9}", start.elapsed().as_secs_f64());
    }
}

pub(super) fn evolve(
    out: &mut impl Write,
    case: &EvolutionCase<'_>,
    segment: Option<Segment<'_>>,
    split: bool,
    rule: LocalQuadrature3,
) -> Result<()> {
    let schema = schema(case, split, rule)?;
    if case.audit || case.watch.is_some() {
        return Err(
            "MHD local stepping has its own event trace and requires evolve, segment or resume"
                .into(),
        );
    }
    let prescribed = match case.motion {
        "fixed" => Motion::Fixed,
        "rigid-rest" => Motion::RigidRest,
        _ => return Err(
            "--mhd-local-steps-v1 supports fixed or rigid-rest motion. Deforming motion, remeshing, refinement and MPI time bins are unsupported".into(),
        ),
    };
    for key in [
        "OMPI_COMM_WORLD_SIZE",
        "PMI_SIZE",
        "MV2_COMM_WORLD_SIZE",
        "SLURM_STEP_NUM_TASKS",
    ] {
        if std::env::var_os(key).is_some_and(|v| v != "1") {
            return Err(
                "--mhd-local-steps-v1 requires one process with shared-memory Rayon workers".into(),
            );
        }
    }
    let fixture = Fixture::select(case.name, case.profile)?;
    let end = case.end;
    let cap = end / f64::from(case.cap_count);
    if !(0. < end && end <= fixture.end_time() && cap.is_finite() && cap > 0.) {
        return Err("MHD local stepping needs a positive endpoint and step cap".into());
    }
    let output = segment.map(Segment::destination).transpose()?;
    let (mut local, first, parent) = if let Some(path) = segment.and_then(|s| s.parent) {
        let bytes = fs::read(path)?;
        let (local, metadata) = LocalSteps3::from_checkpoint(&bytes)?;
        let mut reader = mhd_io::Decoder::new(&metadata);
        if reader.string()? != schema
            || reader.bytes()? != case.checkpoint_identity()
            || reader.boolean()? != case.dual
            || local.is_finished()
            || local.quadrature() != rule
            || local.synchronized().face_reconstruction() != case.face.reconstruction()
            || local.synchronized().induction_correction()
                != InductionCorrection3::MeshScaledResidual
            || local.synchronized().entropy().is_some() != case.dual
            || local.synchronized().cells().len() != usize::try_from(case.n.pow(3))?
            || local.endpoint().to_bits() != end.to_bits()
            || local.step_cap().to_bits() != cap.to_bits()
            || local
                .synchronized()
                .geometry()
                .cells()
                .iter()
                .zip(local.cell_step_caps())
                .any(|(cell, value)| *value != cell_cap(cell.generator.position[0], cap, split))
        {
            return Err("MHD local-step checkpoint belongs to a different evolution".into());
        }
        let first = reader.usize()?;
        reader.finish()?;
        (local, first, checkpoint_digest(&bytes))
    } else {
        let initial = initialize_case(
            fixture,
            case.n,
            prescribed,
            case.profile,
            case.targets,
            case.face,
        )?;
        let initial = if case.dual {
            initial.with_dual_energy(DualEnergy::V1)?
        } else {
            initial
        };
        let mut local = LocalSteps3::new(initial, end, cap)?.with_quadrature(rule)?;
        if split {
            let caps = local
                .synchronized()
                .geometry()
                .cells()
                .iter()
                .map(|cell| cell_cap(cell.generator.position[0], cap, true))
                .collect();
            local = local.with_cell_step_caps(caps)?;
        }
        (local, 0, String::from("-"))
    };
    if first == 0 {
        writeln!(
            out,
            "{schema} {} {} {} {} {} {} {}",
            case.name,
            case.n,
            moving_mesh::parallel::team_size(),
            case.motion,
            case.cap_count,
            Targets::label(case.targets),
            u8::from(case.dual),
        )?;
        write!(out, "LOCAL_MODEL")?;
        words(
            out,
            [end, cap, fixture.model()?.field_scale]
                .into_iter()
                .chain(prescribed.parameters())
                .chain(local.synchronized().conservation_scales()),
        )?;
    }
    let mut event = first;
    let limit = segment.map_or(usize::MAX, |s| s.steps);
    let timer = profile_timer();
    while !local.is_finished() && event - first < limit {
        let report = local.advance(PATH_IMAGE_BUDGET)?;
        event = event
            .checked_add(1)
            .ok_or("MHD local event counter overflow")?;
        write!(
            out,
            "LOCAL_EVENT {event} {} {} {}",
            report.tick,
            report.ticks,
            u8::from(report.synchronized)
        )?;
        for value in report.cells_per_bin.into_iter().chain([
            report.committed_cells,
            report.committed_faces,
            report.committed_mixed_faces,
            report.sampled_faces,
            report.riemann_solves,
            report.projections,
            report.rejected_trials,
            local.pending_cells(),
        ]) {
            write!(out, " {value}")?;
        }
        words(
            out,
            [
                report.time,
                report.min_density,
                report.min_pressure,
                report.injected,
                report.projection_residual,
                report.entropy_budget,
            ]
            .into_iter()
            .chain(report.budget),
        )?;
    }
    profile_elapsed(timer);
    if local.is_finished() {
        let sim = local.synchronized();
        write_endpoint(out, sim, event)?;
        if let Some(entropy) = sim.entropy() {
            write!(out, "LOCAL_ENTROPY {}", entropy.len())?;
            words(
                out,
                [sim.injected_energy()]
                    .into_iter()
                    .chain(entropy.iter().copied()),
            )?;
        }
    }
    if let Some(path) = output {
        let mut metadata = mhd_io::Encoder::new();
        metadata.string(schema);
        metadata.bytes(&case.checkpoint_identity());
        metadata.boolean(case.dual);
        metadata.usize(event);
        let state = local.checkpoint_bytes(&metadata.finish())?;
        out.flush()?;
        publish_checkpoint(path, &state)?;
        eprintln!(
            "LOCAL_CHECKPOINT {first} {event} {} {} {} {parent}",
            u8::from(local.is_finished()),
            state.len(),
            checkpoint_digest(&state)
        );
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::super::{Profile, initialize_projected};
    use super::*;

    #[test]
    fn drift_mixed_clock_restart_preserves_all_events_and_cached_solution() {
        let end = 1. / 1024.;
        let cap = end / 2.;
        let gas = initialize_projected(
            Fixture::Vortex,
            8,
            Motion::RigidRest,
            None,
            FluxProfile::Drift,
        )
        .unwrap();
        let caps = gas
            .geometry()
            .cells()
            .iter()
            .map(|c| cell_cap(c.generator.position[0], cap, true))
            .collect();
        let mut local = LocalSteps3::new(gas, end, cap)
            .unwrap()
            .with_cell_step_caps(caps)
            .unwrap();
        let mut events = 0;
        while !local.is_finished() {
            let bytes = local.checkpoint_bytes(b"drift").unwrap();
            let (mut restart, metadata) = LocalSteps3::from_checkpoint(&bytes).unwrap();
            assert_eq!(restart.checkpoint_bytes(&metadata).unwrap(), bytes);
            let event = local.advance(PATH_IMAGE_BUDGET).unwrap();
            assert_eq!(event.rejected_trials, 0);
            assert_eq!(event.cells_per_bin, [256, 256, 0, 0]);
            assert_eq!(event, restart.advance(PATH_IMAGE_BUDGET).unwrap());
            assert_eq!(
                local.checkpoint_bytes(&[]).unwrap(),
                restart.checkpoint_bytes(&[]).unwrap()
            );
            events += 1;
            if events == 2 {
                assert!(local.pending_cells() > 0);
            }
        }
        assert_eq!(events, 8);
    }

    #[test]
    fn restart_schema_distinguishes_clock_law_and_selected_flux() {
        let mut case = EvolutionCase {
            name: "periodic-orszag-tang-v1",
            n: 8,
            motion: "fixed",
            end: 1. / 1024.,
            cap_count: 4,
            audit: false,
            profile: Profile::ProjectedInitial,
            targets: None,
            watch: None,
            dual: false,
            face: FluxProfile::Drift,
        };
        let drift = case.checkpoint_identity();
        use LocalQuadrature3::{Midpoint, SharedStages, SharedStagesWide};
        let auto = schema(&case, false, Midpoint).unwrap();
        let methods = [
            auto,
            schema(&case, true, Midpoint).unwrap(),
            schema(&case, false, SharedStages).unwrap(),
            schema(&case, true, SharedStages).unwrap(),
            schema(&case, false, SharedStagesWide).unwrap(),
        ];
        for (i, label) in methods.iter().enumerate() {
            assert!(!methods[..i].contains(label));
        }
        assert!(schema(&case, true, SharedStagesWide).is_err());
        case.dual = true;
        assert!(schema(&case, false, Midpoint).is_err());
        assert!(schema(&case, false, SharedStages).is_err());
        case.dual = false;
        case.face = FluxProfile::Compact;
        assert_ne!(auto, schema(&case, false, Midpoint).unwrap());
        assert_ne!(case.checkpoint_identity(), drift);
        assert!(schema(&case, true, Midpoint).is_err());
        assert!(schema(&case, false, SharedStages).is_err());
    }
}
