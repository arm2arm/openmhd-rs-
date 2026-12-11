use super::{
    DualEnergy, EvolutionCase, Fixture, Motion, PATH_IMAGE_BUDGET, Result, Segment, Targets,
    checkpoint_digest, initialize_case, publish_checkpoint, words, write_endpoint,
};
use mhd_vector_pot::moving3::local_steps::LocalSteps3;
use std::{fs, io::Write, time::Instant};

pub(super) const OPTION: &str = "--mhd-local-steps-v1";
const SCHEMA: &str = "openmhd-c03-mhd-local-steps-v1";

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
) -> Result<()> {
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
        if reader.string()? != SCHEMA
            || reader.bytes()? != case.checkpoint_identity()
            || reader.boolean()? != case.dual
            || local.is_finished()
        {
            return Err("MHD local-step checkpoint belongs to a different evolution".into());
        }
        let first = reader.usize()?;
        reader.finish()?;
        (local, first, checkpoint_digest(&bytes))
    } else {
        let initial = initialize_case(fixture, case.n, prescribed, case.profile, case.targets)?;
        let initial = if case.dual {
            initial.with_dual_energy(DualEnergy::V1)?
        } else {
            initial
        };
        (LocalSteps3::new(initial, end, cap)?, 0, String::from("-"))
    };
    if first == 0 {
        writeln!(
            out,
            "{SCHEMA} {} {} {} {} {} {} {}",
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
        metadata.string(SCHEMA);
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
