//! C02 on a supplied periodic mesh. Every snapshot retains its actual oriented polygons.
use mhd_vector_pot::benchmarks::oblique3::ObliqueWave3;
use mhd_vector_pot::moving3::{
    CoupledMethods3, FaceReconstruction3, InductionCorrection3, InductionTransport3,
    MagneticReconstruction3, PeriodicMhd3, PredictorState3, Result, StepReport3,
    event::{CertifiedEventLimits3, CertifiedEventPlan3, EventStep3},
};
use mhd_vector_pot::operators3::{MovingSharedFaceCurl3, independent_divergence};
use moving_mesh::three_d::{
    CartesianDeparture3, DepartureSide3, Domain3, FaceKey3, Generator3, HalfSpaceOracle3,
    PrescribedPolygonRates3, SupportedGeometry3, Vec3,
    fit::FitOrder3,
    kinetic::{
        clock::DyadicClock3, contact::topology::FaceTopologyLimits3,
        frozen_translated_periodic_cloud3,
    },
    motion_io,
    operator_mesh::{CellId, OperatorMesh3},
};
use std::collections::BTreeMap;
use std::fs;
use std::io::{self, Write};
use std::time::{Duration, Instant};

#[path = "m2c_oblique/cubic_affine.rs"]
mod cubic_affine;
#[path = "m2c_oblique/local_steps.rs"]
mod local_steps;

const PATH_IMAGE_BUDGET: usize = 100_000;
const METRIC_WINDOW_CHECKPOINT: &str = "m2c-oblique-metric-window-v1";
const SPLIT_METRIC_WINDOW_CHECKPOINT: &str = "m2c-oblique-metric-split-boost-window-v1";
const RESOLVED_FACE_METRIC_WINDOW_CHECKPOINT: &str =
    "m2c-oblique-metric-split-resolved-face-window-v1";
const RESOLVED_LIMITERS_METRIC_WINDOW_CHECKPOINT: &str =
    "m2c-oblique-metric-split-resolved-limiters-window-v1";
const RESIDUAL_SEGMENT_CHECKPOINT: &str = "m2c-oblique-residual-segment-v1";
const MESH_SCALED_SEGMENT_CHECKPOINT: &str = "m2c-oblique-mesh-scaled-residual-segment-v1";
const PROJECTED_INITIAL_CHECKPOINT: &str = "m2c-oblique-projected-initial-segment-v1";
const REST_MESH_SCALED_CHECKPOINT: &str =
    "m2c-oblique-mesh-scaled-residual-segment-rigid-mesh-rest-v1";
const REST_PROJECTED_INITIAL_CHECKPOINT: &str =
    "m2c-oblique-projected-initial-segment-rigid-mesh-rest-v1";

fn words(out: &mut impl Write, values: impl IntoIterator<Item = f64>) -> io::Result<()> {
    for v in values {
        write!(out, " {:016x}", v.to_bits())?;
    }
    writeln!(out)
}

fn snapshot(
    out: &mut impl Write,
    sim: &PeriodicMhd3,
    wave: ObliqueWave3,
    step: usize,
    boost: Vec3,
) -> Result<()> {
    let g = sim.geometry();
    let mesh = OperatorMesh3::from_validated(g)?;
    let fits = (0..g.cells().len())
        .map(|i| mesh.fit(i, FitOrder3::Linear))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let div = independent_divergence(&mesh, sim.field(), &fits)?;
    write!(
        out,
        "SNAPSHOT {step} {} {}",
        g.cells().len(),
        g.faces().len()
    )?;
    words(out, [sim.time()])?;
    for (i, cell) in g.cells().iter().enumerate() {
        let owner = g.cell_ref(i)?;
        let reference = wave.sample_boosted(g, owner, sim.time(), boost)?;
        let id = cell.generator.id.entity();
        let state = sim.cells()[i];
        let p = sim.primitives()[i];
        let [ix, iy, iz] = cell.generator.winding.0;
        write!(out, "CELL {id} {ix} {iy} {iz}")?;
        words(
            out,
            cell.generator
                .position
                .into_iter()
                .chain(cell.centroid_offset)
                .chain([cell.volume])
                .chain(state.conserved)
                .chain(state.potential)
                .chain([state.phi])
                .chain(sim.field()[i])
                .chain([p.density, p.pressure])
                .chain(reference.state.conserved)
                .chain(reference.mean_field)
                .chain(reference.state.potential)
                .chain([div.cell_ls[i], div.face_mean[i], div.face_limited[i]]),
        )?;
        for face in g.oriented_faces(owner)? {
            let (peer, image) = face
                .incidence
                .neighbour
                .ok_or("wall face in periodic C02")?;
            let [jx, jy, jz] = image.0;
            let vertices = face.vertices();
            write!(
                out,
                "POLYGON {id} {} {} {} {jx} {jy} {jz} {}",
                face.handle.index(),
                face.incidence.sign,
                peer.entity(),
                vertices.len()
            )?;
            words(out, vertices.flatten())?;
        }
    }
    writeln!(out, "END_SNAPSHOT {step}")?;
    out.flush()?;
    Ok(())
}

fn phase_sample(out: &mut impl Write, sim: &PeriodicMhd3, step: usize) -> Result<()> {
    let rate = sim.induction_rate_diagnostics()?;
    write!(out, "PHASE_SAMPLE {step} {}", sim.cells().len())?;
    words(out, [sim.time()])?;
    for (i, cell) in sim.geometry().cells().iter().enumerate() {
        write!(out, "PHASE_CELL {}", cell.generator.id.entity())?;
        words(
            out,
            [cell.volume]
                .into_iter()
                .chain(sim.field()[i])
                .chain(sim.primitives()[i].velocity)
                .chain(rate.geometry[i])
                .chain(rate.raw[i])
                .chain(rate.correction[i])
                .chain(rate.target[i]),
        )?;
    }
    writeln!(out, "END_PHASE_SAMPLE {step}")?;
    Ok(())
}

enum Selection<'a> {
    Initial,
    Evolve(u32, CoupledMethods3),
    ProjectedInitial(u32),
    LocalComparison(local_steps::Comparison),
    Boost(u32, Vec3),
    CalibrateCompact(u32, usize, InductionCorrection3),
    Rates(FaceReconstruction3),
    DonorComparison,
    AnalyticFieldTarget,
    CompactResidualRates {
        correction: InductionCorrection3,
        compare_donor: bool,
    },
    EventClock(u32),
    GeometryClock(u32),
    GeometryDeparture,
    GeometrySplitBoostClock {
        cap: u32,
        translation: Vec3,
    },
    GeometrySplitBoost {
        elapsed: f64,
        translation: Vec3,
    },
    MetricEvent(u32, u8, bool, MagneticReconstruction3),
    MetricSplitBoostStep(u32, u8, Vec3, FaceReconstruction3),
    ProjectedSplitStep(u32, u8, Vec3, MagneticReconstruction3),
    CubicAffine(cubic_affine::AffineCase),
    MetricCheckpoint {
        cap: u32,
        level: u8,
        boost: Vec3,
        split: bool,
        face: FaceReconstruction3,
        from: Option<&'a str>,
        output: &'a str,
    },
    ResidualSegment(ResidualSegment<'a>),
}

#[derive(Clone, Copy)]
enum ResidualSegmentProfile {
    Compact,
    MeshScaled,
    ProjectedInitial,
}

impl ResidualSegmentProfile {
    fn from_mode(mode: &str, prefix: &str) -> Option<Self> {
        match mode.strip_prefix(prefix)? {
            "residual-segment-v1" => Some(Self::Compact),
            "mesh-scaled-residual-segment-v1" => Some(Self::MeshScaled),
            "projected-initial-segment-v1" => Some(Self::ProjectedInitial),
            _ => None,
        }
    }

    fn checkpoint_tag(self, rigid_rest_frame: bool) -> Result<&'static str> {
        match (self, rigid_rest_frame) {
            (Self::Compact, false) => Ok(RESIDUAL_SEGMENT_CHECKPOINT),
            (Self::MeshScaled, false) => Ok(MESH_SCALED_SEGMENT_CHECKPOINT),
            (Self::ProjectedInitial, false) => Ok(PROJECTED_INITIAL_CHECKPOINT),
            (Self::MeshScaled, true) => Ok(REST_MESH_SCALED_CHECKPOINT),
            (Self::ProjectedInitial, true) => Ok(REST_PROJECTED_INITIAL_CHECKPOINT),
            (Self::Compact, true) => {
                Err("the rigid mesh rest frame requires a mesh-scaled profile".into())
            }
        }
    }

    fn correction(self) -> InductionCorrection3 {
        match self {
            Self::Compact => InductionCorrection3::RefineResidual,
            Self::MeshScaled | Self::ProjectedInitial => InductionCorrection3::MeshScaledResidual,
        }
    }
}

#[derive(Clone, Copy)]
struct ResidualSegment<'a> {
    profile: ResidualSegmentProfile,
    cap: u32,
    steps: usize,
    from: Option<&'a str>,
    output: &'a str,
}

impl<'a> ResidualSegment<'a> {
    fn new(
        profile: ResidualSegmentProfile,
        cap: &str,
        steps: &str,
        from: Option<&'a str>,
        output: &'a str,
    ) -> Result<Self> {
        let cap = cap.parse()?;
        let steps = steps.parse()?;
        if cap == 0 || steps == 0 {
            return Err(
                "residual evolution needs a positive timestep cap and segment length".into(),
            );
        }
        Ok(Self {
            profile,
            cap,
            steps,
            from,
            output,
        })
    }
}

struct WindowCheckpoint<'a> {
    case: [u8; 32],
    domain: &'static str,
    from: Option<[u8; 32]>,
    output: &'a str,
    window: u64,
    boost: Vec3,
}

fn checkpoint_identity(profile: &str, wave: ObliqueWave3, cap: u32, catalog: &str) -> [u8; 32] {
    mhd_io::digest(&[
        profile.as_bytes(),
        &[u8::from(wave == ObliqueWave3::Standing)],
        &cap.to_le_bytes(),
        &mhd_io::digest(&[catalog.as_bytes()]),
    ])
}

fn restore_window(
    state: &[u8],
    case: &[u8; 32],
    tag: &str,
    translation: Option<Vec3>,
) -> Result<(PeriodicMhd3, u64)> {
    let (sim, metadata) = PeriodicMhd3::from_checkpoint(state)?;
    let mut r = mhd_io::Decoder::new(&metadata);
    if r.string()? != tag || r.bytes()? != case {
        return Err("checkpoint belongs to a different metric wave case".into());
    }
    let window = r.u64()?;
    let level = r.u64()?;
    let time = r.float()?;
    r.finish()?;
    let (parent_level, face) = match tag {
        RESOLVED_FACE_METRIC_WINDOW_CHECKPOINT => {
            (8, FaceReconstruction3::LimitedLinearResolvedFaces)
        }
        RESOLVED_LIMITERS_METRIC_WINDOW_CHECKPOINT => {
            (8, FaceReconstruction3::LimitedLinearResolvedLimiters)
        }
        _ => (10, FaceReconstruction3::LimitedLinear),
    };
    if window == 0
        || level != parent_level
        || !(0. < time && time < ObliqueWave3::end_time())
        || sim.time().to_bits() != time.to_bits()
        || sim.magnetic_reconstruction() != MagneticReconstruction3::PeriodicMetric
        || sim.face_reconstruction() != face
        || sim.induction_correction() != InductionCorrection3::Screened
        || sim.induction_transport() != InductionTransport3::LinearUpwind
        || sim.prescribed_translation().map(|v| v.map(f64::to_bits))
            != translation.map(|v| v.map(f64::to_bits))
    {
        return Err("checkpoint is not a complete metric window at the required parent level before the end time".into());
    }
    let next = window
        .checked_add(1)
        .ok_or("metric window ordinal overflow")?;
    Ok((sim, next))
}

fn restore_residual_segment(
    state: &[u8],
    case: &[u8; 32],
    profile: ResidualSegmentProfile,
    tag: &str,
) -> Result<(PeriodicMhd3, usize)> {
    let (sim, metadata) = PeriodicMhd3::from_checkpoint(state)?;
    let mut r = mhd_io::Decoder::new(&metadata);
    if r.string()? != tag || r.bytes()? != case {
        return Err(
            "checkpoint belongs to a different residual wave case or coordinate frame".into(),
        );
    }
    let step = r.usize()?;
    let time = r.float()?;
    r.finish()?;
    if step == 0
        || !(0. < time && time < ObliqueWave3::end_time())
        || sim.time().to_bits() != time.to_bits()
        || sim.face_reconstruction() != FaceReconstruction3::CompactCellAverages
        || sim.induction_correction() != profile.correction()
        || sim.induction_transport() != InductionTransport3::LinearUpwind
        || sim.magnetic_reconstruction() != MagneticReconstruction3::Topological
    {
        return Err("residual segment checkpoint must precede the common end time".into());
    }
    Ok((sim, step))
}

fn publish_residual_state(output: &str, state: &[u8]) -> Result<()> {
    let partial = format!("{output}.partial");
    let mut file = fs::File::create_new(&partial)?;
    file.write_all(state)?;
    file.sync_all()?;
    // Both names use the same directory. Publishing a hard link preserves
    // any older checkpoint at the requested destination.
    fs::hard_link(&partial, output)?;
    fs::remove_file(&partial)?;
    Ok(())
}

fn hexadecimal(out: &mut impl Write, bytes: &[u8]) -> io::Result<()> {
    for byte in bytes {
        write!(out, "{byte:02x}")?;
    }
    Ok(())
}

fn geometry_departure(
    out: &mut impl Write,
    wave: ObliqueWave3,
    support: &SupportedGeometry3,
    velocity: &BTreeMap<CellId, Vec3>,
) -> Result<()> {
    let g = support.geometry();
    let potential = (0..g.cells().len())
        .map(|i| {
            wave.sample(g, g.cell_ref(i)?, 0.)
                .map(|w| w.state.potential)
        })
        .collect::<Result<Vec<_>>>()?;
    writeln!(
        out,
        "m2c-oblique-cartesian-departure-v1 {wave:?} {}",
        g.cells().len()
    )?;
    for (name, side) in [
        ("future", DepartureSide3::Future),
        ("past", DepartureSide3::Past),
    ] {
        let departure = CartesianDeparture3::build(support, velocity, side)?;
        let polygons =
            PrescribedPolygonRates3::from_cartesian_departure(support, velocity, &departure)?;
        let map =
            MovingSharedFaceCurl3::assemble_cartesian_departure(support, &polygons, &departure)?;
        let b = map.field().apply(&potential)?;
        let bdot = map.apply(support, &polygons, &potential)?;
        writeln!(out, "DEPARTURE {name} {}", departure.faces().len())?;
        for (&key, f) in departure.faces() {
            let FaceKey3::Interior { lo, hi, hi_image } = key else {
                return Err("wall face in a Cartesian departure".into());
            };
            let [x, y, z] = hi_image.0;
            write!(
                out,
                "MOMENT_FACE {} {} {x} {y} {z} {}",
                lo.entity(),
                hi.entity(),
                u8::from(f.positive_at_epoch)
            )?;
            words(out, f.rates.into_iter().flatten())?;
        }
        for (i, c) in g.cells().iter().enumerate() {
            let id = c.generator.id;
            let rate = departure.motion().cell(g.cell_ref(i)?)?;
            let vd = rate.volume_rate;
            let moment: Vec3 = std::array::from_fn(|k| {
                vd * c.centroid_offset[k]
                    + c.volume * (rate.centroid_velocity[k] - velocity[&id][k])
            });
            write!(out, "MOMENT_CELL {}", id.entity())?;
            words(
                out,
                [c.volume, vd]
                    .into_iter()
                    .chain(moment)
                    .chain(b[i])
                    .chain(bdot[i]),
            )?;
        }
        writeln!(out, "END_DEPARTURE {name}")?;
    }
    out.flush()?;
    Ok(())
}

fn induction_rates(
    out: &mut impl Write,
    sim: &PeriodicMhd3,
    wave: ObliqueWave3,
    compare_donor: bool,
) -> Result<()> {
    let geometry = sim.geometry();
    let comparison = compare_donor
        .then(|| sim.induction_donor_diagnostics())
        .transpose()?;
    let baseline;
    let (schema, row_label, rate) = match &comparison {
        Some(row) => {
            let schema = match sim.induction_correction() {
                InductionCorrection3::Screened => "m2c-oblique-induction-donor-v1",
                InductionCorrection3::RefineResidual => {
                    "m2c-oblique-induction-compact-residual-donor-v1"
                }
                InductionCorrection3::MeshScaledResidual
                | InductionCorrection3::MeshScaledResidualOnePass
                | InductionCorrection3::RectangularResidual
                | InductionCorrection3::LongestSideResidual
                | InductionCorrection3::MeshScaledResidualLattice => {
                    return Err(
                        "donor comparison is not registered for the mesh-scaled screen".into(),
                    );
                }
            };
            (schema, "DONOR_CELL", &row.baseline)
        }
        None => {
            baseline = sim.induction_rate_diagnostics()?;
            let schema = match sim.face_reconstruction() {
                FaceReconstruction3::LimitedLinear => "m2c-oblique-induction-rates-v1",
                FaceReconstruction3::LimitedLinearResolvedFaces => {
                    "m2c-oblique-induction-resolved-face-rates-v1"
                }
                FaceReconstruction3::LimitedLinearResolvedLimiters => {
                    "m2c-oblique-induction-resolved-limiters-rates-v1"
                }
                FaceReconstruction3::QuadraticCellAverages => {
                    "m2c-oblique-induction-quadratic-cell-averages-v1"
                }
                FaceReconstruction3::CartesianAdaptiveHlld
                | FaceReconstruction3::CartesianColdHlld
                | FaceReconstruction3::CartesianResolvedHlld
                | FaceReconstruction3::CartesianGuideHlld
                | FaceReconstruction3::CartesianSlipHlld
                | FaceReconstruction3::CartesianCenteredHlld
                | FaceReconstruction3::CartesianDriftHlld
                | FaceReconstruction3::ProductHlld
                | FaceReconstruction3::CompactCellAveragesHlld => {
                    return Err("unregistered full-HLLD Alfvén rate profile".into());
                }
                FaceReconstruction3::CompactCellAverages => match sim.induction_correction() {
                    InductionCorrection3::Screened => {
                        "m2c-oblique-induction-compact-cell-averages-v1"
                    }
                    InductionCorrection3::RefineResidual => {
                        "m2c-oblique-induction-compact-cell-averages-residual-correction-v1"
                    }
                    InductionCorrection3::MeshScaledResidual => {
                        "m2c-oblique-induction-compact-cell-averages-mesh-scaled-residual-v1"
                    }
                    InductionCorrection3::MeshScaledResidualOnePass
                    | InductionCorrection3::RectangularResidual
                    | InductionCorrection3::LongestSideResidual
                    | InductionCorrection3::MeshScaledResidualLattice => {
                        return Err("unregistered Alfvén rate profile".into());
                    }
                },
                FaceReconstruction3::BlendedCellAverages => {
                    "m2c-oblique-induction-blended-cell-averages-v1"
                }
                FaceReconstruction3::WideCenterCompactJump => {
                    "m2c-oblique-induction-wide-center-compact-jump-v1"
                }
            };
            (schema, "RATE_CELL", &baseline)
        }
    };
    writeln!(
        out,
        "{schema} {wave:?} {} {}",
        geometry.cells().len(),
        moving_mesh::parallel::team_size()
    )?;
    write!(out, "SCALES {}", rate.solve.iterations)?;
    words(
        out,
        [sim.time(), rate.solve.rhs_norm, rate.solve.true_residual],
    )?;
    if sim.face_reconstruction() != FaceReconstruction3::LimitedLinear {
        writeln!(
            out,
            "FACE_RECONSTRUCTION {}",
            sim.face_reconstruction_fallbacks()
        )?;
    }
    if let Some(other) = &comparison {
        let solve = other.low_dissipation_solve;
        write!(out, "LOW_DISSIPATION_SOLVE {}", solve.iterations)?;
        words(out, [solve.rhs_norm, solve.true_residual])?;
    }
    for (i, cell) in geometry.cells().iter().enumerate() {
        let exact = wave.sample(geometry, geometry.cell_ref(i)?, sim.time())?;
        write!(out, "{row_label} {}", cell.generator.id.entity())?;
        let baseline = [cell.volume]
            .into_iter()
            .chain(cell.generator.position)
            .chain(sim.field()[i])
            .chain(exact.mean_field)
            .chain(rate.geometry[i])
            .chain(rate.raw[i])
            .chain(rate.correction[i])
            .chain(rate.target[i]);
        let additional = comparison.as_ref().map(|row| {
            [
                row.guide_cleaning[i],
                row.electromotive[i],
                row.distortion[i],
                row.baseline_transport[i],
                row.low_dissipation_transport[i],
                row.low_dissipation_raw[i],
                row.low_dissipation_correction[i],
                row.finite_volume[i],
            ]
        });
        words(
            out,
            baseline.chain(additional.into_iter().flatten().flatten()),
        )?;
    }
    out.flush()?;
    Ok(())
}

fn analytic_field_target(
    out: &mut impl Write,
    sim: &PeriodicMhd3,
    wave: ObliqueWave3,
) -> Result<()> {
    let geometry = sim.geometry();
    let analytic = (0..geometry.cells().len())
        .map(|i| {
            Ok(wave
                .sample(geometry, geometry.cell_ref(i)?, sim.time())?
                .mean_field)
        })
        .collect::<Result<Vec<_>>>()?;
    let result = sim.induction_target_comparison(&analytic)?;
    writeln!(
        out,
        "m2c-oblique-induction-target-analytic-field-v1 {wave:?} {} {}",
        geometry.cells().len(),
        moving_mesh::parallel::team_size(),
    )?;
    let [stored, supplied] = result.face_fallbacks;
    write!(out, "TARGET_CONTROL {stored} {supplied}")?;
    words(out, [result.max_pressure_difference])?;
    for (i, cell) in geometry.cells().iter().enumerate() {
        write!(out, "TARGET_CELL {}", cell.generator.id.entity())?;
        words(
            out,
            [cell.volume]
                .into_iter()
                .chain(cell.generator.position)
                .chain(sim.field()[i])
                .chain(analytic[i])
                .chain(result.stored_field_target[i])
                .chain(result.supplied_field_target[i]),
        )?;
    }
    out.flush()?;
    Ok(())
}

const EVENT_LIMITS: CertifiedEventLimits3 = CertifiedEventLimits3 {
    max_owner_images: 100_000,
    topology: FaceTopologyLimits3 {
        fraction_bits: 60,
        max_minors: 120_000,
        max_root_occurrences: 100_000,
        max_basis_checks: 50_000_000,
    },
    max_candidate_clouds: 64,
};

fn event_clock(
    out: &mut impl Write,
    wave: ObliqueWave3,
    owners: usize,
    cap_count: u32,
    cfl: Option<f64>,
    translation: Option<Vec3>,
    plan: impl FnOnce(DyadicClock3, CertifiedEventLimits3) -> Result<CertifiedEventPlan3>,
) -> Result<()> {
    let cap = ObliqueWave3::end_time() / f64::from(cap_count);
    let duration = cfl.map_or(cap, |bound| cap.min(bound));
    let clock = DyadicClock3::new(0., duration, 1.)?;
    let schema = if translation.is_some() {
        "m2c-oblique-indexed-split-boost-clock-v1"
    } else if cfl.is_some() {
        "m2c-oblique-indexed-event-clock-v1"
    } else {
        "m2c-oblique-indexed-geometry-clock-v1"
    };
    writeln!(
        out,
        "{schema} {wave:?} {owners} {} {cap_count}",
        moving_mesh::parallel::team_size()
    )?;
    if let Some(shift) = translation {
        write!(out, "SPLIT_TRANSLATION")?;
        words(out, shift)?;
    }
    write!(out, "CLOCK {} {}", clock.fraction_bits(), clock.ticks())?;
    words(
        out,
        [Some(0.), cfl, Some(cap), Some(duration)]
            .into_iter()
            .flatten(),
    )?;
    out.flush()?;
    let plan = plan(clock, EVENT_LIMITS)?;
    if plan.translation() != translation {
        return Err("event plan translation differs from the selected clock".into());
    }
    record_event_plan(out, &plan)
}

fn record_event_plan(out: &mut impl Write, plan: &CertifiedEventPlan3) -> Result<()> {
    writeln!(
        out,
        "EVENT_PLAN {} {}",
        plan.witnesses().len(),
        plan.candidate_clouds()
    )?;
    for witness in plan.witnesses() {
        let FaceKey3::Interior { lo, hi, hi_image } = witness.face else {
            return Err("wall face in periodic wave clock".into());
        };
        let [x, y, z] = hi_image.0;
        let [[a, b], [c, d]] = witness.root_bounds;
        write!(
            out,
            "EVENT_FACE {} {} {x} {y} {z} {} {} {a} {b} {c} {d} {} {}",
            lo.entity(),
            hi.entity(),
            witness.component,
            witness.root_fraction_bits,
            witness.stage.tick,
            witness.rejected.len()
        )?;
        words(out, [witness.stage.elapsed_arg, witness.stage.time_arg])?;
    }
    for level in [8, 9, 10] {
        writeln!(
            out,
            "EVENT_LEVEL {level} {}",
            plan.refinement_intervals(level)?
        )?;
    }
    out.flush()?;
    Ok(())
}

// Opt-in companion to the accepted CELL records. Keep the native stream and
// checkpoint format unchanged so both can be compared byte for byte.
fn record_predictor(
    out: &mut impl Write,
    index: usize,
    step: &EventStep3,
    endpoint: &PeriodicMhd3,
) -> Result<()> {
    let predictor = &step.predictor;
    let geometry = endpoint.geometry().cells();
    if predictor.cells.len() != geometry.len() || predictor.field.len() != geometry.len() {
        return Err("predictor and endpoint catalogues have different lengths".into());
    }
    writeln!(
        out,
        "PREDICTOR {index} {} {} {}",
        step.interval.begin.tick,
        step.interval.end.tick,
        geometry.len()
    )?;
    for (i, cell) in geometry.iter().enumerate() {
        let state = &predictor.cells[i];
        write!(out, "P {}", cell.generator.id.entity())?;
        words(
            out,
            state
                .conserved
                .into_iter()
                .chain(state.potential)
                .chain([state.phi])
                .chain(predictor.field[i]),
        )?;
    }
    Ok(())
}

fn record_gauge_rates(
    out: &mut impl Write,
    screen: Option<&mut io::BufWriter<fs::File>>,
    index: usize,
    clock: [u32; 2],
    dt: f64,
    sim: &PeriodicMhd3,
    predictor: Option<&PredictorState3>,
) -> Result<()> {
    let stage = if predictor.is_some() { "STAR" } else { "OLD" };
    let origin = predictor.map_or_else(|| sim.origin(), |p| p.origin);
    let [x, y, z] = origin.winding.0;
    let [first, last] = clock;
    let rates = if let Some(output) = screen {
        let (rates, sources) = sim.gauge_and_screen_rates(dt, predictor)?;
        write!(
            output,
            "SCREEN {index} {stage} {first} {last} {}",
            sources.len()
        )?;
        words(output, [dt])?;
        for (cell, row) in sim.geometry().cells().iter().zip(sources) {
            write!(output, "S {}", cell.generator.id.entity())?;
            words(
                output,
                row.target.into_iter().chain(row.geometry).chain(row.defect),
            )?;
        }
        rates
    } else {
        sim.gauge_rates(dt, predictor)?
    };
    write!(
        out,
        "GAUGE {index} {stage} {first} {last} {} {x} {y} {z}",
        rates.len()
    )?;
    words(out, [dt].into_iter().chain(origin.position))?;
    for (cell, row) in sim.geometry().cells().iter().zip(rates) {
        write!(out, "G {}", cell.generator.id.entity())?;
        words(
            out,
            row.auxiliary
                .value
                .into_iter()
                .chain(row.auxiliary.jacobian.into_iter().flatten())
                .chain(row.guide_cleaning)
                .chain(row.distortion)
                .chain(row.electromotive)
                .chain(row.transport)
                .chain(row.raw)
                .chain(row.correction),
        )?;
    }
    Ok(())
}

enum MetricSpan {
    Step,
    ProjectedSplitStep,
    Window,
}

fn metric_event(
    out: &mut impl Write,
    sim: &PeriodicMhd3,
    wave: ObliqueWave3,
    cap_count: u32,
    level: u8,
    span: MetricSpan,
    checkpoint: Option<WindowCheckpoint<'_>>,
) -> Result<()> {
    let full_window = matches!(span, MetricSpan::Window);
    let translation = sim.prescribed_translation();
    let cfl = sim.timestep_limit();
    let cap = ObliqueWave3::end_time() / f64::from(cap_count);
    let limit = cap.min(cfl);
    let clock = if checkpoint.is_some() {
        DyadicClock3::capped(sim.time(), limit, ObliqueWave3::end_time(), 1.)?
    } else {
        DyadicClock3::new(sim.time(), limit, 1.)?
    };
    let duration = clock.stage(clock.ticks())?.elapsed_arg;
    let profile = if matches!(span, MetricSpan::ProjectedSplitStep) {
        if checkpoint.is_some()
            || translation.is_none()
            || sim.face_reconstruction() != FaceReconstruction3::LimitedLinearResolvedLimiters
        {
            return Err("unsupported projected split trajectory".into());
        }
        match sim.magnetic_reconstruction() {
            MagneticReconstruction3::PeriodicMetric => "m2c-oblique-metric-split-projected-step-v1",
            MagneticReconstruction3::PeriodicMetricCompact => {
                "m2c-oblique-metric-split-projected-compact-step-v1"
            }
            _ => return Err("unsupported projected split curl".into()),
        }
    } else if sim.magnetic_reconstruction() == MagneticReconstruction3::PeriodicMetricCubic {
        if full_window {
            "m2c-oblique-shared-face-cubic-event-window-v1"
        } else {
            "m2c-oblique-shared-face-cubic-event-step-v1"
        }
    } else if translation.is_some() {
        match (sim.face_reconstruction(), checkpoint.is_some()) {
            (FaceReconstruction3::LimitedLinearResolvedLimiters, true) => {
                "m2c-oblique-metric-split-resolved-limiters-checkpoint-v1"
            }
            (FaceReconstruction3::LimitedLinearResolvedLimiters, false) => {
                "m2c-oblique-metric-split-resolved-limiters-step-v1"
            }
            (FaceReconstruction3::LimitedLinearResolvedFaces, true) => {
                "m2c-oblique-metric-split-resolved-face-checkpoint-v1"
            }
            (FaceReconstruction3::LimitedLinearResolvedFaces, false) => {
                "m2c-oblique-metric-split-resolved-face-step-v1"
            }
            (_, true) => "m2c-oblique-metric-split-boost-checkpoint-v1",
            (_, false) => "m2c-oblique-metric-split-boost-step-v1",
        }
    } else if checkpoint.is_some() {
        "m2c-oblique-metric-event-checkpoint-v1"
    } else if full_window {
        "m2c-oblique-metric-event-window-v1"
    } else {
        "m2c-oblique-metric-event-step-v1"
    };
    writeln!(
        out,
        "{profile} {wave:?} {} {} {cap_count} {level}",
        sim.cells().len(),
        moving_mesh::parallel::team_size()
    )?;
    if let Some(shift) = translation {
        write!(out, "SPLIT_TRANSLATION")?;
        words(out, shift)?;
    }
    let boost =
        translation.unwrap_or_else(|| checkpoint.as_ref().map_or([0.; 3], |record| record.boost));
    snapshot(out, sim, wave, 0, boost)?;
    let plan = sim.plan_certified_event_indexed_witnesses(clock, EVENT_LIMITS)?;
    if let Some(record) = &checkpoint {
        write!(out, "EVENT_WINDOW_BEGIN {} ", record.window)?;
        if let Some(parent) = record.from {
            hexadecimal(out, &parent)?;
        } else {
            write!(out, "-")?;
        }
        writeln!(out)?;
    }
    if checkpoint.is_some() || translation.is_some() {
        write!(out, "CLOCK {} {}", clock.fraction_bits(), clock.ticks())?;
        words(out, [sim.time(), cfl, cap, duration])?;
        record_event_plan(out, &plan)?;
    }
    let mut gauge = std::env::var_os("OPENMHD_B01_GAUGE_RATES")
        .map(fs::File::create_new)
        .transpose()?
        .map(io::BufWriter::new);
    let screen_path = std::env::var_os("OPENMHD_B01_SCREEN_RATES");
    if screen_path.is_some() && gauge.is_none() {
        return Err("screen rate output requires OPENMHD_B01_GAUGE_RATES".into());
    }
    let mut screen = screen_path
        .map(fs::File::create_new)
        .transpose()?
        .map(io::BufWriter::new);
    let mut predictors = std::env::var_os("OPENMHD_B01_PREDICTORS")
        .map(fs::File::create_new)
        .transpose()?
        .map(io::BufWriter::new);
    let mut branch = sim.certified_event_branch(level, &plan)?;
    let intervals = plan.refinement_intervals(level)?;
    let steps = if full_window { intervals } else { 1 };
    let mut last_tick = 0;
    for index in 1..=steps {
        if let Some(writer) = &mut gauge {
            let ticks = [branch.knots()[index - 1], branch.knots()[index]];
            let interval = clock.interval(ticks[0], ticks[1])?;
            record_gauge_rates(
                writer,
                screen.as_mut(),
                index,
                ticks,
                interval.step_arg,
                branch.state(),
                None,
            )?;
        }
        let step = branch
            .advance()?
            .ok_or("certified branch ended before its declared interval count")?;
        record_metric_event_step(out, &plan, clock, intervals, [cap, cfl], &step)?;
        last_tick = step.interval.end.tick;
        snapshot(out, branch.state(), wave, index, boost)?;
        if let Some(writer) = &mut gauge {
            record_gauge_rates(
                writer,
                screen.as_mut(),
                index,
                [step.interval.begin.tick, last_tick],
                step.interval.step_arg,
                branch.state(),
                Some(&step.predictor),
            )?;
        }
        if let Some(writer) = &mut predictors {
            record_predictor(writer, index, &step, branch.state())?;
        }
    }
    if let Some(mut writer) = screen {
        writeln!(writer, "SCREEN_END {steps} {last_tick}")?;
        writer.flush()?;
    }
    if let Some(mut writer) = gauge {
        writeln!(writer, "GAUGE_END {steps} {last_tick}")?;
        writer.flush()?;
    }
    if let Some(mut writer) = predictors {
        writeln!(writer, "PREDICTORS_END {steps} {last_tick}")?;
        writer.flush()?;
    }
    if full_window {
        if last_tick != clock.ticks() || branch.advance()?.is_some() {
            return Err("certified window did not end at its declared final tick".into());
        }
        write!(out, "EVENT_WINDOW_END {steps} {last_tick}")?;
        words(out, [branch.state().time()])?;
    }
    if let Some(record) = checkpoint {
        out.flush()?;
        let mut metadata = mhd_io::Encoder::new();
        metadata.string(record.domain);
        metadata.bytes(&record.case);
        metadata.u64(record.window);
        metadata.u64(u64::from(level));
        metadata.float(branch.state().time());
        let state = branch.state().checkpoint_bytes(&metadata.finish())?;
        let mut file = fs::File::create_new(record.output)?;
        file.write_all(&state)?;
        file.sync_all()?;
        write!(out, "EVENT_CHECKPOINT {} {} ", record.window, state.len())?;
        hexadecimal(out, &mhd_io::digest(&[&state]))?;
        writeln!(out)?;
    }
    out.flush()?;
    Ok(())
}

fn geometry_split_boost(
    out: &mut impl Write,
    wave: ObliqueWave3,
    domain: Domain3,
    sites: &[Generator3],
    deformation: &BTreeMap<CellId, Vec3>,
    elapsed: f64,
    translation: Vec3,
) -> Result<()> {
    let initial = HalfSpaceOracle3::build_indexed_periodic(domain, sites)?;
    let cloud = frozen_translated_periodic_cloud3(&initial, deformation, translation, elapsed)?;
    let support = HalfSpaceOracle3::build_supported_indexed_periodic(domain, &cloud)?;
    let rates = PrescribedPolygonRates3::build(&support, deformation)?
        .with_periodic_translation(&support, translation)?;
    let curl = MovingSharedFaceCurl3::assemble_metric(&support, &rates)?;
    let mesh = support.geometry();
    let potential = (0..mesh.cells().len())
        .map(|i| -> Result<_> {
            let sample = wave.sample_boosted(mesh, mesh.cell_ref(i)?, elapsed, translation)?;
            Ok(sample.state.potential)
        })
        .collect::<Result<Vec<_>>>()?;
    let field = curl.field().apply(&potential)?;
    let derivative = curl.apply(&support, &rates, &potential)?;
    writeln!(
        out,
        "m2c-oblique-split-boost-geometry-v1 {wave:?} {} {} {}",
        mesh.cells().len(),
        mesh.faces().len(),
        moving_mesh::parallel::team_size()
    )?;
    write!(out, "SPLIT_TRANSLATION")?;
    words(out, [elapsed].into_iter().chain(translation))?;
    for (i, cell) in mesh.cells().iter().enumerate() {
        let id = cell.generator.id.entity();
        let [ix, iy, iz] = cell.generator.winding.0;
        let rate = rates.cells_and_faces().cell(mesh.cell_ref(i)?)?;
        write!(out, "CELL {id} {ix} {iy} {iz}")?;
        words(
            out,
            cell.generator
                .position
                .into_iter()
                .chain([cell.volume, rate.volume_rate])
                .chain(rate.centroid_velocity)
                .chain(field[i])
                .chain(derivative[i]),
        )?;
    }
    for (i, face) in mesh.faces().iter().enumerate() {
        let FaceKey3::Interior { lo, hi, hi_image } = face.key else {
            return Err("wall face in periodic split translation".into());
        };
        let [x, y, z] = hi_image.0;
        let handle = mesh.face_ref(i)?;
        let rate = rates.cells_and_faces().face(handle)?;
        let polygon = rates.face(handle)?;
        write!(out, "FACE {} {} {x} {y} {z}", lo.entity(), hi.entity())?;
        words(
            out,
            [face.area, rate.normal_speed, rate.volume_flux]
                .into_iter()
                .chain(face.normal)
                .chain(polygon.area_vector_rate),
        )?;
    }
    out.flush()?;
    Ok(())
}

fn record_metric_event_step(
    out: &mut impl Write,
    plan: &CertifiedEventPlan3,
    clock: DyadicClock3,
    intervals: usize,
    [cap, cfl]: [f64; 2],
    step: &EventStep3,
) -> Result<()> {
    let side = |value| match value {
        None => "smooth",
        Some(DepartureSide3::Future) => "outgoing",
        Some(DepartureSide3::Past) => "incoming",
    };
    write!(
        out,
        "EVENT_STEP {} {} {} {} {} {} {} {} {}",
        plan.witnesses().len(),
        plan.candidate_clouds(),
        intervals,
        clock.fraction_bits(),
        clock.ticks(),
        step.interval.begin.tick,
        step.interval.end.tick,
        side(step.report.cartesian_departure_sides[0]),
        side(step.report.cartesian_departure_sides[1])
    )?;
    words(
        out,
        [
            cap,
            cfl,
            step.interval.begin.time_arg,
            step.interval.end.time_arg,
            step.interval.step_arg,
            step.interval.endpoint_weight,
        ],
    )?;
    for (name, stage) in [
        ("predictor", &step.report.predictor),
        ("corrector", &step.report.corrector),
    ] {
        write!(
            out,
            "EVENT_STAGE {name} {} {} {}",
            stage.exchanges.len(),
            stage.solve.iterations,
            stage.auxiliary_intervals
        )?;
        words(
            out,
            [
                stage.solve.true_residual,
                stage.max_gcl_residual,
                stage.min_density,
                stage.min_pressure,
            ]
            .into_iter()
            .chain(stage.mean_field),
        )?;
    }
    for (key, row) in step.ledger.faces() {
        let FaceKey3::Interior { lo, hi, hi_image } = key else {
            return Err("wall face in periodic wave step".into());
        };
        let [x, y, z] = hi_image.0;
        write!(
            out,
            "EVENT_EXCHANGE {} {} {x} {y} {z}",
            lo.entity(),
            hi.entity()
        )?;
        words(
            out,
            [
                row.old.area,
                row.predictor.area,
                row.predictor_raw_swept_volume,
                row.predictor_swept_volume_correction,
                row.raw_swept_volume,
                row.swept_volume_correction,
            ]
            .into_iter()
            .chain(row.old.rate)
            .chain(row.predictor.rate)
            .chain(row.predictor_gcl_exchange)
            .chain(row.gcl_exchange)
            .chain(step.report.predictor.exchanges[key])
            .chain(step.report.corrector.exchanges[key]),
        )?;
    }
    Ok(())
}

fn wave_step(
    sim: &mut PeriodicMhd3,
    dt: f64,
    step: usize,
    timings: &mut Option<impl Write>,
) -> Result<(StepReport3, PredictorState3)> {
    let Some(out) = timings else {
        return sim.step_with_certified_predictor(dt, PATH_IMAGE_BUDGET);
    };
    let (report, predictor, elapsed) =
        sim.step_with_certified_predictor_timed(dt, PATH_IMAGE_BUDGET)?;
    write!(out, "C02_STEP_WALL {step}")?;
    words(
        out,
        [
            elapsed.path_preparation,
            elapsed.tessellation,
            elapsed.geometry_operators,
            elapsed.heun_advance,
        ]
        .map(|duration| duration.as_secs_f64()),
    )?;
    write!(out, "C02_HEUN_WALL {step}")?;
    words(
        out,
        [
            elapsed.predictor_projection,
            elapsed.predictor_rates,
            elapsed.corrector_projection,
            elapsed.accepted_rates,
        ]
        .map(|duration| duration.as_secs_f64()),
    )?;
    Ok((report, predictor))
}

fn calibrate_compact(
    out: &mut impl Write,
    mut sim: PeriodicMhd3,
    wave: ObliqueWave3,
    cap_count: u32,
    steps: usize,
    initialization: Duration,
    timings: &mut Option<impl Write>,
) -> Result<()> {
    let end = ObliqueWave3::end_time();
    let cap = end / f64::from(cap_count);
    let profile = match sim.induction_correction() {
        InductionCorrection3::Screened => "m2c-oblique-compact-calibration-v1",
        InductionCorrection3::RefineResidual => "m2c-oblique-compact-residual-calibration-v1",
        InductionCorrection3::MeshScaledResidual => {
            "m2c-oblique-compact-mesh-scaled-residual-calibration-v1"
        }
        InductionCorrection3::MeshScaledResidualOnePass
        | InductionCorrection3::RectangularResidual
        | InductionCorrection3::LongestSideResidual
        | InductionCorrection3::MeshScaledResidualLattice => {
            return Err("unregistered calibration profile".into());
        }
    };
    writeln!(
        out,
        "{profile} {wave:?} {} {} {} {cap_count} {steps}",
        sim.cells().len(),
        sim.geometry().faces().len(),
        moving_mesh::parallel::team_size(),
    )?;
    write!(out, "TIMING 0")?;
    words(out, [initialization.as_secs_f64()])?;
    for step in 1..=steps {
        let t0 = sim.time();
        let cfl = sim.timestep_limit();
        let dt = cap.min(cfl).min(end - t0);
        let start = Instant::now();
        let (report, _) = wave_step(&mut sim, dt, step, timings)?;
        let elapsed = start.elapsed();
        write!(out, "TIMING {step}")?;
        words(out, [elapsed.as_secs_f64()])?;
        for (stage, report) in [
            ("predictor", &report.predictor),
            ("corrector", &report.corrector),
        ] {
            write!(
                out,
                "STEP {step} {stage} {} {}",
                report.exchanges.len(),
                report.solve.iterations
            )?;
            words(
                out,
                [
                    t0,
                    sim.time(),
                    dt,
                    cfl,
                    report.solve.true_residual,
                    report.max_gcl_residual,
                    report.min_density,
                    report.min_pressure,
                ]
                .into_iter()
                .chain(report.mean_field),
            )?;
        }
        let [old, predictor] = report.face_reconstruction_fallbacks;
        writeln!(out, "FACE_RECONSTRUCTION {step} {old} {predictor}")?;
    }
    let state = sim.checkpoint_bytes(b"C02 compact calibration v1")?;
    write!(out, "CHECKPOINT_SHA256 ")?;
    for byte in mhd_io::digest(&[&state]) {
        write!(out, "{byte:02x}")?;
    }
    writeln!(out)?;
    Ok(())
}

fn run(
    wave: ObliqueWave3,
    catalog_path: &str,
    selection: Selection<'_>,
    sample_phase: bool,
    time_stages: bool,
    rigid_rest_frame: bool,
) -> Result<()> {
    if time_stages
        && !matches!(
            selection,
            Selection::Evolve(..)
                | Selection::ProjectedInitial(_)
                | Selection::CalibrateCompact(..)
                | Selection::ResidualSegment(_)
        )
    {
        return Err("stage timing requires ordinary evolution or a compact calibration".into());
    }
    let catalog_text = fs::read_to_string(catalog_path)?;
    let catalog = motion_io::parse_catalog(&catalog_text).map_err(|e| e.to_string())?;
    if catalog
        .flow
        .values()
        .any(|p| p.sound_speed != 0. || p.velocity.iter().any(|v| !v.is_finite()))
    {
        return Err(
            "supply prescribed finite mesh velocities and zero sound-speed placeholders".into(),
        );
    }
    if sample_phase
        && !(wave == ObliqueWave3::Travelling
            && catalog.generators.len() == 16_usize.pow(3)
            && catalog.flow.values().all(|p| p.velocity == [0.; 3])
            && matches!(selection, Selection::Evolve(256, methods) if matches!(methods.face,
                   FaceReconstruction3::CompactCellAverages | FaceReconstruction3::WideCenterCompactJump)))
    {
        return Err(
            "phase sampling requires the matched 16-cubed fixed travelling-wave comparison".into(),
        );
    }
    let boost = if rigid_rest_frame {
        let supported = matches!(
            selection,
            Selection::ProjectedInitial(_) | Selection::LocalComparison(_)
        ) || matches!(selection, Selection::Evolve(_, methods)
                if methods.face == FaceReconstruction3::CompactCellAverages
                    && methods.correction == InductionCorrection3::MeshScaledResidual)
            || matches!(selection, Selection::ResidualSegment(request)
                if request.profile.correction() == InductionCorrection3::MeshScaledResidual);
        if !supported {
            return Err("the rigid mesh rest frame requires a mesh-scaled profile".into());
        }
        let translation = catalog
            .flow
            .values()
            .next()
            .ok_or("the rigid mesh rest frame requires generator velocities")?
            .velocity;
        if translation == [0.; 3]
            || catalog
                .flow
                .values()
                .any(|point| point.velocity != translation)
        {
            return Err("the rigid mesh rest frame requires one nonzero translation".into());
        }
        translation.map(|value| -value)
    } else {
        match selection {
            Selection::Boost(_, boost)
            | Selection::MetricSplitBoostStep(_, _, boost, _)
            | Selection::ProjectedSplitStep(_, _, boost, _)
            | Selection::MetricCheckpoint { boost, .. } => boost,
            Selection::CubicAffine(case) => case.boost(),
            _ => [0.; 3],
        }
    };
    let split = matches!(
        selection,
        Selection::MetricSplitBoostStep(..)
            | Selection::ProjectedSplitStep(..)
            | Selection::MetricCheckpoint { split: true, .. }
    );
    let velocity = catalog
        .flow
        .iter()
        .map(|(&id, p)| {
            let velocity = if split || boost == [0.; 3] {
                p.velocity
            } else {
                std::array::from_fn(|k| p.velocity[k] + boost[k])
            };
            (id, velocity)
        })
        .collect();
    let mut out = io::BufWriter::new(io::stdout().lock());
    if let Selection::GeometryClock(count) = selection {
        let geometry =
            HalfSpaceOracle3::build_indexed_periodic(catalog.domain, &catalog.generators)?;
        return event_clock(
            &mut out,
            wave,
            geometry.cells().len(),
            count,
            None,
            None,
            |clock, limits| {
                PeriodicMhd3::plan_indexed_event_geometry(&geometry, &velocity, clock, limits)
            },
        );
    }
    if matches!(selection, Selection::GeometryDeparture) {
        let support = HalfSpaceOracle3::try_supported_product(catalog.domain, &catalog.generators)?
            .ok_or("geometry departure requires a periodic Cartesian product")?;
        return geometry_departure(&mut out, wave, &support, &velocity);
    }
    if let Selection::GeometrySplitBoostClock { cap, translation } = selection {
        let geometry =
            HalfSpaceOracle3::build_indexed_periodic(catalog.domain, &catalog.generators)?;
        return event_clock(
            &mut out,
            wave,
            geometry.cells().len(),
            cap,
            None,
            Some(translation),
            |clock, limits| {
                PeriodicMhd3::plan_translated_indexed_event_geometry(
                    &geometry,
                    &velocity,
                    translation,
                    clock,
                    limits,
                )
            },
        );
    }
    if let Selection::GeometrySplitBoost {
        elapsed,
        translation,
    } = selection
    {
        return geometry_split_boost(
            &mut out,
            wave,
            catalog.domain,
            &catalog.generators,
            &velocity,
            elapsed,
            translation,
        );
    }
    let mut model = wave.model()?;
    if boost != [0.; 3] {
        for (reference, b) in model.reference_velocity.iter_mut().zip(boost) {
            *reference += b;
        }
    }
    let methods = match selection {
        Selection::Evolve(_, methods) => methods,
        Selection::ProjectedInitial(_) | Selection::LocalComparison(_) => CoupledMethods3 {
            face: FaceReconstruction3::CompactCellAverages,
            correction: InductionCorrection3::MeshScaledResidual,
            ..CoupledMethods3::default()
        },
        Selection::Rates(face) => CoupledMethods3 {
            face,
            ..CoupledMethods3::default()
        },
        Selection::AnalyticFieldTarget => CoupledMethods3 {
            face: FaceReconstruction3::CompactCellAverages,
            correction: InductionCorrection3::RefineResidual,
            ..CoupledMethods3::default()
        },
        Selection::CompactResidualRates { correction, .. } => CoupledMethods3 {
            face: FaceReconstruction3::CompactCellAverages,
            correction,
            ..CoupledMethods3::default()
        },
        Selection::CalibrateCompact(_, _, correction) => CoupledMethods3 {
            face: FaceReconstruction3::CompactCellAverages,
            correction,
            ..CoupledMethods3::default()
        },
        Selection::ResidualSegment(request) => CoupledMethods3 {
            face: FaceReconstruction3::CompactCellAverages,
            correction: request.profile.correction(),
            ..CoupledMethods3::default()
        },
        Selection::Boost(_, _) => CoupledMethods3 {
            face: FaceReconstruction3::CompactCellAverages,
            ..CoupledMethods3::default()
        },
        Selection::MetricEvent(_, _, _, magnetic) => CoupledMethods3 {
            magnetic,
            ..CoupledMethods3::default()
        },
        Selection::CubicAffine(case) => CoupledMethods3 {
            induction: case.induction(),
            magnetic: MagneticReconstruction3::PeriodicMetricCubic,
            ..CoupledMethods3::default()
        },
        Selection::MetricCheckpoint { .. } => CoupledMethods3 {
            magnetic: MagneticReconstruction3::PeriodicMetric,
            ..CoupledMethods3::default()
        },
        _ => CoupledMethods3::default(),
    };
    let projected_initial = matches!(
        selection,
        Selection::ProjectedInitial(_)
            | Selection::LocalComparison(_)
            | Selection::ResidualSegment(ResidualSegment {
                profile: ResidualSegmentProfile::ProjectedInitial,
                ..
            })
    );
    let start = Instant::now();
    let initialize = || {
        if let Selection::ProjectedSplitStep(_, _, _, magnetic) = selection {
            return PeriodicMhd3::from_projected_integrals_with_split_methods(
                catalog.domain,
                &catalog.generators,
                velocity,
                boost,
                model,
                CoupledMethods3 {
                    magnetic,
                    face: FaceReconstruction3::LimitedLinearResolvedLimiters,
                    ..CoupledMethods3::default()
                },
                |g, owner| {
                    let sample = wave.sample_boosted(g, owner, 0., boost)?;
                    Ok((sample.state, sample.mean_field))
                },
            );
        }
        if split {
            let face = match selection {
                Selection::MetricSplitBoostStep(_, _, _, face)
                | Selection::MetricCheckpoint { face, .. } => face,
                _ => FaceReconstruction3::LimitedLinear,
            };
            return PeriodicMhd3::from_conserved_integrals_with_split_translation_and_faces(
                catalog.domain,
                &catalog.generators,
                velocity,
                boost,
                model,
                face,
                |g, owner| Ok(wave.sample_boosted(g, owner, 0., boost)?.state),
            );
        }
        if projected_initial
            || matches!(selection, Selection::CubicAffine(case) if case.project_initial_field())
        {
            return PeriodicMhd3::from_conserved_integrals_with_projected_field(
                catalog.domain,
                &catalog.generators,
                velocity,
                model,
                methods,
                |g, owner| {
                    let sample = wave.sample_boosted(g, owner, 0., boost)?;
                    Ok((sample.state, sample.mean_field))
                },
            );
        }
        PeriodicMhd3::from_conserved_integrals_with_methods(
            catalog.domain,
            &catalog.generators,
            velocity,
            model,
            methods,
            |g, owner| Ok(wave.sample_boosted(g, owner, 0., boost)?.state),
        )
    };
    if let Selection::MetricCheckpoint {
        cap,
        level,
        boost,
        split,
        face,
        from,
        output,
    } = selection
    {
        let tag = match face {
            FaceReconstruction3::LimitedLinearResolvedFaces => {
                RESOLVED_FACE_METRIC_WINDOW_CHECKPOINT
            }
            FaceReconstruction3::LimitedLinearResolvedLimiters => {
                RESOLVED_LIMITERS_METRIC_WINDOW_CHECKPOINT
            }
            _ if split => SPLIT_METRIC_WINDOW_CHECKPOINT,
            _ => METRIC_WINDOW_CHECKPOINT,
        };
        let mut case = checkpoint_identity(tag, wave, cap, &catalog_text);
        if split || boost != [0.; 3] {
            let [x, y, z] = boost.map(f64::to_le_bytes);
            case = mhd_io::digest(&[&case, &x, &y, &z]);
        }
        let (sim, window, parent) = if let Some(parent) = from {
            let data = fs::read(parent)?;
            let (sim, window) = restore_window(&data, &case, tag, split.then_some(boost))?;
            (sim, window, Some(mhd_io::digest(&[&data])))
        } else {
            (initialize()?, 1, None)
        };
        let checkpoint = WindowCheckpoint {
            case,
            domain: tag,
            from: parent,
            output,
            window,
            boost,
        };
        return metric_event(
            &mut out,
            &sim,
            wave,
            cap,
            level,
            MetricSpan::Window,
            Some(checkpoint),
        );
    }
    let segment = match selection {
        Selection::ResidualSegment(request) => {
            let tag = request.profile.checkpoint_tag(rigid_rest_frame)?;
            let case = checkpoint_identity(tag, wave, request.cap, &catalog_text);
            Some((request, tag, case))
        }
        _ => None,
    };
    let (mut sim, start_step, parent_digest) = match segment {
        Some((
            ResidualSegment {
                from: Some(path),
                profile,
                ..
            },
            tag,
            case,
        )) => {
            let state = fs::read(path)?;
            let (sim, step) = restore_residual_segment(&state, &case, profile, tag)?;
            (sim, step, Some(mhd_io::digest(&[&state])))
        }
        _ => (initialize()?, 0, None),
    };
    let initialization = start.elapsed();
    let mut timings = time_stages.then(|| io::stderr().lock());
    if let Some(out) = &mut timings {
        write!(out, "C02_INIT_WALL")?;
        words(out, [initialization.as_secs_f64()])?;
    }
    let caps = match selection {
        Selection::LocalComparison(comparison) => {
            return local_steps::run(&mut out, sim, wave, boost, comparison);
        }
        Selection::Initial => None,
        Selection::Evolve(count, _)
        | Selection::ProjectedInitial(count)
        | Selection::Boost(count, _) => Some(count),
        Selection::ResidualSegment(request) => Some(request.cap),
        Selection::CalibrateCompact(cap, steps, _) => {
            return calibrate_compact(
                &mut out,
                sim,
                wave,
                cap,
                steps,
                initialization,
                &mut timings,
            );
        }
        Selection::Rates(_) => return induction_rates(&mut out, &sim, wave, false),
        Selection::DonorComparison => return induction_rates(&mut out, &sim, wave, true),
        Selection::AnalyticFieldTarget => return analytic_field_target(&mut out, &sim, wave),
        Selection::CompactResidualRates { compare_donor, .. } => {
            return induction_rates(&mut out, &sim, wave, compare_donor);
        }
        Selection::EventClock(count) => {
            return event_clock(
                &mut out,
                wave,
                sim.cells().len(),
                count,
                Some(sim.timestep_limit()),
                None,
                |clock, limits| sim.plan_certified_event_indexed_witnesses(clock, limits),
            );
        }
        Selection::MetricEvent(cap, level, full_window, _) => {
            let span = if full_window {
                MetricSpan::Window
            } else {
                MetricSpan::Step
            };
            return metric_event(&mut out, &sim, wave, cap, level, span, None);
        }
        Selection::MetricSplitBoostStep(cap, level, _, _) => {
            return metric_event(&mut out, &sim, wave, cap, level, MetricSpan::Step, None);
        }
        Selection::ProjectedSplitStep(cap, level, _, _) => {
            return metric_event(
                &mut out,
                &sim,
                wave,
                cap,
                level,
                MetricSpan::ProjectedSplitStep,
                None,
            );
        }
        Selection::CubicAffine(case) => return cubic_affine::run(&mut out, sim, wave, case),
        Selection::GeometryClock(_)
        | Selection::GeometryDeparture
        | Selection::GeometrySplitBoostClock { .. }
        | Selection::GeometrySplitBoost { .. }
        | Selection::MetricCheckpoint { .. } => {
            return Err("selected command must precede direct fluid construction".into());
        }
    };
    let end = ObliqueWave3::end_time();
    let header = match (sim.face_reconstruction(), sim.induction_transport()) {
        (
            FaceReconstruction3::CartesianAdaptiveHlld
            | FaceReconstruction3::CartesianColdHlld
            | FaceReconstruction3::CartesianResolvedHlld
            | FaceReconstruction3::CartesianGuideHlld
            | FaceReconstruction3::CartesianSlipHlld
            | FaceReconstruction3::CartesianCenteredHlld
            | FaceReconstruction3::CartesianDriftHlld
            | FaceReconstruction3::CompactCellAveragesHlld,
            _,
        ) => {
            return Err("unregistered full-HLLD Alfvén evolution profile".into());
        }
        (FaceReconstruction3::CompactCellAverages, _) if projected_initial => {
            "m2c-oblique-alfven-compact-cell-averages-projected-initial-v1"
        }
        (FaceReconstruction3::CompactCellAverages, _)
            if sim.induction_correction() == InductionCorrection3::RefineResidual =>
        {
            "m2c-oblique-alfven-compact-cell-averages-residual-correction-v1"
        }
        (FaceReconstruction3::CompactCellAverages, _)
            if sim.induction_correction() == InductionCorrection3::MeshScaledResidual =>
        {
            "m2c-oblique-alfven-compact-cell-averages-mesh-scaled-residual-v1"
        }
        (FaceReconstruction3::QuadraticCellAverages, _) => {
            "m2c-oblique-alfven-quadratic-cell-averages-v1"
        }
        (FaceReconstruction3::CompactCellAverages, _) => {
            "m2c-oblique-alfven-compact-cell-averages-v1"
        }
        (FaceReconstruction3::BlendedCellAverages, _) => {
            "m2c-oblique-alfven-blended-cell-averages-v1"
        }
        (FaceReconstruction3::WideCenterCompactJump, _) => {
            "m2c-oblique-alfven-wide-center-compact-jump-v1"
        }
        (_, InductionTransport3::LinearUpwind) => "m2c-oblique-alfven-v1",
        (_, InductionTransport3::LowDissipationPoint) => {
            "m2c-oblique-alfven-low-dissipation-point-v1"
        }
        (_, InductionTransport3::DirectionalUpwind) => "m2c-oblique-alfven-directional-upwind-v1",
    };
    let frame_suffix = if rigid_rest_frame {
        "-rigid-mesh-rest-v1"
    } else {
        ""
    };
    if start_step == 0 {
        write!(
            out,
            "{header}{frame_suffix} {wave:?} {} {}",
            moving_mesh::parallel::team_size(),
            caps.unwrap_or(0)
        )?;
        words(
            &mut out,
            [end, model.eos.gamma(), model.field_scale]
                .into_iter()
                .chain(model.mean_field)
                .chain(model.reference_velocity)
                .chain(sim.conservation_scales()),
        )?;
        snapshot(&mut out, &sim, wave, 0, boost)?;
        if sample_phase {
            phase_sample(&mut out, &sim, 0)?;
        }
    }
    let Some(count) = caps else {
        return Ok(());
    };
    let cap = end / f64::from(count);
    let mut step = start_step;
    let stop = match segment {
        Some((request, _, _)) => start_step
            .checked_add(request.steps)
            .ok_or("segment step overflow")?,
        None => usize::MAX,
    };
    while sim.time() < end && step < stop {
        let t0 = sim.time();
        let limit = sim.timestep_limit();
        let dt = cap.min(limit).min(end - t0);
        step += 1;
        let (report, predicted) = wave_step(&mut sim, dt, step, &mut timings)?;
        for (label, stage, cells, origin, offset) in [
            (
                "predictor",
                &report.predictor,
                predicted.cells.as_slice(),
                predicted.origin,
                predicted.gauge_offset,
            ),
            (
                "corrector",
                &report.corrector,
                sim.cells(),
                sim.origin(),
                sim.gauge_offset(),
            ),
        ] {
            let totals: [f64; 5] =
                std::array::from_fn(|k| cells.iter().map(|c| c.conserved[k]).sum());
            let transfers: [f64; 3] =
                std::array::from_fn(|k| stage.magnetic_transfers.iter().map(|v| v[k]).sum());
            let absolute: [f64; 3] =
                std::array::from_fn(|k| stage.magnetic_transfers.iter().map(|v| v[k].abs()).sum());
            let [ix, iy, iz] = origin.winding.0;
            write!(
                out,
                "STAGE {step} {label} {} {} {} {ix} {iy} {iz}",
                stage.solve.iterations,
                stage.auxiliary_intervals,
                stage.exchanges.len()
            )?;
            words(
                &mut out,
                [
                    t0,
                    sim.time(),
                    dt,
                    limit,
                    stage.solve.rhs_norm,
                    stage.solve.true_residual,
                    stage.max_gcl_residual,
                    stage.min_density,
                    stage.min_pressure,
                ]
                .into_iter()
                .chain(totals)
                .chain(stage.mean_field)
                .chain(origin.position)
                .chain(offset)
                .chain(transfers)
                .chain(absolute),
            )?;
        }
        if sim.face_reconstruction() != FaceReconstruction3::LimitedLinear {
            let [old, predictor] = report.face_reconstruction_fallbacks;
            writeln!(out, "FACE_RECONSTRUCTION {step} {old} {predictor}")?;
        }
        if sample_phase && ([1, 2, 4, 8].contains(&step) || step % 16 == 0 || sim.time() == end) {
            phase_sample(&mut out, &sim, step)?;
        }
    }
    let finished = sim.time().to_bits() == end.to_bits();
    if finished {
        snapshot(&mut out, &sim, wave, step, boost)?;
    } else if segment.is_none() || step != stop || !sim.time().is_finite() || sim.time() >= end {
        return Err("C02 did not reach the common represented final time".into());
    }
    if let Some((request, tag, case)) = segment {
        out.flush()?;
        drop(timings);
        let mut metadata = mhd_io::Encoder::new();
        metadata.string(tag);
        metadata.bytes(&case);
        metadata.usize(step);
        metadata.float(sim.time());
        let state = sim.checkpoint_bytes(&metadata.finish())?;
        publish_residual_state(request.output, &state)?;
        let mut receipt = io::stderr().lock();
        write!(
            receipt,
            "C02_SEGMENT {start_step} {step} {} {} ",
            u8::from(finished),
            state.len()
        )?;
        hexadecimal(&mut receipt, &mhd_io::digest(&[&state]))?;
        write!(receipt, " ")?;
        if let Some(parent) = parent_digest {
            hexadecimal(&mut receipt, &parent)?;
        } else {
            write!(receipt, "-")?;
        }
        words(&mut receipt, [sim.time()])?;
    }
    Ok(())
}

fn metric_window_args(count: &str, level: &str) -> Result<(u32, u8)> {
    let count = count.parse()?;
    let level = level.parse()?;
    if count == 0 || !(8..=10).contains(&level) {
        return Err("positive cap count and event refinement level 8 through 10 required".into());
    }
    Ok((count, level))
}

fn b01_boost(selection: &str) -> Result<Vec3> {
    match selection {
        "1" => Ok([2., -1., 0.5]),
        "2" => Ok([10., 7., -3.]),
        _ => Err("select B01 boost 1 or 2".into()),
    }
}

fn split_boost(selection: &str) -> Result<Vec3> {
    if selection == "0" {
        Ok([0.; 3])
    } else {
        b01_boost(selection)
    }
}

#[cfg(feature = "rounded-unit-periodic-chart")]
fn checkpoint_digest_argument(value: &str) -> Result<[u8; 32]> {
    let input = value.as_bytes();
    if input.len() != 64 || !input.iter().all(u8::is_ascii_hexdigit) {
        return Err("expected a 64-digit checkpoint identity".into());
    }
    let mut digest = [0; 32];
    for (byte, pair) in digest.iter_mut().zip(input.as_chunks::<2>().0) {
        *byte = u8::from_str_radix(std::str::from_utf8(pair)?, 16)?;
    }
    Ok(digest)
}

#[cfg(feature = "rounded-unit-periodic-chart")]
fn migrate_rounded_chart(
    input: &str,
    checkpoint: &str,
    source: &str,
    executable: &str,
    output: &str,
) -> Result<()> {
    let parent = fs::read(input)?;
    let candidate = PeriodicMhd3::migrate_rounded_unit_checkpoint(
        &parent,
        checkpoint_digest_argument(checkpoint)?,
        checkpoint_digest_argument(source)?,
        checkpoint_digest_argument(executable)?,
    )?;
    let mut file = fs::File::create_new(output)?;
    file.write_all(&candidate)?;
    file.sync_all()?;
    let mut stdout = io::stdout().lock();
    write!(
        &mut stdout,
        "B01_ROUNDED_UNIT_CHART_MIGRATION {} ",
        candidate.len()
    )?;
    hexadecimal(&mut stdout, &mhd_io::digest(&[&candidate]))?;
    writeln!(stdout)?;
    Ok(())
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    if args.as_slice() == ["geometry-limits"] {
        println!(
            "openmhd-c02-geometry-limits-v1 {} {}",
            HalfSpaceOracle3::MAX_PRODUCT_GENERATORS,
            HalfSpaceOracle3::MAX_INDEXED_GENERATORS
        );
        return Ok(());
    }
    #[cfg(feature = "rounded-unit-periodic-chart")]
    match args.as_slice() {
        [mode, input, checkpoint, source, executable, output]
            if mode == "migrate-rounded-chart-checkpoint" =>
        {
            return migrate_rounded_chart(input, checkpoint, source, executable, output);
        }
        _ => {}
    }
    let rigid_rest_frame = args.first().is_some_and(|arg| arg == "--rigid-rest-frame");
    let args = &args[usize::from(rigid_rest_frame)..];
    let sample_phase = args.first().is_some_and(|arg| arg == "--sample-phase");
    let time_stages = args.first().is_some_and(|arg| arg == "--time-stages");
    let args = &args[usize::from(sample_phase || time_stages)..];
    let (wave, catalog, threads, selection) =
        match args {
            [mode, wave, catalog, threads, comparison] if mode == "compare-local-steps-v1" => {
                (wave, catalog, threads, Selection::LocalComparison(local_steps::Comparison::parse(comparison)?))
            }
            [mode, wave, catalog, threads] if mode == "initial" => {
                (wave, catalog, threads, Selection::Initial)
            }
            [mode, wave, catalog, threads] if mode == "induction-rates" => {
                (wave, catalog, threads, Selection::Rates(FaceReconstruction3::LimitedLinear))
            }
            [mode, wave, catalog, threads] if mode == "induction-quadratic-cell-averages-v1" => {
                (wave, catalog, threads, Selection::Rates(FaceReconstruction3::QuadraticCellAverages))
            }
            [mode, wave, catalog, threads] if mode == "induction-compact-cell-averages-v1" => {
                (wave, catalog, threads, Selection::Rates(FaceReconstruction3::CompactCellAverages))
            }
            [mode, wave, catalog, threads] if mode == "induction-blended-cell-averages-v1" => {
                (wave, catalog, threads, Selection::Rates(FaceReconstruction3::BlendedCellAverages))
            }
            [mode, wave, catalog, threads] if mode == "induction-wide-center-compact-jump-v1" => {
                (wave, catalog, threads, Selection::Rates(FaceReconstruction3::WideCenterCompactJump))
            }
            [mode, wave, catalog, threads] if mode == "induction-donor" => {
                (wave, catalog, threads, Selection::DonorComparison)
            }
            [mode, wave, catalog, threads]
                if matches!(
                    mode.as_str(),
                    "induction-compact-cell-averages-residual-correction-v1"
                        | "induction-compact-residual-donor-v1"
                        | "induction-compact-cell-averages-mesh-scaled-residual-v1"
                ) =>
            {
                let compare_donor = mode == "induction-compact-residual-donor-v1";
                let correction = if mode == "induction-compact-cell-averages-mesh-scaled-residual-v1" {
                    InductionCorrection3::MeshScaledResidual
                } else {
                    InductionCorrection3::RefineResidual
                };
                (wave, catalog, threads, Selection::CompactResidualRates { correction, compare_donor })
            }
            [mode, wave, catalog, threads] if mode == "induction-target-analytic-field-v1" => {
                (wave, catalog, threads, Selection::AnalyticFieldTarget)
            }
            [mode, wave, catalog, threads] if mode == "geometry-departure" => {
                (wave, catalog, threads, Selection::GeometryDeparture)
            }
            [mode, wave, catalog, threads, elapsed, boost] if mode == "geometry-split-boost" => {
                let elapsed = f64::from_bits(u64::from_str_radix(elapsed, 16)?);
                if !elapsed.is_finite() || elapsed <= 0. {
                    return Err("a positive represented elapsed time is required".into());
                }
                let translation = b01_boost(boost)?;
                (wave, catalog, threads, Selection::GeometrySplitBoost { elapsed, translation })
            }
            [mode, wave, catalog, threads, count, boost] if mode == "geometry-split-boost-clock" => {
                let cap = count.parse()?;
                if cap == 0 {
                    return Err("positive timestep cap count required".into());
                }
                let translation = b01_boost(boost)?;
                (wave, catalog, threads, Selection::GeometrySplitBoostClock { cap, translation })
            }
            [mode, wave, catalog, threads, count, level]
                if matches!(mode.as_str(), "shared-face-cubic-affine-heun" | "shared-face-cubic-affine-rk4"
                            | "shared-face-cubic-affine-donor-trace"
                            | "shared-face-cubic-directional-heun" | "shared-face-cubic-directional-rk4"
                            | "shared-face-cubic-projected-heun" | "shared-face-cubic-projected-rk4") =>
            {
                let case = cubic_affine::AffineCase::parse(mode, count, level)?;
                (wave, catalog, threads, Selection::CubicAffine(case))
            }
            [mode, wave, catalog, threads, count, level]
                if matches!(
                    mode.as_str(),
                    "metric-event-step" | "metric-event-window"
                        | "shared-face-cubic-event-step" | "shared-face-cubic-event-window"
                ) =>
            {
                let (cap, level) = metric_window_args(count, level)?;
                let magnetic = if mode.starts_with("shared-face-cubic-") {
                    MagneticReconstruction3::PeriodicMetricCubic
                } else {
                    MagneticReconstruction3::PeriodicMetric
                };
                (wave, catalog, threads, Selection::MetricEvent(cap, level, mode.ends_with("-window"), magnetic))
            }
            [mode, wave, catalog, threads, count, level, output]
                if mode == "metric-event-checkpoint" =>
            {
                let (cap, level) = metric_window_args(count, level)?;
                (wave, catalog, threads, Selection::MetricCheckpoint { cap, level, boost: [0.; 3], split: false, face: FaceReconstruction3::LimitedLinear, from: None, output })
            }
            [mode, wave, catalog, threads, count, level, boost] if matches!(mode.as_str(),
                "metric-event-split-projected-step" | "metric-event-split-projected-compact-step") => {
                let magnetic = if mode == "metric-event-split-projected-compact-step" {
                    MagneticReconstruction3::PeriodicMetricCompact
                } else {
                    MagneticReconstruction3::PeriodicMetric
                };
                let (cap, level) = metric_window_args(count, level)?;
                (wave, catalog, threads, Selection::ProjectedSplitStep(cap, level, split_boost(boost)?, magnetic))
            }
            [mode, wave, catalog, threads, count, level, boost]
                if matches!(
                    mode.as_str(),
                    "metric-event-split-boost-step"
                        | "metric-event-split-resolved-face-step"
                        | "metric-event-split-resolved-limiters-step"
                ) =>
            {
                let (cap, level) = metric_window_args(count, level)?;
                let face = match mode.as_str() {
                    "metric-event-split-resolved-face-step" => FaceReconstruction3::LimitedLinearResolvedFaces,
                    "metric-event-split-resolved-limiters-step" => FaceReconstruction3::LimitedLinearResolvedLimiters,
                    _ => FaceReconstruction3::LimitedLinear,
                };
                (wave, catalog, threads, Selection::MetricSplitBoostStep(cap, level, split_boost(boost)?, face))
            }
            [mode, wave, catalog, threads, count, level, boost, output]
                if matches!(
                    mode.as_str(),
                    "metric-event-boost-checkpoint" | "metric-event-split-boost-checkpoint"
                        | "metric-event-split-resolved-face-checkpoint"
                        | "metric-event-split-resolved-limiters-checkpoint"
                ) =>
            {
                let (cap, level) = metric_window_args(count, level)?;
                let split = mode != "metric-event-boost-checkpoint";
                let boost = if split { split_boost(boost)? } else { b01_boost(boost)? };
                let face = match mode.as_str() {
                    "metric-event-split-resolved-face-checkpoint" => FaceReconstruction3::LimitedLinearResolvedFaces,
                    "metric-event-split-resolved-limiters-checkpoint" => {
                        if level != 8 {
                            return Err("resolved-limiters B01 checkpoint requires level 8".into());
                        }
                        FaceReconstruction3::LimitedLinearResolvedLimiters
                    }
                    _ => FaceReconstruction3::LimitedLinear,
                };
                (wave, catalog, threads, Selection::MetricCheckpoint { cap, level, boost, split, face, from: None, output })
            }
            [mode, wave, catalog, threads, count, level, input, output]
                if mode == "metric-event-resume" =>
            {
                let (cap, level) = metric_window_args(count, level)?;
                let checkpoint = Selection::MetricCheckpoint { cap, level, boost: [0.; 3], split: false, face: FaceReconstruction3::LimitedLinear, from: Some(input), output };
                (wave, catalog, threads, checkpoint)
            }
            [mode, wave, catalog, threads, count, level, boost, input, output]
                if matches!(
                    mode.as_str(),
                    "metric-event-split-boost-resume"
                        | "metric-event-split-resolved-face-resume"
                        | "metric-event-split-resolved-limiters-resume"
                ) =>
            {
                let (cap, level) = metric_window_args(count, level)?;
                let face = match mode.as_str() {
                    "metric-event-split-resolved-face-resume" => FaceReconstruction3::LimitedLinearResolvedFaces,
                    "metric-event-split-resolved-limiters-resume" => FaceReconstruction3::LimitedLinearResolvedLimiters,
                    _ => FaceReconstruction3::LimitedLinear,
                };
                if face != FaceReconstruction3::LimitedLinear && level != 8 {
                    return Err("resolved-face B01 continuation requires level 8".into());
                }
                let checkpoint = Selection::MetricCheckpoint {
                    cap, level, boost: split_boost(boost)?, split: true, face, from: Some(input), output,
                };
                (wave, catalog, threads, checkpoint)
            }
            [mode, wave, catalog, threads, cap, steps, output]
                if ResidualSegmentProfile::from_mode(mode, "evolve-").is_some() =>
            {
                let profile = ResidualSegmentProfile::from_mode(mode, "evolve-")
                    .ok_or("unknown residual evolution profile")?;
                let request = ResidualSegment::new(profile, cap, steps, None, output)?;
                (wave, catalog, threads, Selection::ResidualSegment(request))
            }
            [mode, wave, catalog, threads, cap, steps, input, output]
                if ResidualSegmentProfile::from_mode(mode, "resume-").is_some() =>
            {
                let profile = ResidualSegmentProfile::from_mode(mode, "resume-")
                    .ok_or("unknown residual restart profile")?;
                let request = ResidualSegment::new(profile, cap, steps, Some(input), output)?;
                (wave, catalog, threads, Selection::ResidualSegment(request))
            }
            [mode, wave, catalog, threads, count, steps]
                if matches!(
                    mode.as_str(),
                    "calibrate-compact-cell-averages-v1"
                        | "calibrate-compact-cell-averages-residual-correction-v1"
                        | "calibrate-compact-cell-averages-mesh-scaled-residual-v1"
                ) =>
            {
                let cap: u32 = count.parse()?;
                let steps: usize = steps.parse()?;
                if steps == 0 || steps >= cap as usize {
                    return Err("calibration steps must be positive and below the cap count".into());
                }
                let correction = match mode.as_str() {
                    "calibrate-compact-cell-averages-residual-correction-v1" => InductionCorrection3::RefineResidual,
                    "calibrate-compact-cell-averages-mesh-scaled-residual-v1" => InductionCorrection3::MeshScaledResidual,
                    _ => InductionCorrection3::Screened,
                };
                (wave, catalog, threads, Selection::CalibrateCompact(cap, steps, correction))
            }
            [mode, wave, catalog, threads, count, boost]
                if mode == "evolve-compact-cell-averages-boost-v1" =>
            {
                let cap: u32 = count.parse()?;
                let speed = b01_boost(boost)?;
                if cap == 0 {
                    return Err("positive timestep cap count required".into());
                }
                (wave, catalog, threads, Selection::Boost(cap, speed))
            }
            [mode, wave, catalog, threads, count]
                if matches!(
                    mode.as_str(),
                    "evolve" | "evolve-low-dissipation-point-v1" | "evolve-quadratic-cell-averages-v1"
                        | "evolve-compact-cell-averages-v1" | "evolve-blended-cell-averages-v1"
                        | "evolve-wide-center-compact-jump-v1"
                        | "evolve-compact-cell-averages-residual-correction-v1"
                        | "evolve-compact-cell-averages-mesh-scaled-residual-v1"
                        | "evolve-compact-cell-averages-projected-initial-v1"
                        | "event-clock" | "geometry-clock"
                ) => {
                let n: u32 = count.parse()?;
                if n == 0 {
                    return Err("positive timestep cap count required".into());
                }
                let selection = match mode.as_str() {
                    "evolve" => Selection::Evolve(n, CoupledMethods3::default()),
                    "evolve-low-dissipation-point-v1" => {
                        Selection::Evolve(n, CoupledMethods3 {
                            induction: InductionTransport3::LowDissipationPoint,
                            ..CoupledMethods3::default()
                        })
                    }
                    "evolve-quadratic-cell-averages-v1" => {
                        Selection::Evolve(n, CoupledMethods3 {
                            face: FaceReconstruction3::QuadraticCellAverages,
                            ..CoupledMethods3::default()
                        })
                    }
                    "evolve-compact-cell-averages-v1" => {
                        Selection::Evolve(n, CoupledMethods3 {
                            face: FaceReconstruction3::CompactCellAverages,
                            ..CoupledMethods3::default()
                        })
                    }
                    "evolve-blended-cell-averages-v1" => {
                        Selection::Evolve(n, CoupledMethods3 {
                            face: FaceReconstruction3::BlendedCellAverages,
                            ..CoupledMethods3::default()
                        })
                    }
                    "evolve-wide-center-compact-jump-v1" => {
                        Selection::Evolve(n, CoupledMethods3 {
                            face: FaceReconstruction3::WideCenterCompactJump,
                            ..CoupledMethods3::default()
                        })
                    }
                    "evolve-compact-cell-averages-residual-correction-v1" => {
                        Selection::Evolve(n, CoupledMethods3 {
                            face: FaceReconstruction3::CompactCellAverages,
                            correction: InductionCorrection3::RefineResidual,
                            ..CoupledMethods3::default()
                        })
                    }
                    "evolve-compact-cell-averages-mesh-scaled-residual-v1" => {
                        Selection::Evolve(n, CoupledMethods3 {
                            face: FaceReconstruction3::CompactCellAverages,
                            correction: InductionCorrection3::MeshScaledResidual,
                            ..CoupledMethods3::default()
                        })
                    }
                    "evolve-compact-cell-averages-projected-initial-v1" => {
                        Selection::ProjectedInitial(n)
                    }
                    "event-clock" => Selection::EventClock(n),
                    _ => Selection::GeometryClock(n),
                };
                (wave, catalog, threads, selection)
            }
            _ => return Err(
                    "expected initial, induction-rates, induction-donor, induction-target-analytic-field-v1, induction-quadratic-cell-averages-v1, induction-compact-cell-averages-v1, induction-blended-cell-averages-v1, induction-wide-center-compact-jump-v1 or geometry-departure with WAVE CATALOG THREADS. Evolution or clocks also take CAP_COUNT. Prefix the matched fixed travelling comparison with --sample-phase to record accepted-time mode data. The metric-event and shared-face-cubic-event step and window modes take CAP_COUNT LEVEL. Metric-event-checkpoint takes CAP_COUNT LEVEL OUTPUT, metric-event-boost-checkpoint takes CAP_COUNT LEVEL BOOST OUTPUT, and metric-event-resume takes CAP_COUNT LEVEL INPUT OUTPUT. Residual-segment evolution takes CAP_COUNT STEPS OUTPUT, and resume takes CAP_COUNT STEPS INPUT OUTPUT. Use the stem residual-segment-v1, mesh-scaled-residual-segment-v1 or projected-initial-segment-v1 with evolve- or resume-. Calibrate-compact-cell-averages-v1 and calibrate-compact-cell-averages-residual-correction-v1 take CAP_COUNT STEPS. Prefix ordinary evolution, residual segments or compact calibration with --time-stages for wall-clock phases on stderr. Prefix mesh-scaled and projected-initial periods or segments with --rigid-rest-frame to use the rigid mesh rest frame. Evolve-compact-cell-averages-boost-v1 takes CAP_COUNT BOOST"
                    .into(),
            ),
        };
    let wave = match wave.as_str() {
        "travelling" => ObliqueWave3::Travelling,
        "standing" => ObliqueWave3::Standing,
        "travelling-low-beta" => {
            if !matches!(
                selection,
                Selection::CubicAffine(case) if case.induction() == InductionTransport3::DirectionalUpwind
            ) {
                return Err(
                    "travelling-low-beta requires the directional cubic time comparison".into(),
                );
            }
            ObliqueWave3::TravellingLowBeta
        }
        _ => return Err("expected travelling, standing or travelling-low-beta".into()),
    };
    moving_mesh::parallel::with_threads(threads.parse()?, || {
        run(
            wave,
            catalog,
            selection,
            sample_phase,
            time_stages,
            rigid_rest_frame,
        )
    })??;
    Ok(())
}
