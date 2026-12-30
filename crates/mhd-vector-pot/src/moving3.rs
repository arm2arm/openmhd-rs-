//! Coupled ideal MHD on smooth prescribed periodic 3D Voronoi trajectories.
//! The finite-step reference supports a rigid translation or a non-crossing
//! product of moving planes. General deforming topology needs an event controller.
mod cartesian;
pub mod characteristic;
mod checkpoint;
pub use checkpoint::{ParentAssembly3, ParentWork3, StoredState3};
pub mod event;
mod expansion;
mod fluid_motion;
#[cfg(test)]
mod frozen_tube;
mod gauge_rates;
pub use fluid_motion::MeshMotion3;
pub use gauge_rates::{GaugeRate3, ScreenRate3};
pub mod kinematic;
pub mod ledger;
pub mod local_steps;
mod magnetic;
pub mod midpoint;
mod orbit;
pub mod owned;
pub use orbit::OrbitalShear3;
mod profile;
mod projection;
mod remap;
pub use remap::{CellAction3, CellEdit3, SeparatedEdits3};
mod stage;
mod time_reference;
use crate::operators3::{SharedFaceCurl3, StencilKeys3};
use magnetic::MagneticStage;
use mhd_core::{Conservative, IdealGas, cross, dot};
use moving_mesh::parallel;
use moving_mesh::parallel::peers::{noted, timed};
use moving_mesh::three_d::kinetic::contact::KineticPeriodicIndex3;
use moving_mesh::three_d::{operator_mesh::CellId, sweeps::SharedSweeps3, *};
use projection::{Normal, ScreenedCurl};
use stage::{
    CellAverageFaceFits, Closure, FacePotential, PotentialJet, RawPotentialRate3,
    linear::LinearFits,
};
use std::{
    collections::BTreeMap,
    num::NonZeroUsize,
    sync::Arc,
    time::{Duration, Instant},
};

pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;

/// Only a negative fixed-support certificate selects the event integrator.
/// A failed geometry proof, invalid state or budget error must still abort.
#[derive(Debug)]
struct NeedsEvent {
    owner: CellId,
    width: f64,
}

impl std::fmt::Display for NeedsEvent {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(
            f,
            "vertex supports require event resolution for {}",
            self.owner.entity()
        )
    }
}

impl std::error::Error for NeedsEvent {}
fn axpy<const N: usize>(a: [f64; N], s: f64, b: [f64; N]) -> [f64; N] {
    std::array::from_fn(|k| a[k] + s * b[k])
}
fn add<const N: usize>(a: [f64; N], b: [f64; N]) -> [f64; N] {
    axpy(a, 1., b)
}
fn sub<const N: usize>(a: [f64; N], b: [f64; N]) -> [f64; N] {
    axpy(a, -1., b)
}

/// Face rates of one stage: geometry, rows in its face order and the keyed map.
type FaceRates<'a, const N: usize> = (
    GeometryEpoch3,
    &'a [[f64; N]],
    &'a BTreeMap<FaceKey3, [f64; N]>,
);
/// Cell averages of one stage: geometry, rows in its cell order and the keyed map.
type CellRows<'a, const N: usize> = (
    GeometryEpoch3,
    &'a [[f64; N]],
    &'a BTreeMap<CellId, [f64; N]>,
);

/// Time-integrated face rates on the sweep's union of faces. Rates evaluated on
/// the sweep's own endpoint geometries are read by face index, others by key.
fn integrated_on_sweep<const N: usize>(
    sweep: &SharedSweeps3,
    old: FaceRates<'_, N>,
    new: Option<FaceRates<'_, N>>,
    dt: f64,
) -> Vec<[f64; N]> {
    if old.0 != sweep.start_epoch || new.is_some_and(|stage| stage.0 != sweep.end_epoch) {
        return ledger::integrated_rows(sweep.faces().keys(), old.2, new.map(|stage| stage.2), dt);
    }
    let sources = sweep.endpoint_faces();
    parallel::map(sources.len(), |j| {
        let [start, end] = sources[j];
        let initial = start.map_or([0.; N], |i| old.1[i]);
        let rate = match new {
            None => initial,
            Some((_, rows, _)) => add(initial, end.map_or([0.; N], |i| rows[i])).map(|x| 0.5 * x),
        };
        rate.map(|x| dt * x)
    })
}

/// Cell averages in the sweep's owner order. Both endpoint geometries keep
/// that order, so rows evaluated on either are used directly.
fn averages_on_sweep<'a, const N: usize>(
    sweep: &SharedSweeps3,
    stage: CellRows<'a, N>,
) -> std::result::Result<std::borrow::Cow<'a, [[f64; N]]>, sweeps::SweepError3> {
    if (stage.0 == sweep.start_epoch || stage.0 == sweep.end_epoch)
        && stage.1.len() == sweep.owners().len()
    {
        Ok(std::borrow::Cow::Borrowed(stage.1))
    } else {
        sweep_rows(stage.2, sweep).map(std::borrow::Cow::Owned)
    }
}

/// Values of a per-owner map in the sweep's owner order, if it has exactly those keys.
fn sweep_rows<const N: usize>(
    map: &BTreeMap<CellId, [f64; N]>,
    sweep: &SharedSweeps3,
) -> std::result::Result<Vec<[f64; N]>, sweeps::SweepError3> {
    if map.len() == sweep.owners().len() && map.keys().eq(sweep.owners()) {
        Ok(map.values().copied().collect())
    } else {
        Err(sweeps::SweepError3::ExchangeCatalog)
    }
}

/// Values of a per-owner map in the geometry's cell order. Cells are stored
/// in ascending owner order, so this is normally the map's own value order.
fn owner_rows<'a, V>(map: &'a BTreeMap<CellId, V>, g: &ValidatedGeometry3) -> Vec<&'a V> {
    if map.len() == g.cells().len()
        && map
            .keys()
            .zip(g.cells())
            .all(|(&id, c)| id == c.generator.id)
    {
        map.values().collect()
    } else {
        g.cells().iter().map(|c| &map[&c.generator.id]).collect()
    }
}

#[derive(Clone, Copy, Debug)]
pub struct Model3 {
    pub eos: IdealGas,
    pub mean_field: Vec3,
    pub reference_velocity: Vec3,
    /// Fixed positive initial magnetic scale for the 1e-9 configured-mean check.
    pub field_scale: f64,
}

impl Model3 {
    fn advanced_gauge(&self, start: Vec3, dt: f64) -> Result<Vec3> {
        let offset = axpy(start, dt, cross(self.reference_velocity, self.mean_field));
        if !offset.iter().all(|x| x.is_finite()) {
            return Err("nonfinite constant gauge offset".into());
        }
        Ok(offset)
    }
}

/// Face donor for the advective part of the centroid potential rate.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum InductionTransport3 {
    #[default]
    LinearUpwind,
    /// Compact point reconstruction with the fixed 31/64 downstream blend.
    LowDissipationPoint,
    /// Select each donor by the coefficient of the directional least-squares rate.
    DirectionalUpwind,
}

/// The spatial shared-face curl used from initialization through each stage.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum MagneticReconstruction3 {
    #[default]
    Topological,
    /// Smooth metric support with analytic one-sided tangents at Cartesian splits.
    PeriodicMetric,
    /// Quadratic shared-face fit with a smooth support radius of 2.5 cell widths.
    PeriodicMetricCompact,
    /// Two-and-a-half-width cubic Stokes reconstruction on the same periodic stages.
    PeriodicMetricCubic,
    /// Four-width cubic Stokes reconstruction for anisotropic compressed cells.
    PeriodicMetricCubicWide,
}

/// Spatial traces and limiter policies for the coupled update.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum FaceReconstruction3 {
    #[default]
    LimitedLinear,
    /// Use owner-cell states on roundoff-area faces and keep those faces out of gas limiting.
    LimitedLinearResolvedFaces,
    /// Also keep roundoff-area faces out of the potential limiter.
    LimitedLinearResolvedLimiters,
    /// Smooth-flow comparator constrained to the conserved owner-cell mean.
    QuadraticCellAverages,
    /// Refit the gradient on the face neighbours using the wide quadratic curvature.
    CompactCellAverages,
    /// Identical compact traces with full HLLD weight and the usual HLL fallback.
    /// This experimental 3D face profile is separate from the C03 baseline.
    CompactCellAveragesHlld,
    /// Sensor-selected line averages and compact HLLD on regular periodic cubes.
    CartesianAdaptiveHlld,
    /// As above, with extra flattening at magnetically dominated pressure jumps.
    CartesianColdHlld,
    /// Use distinct periodic owners, increasing the stencil order where possible.
    CartesianResolvedHlld,
    /// Add a bounded donor-cell HLL flux at shocks with a coherent guide field.
    CartesianGuideHlld,
    /// Restore a local fifth-order face trace for resolved bulk transport.
    CartesianSlipHlld,
    /// Limit the upwind jump correction to pressure-resolved bulk transport.
    CartesianCenteredHlld,
    /// Isolate the normal bulk speed in a conservative ALE transport term.
    CartesianDriftHlld,
    /// Smooth fifth-order line averages on periodic rectangular products.
    /// Requires six distinct owners and a maximum 2:1 width range per stencil.
    ProductHlld,
    /// Average the wide quadratic and compact refitted gradients.
    BlendedCellAverages,
    /// Combine the wide face-pair mean with the compact conserved jump.
    WideCenterCompactJump,
}

/// Response of the screened curl solve to the conservative rate defect.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum InductionCorrection3 {
    #[default]
    Screened,
    /// Reapply the same screened solve to the remaining physical defect.
    RefineResidual,
    /// Scale the normal-matrix screen by the squared cell-to-box length ratio.
    MeshScaledResidual,
    /// Same two-pass equations and volume scale. Also try a direct Fourier
    /// solve when the uniform lattice has different counts along its axes.
    /// Each candidate must pass the full sparse residual check.
    RectangularResidual,
    /// Two residual passes, with (cell volume)^(2/3) divided by the square
    /// of the longest periodic length. Opt in for rectangular domains.
    LongestSideResidual,
    /// The same equations with one pass over the matrix in each iteration.
    /// Sums are grouped differently, so results agree up to rounding. Serial
    /// (one rank, any team) only.
    MeshScaledResidualOnePass,
    /// One pass, with a Fourier preconditioner from the lattice average of the
    /// operator. The iterates differ, so results agree to the solver tolerance.
    MeshScaledResidualLattice,
}

impl InductionCorrection3 {
    pub fn mesh_scaled(self) -> bool {
        matches!(
            self,
            Self::MeshScaledResidual
                | Self::RectangularResidual
                | Self::LongestSideResidual
                | Self::MeshScaledResidualOnePass
                | Self::MeshScaledResidualLattice
        )
    }

    /// Whether the normal product reads the matrix once per iteration.
    pub(crate) fn one_pass(self) -> bool {
        matches!(
            self,
            Self::MeshScaledResidualOnePass | Self::MeshScaledResidualLattice
        )
    }
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct CoupledMethods3 {
    pub induction: InductionTransport3,
    pub magnetic: MagneticReconstruction3,
    pub face: FaceReconstruction3,
    pub correction: InductionCorrection3,
}

#[derive(Clone, Copy, Debug)]
pub struct CellState3 {
    pub conserved: Conservative,
    pub potential: Vec3,
    pub phi: f64,
}
impl CellState3 {
    fn write(&self, out: &mut Vec<f64>) {
        out.extend(self.conserved);
        out.extend(self.potential);
        out.push(self.phi);
    }
    fn read(words: &mut parallel::peers::Words<'_>) -> Option<Self> {
        Some(Self {
            conserved: words.floats()?,
            potential: words.floats()?,
            phi: words.float()?,
        })
    }
}
/// Material integrals on one physical cell. The fifth component contains
/// internal plus kinetic energy. Magnetic energy comes from the stored curl.
#[derive(Clone, Copy, Debug)]
pub struct CellMaterial3 {
    pub gas_conserved: Conservative,
    pub potential: Vec3,
    pub phi: f64,
}
#[derive(Clone, Copy, Debug)]
pub struct SolveReport {
    /// Conjugate-gradient iterations summed over normal solves. Direct solves add zero.
    pub iterations: usize,
    /// Largest normal-equation RHS norm over the solves.
    pub rhs_norm: f64,
    /// Largest true residual. Relative for each active solve, absolute below the RHS floor.
    pub true_residual: f64,
}
#[derive(Debug)]
pub struct StageReport3 {
    pub solve: SolveReport,
    pub max_gcl_residual: f64,
    pub max_relative_sweep_correction: f64,
    pub auxiliary_intervals: usize,
    pub mean_field: Vec3,
    pub min_pressure: f64,
    pub min_density: f64,
    /// Cellwise S21: geometry, raw potential, screened correction. Code energy units.
    pub magnetic_transfers: Vec<[f64; 3]>,
    /// S14 finite-volume induction target on the rebuilt cells (separate from curl B).
    pub target_field: Vec<Vec3>,
    /// Corrected, time-integrated gas (5) and completed induction (3) exchanges.
    pub exchanges: BTreeMap<FaceKey3, [f64; 8]>,
    /// The dual-energy switch at this stage; `None` without the opt-in closure.
    pub dual: Option<DualStageReport3>,
}

/// What the opt-in dual-energy switch did at one stage closure.
#[derive(Clone, Debug)]
pub struct DualStageReport3 {
    /// Cell-integrated entropy ∫ρA dV after the switch, in cell order.
    pub entropy: Vec<f64>,
    /// Branch taken by each cell (true: pressure from the entropy).
    pub entropy_branch: Vec<bool>,
    /// Cells flagged as the post-shock side of a detected shock face by the
    /// rates that produced this stage.
    pub shocked: Vec<bool>,
    /// Cells on the pre-shock (low-pressure) side of a detected shock face.
    pub pre_shock: Vec<bool>,
    /// Cells whose cold test held.
    pub cold: Vec<bool>,
    /// Cells whose advected entropy was not finite and positive.
    pub invalid_entropy: usize,
    /// Detected shock faces in the rates that produced this stage.
    pub shock_faces: usize,
    /// Total energy added by the entropy-branch resets at this stage (code units).
    pub injected: f64,
    /// Cumulative injection of the accepted steps before this one.
    pub injected_before: f64,
    /// Minimum entropy pressure and minimum pre-reset energy pressure in
    /// entropy-branch cells. Both are infinite if the branch was unused.
    pub min_entropy_branch_pressures: [f64; 2],
}
#[derive(Debug)]
pub struct StepReport3 {
    pub predictor: StageReport3,
    pub corrector: StageReport3,
    /// One-sided curl tangents at the old state and the endpoint predictor, respectively.
    pub cartesian_departure_sides: [Option<DepartureSide3>; 2],
    /// Whole-face fallbacks at the old state and endpoint predictor.
    pub face_reconstruction_fallbacks: [usize; 2],
    /// Face Riemann calls to evaluate the predictor and accepted endpoint
    /// rates, including extra donor fluxes. The old rates were already cached.
    pub riemann_solves: usize,
}

/// Actual first-stage state on the same endpoint cells as the accepted step.
#[derive(Debug)]
pub struct PredictorState3 {
    pub cells: Vec<CellState3>,
    pub field: Vec<Vec3>,
    pub origin: AuxiliaryOrigin3,
    pub gauge_offset: Vec3,
}

/// Magnetic rates on the current cell volumes, in persistent owner order.
#[derive(Debug)]
pub struct InductionRateDiagnostics3 {
    /// Change due to the motion of the shared-face curl.
    pub geometry: Vec<Vec3>,
    /// Curl of the unscreened potential rate.
    pub raw: Vec<Vec3>,
    /// Curl of the screened correction per unit time.
    pub correction: Vec<Vec3>,
    /// Finite-volume rate reconstructed from the stored stage defect.
    pub target: Vec<Vec3>,
    pub solve: SolveReport,
}

/// Finite-volume induction rates on one geometry with two magnetic fields.
#[derive(Debug)]
pub struct InductionTargetComparison3 {
    pub stored_field_target: Vec<Vec3>,
    pub supplied_field_target: Vec<Vec3>,
    pub face_fallbacks: [usize; 2],
    pub max_pressure_difference: f64,
}

/// Current-stage curl rates on the accepted gas and mesh, with a second
/// donor evaluated for comparison. Each row has an unchanged physical target.
#[derive(Debug)]
pub struct InductionDonorDiagnostics3 {
    pub baseline: InductionRateDiagnostics3,
    pub guide_cleaning: Vec<Vec3>,
    pub electromotive: Vec<Vec3>,
    /// Includes the minus sign from the potential equation.
    pub distortion: Vec<Vec3>,
    pub baseline_transport: Vec<Vec3>,
    pub low_dissipation_transport: Vec<Vec3>,
    pub low_dissipation_raw: Vec<Vec3>,
    pub low_dissipation_correction: Vec<Vec3>,
    pub finite_volume: Vec<Vec3>,
    pub low_dissipation_solve: SolveReport,
}

/// One linear potential donor pair on a represented accepted geometry.
#[derive(Clone, Copy, Debug)]
pub struct PotentialDonorObservation3 {
    pub owner: CellId,
    pub face: FaceKey3,
    pub forward: bool,
    pub centroid_contraction: f64,
    pub rate_weight: f64,
    pub neighbour_minus_owner: Vec3,
}

impl PredictorState3 {
    fn capture(step: AcceptedStages<'_>) -> Result<Self> {
        Ok(Self {
            cells: step.predictor.to_vec(),
            field: step.predictor_closure.b.clone(),
            origin: step.origin,
            gauge_offset: step.gauge_offset,
        })
    }
}

#[derive(Clone, Copy)]
struct AcceptedStages<'a> {
    predictor: &'a [CellState3],
    predictor_gas: &'a [mhd_core::Primitive],
    corrector_gas: &'a [mhd_core::Primitive],
    predictor_closure: &'a Closure,
    origin: AuxiliaryOrigin3,
    gauge_offset: Vec3,
    old: &'a PeriodicMhd3,
    endpoint: &'a ValidatedGeometry3,
    rates: &'a Rates,
    predictor_sweep: &'a SharedSweeps3,
    sweep: &'a SharedSweeps3,
    dt: f64,
    end_time: f64,
}

/// Elapsed wall time in the successive phases of an accepted smooth step.
#[derive(Clone, Copy, Debug, Default)]
pub struct StepWallTimes3 {
    /// Interval, path and represented generator endpoint checks.
    pub path_preparation: Duration,
    /// Building the supported endpoint mesh.
    pub tessellation: Duration,
    /// Constructing endpoint operators and checking the old and new epochs.
    pub geometry_operators: Duration,
    /// Advancing both Heun stages and committing the accepted state.
    pub heun_advance: Duration,
    /// Screening the start-of-step induction defect.
    pub predictor_projection: Duration,
    /// Reconstructing the predicted endpoint rates.
    pub predictor_rates: Duration,
    /// Screening the predicted induction defect and averaging the increments.
    pub corrector_projection: Duration,
    /// Reconstructing rates from the accepted state.
    pub accepted_rates: Duration,
}

enum StepPhase {
    PathPreparation,
    Tessellation,
    GeometryOperators,
    HeunPhaseStart,
    PredictorProjection,
    PredictorRates,
    CorrectorProjection,
    AcceptedRates,
    HeunAdvance,
}

/// Metadata copied out of the transport before entering a rank team.
#[derive(Clone, Copy)]
struct FacePartition {
    rank: usize,
    size: NonZeroUsize,
    curve: parallel::partition::Curve,
}

impl FacePartition {
    fn endpoints(self, mesh: &operator_mesh::OperatorMesh3) -> Result<Vec<usize>> {
        self.jobs(mesh).map(|(cells, _)| cells)
    }
    fn jobs(self, mesh: &operator_mesh::OperatorMesh3) -> Result<(Vec<usize>, Vec<usize>)> {
        let mut assigned = Vec::new();
        let producers = stage::distributed::face_owners(mesh, self.size, self.curve)?;
        let mut selected = vec![false; mesh.cell_count()];
        for (j, (face, owner)) in mesh.face_endpoints().zip(producers).enumerate() {
            if owner == self.rank {
                assigned.push(j);
                selected[face.left] = true;
                selected[face.right.ok_or("incomplete assembly face")?] = true;
            }
        }
        Ok((
            selected
                .into_iter()
                .enumerate()
                .filter_map(|(i, yes)| yes.then_some(i))
                .collect(),
            assigned,
        ))
    }
}

#[derive(Clone, Copy)]
struct MetricOwners<'a> {
    ids: &'a [usize],
    assembly: Option<FacePartition>,
    parent: Option<&'a Arc<StencilKeys3>>,
    owner_columns: bool,
    local_linear: bool,
    synchronized: bool,
}

struct RoutedGeometry {
    field: Arc<SharedFaceCurl3>,
    traces: Vec<usize>,
    screen: ScreenedCurl,
    rates: PrescribedPolygonRates3,
}

fn restricted_field(
    support: &SupportedGeometry3,
    ids: &[usize],
    cut: FacePartition,
    parent: &Arc<StencilKeys3>,
    owner_columns: bool,
) -> Result<(SharedFaceCurl3, Vec<usize>, Vec<usize>)> {
    let g = support.geometry();
    let mesh = operator_mesh::OperatorMesh3::from_validated(g)?;
    let (traces, assigned) = cut.jobs(&mesh)?;
    let field = SharedFaceCurl3::for_stencils(
        mesh,
        g,
        parent,
        ids,
        &traces,
        support.support_ordinals(),
        support.support_ordinals().is_some() && owner_columns,
    )?;
    Ok((field, traces, assigned))
}

struct Epoch {
    // A velocity refresh on an unchanged full topological mesh may share
    // its static fits and projection coefficients. Motion rates, time
    // derivatives, closures and fluxes always belong to their own stage.
    support: Arc<SupportedGeometry3>,
    translation: Option<Vec3>,
    magnetic: MagneticStage,
    incoming: Option<MagneticStage>,
    screen: ScreenedCurl,
    fits: Arc<LinearFits>,
    face_fits: Option<Arc<CellAverageFaceFits>>,
    lines: Option<cartesian::Lines>,
    gas_limiter_faces: Option<Vec<bool>>,
    limit_potential_on_resolved_faces: bool,
}

struct StageGeometry<'a> {
    #[cfg(test)]
    tube: Option<stage::tube::Replay>,
    epoch: &'a Epoch,
    magnetic: &'a MagneticStage,
}

/// Only the generator path and quadratic sample identities refer to the
/// opening epoch. The metric already holds the last accepted geometry.
struct PathStart {
    path: GeneratorPath3,
    cartesian: bool,
    keys: Arc<StencilKeys3>,
    smooth_cutoff: bool,
}

impl PathStart {
    fn for_window(start: &Epoch, first_ring: bool) -> Result<Self> {
        Ok(Self {
            path: GeneratorPath3::new(start.support.geometry()),
            cartesian: start.support.is_cartesian_product(),
            keys: if first_ring {
                start.magnetic.samples().window_keys(true)?
            } else {
                start.magnetic.samples().stencil_keys()?
            },
            smooth_cutoff: start.magnetic.has_smooth_sample_cutoff(),
        })
    }
    fn check(&self, next: &Epoch) -> Result<()> {
        let mesh = next.support.geometry();
        if self.path.domain() != mesh.domain() {
            return Err("domain changed on smooth path".into());
        }
        if self
            .path
            .sites()
            .iter()
            .map(|g| g.id)
            .ne(mesh.cells().iter().map(|c| c.generator.id))
        {
            return Err("cell owners changed on smooth path".into());
        }
        if !self.keys.matches(
            next.magnetic.samples(),
            self.smooth_cutoff && next.magnetic.has_smooth_sample_cutoff(),
        ) {
            return Err("quadratic fit support changed on smooth path".into());
        }
        Ok(())
    }
}

/// The faces of a mesh that each peer keeps.
#[derive(Clone, Copy, PartialEq, Eq)]
enum Faces {
    Complete,
    /// All faces, but only the polygons at the own cells.
    OwnPolygons,
    /// Only the faces of the own cells and their neighbours.
    Near,
}

impl CoupledMethods3 {
    /// Whether a step of `count` cells reads only the faces of the own cells
    /// and their neighbours. The metric fits need no faces, and the solve has
    /// to divide the cells like the mesh.
    fn near_faces(self, count: usize, size: usize) -> bool {
        matches!(
            self.magnetic,
            MagneticReconstruction3::PeriodicMetric
                | MagneticReconstruction3::PeriodicMetricCompact
        ) && matches!(
            self.face,
            FaceReconstruction3::QuadraticCellAverages
                | FaceReconstruction3::CompactCellAverages
                | FaceReconstruction3::CompactCellAveragesHlld
                | FaceReconstruction3::BlendedCellAverages
                | FaceReconstruction3::WideCenterCompactJump
        ) && self.induction != InductionTransport3::LowDissipationPoint
            && projection::follows_ranges(count, self.correction, size)
    }
}

impl Epoch {
    /// An unchanged velocity alone is insufficient. Preserve even signed-zero
    /// coordinates and the lifted image used by the face and restart ledgers.
    fn same_generators(&self, sites: &[Generator3]) -> bool {
        let cells = self.support.geometry().cells();
        cells.len() == sites.len()
            && cells.iter().zip(sites).all(|(cell, next)| {
                let current = cell.generator;
                current.id == next.id
                    && current.winding == next.winding
                    && current.position.map(f64::to_bits) == next.position.map(f64::to_bits)
            })
    }

    /// The epoch of the same cells under other prescribed velocities. Only the
    /// face motion and the derivative of the curl depend on them. `None` when
    /// this epoch cannot share its static part.
    fn with_velocity(
        &self,
        velocity: &BTreeMap<CellId, Vec3>,
        methods: CoupledMethods3,
    ) -> Option<Self> {
        // The topological profile has its own refresh in `full_opening`, and this
        // path stays the complete build that checks it.
        let shared = methods.magnetic != MagneticReconstruction3::Topological
            && self.translation.is_none()
            && self.incoming.is_none()
            && self.lines.is_none()
            && self.gas_limiter_faces.is_none()
            && !self.limit_potential_on_resolved_faces
            && self.support.support_ordinals().is_none()
            && self.magnetic.restricted_rows().is_none()
            && !self.fits.restricted();
        if !shared {
            return None;
        }
        let screen = self.screen.share_complete(methods.correction)?;
        // A departure with two time sides takes the complete path.
        let magnetic = self.magnetic.refresh_full(&self.support, velocity).ok()?;
        Some(Self {
            support: Arc::clone(&self.support),
            translation: None,
            magnetic,
            incoming: None,
            screen,
            fits: Arc::clone(&self.fits),
            face_fits: self.face_fits.clone(),
            lines: None,
            gas_limiter_faces: None,
            limit_potential_on_resolved_faces: false,
        })
    }

    /// Face keys include the trajectory image. Equality is transitive over
    /// accepted drifts. Compare the stencil with the original samples even
    /// when the previous rank stored only selected derivatives.
    fn check_smooth_successor(&self, next: &Epoch, window: Option<&PathStart>) -> Result<()> {
        let old = self.support.geometry();
        let new = next.support.geometry();
        if old.domain() != new.domain() {
            return Err("domain changed on smooth path".into());
        }
        if old
            .cells()
            .iter()
            .map(|c| c.generator.id)
            .ne(new.cells().iter().map(|c| c.generator.id))
        {
            return Err("cell owners changed on smooth path".into());
        }
        let divided = old.near().is_some() || new.near().is_some();
        if !magnetic::agreed(divided, old.face_keys().eq(new.face_keys())) {
            return Err("face keys changed on smooth path".into());
        }
        if let Some(start) = window {
            return start.check(next);
        }
        if !self.magnetic.samples().same_stencils(
            next.magnetic.samples(),
            next.magnetic.has_smooth_sample_cutoff() && self.magnetic.has_smooth_sample_cutoff(),
        ) {
            return Err("quadratic fit support changed on smooth path".into());
        }
        Ok(())
    }

    fn stage_geometry(&self, side: DepartureSide3) -> StageGeometry<'_> {
        let magnetic = match (&self.incoming, side) {
            (Some(incoming), DepartureSide3::Past) => incoming,
            _ => &self.magnetic,
        };
        StageGeometry {
            #[cfg(test)]
            tube: None,
            epoch: self,
            magnetic,
        }
    }

    fn support_at(
        domain: Domain3,
        sites: &[Generator3],
    ) -> std::result::Result<SupportedGeometry3, GeometryError3> {
        Self::support_with(domain, sites, None, Faces::Complete)
    }

    fn support_with(
        domain: Domain3,
        sites: &[Generator3],
        peers: Option<&dyn parallel::peers::Peers>,
        faces: Faces,
    ) -> std::result::Result<SupportedGeometry3, GeometryError3> {
        let several = peers.filter(|p| p.size() > 1 && faces != Faces::Complete);
        match (
            HalfSpaceOracle3::try_supported_product(domain, sites)?,
            several,
        ) {
            (Some(product), _) => Ok(product),
            (None, Some(peers)) if sites.len() > 343 && faces == Faces::Near => {
                HalfSpaceOracle3::build_supported_indexed_periodic_near(domain, sites, peers)
            }
            (None, Some(peers)) if sites.len() > 343 => {
                HalfSpaceOracle3::build_supported_indexed_periodic_divided(domain, sites, peers)
            }
            // The occupied-bin cover also serves the counts between 7³ and 8³
            // that remain when an 8³ mesh loses cells. The all-pairs oracle
            // runs out of its budget there.
            (None, _) if sites.len() > 343 => {
                HalfSpaceOracle3::build_supported_indexed_periodic_with(domain, sites, peers)
            }
            (None, _) => HalfSpaceOracle3::build_supported_periodic(domain, sites),
        }
    }

    fn new(
        domain: Domain3,
        sites: &[Generator3],
        velocity: &BTreeMap<CellId, Vec3>,
        methods: CoupledMethods3,
    ) -> Result<Self> {
        Self::new_with_translation(domain, sites, velocity, methods, None)
    }

    fn new_with_translation(
        domain: Domain3,
        sites: &[Generator3],
        velocity: &BTreeMap<CellId, Vec3>,
        methods: CoupledMethods3,
        translation: Option<Vec3>,
    ) -> Result<Self> {
        // Every caller builds an epoch between two stages, on the thread that
        // communicates.
        let peers = parallel::peers::current();
        let peers = peers.as_deref();
        let build = |faces| -> Result<Self> {
            let support = timed(peers, "cells", || {
                Self::support_with(domain, sites, peers, faces)
            })?;
            timed(peers, "operators", || {
                Self::from_support(support, velocity, methods, translation)
            })
        };
        // The cubic curl reads the polygons of all faces. So do the one-sided
        // rates at a corner where the mesh changes its connections.
        let divided = peers.is_some_and(|p| p.own_polygons())
            && !matches!(
                methods.magnetic,
                MagneticReconstruction3::PeriodicMetricCubic
                    | MagneticReconstruction3::PeriodicMetricCubicWide
            );
        let faces = match peers {
            Some(peers) if divided && translation.is_none() => {
                if methods.near_faces(sites.len(), peers.size()) {
                    Faces::Near
                } else {
                    Faces::OwnPolygons
                }
            }
            _ if divided => Faces::OwnPolygons,
            _ => Faces::Complete,
        };
        match build(faces) {
            Err(error) if error.is::<magnetic::DividedPolygons>() => build(Faces::Complete),
            built => built,
        }
    }

    fn from_support(
        support: SupportedGeometry3,
        velocity: &BTreeMap<CellId, Vec3>,
        methods: CoupledMethods3,
        translation: Option<Vec3>,
    ) -> Result<Self> {
        Self::from_support_for(support, velocity, methods, translation, None, None)
    }

    fn from_support_for(
        support: SupportedGeometry3,
        velocity: &BTreeMap<CellId, Vec3>,
        methods: CoupledMethods3,
        translation: Option<Vec3>,
        owners: Option<MetricOwners<'_>>,
        ready: Option<RoutedGeometry>,
    ) -> Result<Self> {
        Self::from_shared_support(
            Arc::new(support),
            velocity,
            methods,
            translation,
            owners,
            ready,
        )
    }

    fn from_shared_support(
        support: Arc<SupportedGeometry3>,
        velocity: &BTreeMap<CellId, Vec3>,
        methods: CoupledMethods3,
        translation: Option<Vec3>,
        owners: Option<MetricOwners<'_>>,
        ready: Option<RoutedGeometry>,
    ) -> Result<Self> {
        let targets = owners.map(|m| m.ids);
        let assembly = owners.and_then(|m| m.assembly);
        let use_resolved_faces = matches!(
            methods.face,
            FaceReconstruction3::LimitedLinearResolvedFaces
                | FaceReconstruction3::LimitedLinearResolvedLimiters
        );
        if translation.is_some()
            && methods != SPLIT_TRANSLATED_METRIC
            && methods != SPLIT_RESOLVED_FACES_METRIC
            && methods != SPLIT_RESOLVED_LIMITERS_METRIC
            && methods != SPLIT_COMPACT_METRIC
        {
            return Err("split translation requires the registered periodic metric methods".into());
        }
        if translation.is_none() && use_resolved_faces {
            return Err("the resolved-face comparator requires split translation".into());
        }
        // A uniform-volume candidate must retain the unmodified FFT
        // eligibility check. The compact quadratic donor needs all jets.
        let g = support.geometry();
        let scoped = owners
            .and_then(|m| Some((m.parent?, m.assembly?, m.ids)))
            .filter(|_| {
                translation.is_none()
                    && methods.magnetic == MagneticReconstruction3::Topological
                    && methods.induction != InductionTransport3::LowDissipationPoint
                    && ScreenedCurl::can_restrict(
                        methods.correction,
                        g.cells().iter().map(|c| c.volume),
                    )
            });
        let mut endpoints = None;
        let mut precomputed = None;
        let (magnetic, incoming) = if let Some(part) = ready {
            let (_, _, ids) = scoped.ok_or("invalid routed motion scope")?;
            endpoints = Some(part.traces);
            precomputed = Some(part.screen);
            let stage = if owners.is_some_and(|m| m.synchronized) {
                MagneticStage::close_on_owners(&support, ids, part.field, part.rates)?
            } else {
                MagneticStage::from_local_rates(&support, ids, part.field, part.rates)?
            };
            (stage, None)
        } else if let Some(owners) = owners.filter(|m| m.synchronized) {
            if methods.magnetic != MagneticReconstruction3::Topological
                || translation.is_some()
                || owners.parent.is_some()
                || owners.local_linear != assembly.is_some()
                || (assembly.is_some()
                    && (support.support_ordinals().is_none()
                        || methods.induction == InductionTransport3::LowDissipationPoint
                        || !ScreenedCurl::can_restrict(
                            methods.correction,
                            g.cells().iter().map(|c| c.volume),
                        )))
            {
                return Err("unsupported synchronized derivative cut".into());
            }
            let stage = MagneticStage::synchronized(&support, velocity, owners.ids)?;
            endpoints = assembly
                .map(|cut| cut.endpoints(stage.samples().mesh()))
                .transpose()?;
            (stage, None)
        } else if let Some((parent, cut, ids)) = scoped {
            let (field, traces, _) = restricted_field(
                &support,
                ids,
                cut,
                parent,
                owners.is_some_and(|m| m.owner_columns),
            )?;
            endpoints = Some(traces);
            (MagneticStage::local(&support, velocity, ids, field)?, None)
        } else {
            noted("curl fits", || {
                MagneticStage::build(&support, velocity, methods.magnetic, translation, targets)
            })?
        };
        let mut screen = if let Some(screen) = precomputed {
            screen
        } else if assembly.is_some() && magnetic.restricted_rows().is_some() {
            ScreenedCurl::assemble(magnetic.samples(), methods.correction, targets)?
        } else {
            noted("curl matrix", || magnetic.screen(methods.correction))?
        };
        // A periodic spectral candidate retains the shared global solve.
        // Recreate both one-sided derivatives on the same validated support.
        if magnetic.restricted_rows().is_some() && screen.uses_fourier() {
            return Self::from_shared_support(support, velocity, methods, translation, None, None);
        }
        screen.require_true_residual =
            methods.face == FaceReconstruction3::LimitedLinearResolvedLimiters;
        let sampler = magnetic.shared_samples();
        let mesh = sampler.mesh();
        // The fit cut is valid only on a stage with local magnetic rows
        // and known Riemann producers. Preserve the dense fallback.
        let local = owners.filter(|m| m.local_linear).and_then(|owner| {
            let ids = if owner.synchronized {
                Some(owner.ids)
            } else {
                sampler.targets()
            };
            ids.zip(endpoints.as_deref())
        });
        let fits = if local.is_none() && sampler.on_demand() {
            LinearFits::on_demand(sampler)
        } else {
            noted("linear fits", || LinearFits::build(mesh, local))?
        };
        let uses_cell_averages =
            methods.face != FaceReconstruction3::LimitedLinear && !use_resolved_faces;
        let face_fits = uses_cell_averages
            .then(|| {
                let traces = match endpoints {
                    Some(ids) => Some(ids),
                    None => assembly.map(|cut| cut.endpoints(mesh)).transpose()?,
                };
                noted("face fits", || {
                    CellAverageFaceFits::build(support.geometry(), sampler, methods.face, traces)
                })
            })
            .transpose()?;
        let lines = matches!(
            methods.face,
            FaceReconstruction3::ProductHlld
                | FaceReconstruction3::CartesianAdaptiveHlld
                | FaceReconstruction3::CartesianColdHlld
                | FaceReconstruction3::CartesianResolvedHlld
                | FaceReconstruction3::CartesianGuideHlld
                | FaceReconstruction3::CartesianSlipHlld
                | FaceReconstruction3::CartesianCenteredHlld
                | FaceReconstruction3::CartesianDriftHlld
        )
        .then(|| {
            if methods.face == FaceReconstruction3::ProductHlld {
                return cartesian::Lines::product(mesh);
            }
            cartesian::Lines::build(
                mesh,
                matches!(
                    methods.face,
                    FaceReconstruction3::CartesianResolvedHlld
                        | FaceReconstruction3::CartesianGuideHlld
                        | FaceReconstruction3::CartesianSlipHlld
                        | FaceReconstruction3::CartesianCenteredHlld
                        | FaceReconstruction3::CartesianDriftHlld
                ),
            )
        })
        .transpose()?;
        let gas_limiter_faces = use_resolved_faces.then(|| stage::resolved_gas_faces(mesh));
        Ok(Self {
            support,
            translation,
            magnetic,
            incoming,
            screen,
            fits: Arc::new(fits),
            face_fits: face_fits.map(Arc::new),
            lines,
            gas_limiter_faces,
            limit_potential_on_resolved_faces: methods.face
                == FaceReconstruction3::LimitedLinearResolvedLimiters,
        })
    }

    fn potential_limiter_faces(&self) -> Option<&[bool]> {
        self.gas_limiter_faces
            .as_deref()
            .filter(|_| self.limit_potential_on_resolved_faces)
    }
}
fn totals(state: &[CellState3]) -> Conservative {
    state.iter().fold([0.; 5], |sum, c| add(sum, c.conserved))
}

fn conservation_scales(expected: Conservative) -> Result<Conservative> {
    let [mass, _, _, _, energy] = expected;
    let momentum = mass * (2. * energy / mass).sqrt();
    let scales = [mass, momentum, momentum, momentum, energy];
    if !expected.iter().all(|x| x.is_finite()) || !scales.iter().all(|x| x.is_finite() && *x > 0.) {
        return Err("invalid conservation budget".into());
    }
    Ok(scales)
}

#[derive(Default)]
struct StepContext<'a> {
    ranks: Option<&'a dyn parallel::layout::Exchange>,
    clocks: Option<&'a mut event::EventRegisters>,
}

struct StageUpdate<'a> {
    clocks: Option<&'a mut event::EventRegisters>,
    next: Option<&'a Rates>,
    sweep: &'a SharedSweeps3,
    increment: Option<&'a (Vec<Vec3>, SolveReport)>,
    origin: AuxiliaryOrigin3,
}

/// Only present between a mixed Lloyd synchronization and owner retention.
/// Cell bounds remain in owner order. With owner slopes the same applies
/// to the rate vectors until the ordered witness is complete.
#[derive(Clone)]
struct ClosingRates {
    owner_witness: bool,
    bounds: [f64; 2],
    commitment: [u8; 32],
    inventory: [usize; 5],
}

#[derive(Clone)]
struct Rates {
    limited_slopes: Option<[usize; 4]>,
    closing: Option<ClosingRates>,
    raw: Vec<Vec3>,
    chi: Vec<f64>,
    defect: Vec<Vec3>,
    face_flux: BTreeMap<FaceKey3, [f64; 8]>,
    averages: BTreeMap<CellId, [f64; 8]>,
    /// Geometry of these rates, and `face_flux` and `averages` in its face and cell order.
    epoch: GeometryEpoch3,
    face_rows: Vec<[f64; 8]>,
    average_rows: Vec<[f64; 8]>,
    timestep_limit: f64,
    cell_timestep_limits: Vec<f64>,
    riemann_solves: usize,
    face_reconstruction_fallbacks: usize,
    /// Entropy fluxes and shock flags; present only with the dual-energy closure.
    dual: Option<DualRates>,
}

/// Rates of the advected entropy ∫ρA dV and the stage's shock flags.
#[derive(Clone)]
struct DualRates {
    /// Mass flux times the upwind face value of A, with face area.
    entropy_flux: BTreeMap<FaceKey3, [f64; 1]>,
    /// Entropy density ρA of each cell, for the geometric correction.
    entropy_averages: BTreeMap<CellId, [f64; 1]>,
    /// `entropy_flux` and `entropy_averages` in the face and cell order of the rates.
    entropy_rows: Vec<[f64; 1]>,
    entropy_average_rows: Vec<[f64; 1]>,
    /// Post-shock (higher-pressure) side of a detected shock face.
    shocked: Vec<bool>,
    /// Pre-shock side of a detected shock face (reported only).
    pre_shock: Vec<bool>,
    shock_faces: usize,
    face_shock_sides: Vec<Option<bool>>,
}

/// Accepted entropy of the opt-in dual-energy closure.
#[derive(Clone, Debug)]
struct DualState3 {
    params: crate::dual_energy::DualEnergy,
    /// Cell-integrated ∫ρA dV in cell order.
    entropy: Vec<f64>,
    /// Total energy added by entropy-branch resets in accepted steps.
    injected: f64,
}

/// If the sites are a Cartesian product and each plane has one axial speed,
/// squared-distance minimization separates into three cyclic 1D problems.
/// A lower bound on every adjacent spacing excludes interior face events.
fn smooth_path(g: &ValidatedGeometry3, w: &BTreeMap<CellId, Vec3>, dt: f64) -> Result<()> {
    if w.values().all(|v| v == w.first_key_value().unwrap().1) {
        return Ok(());
    }
    let mut product = 1_usize;
    for axis in 0..3 {
        let mut planes: Vec<_> = g
            .cells()
            .iter()
            .map(|c| (c.generator.position[axis], w[&c.generator.id][axis]))
            .collect();
        planes.sort_by(|a, b| a.0.total_cmp(&b.0));
        if planes
            .windows(2)
            .any(|p| p[0].0 == p[1].0 && p[0].1 != p[1].1)
        {
            return Err("nonseparable mesh motion requires event resolution".into());
        }
        planes.dedup_by(|a, b| a.0 == b.0);
        product = product
            .checked_mul(planes.len())
            .ok_or("plane count overflow")?;
        let width = g.domain().width[axis];
        for (i, &(x, u)) in planes.iter().enumerate() {
            let (y, v) = planes[(i + 1) % planes.len()];
            let gap = if i + 1 == planes.len() {
                (g.domain().anchor[axis] + width - x) + (y - g.domain().anchor[axis])
            } else {
                y - x
            };
            let shift = dt * (v - u);
            let margin =
                64. * f64::EPSILON * (width + x.abs() + y.abs() + dt * (u.abs() + v.abs()));
            if !shift.is_finite() || gap.min(gap + shift) <= margin {
                return Err("moving planes can meet inside timestep".into());
            }
        }
    }
    if product != g.cells().len() {
        return Err("irregular deformation requires event resolution".into());
    }
    Ok(())
}

/// The auxiliary grid uses a wrapped origin and a separate checked winding.
/// A trial moving it a full box along an axis must be subdivided.
#[derive(Clone, Copy, Debug)]
pub struct AuxiliaryOrigin3 {
    pub position: Vec3,
    pub winding: Image3,
}
impl AuxiliaryOrigin3 {
    fn shifted(self, domain: Domain3, velocity: Vec3, dt: f64) -> Result<Self> {
        let mut next = self;
        for (k, v) in velocity.into_iter().enumerate() {
            let width = domain.width[k];
            let lo = domain.anchor[k];
            let hi = lo + width;
            let d = v * dt;
            let x = self.position[k];
            if !d.is_finite() || d.abs() >= width {
                return Err("auxiliary shift requires a smaller timestep".into());
            }
            let (mut y, mut turns) = if d < 0. && -d > x - lo {
                (hi + ((x - lo) + d), -1_i64)
            } else if d > 0. && d >= hi - x {
                (lo + (d - (hi - x)), 1)
            } else {
                (x + d, 0)
            };
            if y == hi {
                y = lo;
                turns += 1;
            }
            next.position[k] = y;
            next.winding.0[k] = self.winding.0[k]
                .checked_add(turns)
                .ok_or("auxiliary origin winding overflow")?;
        }
        Ok(next)
    }
}

pub struct PeriodicMhd3 {
    model: Model3,
    methods: CoupledMethods3,
    epoch: Arc<Epoch>,
    velocity: BTreeMap<CellId, Vec3>,
    state: Vec<CellState3>,
    closure: Closure,
    staged: Rates,
    initial_totals: Conservative,
    budget_scales: Conservative,
    time: f64,
    origin: AuxiliaryOrigin3,
    gauge_offset: Vec3,
    dual: Option<DualState3>,
    /// Earlier projections if the next ones start from them.
    earlier: Option<projection::Earlier>,
    /// Swept-volume catalogs of the last stationary step; see [`StationarySweeps`].
    stationary_sweeps: Option<StationarySweeps>,
}

/// The Euler and Heun swept-volume catalogs depend only on the epoch's geometry,
/// its motion rates and dt. A stationary step keeps its epoch, so a following
/// step with the same epoch and the same dt bits reuses them unchanged.
struct StationarySweeps {
    epoch: Arc<Epoch>,
    /// The dt bits the catalogs were built for, or `None` when no face moves
    /// any volume. dt enters a catalog only as `dt * (share * flux)`, so with
    /// every flux a signed zero each raw sweep is that same signed zero at any
    /// positive dt, and the catalogs are bitwise independent of dt.
    dt: Option<u64>,
    euler: Arc<SharedSweeps3>,
    heun: Arc<SharedSweeps3>,
}

/// Whether no face of `geometry` moves any volume under `rates`.
fn volume_still(geometry: &ValidatedGeometry3, rates: &MotionRates3) -> Result<bool> {
    let mut still = true;
    for i in (0..geometry.faces().len()).filter(|&i| geometry.is_own_face(i)) {
        if rates.face(geometry.face_ref(i)?)?.volume_flux != 0. {
            still = false;
            break;
        }
    }
    Ok(magnetic::agreed(geometry.near().is_some(), still))
}

const SPLIT_TRANSLATED_METRIC: CoupledMethods3 = CoupledMethods3 {
    induction: InductionTransport3::LinearUpwind,
    magnetic: MagneticReconstruction3::PeriodicMetric,
    face: FaceReconstruction3::LimitedLinear,
    correction: InductionCorrection3::Screened,
};

const SPLIT_RESOLVED_FACES_METRIC: CoupledMethods3 = CoupledMethods3 {
    face: FaceReconstruction3::LimitedLinearResolvedFaces,
    ..SPLIT_TRANSLATED_METRIC
};
const SPLIT_COMPACT_METRIC: CoupledMethods3 = CoupledMethods3 {
    magnetic: MagneticReconstruction3::PeriodicMetricCompact,
    ..SPLIT_RESOLVED_LIMITERS_METRIC
};
const SPLIT_RESOLVED_LIMITERS_METRIC: CoupledMethods3 = CoupledMethods3 {
    face: FaceReconstruction3::LimitedLinearResolvedLimiters,
    ..SPLIT_TRANSLATED_METRIC
};

#[derive(Clone, Copy)]
struct Continuation {
    time: f64,
    origin: AuxiliaryOrigin3,
    gauge_offset: Vec3,
    initial_totals: Conservative,
    injected_energy: f64,
}

impl PeriodicMhd3 {
    pub fn new(
        domain: Domain3,
        sites: &[Generator3],
        velocity: BTreeMap<CellId, Vec3>,
        model: Model3,
        initial: impl Fn(&CellGeometry3) -> Result<CellState3>,
    ) -> Result<Self> {
        Self::assemble(
            domain,
            sites,
            velocity,
            model,
            CoupledMethods3::default(),
            initial,
            None,
        )
    }

    /// Initialize with the total conserved integrals on the solver's actual cells.
    /// The caller supplies total energy including magnetic energy, centroid A and
    /// the cleaning scalar. The operator reconstructs B from that A and the mean
    /// field before the usual positive-pressure check.
    pub fn from_conserved_integrals(
        domain: Domain3,
        sites: &[Generator3],
        velocity: BTreeMap<CellId, Vec3>,
        model: Model3,
        initial: impl Fn(&ValidatedGeometry3, CellRef3) -> Result<CellState3>,
    ) -> Result<Self> {
        Self::from_conserved_integrals_with_induction(
            domain,
            sites,
            velocity,
            model,
            InductionTransport3::LinearUpwind,
            initial,
        )
    }

    /// Use a named donor for the full initial, predictor and corrector stages.
    pub fn from_conserved_integrals_with_induction(
        domain: Domain3,
        sites: &[Generator3],
        velocity: BTreeMap<CellId, Vec3>,
        model: Model3,
        induction_transport: InductionTransport3,
        initial: impl Fn(&ValidatedGeometry3, CellRef3) -> Result<CellState3>,
    ) -> Result<Self> {
        Self::from_conserved_integrals_with_methods(
            domain,
            sites,
            velocity,
            model,
            CoupledMethods3 {
                induction: induction_transport,
                ..CoupledMethods3::default()
            },
            initial,
        )
    }

    /// Select the spatial curl, induction transport, correction and physical face traces.
    pub fn from_conserved_integrals_with_methods(
        domain: Domain3,
        sites: &[Generator3],
        velocity: BTreeMap<CellId, Vec3>,
        model: Model3,
        methods: CoupledMethods3,
        initial: impl Fn(&ValidatedGeometry3, CellRef3) -> Result<CellState3>,
    ) -> Result<Self> {
        Self::assemble_integrals(
            domain,
            sites,
            (velocity, None),
            model,
            methods,
            None,
            initial,
        )
    }

    /// Initialize the certified periodic metric candidate with separate
    /// deformation and uniform translation velocities for its affine path.
    pub fn from_conserved_integrals_with_split_translation(
        domain: Domain3,
        sites: &[Generator3],
        deformation: BTreeMap<CellId, Vec3>,
        translation: Vec3,
        model: Model3,
        initial: impl Fn(&ValidatedGeometry3, CellRef3) -> Result<CellState3>,
    ) -> Result<Self> {
        Self::from_conserved_integrals_with_split_translation_and_faces(
            domain,
            sites,
            deformation,
            translation,
            model,
            FaceReconstruction3::LimitedLinear,
            initial,
        )
    }

    /// Initialize a split trajectory and select its gas face reconstruction.
    pub fn from_conserved_integrals_with_split_translation_and_faces(
        domain: Domain3,
        sites: &[Generator3],
        deformation: BTreeMap<CellId, Vec3>,
        translation: Vec3,
        model: Model3,
        face: FaceReconstruction3,
        initial: impl Fn(&ValidatedGeometry3, CellRef3) -> Result<CellState3>,
    ) -> Result<Self> {
        Self::assemble_integrals(
            domain,
            sites,
            (deformation, Some(translation)),
            model,
            CoupledMethods3 {
                face,
                ..SPLIT_TRANSLATED_METRIC
            },
            None,
            initial,
        )
    }

    /// Fit an independently prescribed cell-average field on the initial curl
    /// using two screened residual updates to A. The supplied gas integrals
    /// remain the initial conserved state. The configured periodic mean fixes
    /// the harmonic part of B, and the final assembly checks positive pressure.
    pub fn from_conserved_integrals_with_projected_field(
        domain: Domain3,
        sites: &[Generator3],
        velocity: BTreeMap<CellId, Vec3>,
        model: Model3,
        methods: CoupledMethods3,
        initial: impl Fn(&ValidatedGeometry3, CellRef3) -> Result<(CellState3, Vec3)>,
    ) -> Result<Self> {
        Self::assemble_projected(domain, sites, (velocity, None), model, methods, initial)
    }

    /// Apply the two initial screened curl corrections to a periodic metric
    /// mesh while keeping the common translation separate from site motion.
    /// The caller supplies conservative gas integrals and a magnetic target
    /// for each cell. Only the potential changes during initialization.
    pub fn from_projected_integrals_with_split_translation(
        domain: Domain3,
        sites: &[Generator3],
        deformation: BTreeMap<CellId, Vec3>,
        translation: Vec3,
        model: Model3,
        face: FaceReconstruction3,
        initial: impl Fn(&ValidatedGeometry3, CellRef3) -> Result<(CellState3, Vec3)>,
    ) -> Result<Self> {
        Self::from_projected_integrals_with_split_methods(
            domain,
            sites,
            deformation,
            translation,
            model,
            CoupledMethods3 {
                face,
                ..SPLIT_TRANSLATED_METRIC
            },
            initial,
        )
    }

    /// Choose a supported split method for both initial projection and motion.
    /// The compact quadratic curl uses resolved limiters and linear upwinding.
    /// Unsupported method combinations fail at the geometry assembly boundary.
    pub fn from_projected_integrals_with_split_methods(
        domain: Domain3,
        sites: &[Generator3],
        deformation: BTreeMap<CellId, Vec3>,
        translation: Vec3,
        model: Model3,
        methods: CoupledMethods3,
        initial: impl Fn(&ValidatedGeometry3, CellRef3) -> Result<(CellState3, Vec3)>,
    ) -> Result<Self> {
        Self::assemble_projected(
            domain,
            sites,
            (deformation, Some(translation)),
            model,
            methods,
            initial,
        )
    }

    fn assemble_projected(
        domain: Domain3,
        sites: &[Generator3],
        motion: (BTreeMap<CellId, Vec3>, Option<Vec3>),
        model: Model3,
        methods: CoupledMethods3,
        initial: impl Fn(&ValidatedGeometry3, CellRef3) -> Result<(CellState3, Vec3)>,
    ) -> Result<Self> {
        Self::assemble_catalog(domain, sites, motion, model, methods, None, |epoch| {
            let geometry = epoch.support.geometry();
            let cells = Self::sample_cells(
                geometry,
                &initial,
                |(cell, b), out| {
                    cell.write(out);
                    out.extend(b);
                },
                |words| Some((CellState3::read(words)?, words.floats()?)),
            )?;
            let (mut state, target): (Vec<_>, Vec<_>) = cells.into_iter().unzip();
            if target.iter().flatten().any(|b| !b.is_finite()) {
                return Err("nonfinite initial cell-average magnetic target".into());
            }
            let mut field =
                epoch.magnetic_field(model.mean_field, state.iter().map(|s| s.potential))?;
            for _ in 0..2 {
                let defect: Vec<_> = target
                    .iter()
                    .zip(&field)
                    .map(|(&want, &actual)| sub(want, actual))
                    .collect();
                let (increment, _) = epoch.screen.correction(&defect, 1.)?;
                for (cell, z) in state.iter_mut().zip(increment) {
                    cell.potential = add(cell.potential, z);
                }
                field =
                    epoch.magnetic_field(model.mean_field, state.iter().map(|s| s.potential))?;
            }
            Ok((state, field))
        })
    }

    /// Sample the material and potential on the same tessellation used by the
    /// solver. Add V |B|² / 2 to each gas-energy integral using its discrete
    /// cell-average B, including the configured mean field.
    pub fn from_material_integrals(
        domain: Domain3,
        sites: &[Generator3],
        velocity: BTreeMap<CellId, Vec3>,
        model: Model3,
        initial: impl Fn(&ValidatedGeometry3, CellRef3) -> Result<CellMaterial3>,
    ) -> Result<Self> {
        Self::from_material_integrals_with_methods(
            domain,
            sites,
            (velocity, None),
            model,
            CoupledMethods3::default(),
            initial,
        )
    }

    /// Initialize gas and magnetic energy with the same reconstruction used
    /// in subsequent stages. The material energy excludes magnetic energy.
    /// Motion specifies the per-site velocities and an optional uniform
    /// translation added separately. Resolved faces require the split form,
    /// including an explicit zero for a stationary frame.
    pub fn from_material_integrals_with_methods(
        domain: Domain3,
        sites: &[Generator3],
        motion: (BTreeMap<CellId, Vec3>, Option<Vec3>),
        model: Model3,
        methods: CoupledMethods3,
        initial: impl Fn(&ValidatedGeometry3, CellRef3) -> Result<CellMaterial3>,
    ) -> Result<Self> {
        Self::assemble_catalog(domain, sites, motion, model, methods, None, |epoch| {
            let geometry = epoch.support.geometry();
            let material = Self::sample_cells(
                geometry,
                &initial,
                |cell: &CellMaterial3, out| {
                    out.extend(cell.gas_conserved);
                    out.extend(cell.potential);
                    out.push(cell.phi);
                },
                |words| {
                    Some(CellMaterial3 {
                        gas_conserved: words.floats()?,
                        potential: words.floats()?,
                        phi: words.float()?,
                    })
                },
            )?;
            let field =
                epoch.magnetic_field(model.mean_field, material.iter().map(|s| s.potential))?;
            let state = material
                .into_iter()
                .zip(geometry.cells())
                .zip(&field)
                .map(|((s, cell), &b)| {
                    let mut conserved = s.gas_conserved;
                    conserved[4] += 0.5 * cell.volume * dot(b, b);
                    CellState3 {
                        conserved,
                        potential: s.potential,
                        phi: s.phi,
                    }
                })
                .collect();
            Ok((state, field))
        })
    }

    fn assemble(
        domain: Domain3,
        sites: &[Generator3],
        velocity: BTreeMap<CellId, Vec3>,
        model: Model3,
        methods: CoupledMethods3,
        initial: impl Fn(&CellGeometry3) -> Result<CellState3>,
        saved: Option<Continuation>,
    ) -> Result<Self> {
        Self::assemble_integrals(
            domain,
            sites,
            (velocity, None),
            model,
            methods,
            saved,
            |geometry, owner| initial(geometry.cell(owner)?),
        )
    }

    fn assemble_integrals(
        domain: Domain3,
        sites: &[Generator3],
        motion: (BTreeMap<CellId, Vec3>, Option<Vec3>),
        model: Model3,
        methods: CoupledMethods3,
        saved: Option<Continuation>,
        initial: impl Fn(&ValidatedGeometry3, CellRef3) -> Result<CellState3>,
    ) -> Result<Self> {
        Self::assemble_catalog(domain, sites, motion, model, methods, saved, |epoch| {
            let geometry = epoch.support.geometry();
            let state =
                Self::sample_cells(geometry, &initial, CellState3::write, CellState3::read)?;
            let field =
                epoch.magnetic_field(model.mean_field, state.iter().map(|s| s.potential))?;
            Ok((state, field))
        })
    }

    /// Initial values of all cells. Peers sample their own cells, the only
    /// ones whose polygons they are sure to have, and receive the others.
    fn sample_cells<T: Send + Sync>(
        geometry: &ValidatedGeometry3,
        initial: impl Fn(&ValidatedGeometry3, CellRef3) -> Result<T>,
        write: impl Fn(&T, &mut Vec<f64>) + Sync + Send,
        read: impl Fn(&mut parallel::peers::Words<'_>) -> Option<T> + Sync + Send,
    ) -> Result<Vec<T>> {
        let one = |i| initial(geometry, geometry.cell_ref(i)?);
        let cells = |own: std::ops::Range<usize>| own.map(one).collect();
        noted("initial cells", || {
            parallel::peers::try_ranges_shared(geometry.cells().len(), cells, write, read)
        })
    }

    fn assemble_catalog(
        domain: Domain3,
        sites: &[Generator3],
        motion: (BTreeMap<CellId, Vec3>, Option<Vec3>),
        model: Model3,
        methods: CoupledMethods3,
        saved: Option<Continuation>,
        initial: impl FnOnce(&Epoch) -> Result<(Vec<CellState3>, Vec<Vec3>)>,
    ) -> Result<Self> {
        Self::validate_initial_model(domain, &model)?;
        let (velocity, translation) = motion;
        let epoch = Arc::new(Epoch::new_with_translation(
            domain,
            sites,
            &velocity,
            methods,
            translation,
        )?);
        let (state, field) = initial(&epoch)?;
        Self::finish_assembly(epoch, velocity, model, methods, saved, state, field)
    }

    fn validate_initial_model(domain: Domain3, model: &Model3) -> Result<()> {
        if !model.field_scale.is_finite()
            || model.field_scale <= 0.
            || domain.boundary != Boundary3::Periodic
            || !model
                .mean_field
                .iter()
                .chain(&model.reference_velocity)
                .all(|x| x.is_finite())
        {
            return Err("periodic geometry and finite frame/mean are required".into());
        }
        Ok(())
    }

    fn finish_assembly(
        epoch: Arc<Epoch>,
        velocity: BTreeMap<CellId, Vec3>,
        model: Model3,
        methods: CoupledMethods3,
        saved: Option<Continuation>,
        state: Vec<CellState3>,
        field: Vec<Vec3>,
    ) -> Result<Self> {
        Self::finish_assembly_on(epoch, velocity, model, methods, saved, (state, field), None)
    }

    fn finish_assembly_on(
        epoch: Arc<Epoch>,
        velocity: BTreeMap<CellId, Vec3>,
        model: Model3,
        methods: CoupledMethods3,
        saved: Option<Continuation>,
        (state, field): (Vec<CellState3>, Vec<Vec3>),
        ranks: Option<&dyn parallel::layout::Exchange>,
    ) -> Result<Self> {
        let domain = epoch.support.geometry().domain();
        let current = totals(&state);
        let Continuation {
            time,
            origin,
            gauge_offset,
            initial_totals,
            injected_energy,
        } = saved.unwrap_or(Continuation {
            time: 0.,
            origin: AuxiliaryOrigin3 {
                position: domain.anchor,
                winding: Image3::ZERO,
            },
            gauge_offset: [0.; 3],
            initial_totals: current,
            injected_energy: 0.,
        });
        if !time.is_finite()
            || time < 0.
            || !gauge_offset
                .iter()
                .chain(&initial_totals)
                .all(|v| v.is_finite())
            || (0..3).any(|k| {
                !(domain.anchor[k]..domain.anchor[k] + domain.width[k])
                    .contains(&origin.position[k])
            })
        {
            return Err("invalid accepted time, gauge, initial totals or auxiliary origin".into());
        }
        let closure = epoch.close_with_field(&model, &state, origin.position, field)?;
        let staged = epoch
            .stage_geometry(DepartureSide3::Future)
            .rates_scheduled::<true>(
                &state,
                &closure,
                &model,
                &velocity,
                methods.induction,
                None,
                ranks,
                None,
                None,
                None,
                |_, _| {},
            )?;
        let budget_scales = conservation_scales(initial_totals)?;
        let mut expected = initial_totals;
        expected[4] += injected_energy;
        if !injected_energy.is_finite()
            || current
                .iter()
                .zip(expected)
                .zip(budget_scales)
                .any(|((&q, b), s)| !q.is_finite() || (q - b).abs() > 1e-10 * s)
        {
            return Err("accepted total disagrees with the initial conservation budget".into());
        }
        Ok(Self {
            model,
            methods,
            epoch,
            velocity,
            state,
            closure,
            staged,
            initial_totals,
            budget_scales,
            time,
            origin,
            gauge_offset,
            dual: None,
            earlier: None,
            stationary_sweeps: None,
        })
    }

    /// Enable the opt-in dual-energy closure (`docs/DUAL_ENERGY.md`). The
    /// entropy ∫ρA dV starts from the accepted pressure of every cell and the
    /// accepted rates are recomputed with its fluxes and the shock flags.
    /// Without this call the solver is unchanged.
    pub fn with_dual_energy(mut self, params: crate::dual_energy::DualEnergy) -> Result<Self> {
        params.validate()?;
        if self
            .velocity
            .values()
            .next()
            .is_some_and(|first| self.velocity.values().any(|w| w != first))
        {
            return Err("dual energy requires fixed or rigid generator motion".into());
        }
        if self.dual.is_some() {
            return Err("dual energy is already enabled".into());
        }
        let gamma = self.model.eos.gamma();
        let entropy: Vec<f64> = self
            .geometry()
            .cells()
            .iter()
            .zip(&self.closure.gas)
            .map(|(c, q)| {
                c.volume * crate::dual_energy::entropy_density(gamma, q.density, q.pressure)
            })
            .collect();
        self.install_dual_energy(DualState3 {
            params,
            entropy,
            injected: 0.,
        })?;
        Ok(self)
    }

    fn install_dual_energy(&mut self, dual: DualState3) -> Result<()> {
        dual.params.validate()?;
        if dual.entropy.len() != self.state.len()
            || !dual.injected.is_finite()
            || !dual.entropy.iter().all(|s| s.is_finite() && *s > 0.)
        {
            return Err(
                "accepted dual energy needs finite injection and positive entropy per cell".into(),
            );
        }
        self.staged = self.epoch.stage_geometry(DepartureSide3::Future).rates(
            &self.state,
            &self.closure,
            &self.model,
            &self.velocity,
            self.methods.induction,
            Some((&dual.entropy, dual.params)),
        )?;
        self.dual = Some(dual);
        Ok(())
    }

    /// Start each projection from those of the last stages. Results agree with
    /// the plain solve to the solver tolerance. Checkpoints keep the earlier
    /// projections, so a restart continues with the same bits.
    pub fn reuse_projections(&mut self) -> Result<()> {
        if self.methods.correction != InductionCorrection3::MeshScaledResidualLattice {
            return Err("only the lattice projection starts from earlier ones".into());
        }
        self.earlier.get_or_insert_default();
        Ok(())
    }

    /// The dual-energy parameters, when the closure is enabled.
    pub fn dual_energy(&self) -> Option<crate::dual_energy::DualEnergy> {
        self.dual.as_ref().map(|d| d.params)
    }

    /// Accepted cell-integrated entropy ∫ρA dV, when the closure is enabled.
    pub fn entropy(&self) -> Option<&[f64]> {
        self.dual.as_ref().map(|d| d.entropy.as_slice())
    }

    /// Total energy added by entropy-branch resets in the accepted steps.
    pub fn injected_energy(&self) -> f64 {
        self.dual.as_ref().map_or(0., |d| d.injected)
    }

    pub fn geometry(&self) -> &ValidatedGeometry3 {
        self.epoch.support.geometry()
    }
    pub fn cells(&self) -> &[CellState3] {
        &self.state
    }
    pub fn induction_transport(&self) -> InductionTransport3 {
        self.methods.induction
    }
    pub fn magnetic_reconstruction(&self) -> MagneticReconstruction3 {
        self.methods.magnetic
    }

    pub fn prescribed_translation(&self) -> Option<Vec3> {
        self.epoch.translation
    }

    pub fn face_reconstruction(&self) -> FaceReconstruction3 {
        self.methods.face
    }

    pub fn induction_correction(&self) -> InductionCorrection3 {
        self.methods.correction
    }

    /// Is a direct Fourier candidate available on the current accepted geometry?
    /// A failed sparse residual check still falls back to conjugate gradients.
    pub fn has_fourier_candidate(&self) -> bool {
        self.epoch.screen.uses_fourier()
    }

    /// Multipliers applied to the normal diagonal on the accepted geometry,
    /// in cell order. Unscaled correction schemes return None.
    pub fn induction_screen_scales(&self) -> Option<&[f64]> {
        self.epoch.screen.scales()
    }
    /// Number of pairs that used limited linear traces at this accepted state.
    pub fn face_reconstruction_fallbacks(&self) -> usize {
        self.staged.face_reconstruction_fallbacks
    }
    pub fn field(&self) -> &[Vec3] {
        &self.closure.b
    }
    pub fn primitives(&self) -> &[mhd_core::Primitive] {
        &self.closure.gas
    }
    /// Scales of the conserved components, including any applied source.
    pub fn conservation_scales(&self) -> Conservative {
        self.budget_scales
    }
    pub fn timestep_limit(&self) -> f64 {
        self.staged.timestep_limit
    }
    pub fn time(&self) -> f64 {
        self.time
    }
    pub fn origin(&self) -> AuxiliaryOrigin3 {
        self.origin
    }
    pub fn gauge_offset(&self) -> Vec3 {
        self.gauge_offset
    }

    /// Inspect the current tangent update without advancing gas or geometry.
    pub fn induction_rate_diagnostics(&self) -> Result<InductionRateDiagnostics3> {
        let epoch = &self.epoch;
        let potential: Vec<_> = self.state.iter().map(|cell| cell.potential).collect();
        let geometry = epoch
            .magnetic
            .rate(&epoch.support, &self.velocity, &potential)?;
        let raw = epoch.magnetic.field(&epoch.support, &self.staged.raw)?;
        let (increment, solve) = epoch.screen.correction(&self.staged.defect, 1.)?;
        let correction = epoch.magnetic.field(&epoch.support, &increment)?;
        let target = self
            .staged
            .defect
            .iter()
            .zip(geometry.iter().zip(&raw))
            .map(|(&error, (&moving, &uncorrected))| add(add(error, uncorrected), moving))
            .collect();
        Ok(InductionRateDiagnostics3 {
            geometry,
            raw,
            correction,
            target,
            solve,
        })
    }

    /// Reevaluate the physical induction target using supplied cell means.
    /// Adjust the diagnostic total energies for the substituted magnetic energy
    /// so density, velocity and gas pressure refer to the same material state.
    pub fn induction_target_comparison(
        &self,
        field: &[Vec3],
    ) -> Result<InductionTargetComparison3> {
        if field.len() != self.state.len() || field.iter().flatten().any(|b| !b.is_finite()) {
            return Err("supply one finite magnetic field per accepted cell".into());
        }
        let epoch = &self.epoch;
        let stage = epoch.stage_geometry(DepartureSide3::Future);
        let evaluate = |state: &[CellState3], closure: &Closure| -> Result<_> {
            let mut target = Vec::with_capacity(state.len());
            let rates = stage.rates_observing::<true>(
                state,
                closure,
                &self.model,
                &self.velocity,
                self.methods.induction,
                None,
                |_, rate| target.push(rate),
            )?;
            Ok((target, rates))
        };
        let (stored_field_target, stored) = evaluate(&self.state, &self.closure)?;
        if stored.raw != self.staged.raw || stored.defect != self.staged.defect {
            return Err("target comparison did not reproduce the accepted rates".into());
        }

        let mut state = self.state.clone();
        let geometry = self.geometry();
        for (((candidate, cell), &old), &b) in state
            .iter_mut()
            .zip(geometry.cells())
            .zip(self.field())
            .zip(field)
        {
            candidate.conserved[4] += 0.5 * cell.volume * (dot(b, b) - dot(old, old));
        }
        let supplied =
            epoch.close_with_field(&self.model, &state, self.origin.position, field.to_vec())?;
        let (supplied_field_target, evaluated) = evaluate(&state, &supplied)?;
        let max_pressure_difference = self
            .primitives()
            .iter()
            .zip(&supplied.gas)
            .map(|(old, new)| (old.pressure - new.pressure).abs())
            .fold(0., f64::max);
        Ok(InductionTargetComparison3 {
            stored_field_target,
            supplied_field_target,
            face_fallbacks: [
                stored.face_reconstruction_fallbacks,
                evaluated.face_reconstruction_fallbacks,
            ],
            max_pressure_difference,
        })
    }

    /// Inspect the two linear traces, geometric donor signal and actual rate weight.
    pub fn potential_donor_observations(&self) -> Result<Vec<PotentialDonorObservation3>> {
        let epoch = &self.epoch;
        let geometry = self.geometry();
        let op = epoch.magnetic.samples();
        let mesh = op.mesh();
        let rates = epoch.magnetic.rates.cells_and_faces();
        let a: Vec<_> = self.state.iter().map(|state| state.potential).collect();
        let gradient = parallel::map(a.len(), |i| stage::gradients(op.fit(i)?, &a))
            .into_iter()
            .collect::<Result<Vec<_>>>()?;
        let limited = parallel::map(a.len(), |i| {
            stage::limited_on_faces(
                mesh,
                i,
                &a,
                &gradient,
                true,
                epoch.potential_limiter_faces(),
            )
        });
        let mut observations = Vec::new();
        for (i, c) in mesh.cells().iter().enumerate() {
            let centroid_velocity = rates.cell(geometry.cell_ref(i)?)?.centroid_velocity;
            let b = sub(
                centroid_velocity,
                self.closure.auxiliary.sample(c.centroid)?.value,
            );
            observations.extend(
                epoch
                    .fits
                    .fit(i)?
                    .linear_donor_observations(mesh, geometry, i, b, &a, &limited),
            );
        }
        Ok(observations)
    }

    /// Reevaluate the low-dissipation point donor at the same accepted stage.
    /// The two corrections use the same geometry, gas and physical face fluxes.
    pub fn induction_donor_diagnostics(&self) -> Result<InductionDonorDiagnostics3> {
        if self.methods.induction != InductionTransport3::LinearUpwind {
            return Err("donor comparison requires the linear upwind baseline".into());
        }
        let baseline = self.induction_rate_diagnostics()?;
        let epoch = &self.epoch;
        let op = epoch.magnetic.samples();
        let mesh = op.mesh();
        let potential: Vec<_> = self.state.iter().map(|cell| cell.potential).collect();
        let mut samples = Vec::with_capacity(potential.len());
        let mut finite_volume = Vec::with_capacity(potential.len());
        let replay = epoch
            .stage_geometry(DepartureSide3::Future)
            .rates_observing::<true>(
                &self.state,
                &self.closure,
                &self.model,
                &self.velocity,
                self.methods.induction,
                None,
                |row, b| {
                    samples.push(row);
                    finite_volume.push(b);
                },
            )?;
        let words = |v: Vec3| v.map(f64::to_bits);
        if !replay
            .raw
            .iter()
            .copied()
            .map(words)
            .eq(self.staged.raw.iter().copied().map(words))
            || !replay.defect.iter().copied().map(words).eq(self
                .staged
                .defect
                .iter()
                .copied()
                .map(words))
        {
            return Err("donor comparison did not reproduce the accepted stage rates".into());
        }
        let sampling = FacePotential::LOW_DISSIPATION_POINT;
        let jets = PotentialJet::limited_face_jets(
            mesh,
            epoch.fits.full()?,
            op.full_fits()?,
            &potential,
            sampling,
        )?;
        let transport = moving_mesh::parallel::map(potential.len(), |i| {
            epoch.fits.fit(i)?.quadratic_potential_transport(
                mesh,
                i,
                samples[i].relative_velocity,
                &potential,
                &jets,
                sampling,
            )
        })
        .into_iter()
        .collect::<Result<Vec<_>>>()?;
        let candidate: Vec<_> = samples
            .iter()
            .zip(&transport)
            .map(|(row, &direction)| row.combine(direction))
            .collect();
        let low_dissipation_raw = epoch.magnetic.field(&epoch.support, &candidate)?;
        let defect: Vec<_> = finite_volume
            .iter()
            .zip(baseline.geometry.iter().zip(&low_dissipation_raw))
            .map(|(&target, (&geometry, &raw))| sub(sub(target, geometry), raw))
            .collect();
        let (increment, low_dissipation_solve) = epoch.screen.correction(&defect, 1.)?;
        let curl = |term: fn(&RawPotentialRate3) -> Vec3| {
            epoch.magnetic.field(
                &epoch.support,
                &samples.iter().map(term).collect::<Vec<_>>(),
            )
        };
        Ok(InductionDonorDiagnostics3 {
            baseline,
            guide_cleaning: curl(|row| row.guide_cleaning)?,
            electromotive: curl(|row| row.electromotive)?,
            distortion: curl(|row| row.distortion.map(|x| -x))?,
            baseline_transport: curl(|row| row.transport)?,
            low_dissipation_transport: epoch.magnetic.field(&epoch.support, &transport)?,
            low_dissipation_raw,
            low_dissipation_correction: epoch.magnetic.field(&epoch.support, &increment)?,
            finite_volume,
            low_dissipation_solve,
        })
    }

    /// Apply a synchronized body-force kick in cell order on a fixed mesh.
    /// The update holds thermal energy fixed and refreshes the hydro stage
    /// without advancing its clock. This reference hook requires zero magnetic
    /// and cleaning state and the total-energy closure.
    pub fn kick_fixed_unmagnetized_gas(
        &mut self,
        acceleration: &[Vec3],
        duration: f64,
    ) -> Result<()> {
        self.require_unmagnetized_kick()?;
        self.kick_fixed_mhd(acceleration, duration)
    }

    /// Apply a synchronized fixed-grid impulse with supplied total-energy
    /// increments in cell order. These are integrated work (not a rate or
    /// a correction to kinetic work). Negative thermal energy rejects the
    /// entire trial before any state, budget or staged rates are committed.
    pub fn kick_fixed_unmagnetized_gas_with_work(
        &mut self,
        acceleration: &[Vec3],
        duration: f64,
        work: &[f64],
    ) -> Result<()> {
        self.require_unmagnetized_kick()?;
        self.kick_fixed_mhd_with_work(acceleration, duration, work)
    }

    /// Apply a synchronized fixed-mesh impulse and an integrated total-energy
    /// increment per cell. The supplied work replaces the kinetic-only increment.
    /// Magnetic state and clock stay fixed. As for the ordinary kick, require
    /// total-energy closure and rebuild the primitive state and staged rates
    /// before committing any change, including the source budget.
    pub fn kick_fixed_mhd_with_work(
        &mut self,
        acceleration: &[Vec3],
        duration: f64,
        work: &[f64],
    ) -> Result<()> {
        if work.len() != self.state.len() || work.iter().any(|w| !w.is_finite()) {
            return Err("invalid gas work or count".into());
        }
        self.kick_fixed_sources(acceleration, duration, Some(work))
    }

    fn require_unmagnetized_kick(&self) -> Result<()> {
        if self.model.mean_field != [0.; 3]
            || self
                .state
                .iter()
                .any(|c| c.potential != [0.; 3] || c.phi != 0.)
        {
            return Err("gas kick requires fixed-mesh unmagnetized total-energy gas".into());
        }
        Ok(())
    }

    /// Synchronized source substep at fixed cell volumes, in geometry cell order.
    /// The impulse changes only momentum and kinetic energy. A, phi and the
    /// guide field stay fixed, so the existing reconstructed B is still valid.
    /// Recompute velocity-dependent rates and CFL before committing the trial.
    pub fn kick_fixed_mhd(&mut self, acceleration: &[Vec3], duration: f64) -> Result<()> {
        self.kick_fixed_sources(acceleration, duration, None)
    }

    fn kick_fixed_sources(
        &mut self,
        acceleration: &[Vec3],
        duration: f64,
        supplied_work: Option<&[f64]>,
    ) -> Result<()> {
        if !duration.is_finite() || duration <= 0. || acceleration.len() != self.state.len() {
            return Err("invalid gas kick duration or acceleration count".into());
        }
        if self.dual.is_some()
            || self.epoch.translation.is_some()
            || self.velocity.values().any(|w| *w != [0.; 3])
        {
            return Err("body force requires fixed-mesh total-energy MHD".into());
        }
        self.kick_instantaneous(acceleration, duration, supplied_work)
    }

    /// The same impulse between two complete intervals of a moving mesh. The
    /// prescribed site velocities do not change.
    pub fn kick_synchronized_mhd(&mut self, acceleration: &[Vec3], duration: f64) -> Result<()> {
        self.kick_instantaneous(acceleration, duration, None)
    }

    /// Synchronized impulse on the accepted moving volumes. Supply the entire
    /// energy change of this source in cell order, replacing kinetic work.
    /// The caller accounts for any earlier kick and any work on mass crossing
    /// faces. This leaves the current field, site velocities and time unchanged.
    /// A failed closure or staged rate evaluation commits nothing.
    pub fn kick_synchronized_mhd_with_work(
        &mut self,
        acceleration: &[Vec3],
        duration: f64,
        work: &[f64],
    ) -> Result<()> {
        self.kick_instantaneous(acceleration, duration, Some(work))
    }

    /// The geometry is held fixed during this source impulse. A moving
    /// integrator may call it only between complete synchronized windows.
    fn kick_instantaneous(
        &mut self,
        acceleration: &[Vec3],
        duration: f64,
        supplied_work: Option<&[f64]>,
    ) -> Result<()> {
        if self.dual.is_some()
            || self.epoch.translation.is_some()
            || !duration.is_finite()
            || duration <= 0.
            || acceleration.len() != self.state.len()
            || acceleration.iter().flatten().any(|v| !v.is_finite())
            || supplied_work
                .is_some_and(|w| w.len() != self.state.len() || w.iter().any(|v| !v.is_finite()))
        {
            return Err("invalid synchronized MHD source".into());
        }
        let mut trial = self.state.clone();
        let mut source = [0.; 5];
        for (i, (cell, &g)) in trial.iter_mut().zip(acceleration).enumerate() {
            let q = &mut cell.conserved;
            let before = [q[1], q[2], q[3]];
            let impulse = g.map(|a| q[0] * (a * duration));
            let after = add(before, impulse);
            let mass = q[0];
            let work = if let Some(w) = supplied_work {
                w[i]
            } else {
                0.5 * (dot(after, after.map(|p| p / mass)) - dot(before, before.map(|p| p / mass)))
            };
            q[1..4].copy_from_slice(&after);
            q[4] += work;
            source = add(source, [0., impulse[0], impulse[1], impulse[2], work]);
        }
        // Carry the applied source in the expected totals used by the
        // conservative hydro check and checkpoint. Preserve the hydro residual.
        let expected = add(self.initial_totals, source);
        let scales = conservation_scales(expected)?;
        let closure = self.epoch.close_with_field(
            &self.model,
            &trial,
            self.origin.position,
            self.field().to_vec(),
        )?;
        let staged = self.epoch.stage_geometry(DepartureSide3::Future).rates(
            &trial,
            &closure,
            &self.model,
            &self.velocity,
            self.methods.induction,
            None,
        )?;
        self.state = trial;
        self.closure = closure;
        self.staged = staged;
        self.initial_totals = expected;
        self.budget_scales = scales;
        Ok(())
    }

    /// S11–S14 on rebuilt endpoint geometry. All trial data are private until
    /// positive predictor/final closure and both screened solves succeed.
    pub fn step(&mut self, dt: f64) -> Result<StepReport3> {
        Ok(self
            .step_observing::<false, _>(dt, None, |_| {}, |_| Ok(()))?
            .0)
    }

    /// Report the sampled physical fluxes from the two stages that actually
    /// advance this step, with the geometric-conservation correction recorded separately.
    pub fn step_with_face_ledger(
        &mut self,
        dt: f64,
    ) -> Result<(StepReport3, ledger::HeunFaceLedger3)> {
        self.step_observing::<false, _>(dt, None, |_| {}, ledger::HeunFaceLedger3::capture)
    }

    /// Retain the actual private Euler predictor only after the full step succeeds.
    pub fn step_with_predictor(&mut self, dt: f64) -> Result<(StepReport3, PredictorState3)> {
        self.step_observing::<false, _>(dt, None, |_| {}, PredictorState3::capture)
    }

    /// Advance an interval that retains its vertex supports over the prescribed
    /// affine path. `max_planes` bounds each owner's full path image inventory.
    /// The rebuilt rounded endpoint must retain those supports in its lift.
    pub fn step_with_certified_predictor(
        &mut self,
        dt: f64,
        max_planes: usize,
    ) -> Result<(StepReport3, PredictorState3)> {
        self.step_observing::<false, _>(dt, Some(max_planes), |_| {}, PredictorState3::capture)
    }

    /// Advance the certified step and measure its wall time by phase.
    /// A reused stationary epoch does no tessellation or operator construction.
    pub fn step_with_certified_predictor_timed(
        &mut self,
        dt: f64,
        max_planes: usize,
    ) -> Result<(StepReport3, PredictorState3, StepWallTimes3)> {
        let mut times = StepWallTimes3::default();
        let mut previous = Instant::now();
        let mut heun_start = previous;
        let observe = |phase| {
            let now = Instant::now();
            let elapsed = now.duration_since(previous);
            previous = now;
            match phase {
                StepPhase::PathPreparation => times.path_preparation = elapsed,
                StepPhase::Tessellation => times.tessellation = elapsed,
                StepPhase::GeometryOperators => {
                    times.geometry_operators = elapsed;
                    heun_start = now;
                }
                StepPhase::HeunPhaseStart => {}
                StepPhase::PredictorProjection => times.predictor_projection = elapsed,
                StepPhase::PredictorRates => times.predictor_rates = elapsed,
                StepPhase::CorrectorProjection => times.corrector_projection = elapsed,
                StepPhase::AcceptedRates => times.accepted_rates = elapsed,
                StepPhase::HeunAdvance => times.heun_advance = now.duration_since(heun_start),
            }
        };
        let (report, predictor) = self.step_observing::<false, _>(
            dt,
            Some(max_planes),
            observe,
            PredictorState3::capture,
        )?;
        Ok((report, predictor, times))
    }

    /// Retain the predictor and oriented face ledger from the same accepted step.
    pub fn step_with_face_ledger_and_predictor(
        &mut self,
        dt: f64,
    ) -> Result<(StepReport3, PredictorState3, ledger::HeunFaceLedger3)> {
        let (report, (predictor, faces)) = self.step_observing::<false, _>(
            dt,
            None,
            |_| {},
            |stages| {
                Ok((
                    PredictorState3::capture(stages)?,
                    ledger::HeunFaceLedger3::capture(stages)?,
                ))
            },
        )?;
        Ok((report, predictor, faces))
    }

    /// Historical finite-endpoint projection as a measurement control. Each
    /// stage independently solves against its own finite induction target.
    pub fn step_finite_endpoint_control(
        &mut self,
        dt: f64,
    ) -> Result<(StepReport3, PredictorState3)> {
        if self.methods.correction != InductionCorrection3::Screened {
            return Err("finite-endpoint control requires the original screened solve".into());
        }
        self.step_observing::<true, _>(dt, None, |_| {}, PredictorState3::capture)
    }

    /// Certify the general affine path before any new stage uses its geometry.
    /// The separable and translation paths already have a direct certificate.
    fn path_index(
        &self,
        dt: f64,
        path_image_budget: Option<usize>,
    ) -> Result<Option<(KineticPeriodicIndex3, usize)>> {
        if self.epoch.translation.is_some() {
            return Err("split translation requires the certified event trajectory".into());
        }
        Self::path_for_velocity(self.geometry(), &self.velocity, dt, path_image_budget)
    }

    fn path_for_velocity(
        g: &ValidatedGeometry3,
        velocity: &BTreeMap<CellId, Vec3>,
        dt: f64,
        path_image_budget: Option<usize>,
    ) -> Result<Option<(KineticPeriodicIndex3, usize)>> {
        let max_planes = match (smooth_path(g, velocity, dt), path_image_budget) {
            (Ok(()), _) => return Ok(None),
            (Err(error), None) => return Err(error),
            (Err(_), Some(max_planes)) => max_planes,
        };
        let sites: Vec<_> = g.cells().iter().map(|c| c.generator).collect();
        let index = KineticPeriodicIndex3::new(g.domain(), &sites, velocity, dt)?;
        Ok(Some((index, max_planes)))
    }

    fn check_smooth_interval(&self, dt: f64, path_image_budget: Option<usize>) -> Result<bool> {
        let Some((index, max_planes)) = self.path_index(dt, path_image_budget)? else {
            return Ok(false);
        };
        let cells = self.geometry().cells();
        parallel::visit_ordered(
            cells.len(),
            NonZeroUsize::new(parallel::team_size()).unwrap(),
            NonZeroUsize::MIN,
            |i| index.certifies_fixed_vertex_supports(cells[i].generator.id, max_planes),
            |i, fixed| -> Result<()> {
                if !fixed? {
                    return Err(NeedsEvent {
                        owner: cells[i].generator.id,
                        width: dt,
                    }
                    .into());
                }
                Ok(())
            },
        )?;
        Ok(true)
    }

    fn check_smooth_epoch(&self, end: &Epoch, indexed: bool) -> Result<()> {
        self.epoch.check_smooth_successor(end, None)?;
        let (old, new) = (&self.epoch.support, &end.support);
        if indexed
            && !magnetic::agreed(
                [old, new].iter().any(|s| s.own_faces().is_some()),
                old.same_periodic_vertex_supports(new)?,
            )
        {
            return Err("rounded endpoint changed the certified vertex supports".into());
        }
        Ok(())
    }

    fn step_observing<const FINITE_ENDPOINT: bool, T>(
        &mut self,
        dt: f64,
        path_image_budget: Option<usize>,
        observe: impl FnMut(StepPhase),
        capture: impl FnOnce(AcceptedStages<'_>) -> Result<T>,
    ) -> Result<(StepReport3, T)> {
        self.step_observing_on::<FINITE_ENDPOINT, T>(dt, path_image_budget, None, observe, capture)
    }

    fn step_observing_on<const FINITE_ENDPOINT: bool, T>(
        &mut self,
        dt: f64,
        path_image_budget: Option<usize>,
        ranks: Option<&dyn parallel::layout::Exchange>,
        mut observe: impl FnMut(StepPhase),
        capture: impl FnOnce(AcceptedStages<'_>) -> Result<T>,
    ) -> Result<(StepReport3, T)> {
        let end_time = self.time + dt;
        self.check_interval(dt, end_time)?;
        let g = self.geometry();
        let indexed = self.check_smooth_interval(dt, path_image_budget)?;
        let sites = generator_endpoints3(g, &self.velocity, dt)?;
        // A stationary layout keeps the original metric and all of its
        // epoch-bound operators when every represented endpoint is identical.
        let stationary =
            self.velocity.values().all(|w| *w == [0.; 3]) && self.epoch.same_generators(&sites);
        observe(StepPhase::PathPreparation);
        let support = if stationary {
            None
        } else {
            Some(Epoch::support_at(g.domain(), &sites)?)
        };
        observe(StepPhase::Tessellation);
        let rebuilt = if let Some(support) = support {
            let end = Epoch::from_support(support, &self.velocity, self.methods, None)?;
            self.check_smooth_epoch(&end, indexed)?;
            Some(Arc::new(end))
        } else {
            None
        };
        observe(StepPhase::GeometryOperators);
        let accepted = self.advance_on::<FINITE_ENDPOINT, T>(
            dt,
            end_time,
            rebuilt,
            StepContext {
                ranks,
                clocks: None,
            },
            &mut observe,
            capture,
        )?;
        observe(StepPhase::HeunAdvance);
        Ok(accepted)
    }

    fn check_interval(&self, dt: f64, end_time: f64) -> Result<()> {
        if !dt.is_finite() || dt <= 0. || !end_time.is_finite() || end_time <= self.time {
            return Err("invalid timestep".into());
        }
        if dt > self.staged.timestep_limit {
            return Err("old-stage CFL exceeded".into());
        }
        Ok(())
    }

    fn rebuild_for_velocity(
        &self,
        sites: &[Generator3],
        velocity: BTreeMap<CellId, Vec3>,
    ) -> Result<Self> {
        let mut rebuilt = self.assemble_for_velocity(sites, velocity)?;
        rebuilt.earlier.clone_from(&self.earlier);
        Ok(rebuilt)
    }

    fn assemble_for_velocity(
        &self,
        sites: &[Generator3],
        velocity: BTreeMap<CellId, Vec3>,
    ) -> Result<Self> {
        if self.dual.is_some() {
            return Err("dual energy supports the smooth prescribed step only".into());
        }
        let original = self.geometry();
        let saved = Continuation {
            time: self.time,
            origin: self.origin,
            gauge_offset: self.gauge_offset,
            initial_totals: self.initial_totals,
            injected_energy: 0.,
        };
        let refreshed = if self.epoch.same_generators(sites) {
            self.epoch.with_velocity(&velocity, self.methods)
        } else {
            None
        };
        if let Some(epoch) = refreshed {
            let field = self.field_on_epoch(&epoch)?;
            return Self::finish_assembly(
                Arc::new(epoch),
                velocity,
                self.model,
                self.methods,
                Some(saved),
                self.state.clone(),
                field,
            );
        }
        Self::assemble_integrals(
            original.domain(),
            sites,
            (velocity, self.epoch.translation),
            self.model,
            self.methods,
            Some(saved),
            |geometry, owner| {
                let c = geometry.cell(owner)?;
                let i = original
                    .cells()
                    .binary_search_by_key(&c.generator.id, |v| v.generator.id)
                    .map_err(|_| "event branch lost its original owner")?;
                Ok(self.state[i])
            },
        )
    }

    fn gauge_offset_after(&self, dt: f64) -> Result<Vec3> {
        self.model.advanced_gauge(self.gauge_offset, dt)
    }

    fn field_on_epoch(&self, epoch: &Epoch) -> Result<Vec<Vec3>> {
        epoch.magnetic_field(
            self.model.mean_field,
            self.state.iter().map(|s| s.potential),
        )
    }

    fn trial_stage(
        &self,
        end: &Epoch,
        dt: f64,
        bg: &[Vec3],
        update: StageUpdate<'_>,
    ) -> Result<(Vec<CellState3>, Closure, StageReport3)> {
        let StageUpdate {
            clocks,
            next: new,
            sweep,
            increment,
            origin,
        } = update;
        let old = &self.staged;
        let g = self.geometry();
        let end_g = end.support.geometry();
        let integrated = integrated_on_sweep(
            sweep,
            (old.epoch, &old.face_rows, &old.face_flux),
            new.map(|r| (r.epoch, r.face_rows.as_slice(), &r.face_flux)),
            dt,
        );
        let averages = averages_on_sweep(sweep, (old.epoch, &old.average_rows, &old.averages))?;
        let predicted = new
            .map(|r| averages_on_sweep(sweep, (r.epoch, &r.average_rows, &r.averages)))
            .transpose()?;
        // Cells and sweep owners share one order (checked when the sweep was built).
        let sweeps::SweepExchangeRows3 {
            faces: face_exchanges,
            cell_increments: increments,
        } = sweep.exchange_rows(&integrated, &averages, predicted.as_deref())?;
        let clocked = clocks
            .as_deref()
            .map(|clock| clock.stages(&self.state, &increments, dt, new))
            .transpose()?;
        let rows = parallel::map(self.state.len(), |i| {
            let s = &self.state[i];
            let c = &end_g.cells()[i];
            let delta = &increments[i];
            let cell = if let Some(cells) = &clocked {
                cells[i]
            } else {
                let (r, chi) = if let Some(next) = new {
                    (
                        add(old.raw[i], next.raw[i]).map(|x| 0.5 * x),
                        0.5 * (old.chi[i] + next.chi[i]),
                    )
                } else {
                    (old.raw[i], old.chi[i])
                };
                let raw = axpy(s.potential, dt, r);
                CellState3 {
                    conserved: std::array::from_fn(|k| s.conserved[k] + delta[k]),
                    potential: raw,
                    phi: s.phi + dt * chi,
                }
            };
            let target: Vec3 = std::array::from_fn(|k| {
                (g.cells()[i].volume * self.field()[i][k] + delta[k + 5]) / c.volume
            });
            (cell, cell.potential, target)
        });
        if let Some(clock) = clocks.filter(|_| new.is_some()) {
            clock.post(&increments);
        }
        let mut trial = Vec::with_capacity(rows.len());
        let mut raw_a = Vec::with_capacity(rows.len());
        let mut target_field = Vec::with_capacity(rows.len());
        for (cell, raw, target) in rows {
            trial.push(cell);
            raw_a.push(raw);
            target_field.push(target);
        }
        // The stage report's face map is built while the raw field is evaluated.
        let (exchanges, braw) = parallel::overlap(
            || -> BTreeMap<_, _> { sweep.faces().keys().copied().zip(face_exchanges).collect() },
            || end.magnetic.field(&end.support, &raw_a),
        );
        let braw = braw?;
        let endpoint_increment;
        let (correction, solve) = match increment {
            Some(pair) => pair,
            None => {
                // Historical v1, using the actual target on V1 and a single endpoint solve.
                let mismatch: Vec<_> = target_field
                    .iter()
                    .zip(&braw)
                    .map(|(&target, &curl)| sub(sub(target, self.model.mean_field), curl))
                    .collect();
                endpoint_increment = end.screen.correction(&mismatch, 1.)?;
                &endpoint_increment
            }
        };
        for (cell, &z) in trial.iter_mut().zip(correction) {
            cell.potential = add(cell.potential, z);
        }
        let (closed, dual) = match &self.dual {
            None => (end.close(&self.model, &trial, origin.position)?, None),
            Some(accepted) => {
                // The same field `close` computes, needed by the switch first.
                let field =
                    end.magnetic_field(self.model.mean_field, trial.iter().map(|s| s.potential))?;
                let report = self.dual_stage(accepted, end, dt, sweep, new, &mut trial, &field)?;
                let closed = end.close_with_field(&self.model, &trial, origin.position, field)?;
                (closed, Some(report))
            }
        };
        if closed.auxiliary.intervals() != self.closure.auxiliary.intervals() {
            return Err("auxiliary root changed on smooth step".into());
        }
        // Entropy-branch resets change the total energy by their recorded injection.
        let mut expected = self.initial_totals;
        if let Some(report) = &dual {
            expected[4] += report.injected_before + report.injected;
        }
        if totals(&trial)
            .iter()
            .zip(expected)
            .zip(self.budget_scales)
            .any(|((&v, initial), scale)| !v.is_finite() || (v - initial).abs() > 1e-10 * scale)
        {
            return Err("periodic gas budget exceeded".into());
        }
        let mut mean = [0.; 3];
        let mut vol = 0.;
        let transfers = end_g
            .cells()
            .iter()
            .enumerate()
            .map(|(i, c)| {
                let eb = |b: Vec3| 0.5 * dot(b, b);
                let raw = add(braw[i], self.model.mean_field);
                mean = axpy(mean, c.volume, closed.b[i]);
                vol += c.volume;
                [
                    c.volume * eb(bg[i]) - g.cells()[i].volume * eb(self.field()[i]),
                    c.volume * (eb(raw) - eb(bg[i])),
                    c.volume * (eb(closed.b[i]) - eb(raw)),
                ]
            })
            .collect::<Vec<_>>();
        if !transfers
            .iter()
            .flatten()
            .chain(target_field.iter().flatten())
            .chain(&mean)
            .all(|x| x.is_finite())
        {
            return Err("nonfinite field ledger".into());
        }
        let report = StageReport3 {
            solve: *solve,
            max_gcl_residual: sweep.max_corrected_relative_defect,
            max_relative_sweep_correction: sweep.max_relative_face_correction,
            auxiliary_intervals: closed.auxiliary.intervals(),
            mean_field: mean.map(|x| x / vol),
            min_pressure: closed
                .gas
                .iter()
                .map(|q| q.pressure)
                .fold(f64::INFINITY, f64::min),
            min_density: closed
                .gas
                .iter()
                .map(|q| q.density)
                .fold(f64::INFINITY, f64::min),
            magnetic_transfers: transfers,
            target_field,
            exchanges,
            dual,
        };
        Ok((trial, closed, report))
    }

    /// Advance ∫ρA dV with the same sweep as the gas and apply the switch to
    /// every trial cell. Entropy-branch cells get E = e_S + K + M; the others
    /// keep E and resynchronize ∫ρA dV from it.
    #[allow(clippy::too_many_arguments)]
    fn dual_stage(
        &self,
        accepted: &DualState3,
        end: &Epoch,
        dt: f64,
        sweep: &SharedSweeps3,
        new: Option<&Rates>,
        trial: &mut [CellState3],
        field: &[Vec3],
    ) -> Result<DualStageReport3> {
        use crate::dual_energy::{Branch, select};
        let missing = "dual-energy rates are missing";
        let old = self.staged.dual.as_ref().ok_or(missing)?;
        let next = new.map(|r| r.dual.as_ref().ok_or(missing)).transpose()?;
        let epochs = (self.staged.epoch, new.map(|r| r.epoch));
        let integrated = integrated_on_sweep(
            sweep,
            (epochs.0, &old.entropy_rows, &old.entropy_flux),
            next.zip(epochs.1)
                .map(|(r, epoch)| (epoch, r.entropy_rows.as_slice(), &r.entropy_flux)),
            dt,
        );
        let averages = averages_on_sweep(
            sweep,
            (epochs.0, &old.entropy_average_rows, &old.entropy_averages),
        )?;
        let predicted = next
            .zip(epochs.1)
            .map(|(r, epoch)| {
                averages_on_sweep(sweep, (epoch, &r.entropy_average_rows, &r.entropy_averages))
            })
            .transpose()?;
        let increments = sweep
            .exchange_rows(&integrated, &averages, predicted.as_deref())?
            .cell_increments;
        let gamma = self.model.eos.gamma();
        let translation = end.translation.unwrap_or([0.; 3]);
        let n = trial.len();
        let mut report = DualStageReport3 {
            entropy: Vec::with_capacity(n),
            entropy_branch: Vec::with_capacity(n),
            shocked: Vec::with_capacity(n),
            pre_shock: Vec::with_capacity(n),
            cold: Vec::with_capacity(n),
            invalid_entropy: 0,
            shock_faces: old.shock_faces + next.map_or(0, |r| r.shock_faces),
            injected: 0.,
            injected_before: accepted.injected,
            min_entropy_branch_pressures: [f64::INFINITY; 2],
        };
        let end_g = end.support.geometry();
        let velocity = owner_rows(&self.velocity, end_g);
        // Each cell's switch is independent; the injected energy and the
        // minimum pressures are then reduced in cell order.
        let trial_cells: &[CellState3] = trial;
        let choices = parallel::map(n, |i| {
            let c = &end_g.cells()[i];
            let s = accepted.entropy[i] + increments[i][0];
            let shocked = old.shocked[i] || next.is_some_and(|r| r.shocked[i]);
            let frame = add(*velocity[i], translation);
            select(
                accepted.params,
                gamma,
                trial_cells[i].conserved.map(|x| x / c.volume),
                field[i],
                s / c.volume,
                frame,
                shocked,
            )
        });
        for (i, ((cell, c), choice)) in trial.iter_mut().zip(end_g.cells()).zip(choices).enumerate()
        {
            let shocked = old.shocked[i] || next.is_some_and(|r| r.shocked[i]);
            let pre_shock = old.pre_shock[i] || next.is_some_and(|r| r.pre_shock[i]);
            if let Some(pressures) = choice.entropy_branch_pressures {
                let before = cell.conserved[4];
                cell.conserved[4] = choice.energy * c.volume;
                report.injected += cell.conserved[4] - before;
                for (minimum, pressure) in report
                    .min_entropy_branch_pressures
                    .iter_mut()
                    .zip(pressures)
                {
                    *minimum = minimum.min(pressure);
                }
            }
            report.entropy.push(choice.entropy * c.volume);
            report.entropy_branch.push(choice.branch == Branch::Entropy);
            report.shocked.push(shocked);
            report.pre_shock.push(pre_shock);
            report.cold.push(choice.cold);
            report.invalid_entropy += usize::from(choice.invalid_entropy);
        }
        if !report.injected.is_finite() || !report.entropy.iter().all(|s| s.is_finite()) {
            return Err("nonfinite dual-energy stage".into());
        }
        Ok(report)
    }

    #[cfg(test)]
    fn advance_to<const FINITE_ENDPOINT: bool, T>(
        &mut self,
        dt: f64,
        end_time: f64,
        rebuilt: Option<Arc<Epoch>>,
        observe: impl FnMut(StepPhase),
        capture: impl FnOnce(AcceptedStages<'_>) -> Result<T>,
    ) -> Result<(StepReport3, T)> {
        self.advance_on::<FINITE_ENDPOINT, T>(
            dt,
            end_time,
            rebuilt,
            StepContext::default(),
            observe,
            capture,
        )
    }

    /// Take a synchronized Drift step in a stationary simulation chart.
    /// Call collectively on the communication thread. Every rank holds a
    /// checkpoint-equivalent state. Only the two new face sweeps are shared.
    pub fn step_with_distributed_faces(
        &mut self,
        dt: f64,
        layout: &dyn parallel::layout::Exchange,
    ) -> Result<StepReport3> {
        let eligible = self.face_reconstruction() == FaceReconstruction3::CartesianDriftHlld
            && self.induction_correction() == InductionCorrection3::MeshScaledResidual
            && self.dual.is_none()
            && self.velocity.values().all(|w| *w == [0.; 3])
            && self.epoch.translation.is_none();
        layout.agree_bytes(&[u8::from(eligible)])?;
        if !eligible {
            return Err("rank-owned faces require stationary total-energy Drift with mesh-scaled correction".into());
        }
        layout.agree_bytes(&self.checkpoint_bytes(&dt.to_le_bytes())?)?;
        let end = self.time + dt;
        self.check_interval(dt, end)?;
        self.check_smooth_interval(dt, None)?;
        Ok(self
            .advance_on::<false, _>(
                dt,
                end,
                None,
                StepContext {
                    ranks: Some(layout),
                    clocks: None,
                },
                |_| {},
                |_| Ok(()),
            )?
            .0)
    }

    fn advance_on<const FINITE_ENDPOINT: bool, T>(
        &mut self,
        dt: f64,
        end_time: f64,
        rebuilt: Option<Arc<Epoch>>,
        context: StepContext<'_>,
        mut observe: impl FnMut(StepPhase),
        capture: impl FnOnce(AcceptedStages<'_>) -> Result<T>,
    ) -> Result<(StepReport3, T)> {
        let StepContext { ranks, mut clocks } = context;
        let stationary = rebuilt.is_none();
        let reused = self.stationary_sweeps.take().filter(|cached| {
            stationary
                && Arc::ptr_eq(&cached.epoch, &self.epoch)
                && cached.dt.is_none_or(|bits| bits == dt.to_bits())
        });
        let end = rebuilt.as_deref().unwrap_or(&self.epoch);
        let g = self.geometry();
        let domain = g.domain();
        let old = &self.staged;
        let old_motion = self.epoch.magnetic.rates.cells_and_faces();
        let end_g = end.support.geometry();
        let predictor_sweep = match &reused {
            Some(cached) => Arc::clone(&cached.euler),
            None => Arc::new(noted("sweeps", || {
                SharedSweeps3::for_step(g, old_motion, end_g, None, dt)
            })?),
        };
        observe(StepPhase::HeunPhaseStart);
        let mut earlier = self.earlier.clone();
        let project = |screen: &ScreenedCurl, defect: &[Vec3], dt, earlier: &mut Option<_>| {
            let Some(earlier) = earlier else {
                return screen.correction(defect, dt);
            };
            let (parts, solve) = screen.correction_from(defect, dt, earlier)?;
            let sum = projection::sum_of(&parts);
            earlier.add(Arc::new(parts));
            Ok((sum, solve))
        };
        let predictor_increment = if FINITE_ENDPOINT {
            None
        } else {
            Some(project(&self.epoch.screen, &old.defect, dt, &mut earlier)?)
        };
        observe(StepPhase::PredictorProjection);
        let bg = self.field_on_epoch(end)?;
        let op = self.origin.shifted(domain, self.closure.bulk, dt)?;
        let (trial, closure_p, predictor) = noted("update", || {
            self.trial_stage(
                end,
                dt,
                &bg,
                StageUpdate {
                    clocks: clocks.as_deref_mut(),
                    next: None,
                    sweep: &predictor_sweep,
                    increment: predictor_increment.as_ref(),
                    origin: op,
                },
            )
        })?;
        // The Heun quadrature approaches the endpoint from this interval.
        let arrival = end.stage_geometry(DepartureSide3::Past);
        observe(StepPhase::HeunPhaseStart);
        let predicted = noted("rates", || {
            arrival.rates_scheduled::<true>(
                &trial,
                &closure_p,
                &self.model,
                &self.velocity,
                self.methods.induction,
                self.dual
                    .as_ref()
                    .zip(predictor.dual.as_ref())
                    .map(|(d, p)| (p.entropy.as_slice(), d.params)),
                ranks,
                None,
                None,
                None,
                |_, _| {},
            )
        })?;
        observe(StepPhase::PredictorRates);
        let face_reconstruction_fallbacks = [
            old.face_reconstruction_fallbacks,
            predicted.face_reconstruction_fallbacks,
        ];
        let cartesian_departure_sides = [
            self.epoch.magnetic.rates.departure_side(),
            arrival.magnetic.rates.departure_side(),
        ];
        if dt > predicted.timestep_limit {
            return Err("predictor CFL exceeded".into());
        }
        if let Some(c) = &clocks {
            c.check_cfl(&predicted)?;
        }
        let heun_sweep = match &reused {
            Some(cached) => Arc::clone(&cached.heun),
            None => Arc::new(noted("sweeps", || {
                SharedSweeps3::for_step(
                    g,
                    old_motion,
                    end_g,
                    Some(arrival.magnetic.rates.cells_and_faces()),
                    dt,
                )
            })?),
        };
        let sweep_dt = match &reused {
            Some(cached) => cached.dt,
            None if stationary
                && volume_still(g, old_motion)?
                && volume_still(end_g, arrival.magnetic.rates.cells_and_faces())? =>
            {
                None
            }
            None => Some(dt.to_bits()),
        };
        observe(StepPhase::HeunPhaseStart);
        let corrector_increment = if let Some((zp, _)) = predictor_increment {
            let (mut zh, solve) = project(&end.screen, &predicted.defect, 0.5 * dt, &mut earlier)?;
            for (v, p) in zh.iter_mut().zip(zp) {
                *v = axpy(*v, 0.5, p);
            }
            Some((zh, solve))
        } else {
            None
        };
        observe(StepPhase::CorrectorProjection);
        let origin = self.origin.shifted(
            domain,
            add(self.closure.bulk, closure_p.bulk).map(|x| 0.5 * x),
            dt,
        )?;
        let (state, closure, corrector) = noted("update", || {
            self.trial_stage(
                end,
                dt,
                &bg,
                StageUpdate {
                    clocks: clocks.as_deref_mut(),
                    next: Some(&predicted),
                    sweep: &heun_sweep,
                    increment: corrector_increment.as_ref(),
                    origin,
                },
            )
        })?;
        let offset = self.gauge_offset_after(dt)?;
        // Recompute the accepted right-hand side for the next interval.
        observe(StepPhase::HeunPhaseStart);
        let staged = noted("rates", || {
            end.stage_geometry(DepartureSide3::Future)
                .rates_scheduled::<true>(
                    &state,
                    &closure,
                    &self.model,
                    &self.velocity,
                    self.methods.induction,
                    self.dual
                        .as_ref()
                        .zip(corrector.dual.as_ref())
                        .map(|(d, c)| (c.entropy.as_slice(), d.params)),
                    ranks,
                    None,
                    None,
                    None,
                    |_, _| {},
                )
        })?;
        observe(StepPhase::AcceptedRates);
        let riemann_solves = predicted.riemann_solves + staged.riemann_solves;
        if dt > staged.timestep_limit {
            return Err("corrector CFL exceeded".into());
        }
        if let Some(c) = clocks {
            c.check_cfl(&staged)?;
        }
        let observed = capture(AcceptedStages {
            predictor: &trial,
            predictor_gas: &closure_p.gas,
            corrector_gas: &closure.gas,
            predictor_closure: &closure_p,
            origin: op,
            gauge_offset: offset,
            old: self,
            endpoint: end_g,
            rates: &predicted,
            predictor_sweep: &predictor_sweep,
            sweep: &heun_sweep,
            dt,
            end_time,
        })?;
        if let Some(layout) = ranks {
            // Compare integrals, potential, cleaning scalar, magnetic field
            // and next CFL before any rank publishes the corrected state.
            let mut out = mhd_io::Encoder::new();
            out.float(end_time);
            out.float(staged.timestep_limit);
            out.floats(&origin.position);
            for winding in origin.winding.0 {
                out.u64(winding as u64);
            }
            out.floats(&offset);
            for (cell, field) in state.iter().zip(&closure.b) {
                out.floats(&cell.conserved);
                out.floats(&cell.potential);
                out.float(cell.phi);
                out.floats(field);
            }
            layout.agree_bytes(&out.finish())?;
        }
        if let (Some(accepted), Some(stage)) = (self.dual.as_mut(), corrector.dual.as_ref()) {
            accepted.entropy.clone_from(&stage.entropy);
            accepted.injected += stage.injected;
        }
        // The replaced rates, sweeps and epoch hold large keyed maps; free
        // them off this thread.
        parallel::discard(std::mem::replace(&mut self.staged, staged));
        parallel::discard(predicted);
        self.time = end_time;
        if let Some(end) = rebuilt {
            parallel::discard(std::mem::replace(&mut self.epoch, end));
        }
        if stationary {
            self.stationary_sweeps = Some(StationarySweeps {
                epoch: Arc::clone(&self.epoch),
                dt: sweep_dt,
                euler: predictor_sweep,
                heun: heun_sweep,
            });
        } else {
            parallel::discard((predictor_sweep, heun_sweep));
        }
        self.state = state;
        self.closure = closure;
        self.origin = origin;
        self.gauge_offset = offset;
        self.earlier = earlier;
        Ok((
            StepReport3 {
                predictor,
                corrector,
                cartesian_departure_sides,
                face_reconstruction_fallbacks,
                riemann_solves,
            },
            observed,
        ))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::benchmarks::oblique3::ObliqueWave3;
    use moving_mesh::parallel::partition::EntityId;

    pub(super) fn cubic_jitter_sites() -> Vec<Generator3> {
        include_str!("../tests/fixtures/m2c_shared_jitter.bits")
            .lines()
            .enumerate()
            .map(|(i, row)| {
                let position: Vec<_> = row
                    .split_whitespace()
                    .map(|w| f64::from_bits(u64::from_str_radix(w, 16).unwrap()))
                    .collect();
                Generator3 {
                    id: CellId::new(EntityId::new(0x49, i as u64)),
                    position: position.try_into().unwrap(),
                    winding: Image3::ZERO,
                }
            })
            .collect()
    }

    /// 8³ sites whose first planes are displaced.
    fn irregular_planes(planes: usize) -> Vec<Generator3> {
        let site = |i: usize| {
            let cell = [i / 64, i / 8 % 8, i % 8];
            let shift = |k: usize| match cell[0] < planes {
                true => ((37 * i + 11 * k) % 64) as f64 / 640.,
                false => 0.,
            };
            Generator3 {
                id: CellId::new(EntityId::new(0x51, i as u64)),
                position: std::array::from_fn(|k| (cell[k] as f64 + 0.3 + shift(k)) / 8.),
                winding: Image3::ZERO,
            }
        };
        (0..512).map(site).collect()
    }

    #[test]
    fn peers_repeat_every_step_of_one_process() {
        use moving_mesh::three_d::kinetic::clock::DyadicClock3;
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let wave = ObliqueWave3::Standing;
        // Mirrored planes of regular cells move at exactly opposite speeds.
        let sine = |x: f64| {
            let half = if x < 0.5 { x } else { x - 0.5 };
            let value = (std::f64::consts::TAU * half.min(0.5 - half)).sin();
            if x < 0.5 { value } else { -value }
        };
        let flow = |x: Vec3| [x[1], x[2], x[0]].map(|v| 0.2 * sine(v));
        let run = |sites: &[Generator3], methods, moving: bool, dual: bool, reuse: bool| {
            let speed = |g: &Generator3| if moving { flow(g.position) } else { [0.; 3] };
            let mut sim = PeriodicMhd3::from_conserved_integrals_with_methods(
                domain,
                sites,
                sites.iter().map(|g| (g.id, speed(g))).collect(),
                wave.model().unwrap(),
                methods,
                |g, owner| Ok(wave.sample(g, owner, 0.)?.state),
            )
            .unwrap();
            if dual {
                sim = sim
                    .with_dual_energy(crate::dual_energy::DualEnergy::V1)
                    .unwrap();
            }
            if reuse {
                sim.reuse_projections().unwrap();
            }
            let step = if sites.len() > 343 {
                1. / 1024.
            } else {
                1. / 128.
            };
            if moving {
                let clock = DyadicClock3::new(0., step, 1.).unwrap();
                let mut branch = sim.sampled_coarse_branch(1, clock).unwrap();
                while branch.advance().unwrap().is_some() {}
                sim = branch.finish().unwrap();
            } else {
                sim.step(0.5 * step).unwrap();
            }
            // Peers build a mesh together from 344 cells on.
            let peers_now = parallel::peers::current();
            let own_polygons = peers_now.as_ref().is_some_and(|p| p.own_polygons());
            let several = own_polygons && sites.len() > 343;
            assert_eq!(sim.epoch.support.own_faces().is_some(), several);
            let size = peers_now.as_ref().map_or(1, |p| p.size());
            let near = sim.geometry().near().is_some();
            assert_eq!(near, several && methods.near_faces(sites.len(), size));
            let geometry: Vec<_> = sim.epoch.magnetic.samples().mesh().cells().to_vec();
            // Debug output of binary64 names every value uniquely.
            let rates = &sim.staged;
            let divergences =
                crate::operators3::independent_divergences(sim.geometry(), &[sim.field()]).unwrap();
            let divergence = &divergences[0];
            let cells = format!(
                "{:?} {:?} {:?} {:?} {} {} {:?} {geometry:?} {:?} {:?} {:?} {:?}",
                sim.state,
                rates.raw,
                rates.chi,
                rates.defect,
                rates.riemann_solves,
                rates.face_reconstruction_fallbacks,
                rates.dual.as_ref().map(|d| (&d.shocked, d.shock_faces)),
                divergence.cell_ls,
                divergence.face_mean,
                divergence.face_limited,
                (!dual).then(|| sim.checkpoint_bytes(b"test").unwrap()),
            );
            // A process with near faces has the rates at its own cells.
            let g = sim.geometry();
            let own = |&j: &usize| g.is_own_face(j);
            let entropy = |key| rates.dual.as_ref().map(|d| d.entropy_flux[&key]);
            let faces: BTreeMap<_, _> = (0..g.faces().len())
                .filter(own)
                .map(|j| (g.faces()[j].key, j))
                .map(|(key, j)| (key, (rates.face_rows[j], entropy(key))))
                .collect();
            assert!(faces.keys().eq(rates.face_flux.keys()));
            (cells, faces, near)
        };
        let methods = |face, induction| CoupledMethods3 {
            face,
            induction,
            correction: InductionCorrection3::RefineResidual,
            ..CoupledMethods3::default()
        };
        let averages = FaceReconstruction3::CompactCellAverages;
        let upwind = InductionTransport3::LinearUpwind;
        let limited = FaceReconstruction3::LimitedLinear;
        let point = InductionTransport3::LowDissipationPoint;
        let ladder = CoupledMethods3 {
            magnetic: MagneticReconstruction3::PeriodicMetricCompact,
            correction: InductionCorrection3::MeshScaledResidualLattice,
            ..methods(averages, upwind)
        };
        // Without the lattice solve any number of peers can keep near faces.
        let wide = CoupledMethods3 {
            magnetic: MagneticReconstruction3::PeriodicMetricCompact,
            ..methods(averages, upwind)
        };
        let (few, many) = (cubic_jitter_sites(), irregular_planes(8));
        // The first mesh keeps all faces because its corners join eight cells.
        let mut regular = irregular_planes(0);
        for (i, site) in regular.iter_mut().enumerate() {
            site.position = [i / 64, i / 8 % 8, i % 8].map(|k| (k as f64 + 0.5) / 8.);
        }
        for (sites, methods, moving, dual, reuse) in [
            (&few, methods(averages, upwind), true, false, false),
            (&few, methods(averages, upwind), false, true, false),
            (&few, methods(limited, point), false, false, false),
            (&many, ladder, true, false, false),
            (&many, ladder, false, false, false),
            (&many, ladder, true, false, true),
            (&many, wide, true, false, false),
            (&many, wide, false, true, false),
            (&regular, ladder, true, false, false),
            (&regular, wide, true, false, false),
        ] {
            let alone = run(sites, methods, moving, dual, reuse);
            let again = |_| run(sites, methods, moving, dual, reuse);
            let whole = parallel::peers::local::run(3, again);
            let divided = [2, 3].map(|size| parallel::peers::local::run_divided(size, again));
            for found in whole.iter().chain(divided.iter().flatten()) {
                assert!(found.0 == alone.0, "{} {methods:?}", sites.len());
                assert!(found.2 || found.1.len() == alone.1.len());
                for (key, row) in &found.1 {
                    assert_eq!(row, &alone.1[key]);
                }
            }
        }
    }

    #[test]
    fn earlier_projections_save_iterations_and_survive_a_restart() {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let sites = cubic_jitter_sites();
        let wave = ObliqueWave3::Standing;
        let methods = |correction| CoupledMethods3 {
            magnetic: MagneticReconstruction3::PeriodicMetricCompact,
            face: FaceReconstruction3::CompactCellAverages,
            correction,
            ..CoupledMethods3::default()
        };
        let start = |correction| {
            PeriodicMhd3::from_conserved_integrals_with_methods(
                domain,
                &sites,
                sites.iter().map(|g| (g.id, [0.; 3])).collect(),
                wave.model().unwrap(),
                methods(correction),
                |g, owner| Ok(wave.sample(g, owner, 0.)?.state),
            )
            .unwrap()
        };
        let advance = |sim: &mut PeriodicMhd3| -> Vec<usize> {
            let solves = |_| {
                let report = sim.step(1. / 256.).unwrap();
                report.predictor.solve.iterations + report.corrector.solve.iterations
            };
            (0..3).map(solves).collect()
        };
        assert!(
            start(InductionCorrection3::MeshScaledResidual)
                .reuse_projections()
                .is_err()
        );
        let lattice = InductionCorrection3::MeshScaledResidualLattice;
        let (mut plain, mut reused) = (start(lattice), start(lattice));
        reused.reuse_projections().unwrap();
        let (all, fewer) = (advance(&mut plain), advance(&mut reused));
        assert!(4 * fewer[2] < 3 * all[2], "{all:?} {fewer:?}");
        for (a, b) in plain.state.iter().zip(&reused.state) {
            for (x, y) in a.conserved.iter().zip(&b.conserved) {
                assert!((x - y).abs() < 1e-11, "{x} {y}");
            }
            for (x, y) in a.potential.iter().zip(&b.potential) {
                assert!((x - y).abs() < 1e-9, "{x} {y}");
            }
        }
        let bytes = reused.checkpoint_bytes(b"case").unwrap();
        let (mut restored, metadata) = PeriodicMhd3::from_checkpoint(&bytes).unwrap();
        assert_eq!(metadata, b"case");
        assert!(restored.checkpoint_bytes(b"case").unwrap() == bytes);
        assert_eq!(advance(&mut reused), advance(&mut restored));
        let last = |sim: &PeriodicMhd3| sim.checkpoint_bytes(b"").unwrap();
        assert!(last(&reused) == last(&restored));
        assert!(PeriodicMhd3::inspect_checkpoint(&bytes).is_ok());
        assert!(PeriodicMhd3::from_checkpoint(&bytes[..bytes.len() - 8]).is_err());
    }

    /// Corners of more than four cells need the one-sided rates, which read
    /// all polygons. Only some peers have such a corner at their own cells.
    #[test]
    fn peers_rebuild_all_polygons_together() {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        // The other planes are regular and have corners of eight cells.
        let sites = irregular_planes(5);
        let flow = |x: Vec3| [x[1], x[2], x[0]].map(|v| 0.2 * (std::f64::consts::TAU * v).sin());
        let velocity = sites.iter().map(|g| (g.id, flow(g.position))).collect();
        let methods = CoupledMethods3 {
            magnetic: MagneticReconstruction3::PeriodicMetricCompact,
            face: FaceReconstruction3::CompactCellAverages,
            correction: InductionCorrection3::RefineResidual,
            ..CoupledMethods3::default()
        };
        let potential: Vec<_> = sites.iter().map(|g| flow(g.position)).collect();
        let build = || {
            let epoch = Epoch::new(domain, &sites, &velocity, methods).unwrap();
            assert!(epoch.support.own_faces().is_none());
            assert!(epoch.incoming.is_some());
            let rate = epoch.magnetic.rate(&epoch.support, &velocity, &potential);
            format!("{:?}", rate.unwrap())
        };
        let alone = build();
        for found in parallel::peers::local::run_divided(3, |_| build()) {
            assert!(found == alone);
        }
    }

    #[test]
    fn supplied_magnetic_target_preserves_material_pressure_and_the_accepted_state() {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let sites = cubic_jitter_sites();
        let velocity = sites.iter().map(|g| (g.id, [0.; 3])).collect();
        let wave = ObliqueWave3::Standing;
        let methods = CoupledMethods3 {
            face: FaceReconstruction3::CompactCellAverages,
            correction: InductionCorrection3::RefineResidual,
            ..CoupledMethods3::default()
        };
        let sim = PeriodicMhd3::from_conserved_integrals_with_methods(
            domain,
            &sites,
            velocity,
            wave.model().unwrap(),
            methods,
            |g, owner| Ok(wave.sample(g, owner, 0.)?.state),
        )
        .unwrap();
        let before = sim
            .checkpoint_bytes(b"induction target comparison")
            .unwrap();
        let same = sim.induction_target_comparison(sim.field()).unwrap();
        assert_eq!(same.stored_field_target, same.supplied_field_target);
        assert_eq!(same.max_pressure_difference, 0.);

        let geometry = sim.geometry();
        let analytic: Vec<_> = (0..sites.len())
            .map(|i| {
                wave.sample(geometry, geometry.cell_ref(i).unwrap(), 0.)
                    .unwrap()
                    .mean_field
            })
            .collect();
        let replaced = sim.induction_target_comparison(&analytic).unwrap();
        assert_eq!(same.stored_field_target, replaced.stored_field_target);
        assert_ne!(replaced.stored_field_target, replaced.supplied_field_target);
        assert!(replaced.max_pressure_difference < 1e-12);
        assert!(sim.induction_target_comparison(&analytic[..1]).is_err());
        assert_eq!(
            sim.checkpoint_bytes(b"induction target comparison")
                .unwrap(),
            before
        );
    }

    #[test]
    fn directional_cubic_checkpoint_preserves_all_selected_methods() {
        let sites = cubic_jitter_sites();
        let g = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let wave = ObliqueWave3::Travelling;
        let methods = CoupledMethods3 {
            induction: InductionTransport3::DirectionalUpwind,
            magnetic: MagneticReconstruction3::PeriodicMetricCubic,
            face: FaceReconstruction3::CompactCellAverages,
            correction: InductionCorrection3::RefineResidual,
        };
        let v = sites.iter().map(|g| (g.id, [0.; 3])).collect();
        let sim = PeriodicMhd3::from_conserved_integrals_with_methods(
            g,
            &sites,
            v,
            wave.model().unwrap(),
            methods,
            |g, owner| Ok(wave.sample(g, owner, 0.)?.state),
        )
        .unwrap();
        let bytes = sim.checkpoint_bytes(b"directional upwind").unwrap();
        let (restored, context) = PeriodicMhd3::from_checkpoint(&bytes).unwrap();
        assert_eq!(restored.methods, methods);
        assert_eq!(context, b"directional upwind");
        assert_eq!(restored.checkpoint_bytes(&context).unwrap(), bytes);
    }

    #[test]
    fn cubic_affine_metric_cutoff_has_a_continuous_quadratic_jet() {
        use moving_mesh::three_d::operator_mesh::{MetricSupport3, OperatorMesh3};
        use std::collections::BTreeSet;

        let sites = cubic_jitter_sites();
        let velocity = BTreeMap::from_iter(sites.iter().enumerate().map(|(i, g)| {
            let speed = [
                ((7 * i + 3) % 13) as f64 - 6.,
                ((5 * i + 1) % 11) as f64 - 5.,
                ((3 * i + 2) % 17) as f64 - 8.,
            ]
            .map(|x| x / 128.);
            (g.id, speed)
        }));
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let at = |t| {
            let moved: Vec<_> = sites
                .iter()
                .map(|g| Generator3 {
                    position: axpy(g.position, t, velocity[&g.id]),
                    ..*g
                })
                .collect();
            Epoch::support_at(domain, &moved).unwrap()
        };
        // The original finest RK4 history stopped between these stage times.
        let (mut lo, mut hi) = (16. / 32_768., 18. / 32_768.);
        let before = at(lo);
        let after = at(hi);
        assert!(before.same_periodic_vertex_supports(&after).unwrap());
        let fits0 = SharedFaceCurl3::from_validated_metric(before.geometry()).unwrap();
        let fits1 = SharedFaceCurl3::from_validated_metric(after.geometry()).unwrap();
        let (owner, key) = fits0
            .full_fits()
            .unwrap()
            .iter()
            .zip(fits1.full_fits().unwrap())
            .enumerate()
            .find_map(|(i, (a, b))| {
                let u: BTreeSet<_> = a.fit.samples().iter().map(|s| s.key).collect();
                let v: BTreeSet<_> = b.fit.samples().iter().map(|s| s.key).collect();
                u.symmetric_difference(&v).next().map(|k| (i, *k))
            })
            .expect("an observed metric cutoff crosses this affine interval");
        let evaluate = |t| {
            let support = at(t);
            assert!(before.same_periodic_vertex_supports(&support).unwrap());
            let mesh = OperatorMesh3::from_validated(support.geometry()).unwrap();
            let fit = MetricSupport3::new(&mesh).unwrap().fit(owner).unwrap();
            let present = fit.fit.samples().iter().any(|s| s.key == key);
            let y: Vec<_> = fit
                .owners
                .iter()
                .map(|&k| ((13 * k * k + 7 * k + 3) % 31) as f64 / 16.)
                .collect();
            let jet = fit.fit.apply(&y).unwrap();
            let terms: Vec<_> = [jet.value]
                .into_iter()
                .chain(jet.gradient)
                .chain(jet.hessian.unwrap().into_iter().flatten())
                .collect();
            (present, terms)
        };
        let (mut lower, mut upper) = (evaluate(lo), evaluate(hi));
        assert_ne!(lower.0, upper.0);
        let difference = |a: &[f64], b: &[f64]| {
            a.iter()
                .zip(b)
                .map(|(&x, &y)| (x - y).abs() / (1. + x.abs().max(y.abs())))
                .fold(0., f64::max)
        };
        let initial = difference(&lower.1, &upper.1);
        for _ in 0..14 {
            let mid = lo.midpoint(hi);
            let sample = evaluate(mid);
            if sample.0 == lower.0 {
                lo = mid;
                lower = sample;
            } else {
                hi = mid;
                upper = sample;
            }
        }
        let finest = difference(&lower.1, &upper.1);
        println!(
            "CUBIC_AFFINE_CUTOFF {owner} {initial:.17e} {finest:.17e} {:.17e}",
            hi - lo
        );
        assert!(initial > 0. && finest < initial / 1000. && finest < 1e-8);
    }

    #[test]
    fn parallel_coupled_stages_preserve_checkpoint_and_exchange_words() {
        const N: usize = 8;
        let wave = ObliqueWave3::Travelling;
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let sites: Vec<_> = (0..N.pow(3))
            .map(|i| Generator3 {
                id: CellId::new(EntityId::new(1, i as u64 + 1)),
                position: [i % N, (i / N) % N, i / (N * N)].map(|x| (x as f64 + 0.5) / N as f64),
                winding: Image3::ZERO,
            })
            .collect();
        let run = |threads| {
            parallel::with_threads(threads, || {
                assert_eq!(parallel::team_size(), threads);
                let velocity =
                    BTreeMap::from_iter(sites.iter().map(|g| (g.id, [0.125, -0.25, 0.125])));
                let mut sim = PeriodicMhd3::from_conserved_integrals_with_methods(
                    domain,
                    &sites,
                    velocity,
                    wave.model().unwrap(),
                    CoupledMethods3 {
                        face: FaceReconstruction3::CompactCellAverages,
                        ..CoupledMethods3::default()
                    },
                    |g, owner| Ok(wave.sample(g, owner, 0.)?.state),
                )
                .unwrap();
                let mut checkpoints = vec![sim.checkpoint_bytes(b"stage-parallelism").unwrap()];
                let mut exchanges = Vec::new();
                for _ in 0..2 {
                    let report = sim.step(1. / 4096.).unwrap();
                    assert_eq!(report.face_reconstruction_fallbacks, [0; 2]);
                    for stage in [report.predictor, report.corrector] {
                        assert_eq!(stage.exchanges.len(), 3 * sites.len());
                        exchanges.push(
                            stage
                                .exchanges
                                .into_iter()
                                .map(|(face, values)| (face, values.map(f64::to_bits)))
                                .collect::<Vec<_>>(),
                        );
                    }
                    checkpoints.push(sim.checkpoint_bytes(b"stage-parallelism").unwrap());
                }
                (checkpoints, exchanges)
            })
            .unwrap()
        };
        assert!(
            run(2) == run(1),
            "checkpoint or exchange differs across threads"
        );
    }

    #[test]
    fn refined_induction_defect_preserves_the_compact_wave_restart() {
        check_compact_wave_correction_restart(
            InductionCorrection3::RefineResidual,
            ObliqueWave3::Travelling,
            [0.; 3],
        );
    }

    #[test]
    fn mesh_scaled_residual_preserves_the_compact_wave_restart() {
        check_compact_wave_correction_restart(
            InductionCorrection3::MeshScaledResidual,
            ObliqueWave3::Standing,
            [1. / 256., -1. / 512., 1. / 1024.],
        );
    }

    #[test]
    fn longest_side_residual_preserves_the_compact_wave_restart() {
        check_compact_wave_correction_restart(
            InductionCorrection3::LongestSideResidual,
            ObliqueWave3::Standing,
            [1. / 256., -1. / 512., 1. / 1024.],
        );
    }

    fn check_compact_wave_correction_restart(
        correction: InductionCorrection3,
        wave: ObliqueWave3,
        first_generator_offset: Vec3,
    ) {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let sites: Vec<_> = (0..64)
            .map(|i| {
                let center = [i % 4, (i / 4) % 4, i / 16].map(|x| (x as f64 + 0.5) / 4.);
                // Break the standing mode's exact lattice symmetry so the
                // restart test exercises an iterative correction.
                let position = if i == 0 {
                    add(center, first_generator_offset)
                } else {
                    center
                };
                Generator3 {
                    id: CellId::new(EntityId::new(1, i + 1)),
                    position,
                    winding: Image3::ZERO,
                }
            })
            .collect();
        let velocity = BTreeMap::from_iter(sites.iter().map(|g| (g.id, [0.; 3])));
        let methods = CoupledMethods3 {
            face: FaceReconstruction3::CompactCellAverages,
            correction,
            ..CoupledMethods3::default()
        };
        let mut sim = PeriodicMhd3::from_conserved_integrals_with_methods(
            domain,
            &sites,
            velocity,
            wave.model().unwrap(),
            methods,
            |g, owner| Ok(wave.sample(g, owner, 0.)?.state),
        )
        .unwrap();
        let dt = 1. / 4096.;
        let before = sim.checkpoint_bytes(b"refined correction").unwrap();
        assert!(sim.step_finite_endpoint_control(dt).is_err());
        assert_eq!(before, sim.checkpoint_bytes(b"refined correction").unwrap());
        let report = sim.step(dt).unwrap();
        assert_eq!(report.face_reconstruction_fallbacks, [0; 2]);
        assert!(report.corrector.solve.iterations > 0);
        assert!(report.corrector.solve.true_residual <= 1e-9);
        let checkpoint = sim.checkpoint_bytes(b"refined correction").unwrap();
        let (mut resumed, metadata) = PeriodicMhd3::from_checkpoint(&checkpoint).unwrap();
        assert_eq!(resumed.methods, methods);
        assert_eq!(metadata, b"refined correction");
        assert_eq!(checkpoint, resumed.checkpoint_bytes(&metadata).unwrap());
        sim.step(dt).unwrap();
        resumed.step(dt).unwrap();
        assert_eq!(
            sim.checkpoint_bytes(&metadata).unwrap(),
            resumed.checkpoint_bytes(&metadata).unwrap(),
        );
    }

    fn dual_wave(wave: ObliqueWave3, dual: bool) -> PeriodicMhd3 {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let sites: Vec<_> = (0..64)
            .map(|i| Generator3 {
                id: CellId::new(EntityId::new(1, i + 1)),
                position: [i % 4, (i / 4) % 4, i / 16].map(|x| (x as f64 + 0.5) / 4.),
                winding: Image3::ZERO,
            })
            .collect();
        let velocity = BTreeMap::from_iter(sites.iter().map(|g| (g.id, [0.; 3])));
        let methods = CoupledMethods3 {
            face: FaceReconstruction3::CompactCellAverages,
            correction: InductionCorrection3::MeshScaledResidual,
            ..CoupledMethods3::default()
        };
        let sim = PeriodicMhd3::from_conserved_integrals_with_methods(
            domain,
            &sites,
            velocity,
            wave.model().unwrap(),
            methods,
            |g, owner| Ok(wave.sample(g, owner, 0.)?.state),
        )
        .unwrap();
        if dual {
            sim.with_dual_energy(crate::dual_energy::DualEnergy::V1)
                .unwrap()
        } else {
            sim
        }
    }

    #[test]
    fn fixed_mhd_supplied_work_updates_energy_and_restart() -> Result<()> {
        let mut gas = dual_wave(ObliqueWave3::Travelling, false);
        let old = gas.cells().to_vec();
        let field = gas.field().to_vec();
        let n = old.len();
        let dt = 1. / 256.;
        let acceleration = vec![[1., -0.5, 0.]; n];
        let work: Vec<_> = (0..n).map(|i| (i as f64 - 28.) * 1e-8).collect();
        gas.kick_fixed_mhd_with_work(&acceleration, dt, &work)?;
        assert_eq!(gas.time(), 0.);
        assert_eq!(gas.field(), field);
        for (i, (a, b)) in old.iter().zip(gas.cells()).enumerate() {
            assert_eq!(a.potential, b.potential);
            assert_eq!(a.phi, b.phi);
            let mut q = a.conserved;
            for k in 0..3 {
                q[k + 1] += q[0] * (dt * acceleration[i][k]);
            }
            q[4] += work[i];
            assert_eq!(b.conserved, q);
        }
        let bytes = gas.checkpoint_bytes(b"work")?;
        let (mut restored, _) = PeriodicMhd3::from_checkpoint(&bytes)?;
        assert_eq!(bytes, restored.checkpoint_bytes(b"work")?);
        gas.step(1. / 4096.)?;
        restored.step(1. / 4096.)?;
        assert_eq!(gas.checkpoint_bytes(&[])?, restored.checkpoint_bytes(&[])?);
        Ok(())
    }

    #[test]
    fn fixed_mhd_invalid_work_rolls_back() -> Result<()> {
        let mut gas = dual_wave(ObliqueWave3::Travelling, false);
        let saved = gas.checkpoint_bytes(&[])?;
        let n = gas.cells().len();
        let g = vec![[1., 0., 0.]; n];
        let dt = 1. / 256.;
        let mut work = vec![0.; n];
        assert!(
            gas.kick_fixed_unmagnetized_gas_with_work(&g, dt, &work)
                .is_err()
        );
        assert!(gas.kick_fixed_mhd_with_work(&g, dt, &work[1..]).is_err());
        assert!(gas.kick_fixed_mhd_with_work(&g[1..], dt, &work).is_err());
        assert!(gas.kick_fixed_mhd_with_work(&g, 0., &work).is_err());
        for bad in [
            f64::NAN,
            f64::INFINITY,
            -2. * gas.cells()[n - 1].conserved[4],
        ] {
            work[n - 1] = bad;
            assert!(gas.kick_fixed_mhd_with_work(&g, dt, &work).is_err());
            assert_eq!(saved, gas.checkpoint_bytes(&[])?);
        }
        let mut dual = dual_wave(ObliqueWave3::Travelling, true);
        assert!(dual.kick_fixed_mhd_with_work(&g, dt, &vec![0.; n]).is_err());
        Ok(())
    }

    #[test]
    fn dual_energy_without_cold_cells_keeps_every_default_bit() {
        let mut plain = dual_wave(ObliqueWave3::Travelling, false);
        let mut dual = dual_wave(ObliqueWave3::Travelling, true);
        assert!(plain.entropy().is_none() && plain.dual_energy().is_none());
        assert!(dual.checkpoint_bytes(b"dual").is_err());
        let bits = |sim: &PeriodicMhd3| -> Vec<u64> {
            sim.cells()
                .iter()
                .flat_map(|c| c.conserved.into_iter().chain(c.potential).chain([c.phi]))
                .chain(sim.field().iter().flatten().copied())
                .chain(sim.primitives().iter().map(|q| q.pressure))
                .chain([sim.timestep_limit()])
                .map(f64::to_bits)
                .collect()
        };
        assert_eq!(bits(&plain), bits(&dual));
        for _ in 0..3 {
            let a = plain.step(1. / 4096.).unwrap();
            let b = dual.step(1. / 4096.).unwrap();
            assert!(a.corrector.dual.is_none());
            for stage in [&b.predictor, &b.corrector] {
                let report = stage.dual.as_ref().unwrap();
                assert!(report.entropy_branch.iter().all(|&e| !e));
                assert!(report.cold.iter().all(|&c| !c));
                assert_eq!(report.injected, 0.);
                assert_eq!(report.invalid_entropy, 0);
            }
            assert_eq!(bits(&plain), bits(&dual));
        }
        assert_eq!(dual.injected_energy(), 0.);
        // The resynchronized entropy is the entropy of the energy pressure.
        let gamma = dual.model.eos.gamma();
        for ((s, q), c) in dual
            .entropy()
            .unwrap()
            .iter()
            .zip(dual.primitives())
            .zip(dual.geometry().cells())
        {
            let expected = c.volume * q.pressure * q.density.powf(1. - gamma);
            assert!((s - expected).abs() <= 1e-14 * expected);
        }
    }

    #[test]
    fn low_beta_wave_takes_the_entropy_pressure_and_records_the_injection() {
        let mut sim = dual_wave(ObliqueWave3::TravellingLowBeta, true);
        let initial = totals(sim.cells());
        let gamma = sim.model.eos.gamma();
        let mut entropy_cells = 0;
        let mut injected = 0.;
        for _ in 0..4 {
            let report = sim.step(1. / 4096.).unwrap();
            let stage = report.corrector.dual.as_ref().unwrap();
            assert!(stage.cold.iter().all(|&c| c));
            // The wave is barely resolved at 4³: its jumps trip the detector
            // in some cells, which then keep the energy pressure.
            assert!(
                stage
                    .shocked
                    .iter()
                    .zip(&stage.entropy_branch)
                    .all(|(&shocked, &entropy)| !(shocked && entropy))
            );
            entropy_cells += stage.entropy_branch.iter().filter(|&&e| e).count();
            injected += stage.injected;
            assert_eq!(
                stage.injected_before.to_bits(),
                (injected - stage.injected).to_bits()
            );
            for (((&s, &e), q), c) in stage
                .entropy
                .iter()
                .zip(&stage.entropy_branch)
                .zip(sim.primitives())
                .zip(sim.geometry().cells())
            {
                let from_entropy = s / c.volume * q.density.powf(gamma - 1.);
                if e {
                    assert!((q.pressure - from_entropy).abs() <= 1e-12 * from_entropy);
                } else {
                    assert!(q.pressure >= from_entropy * (1. - 1e-12));
                }
            }
        }
        assert!(entropy_cells > 0);
        assert_eq!(sim.injected_energy(), injected);
        let now = totals(sim.cells());
        let scale = sim.conservation_scales();
        for k in 0..4 {
            assert!((now[k] - initial[k]).abs() <= 1e-12 * scale[k]);
        }
        assert!((now[4] - initial[4] - injected).abs() <= 1e-12 * scale[4]);
        // The 4³ low-beta wave is barely resolved; its reset stays small.
        assert!(injected > 0. && injected <= 1e-4 * scale[4]);
    }

    #[test]
    fn distributed_drift_matches_serial_and_rejects_reordered_packets_before_commit() {
        use moving_mesh::parallel::{layout::Exchange, partition::Curve};
        use std::cell::Cell;
        struct Split {
            sweeps: Cell<usize>,
            corrupt: bool,
        }
        impl Exchange for Split {
            fn rank_count(&self) -> NonZeroUsize {
                NonZeroUsize::new(7).unwrap()
            }
            fn rank_curve(&self) -> Curve {
                Curve::PeanoHilbert
            }
            fn agree_bytes(&self, _: &[u8]) -> std::result::Result<(), String> {
                Ok(())
            }
            fn exchange(
                &self,
                owners: &[usize],
                compute: &(dyn Fn(usize) -> std::result::Result<Vec<u8>, String> + Send + Sync),
            ) -> std::result::Result<Vec<Vec<u8>>, String> {
                self.sweeps.set(self.sweeps.get() + 1);
                let mut packets = vec![vec![]; owners.len()];
                for rank in (0..7).rev() {
                    assert!(owners.contains(&rank));
                    for (j, &owner) in owners.iter().enumerate() {
                        if owner == rank {
                            packets[j] = compute(j)?;
                        }
                    }
                }
                if self.corrupt && self.sweeps.get() == 2 {
                    packets.swap(0, 1);
                }
                Ok(packets)
            }
        }
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let sites: Vec<_> = (0..64)
            .map(|i| Generator3 {
                id: CellId::new(EntityId::new(1, i + 1)),
                position: [i % 4, (i / 4) % 4, i / 16].map(|x| (x as f64 + 0.5) / 4.),
                winding: Image3::ZERO,
            })
            .collect();
        let wave = ObliqueWave3::Standing;
        let mut serial = PeriodicMhd3::from_conserved_integrals_with_methods(
            domain,
            &sites,
            sites.iter().map(|g| (g.id, [0.; 3])).collect(),
            wave.model().unwrap(),
            CoupledMethods3 {
                face: FaceReconstruction3::CartesianDriftHlld,
                correction: InductionCorrection3::MeshScaledResidual,
                ..CoupledMethods3::default()
            },
            |g, i| Ok(wave.sample(g, i, 0.)?.state),
        )
        .unwrap();
        let dt = serial.timestep_limit() / 16.;
        let before = serial.checkpoint_bytes(&[]).unwrap();
        let (mut distributed, _) = PeriodicMhd3::from_checkpoint(&before).unwrap();
        let broken = Split {
            sweeps: Cell::new(0),
            corrupt: true,
        };
        let err = distributed
            .step_with_distributed_faces(dt, &broken)
            .err()
            .unwrap();
        assert!(err.to_string().contains("face index mismatch"));
        assert_eq!(before, distributed.checkpoint_bytes(&[]).unwrap());
        let plan = Split {
            sweeps: Cell::new(0),
            corrupt: false,
        };
        for _ in 0..2 {
            let reference = serial.step(dt).unwrap();
            let candidate = distributed.step_with_distributed_faces(dt, &plan).unwrap();
            assert_eq!(candidate.riemann_solves, reference.riemann_solves);
            assert_eq!(
                distributed.checkpoint_bytes(&[]).unwrap(),
                serial.checkpoint_bytes(&[]).unwrap()
            );
        }
        assert_eq!(plan.sweeps.get(), 4);
    }

    #[test]
    fn quadratic_cell_average_faces_change_the_shared_flux_and_restart_exactly() {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let sites: Vec<_> = (0..64)
            .map(|i| Generator3 {
                id: CellId::new(EntityId::new(1, i + 1)),
                position: [i % 4, (i / 4) % 4, i / 16].map(|x| (x as f64 + 0.5) / 4.),
                winding: Image3::ZERO,
            })
            .collect();
        let velocity = BTreeMap::from_iter(sites.iter().map(|g| (g.id, [0.125, -0.25, 0.125])));
        let wave = ObliqueWave3::Travelling;
        let model = wave.model().unwrap();
        let initial =
            |geometry: &ValidatedGeometry3, owner| Ok(wave.sample(geometry, owner, 0.)?.state);
        let baseline = PeriodicMhd3::from_conserved_integrals(
            domain,
            &sites,
            velocity.clone(),
            model,
            initial,
        )
        .unwrap();
        let candidates = [
            FaceReconstruction3::QuadraticCellAverages,
            FaceReconstruction3::CompactCellAverages,
            FaceReconstruction3::BlendedCellAverages,
            FaceReconstruction3::WideCenterCompactJump,
            FaceReconstruction3::CompactCellAveragesHlld,
            FaceReconstruction3::CartesianAdaptiveHlld,
            FaceReconstruction3::CartesianColdHlld,
            FaceReconstruction3::CartesianResolvedHlld,
            FaceReconstruction3::CartesianGuideHlld,
            FaceReconstruction3::CartesianSlipHlld,
            FaceReconstruction3::CartesianCenteredHlld,
            FaceReconstruction3::CartesianDriftHlld,
        ]
        .map(|face| {
            PeriodicMhd3::from_conserved_integrals_with_methods(
                domain,
                &sites,
                velocity.clone(),
                model,
                CoupledMethods3 {
                    face,
                    ..CoupledMethods3::default()
                },
                initial,
            )
            .unwrap()
        });
        assert_ne!(
            candidates[0].staged.face_flux,
            candidates[1].staged.face_flux
        );
        assert_ne!(
            candidates[2].staged.face_flux,
            candidates[0].staged.face_flux
        );
        assert_ne!(
            candidates[2].staged.face_flux,
            candidates[1].staged.face_flux
        );
        assert_ne!(
            candidates[3].staged.face_flux,
            candidates[1].staged.face_flux
        );
        assert_ne!(
            candidates[3].staged.face_flux,
            candidates[0].staged.face_flux
        );
        let target = baseline.induction_rate_diagnostics().unwrap().target;
        for mut candidate in candidates {
            assert_eq!(candidate.field(), baseline.field());
            assert_eq!(candidate.staged.averages, baseline.staged.averages);
            assert_eq!(candidate.face_reconstruction_fallbacks(), 0);
            assert_eq!(
                candidate.staged.face_flux.len(),
                baseline.staged.face_flux.len()
            );
            assert_ne!(candidate.staged.face_flux, baseline.staged.face_flux);
            assert_ne!(
                candidate.induction_rate_diagnostics().unwrap().target,
                target
            );
            let dt = 1. / 4096.;
            let stepped = candidate.step(dt).unwrap();
            assert_eq!(stepped.face_reconstruction_fallbacks, [0; 2]);
            assert!(stepped.predictor.min_pressure > 0. && stepped.corrector.min_pressure > 0.);
            let bytes = candidate.checkpoint_bytes(b"quadratic").unwrap();
            let (mut restored, info) = PeriodicMhd3::from_checkpoint(&bytes).unwrap();
            assert_eq!(
                restored.face_reconstruction(),
                candidate.face_reconstruction()
            );
            assert_eq!(info, b"quadratic");
            assert_eq!(bytes, restored.checkpoint_bytes(&info).unwrap());
            candidate.step(dt).unwrap();
            restored.step(dt).unwrap();
            assert_eq!(
                candidate.checkpoint_bytes(&info).unwrap(),
                restored.checkpoint_bytes(&info).unwrap(),
            );
        }
    }

    #[test]
    fn low_dissipation_evolution_reuses_the_measured_donor_and_preserves_its_restart() {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let sites: Vec<_> = (0..64)
            .map(|i| Generator3 {
                id: CellId::new(EntityId::new(1, i + 1)),
                position: [i % 4, (i / 4) % 4, i / 16].map(|x| (x as f64 + 0.5) / 4.),
                winding: Image3::ZERO,
            })
            .collect();
        let velocity = BTreeMap::from_iter(sites.iter().map(|g| (g.id, [0.125, -0.25, 0.125])));
        let wave = ObliqueWave3::Travelling;
        let model = wave.model().unwrap();
        let initial =
            |geometry: &ValidatedGeometry3, owner| Ok(wave.sample(geometry, owner, 0.)?.state);
        let mut baseline = PeriodicMhd3::from_conserved_integrals(
            domain,
            &sites,
            velocity.clone(),
            model,
            initial,
        )
        .unwrap();
        let profile = InductionTransport3::LowDissipationPoint;
        let mut alternative = PeriodicMhd3::from_conserved_integrals_with_induction(
            domain, &sites, velocity, model, profile, initial,
        )
        .unwrap();
        let comparison = baseline.induction_donor_diagnostics().unwrap();
        let actual = alternative.induction_rate_diagnostics().unwrap();
        let words = |v: &Vec3| v.map(f64::to_bits);
        assert!(
            actual
                .raw
                .iter()
                .map(words)
                .eq(comparison.low_dissipation_raw.iter().map(words))
        );
        assert!(
            actual
                .correction
                .iter()
                .map(words)
                .eq(comparison.low_dissipation_correction.iter().map(words))
        );
        assert_ne!(comparison.baseline.raw, actual.raw);
        assert_eq!(baseline.staged.face_flux, alternative.staged.face_flux);
        assert_eq!(baseline.staged.chi, alternative.staged.chi);
        assert!(alternative.induction_donor_diagnostics().is_err());

        let dt = 1. / 4096.;
        let clock =
            moving_mesh::three_d::kinetic::clock::DyadicClock3::new(0., 256. * dt, 1.).unwrap();
        {
            let private = alternative.event_branch(clock, 8, &[]).unwrap();
            assert_eq!(private.state().induction_transport(), profile);
        }
        let original = baseline.step(dt).unwrap();
        let modified = alternative.step(dt).unwrap();
        assert_eq!(original.predictor.exchanges, modified.predictor.exchanges);
        assert_ne!(
            baseline.cells()[0].potential,
            alternative.cells()[0].potential
        );
        let saved = alternative.checkpoint_bytes(b"donor").unwrap();
        let original_format = baseline.checkpoint_bytes(b"donor").unwrap();
        let (mut restored, info) = PeriodicMhd3::from_checkpoint(&saved).unwrap();
        assert_ne!(&saved[16..24], &original_format[16..24]);
        assert_eq!(restored.induction_transport(), profile);
        assert_eq!(info, b"donor");
        assert_eq!(saved, restored.checkpoint_bytes(&info).unwrap());
        alternative.step(dt).unwrap();
        restored.step(dt).unwrap();
        assert_eq!(
            alternative.checkpoint_bytes(&info).unwrap(),
            restored.checkpoint_bytes(&info).unwrap()
        );
        restored.step_rk4_reference(dt).unwrap();
        assert_eq!(restored.induction_transport(), profile);
    }

    #[test]
    fn metric_cartesian_root_uses_incoming_then_outgoing_curl() {
        check_cartesian_root(
            CoupledMethods3 {
                magnetic: MagneticReconstruction3::PeriodicMetric,
                ..CoupledMethods3::default()
            },
            ObliqueWave3::Travelling,
            false,
        )
        .unwrap();
    }

    #[test]
    fn cubic_cartesian_root_uses_incoming_then_outgoing_curl() {
        check_cartesian_root(
            CoupledMethods3 {
                magnetic: MagneticReconstruction3::PeriodicMetricCubic,
                ..CoupledMethods3::default()
            },
            ObliqueWave3::Travelling,
            false,
        )
        .unwrap();
    }

    #[test]
    fn unprojected_low_beta_cartesian_root_rejects_nonpositive_pressure() {
        let error = check_cartesian_root(
            CoupledMethods3 {
                magnetic: MagneticReconstruction3::PeriodicMetricCubic,
                induction: InductionTransport3::DirectionalUpwind,
                ..CoupledMethods3::default()
            },
            ObliqueWave3::TravellingLowBeta,
            false,
        )
        .expect_err("the unprojected cell field exhausts the supplied thermal energy");
        assert_eq!(
            error.to_string(),
            "primitive state requires finite values, positive density and pressure"
        );
    }

    #[test]
    fn projected_low_beta_curl_preserves_the_cartesian_root_exchange() {
        check_cartesian_root(
            CoupledMethods3 {
                magnetic: MagneticReconstruction3::PeriodicMetricCubic,
                induction: InductionTransport3::DirectionalUpwind,
                ..CoupledMethods3::default()
            },
            ObliqueWave3::TravellingLowBeta,
            true,
        )
        .unwrap();
    }

    fn check_cartesian_root(
        methods: CoupledMethods3,
        wave: ObliqueWave3,
        project_initial: bool,
    ) -> Result<()> {
        use moving_mesh::three_d::kinetic::clock::DyadicClock3;

        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let root: Vec<_> = (0..27)
            .map(|i| Generator3 {
                id: CellId::new(EntityId::new(7, i as u64)),
                position: [i % 3, (i / 3) % 3, i / 9].map(|j| [0.125, 0.4375, 0.8125][j]),
                winding: Image3::ZERO,
            })
            .collect();
        let velocity: BTreeMap<_, _> = root
            .iter()
            .map(|g| (g.id, [0.125 * g.position[1], 0., 0.]))
            .collect();
        let dt = 1. / 32_768.;
        let start: Vec<_> = root
            .iter()
            .map(|g| Generator3 {
                position: axpy(g.position, -dt, velocity[&g.id]),
                ..*g
            })
            .collect();
        let model = wave.model().unwrap();
        let initial = |g: &ValidatedGeometry3, cell| Ok(wave.sample(g, cell, 0.)?.state);
        assert!(
            PeriodicMhd3::from_conserved_integrals(domain, &root, velocity.clone(), model, initial)
                .is_err()
        );
        let sim = if project_initial {
            PeriodicMhd3::from_conserved_integrals_with_projected_field(
                domain,
                &start,
                velocity.clone(),
                model,
                methods,
                |g, cell| {
                    let sample = wave.sample(g, cell, 0.)?;
                    Ok((sample.state, sample.mean_field))
                },
            )
        } else {
            PeriodicMhd3::from_conserved_integrals_with_methods(
                domain,
                &start,
                velocity.clone(),
                model,
                methods,
                initial,
            )
        }?;
        let clock = DyadicClock3::new(0., 256. * dt, 1.).unwrap();
        let mut branch = sim.event_branch(clock, 8, &[]).unwrap();
        let (old_update, _) = branch
            .state()
            .epoch
            .screen
            .correction(&branch.state().staged.defect, dt)
            .unwrap();
        let incoming_step = branch.advance().unwrap().unwrap();
        let at_root = branch.state();
        assert_eq!(at_root.time().to_bits(), dt.to_bits());
        assert_eq!(
            incoming_step.report.cartesian_departure_sides,
            [None, Some(DepartureSide3::Past)]
        );
        assert!(at_root.geometry().cells().iter().zip(&root).all(|(c, g)| {
            c.generator.id == g.id
                && c.generator.position.map(f64::to_bits) == g.position.map(f64::to_bits)
        }));
        assert!(incoming_step.report.predictor.max_gcl_residual <= 1e-12);
        assert!(incoming_step.report.corrector.max_gcl_residual <= 1e-12);
        let pred = &incoming_step.predictor;
        let epoch = &at_root.epoch;
        let closure = epoch
            .close(&model, &pred.cells, pred.origin.position)
            .unwrap();
        let corrected_with = |side| {
            let rate = epoch
                .stage_geometry(side)
                .rates(
                    &pred.cells,
                    &closure,
                    &model,
                    &velocity,
                    sim.methods.induction,
                    None,
                )
                .unwrap();
            let (increment, _) = epoch.screen.correction(&rate.defect, 0.5 * dt).unwrap();
            sim.state
                .iter()
                .zip(rate.raw)
                .zip(increment)
                .zip(&old_update)
                .enumerate()
                .map(|(i, (((old, pred_rate), new), old_correction))| {
                    std::array::from_fn::<_, 3, _>(|k| {
                        old.potential[k]
                            + dt * 0.5 * (sim.staged.raw[i][k] + pred_rate[k])
                            + 0.5 * old_correction[k]
                            + new[k]
                    })
                })
                .collect::<Vec<_>>()
        };
        let incoming = corrected_with(DepartureSide3::Past);
        let wrong = corrected_with(DepartureSide3::Future);
        let max_error = |expected: &[Vec3]| {
            at_root
                .state
                .iter()
                .zip(expected)
                .flat_map(|(cell, value)| {
                    cell.potential
                        .into_iter()
                        .zip(value)
                        .map(|(a, b)| (a - b).abs())
                })
                .fold(0., f64::max)
        };
        let error = max_error(&incoming);
        let outgoing_error = max_error(&wrong);
        println!("CARTESIAN_STAGE_RESIDUAL {error:.17e} {outgoing_error:.17e}");
        assert!(error <= 2e-15, "incoming stage residual {error}");
        assert!(
            outgoing_error > 1e-12,
            "outgoing substitution {outgoing_error}"
        );
        let saved = at_root.checkpoint_bytes(b"periodic metric root").unwrap();
        let (restored, metadata) = PeriodicMhd3::from_checkpoint(&saved).unwrap();
        assert_eq!(metadata, b"periodic metric root");
        assert_eq!(restored.methods, sim.methods);
        assert_eq!(
            restored.epoch.magnetic.rates.departure_side(),
            Some(DepartureSide3::Future)
        );
        assert_eq!(restored.checkpoint_bytes(&metadata).unwrap(), saved);
        let next = branch.advance().unwrap().unwrap();
        assert_eq!(
            next.report.cartesian_departure_sides,
            [Some(DepartureSide3::Future), None]
        );
        if wave == ObliqueWave3::TravellingLowBeta {
            let beta_bounds = sim
                .primitives()
                .iter()
                .zip(sim.field())
                .map(|(primitive, &field)| {
                    let beta = 2. * primitive.pressure / dot(field, field);
                    assert!(beta > 0. && beta <= 0.05);
                    beta
                })
                .fold((f64::INFINITY, 0_f64), |(lo, hi), beta| {
                    (lo.min(beta), hi.max(beta))
                });
            let stages = [
                &incoming_step.report.predictor,
                &incoming_step.report.corrector,
                &next.report.predictor,
                &next.report.corrector,
            ];
            let min_pressure = stages
                .iter()
                .map(|stage| stage.min_pressure)
                .fold(f64::INFINITY, f64::min);
            assert!(min_pressure > 0.);
            assert!(stages.iter().all(|stage| stage.min_density > 0.
                && stage.max_gcl_residual <= 1e-12
                && stage.solve.true_residual <= 1e-9));
            println!(
                "LOW_BETA_CARTESIAN_ROOT {:.17e} {:.17e} {min_pressure:.17e}",
                beta_bounds.0, beta_bounds.1
            );
        }
        if methods.magnetic == MagneticReconstruction3::PeriodicMetricCubic {
            let end = branch.state();
            let field_error = check_cubic_stage_field(&restored).max(check_cubic_stage_field(end));
            let magnetic_energy = |state: &PeriodicMhd3| {
                state
                    .geometry()
                    .cells()
                    .iter()
                    .zip(state.field())
                    .map(|(c, &b)| 0.5 * c.volume * dot(b, b))
                    .sum::<f64>()
            };
            let partition: f64 = [&incoming_step.report.corrector, &next.report.corrector]
                .into_iter()
                .flat_map(|stage| stage.magnetic_transfers.iter().flatten())
                .sum();
            let partition_error = (partition - magnetic_energy(end) + magnetic_energy(&sim)).abs();
            assert!(partition_error < 1e-12);
            println!(
                "CUBIC_COUPLED_EVENT {error:.17e} {outgoing_error:.17e} {field_error:.17e} {partition_error:.17e}"
            );
        }
        assert_eq!(sim.time(), 0.);
        Ok(())
    }

    fn check_cubic_stage_field(sim: &PeriodicMhd3) -> f64 {
        use crate::operators3::{CubicFaceMoments3, periodic_metric_cubic_curl};
        use moving_mesh::three_d::operator_mesh::{MetricRadius3, OperatorMesh3};

        let g = sim.geometry();
        let a: Vec<_> = sim.cells().iter().map(|c| c.potential).collect();
        let mesh = OperatorMesh3::from_validated(g).unwrap();
        let moments: Vec<_> = g
            .faces()
            .iter()
            .map(|f| CubicFaceMoments3::from_face(f).unwrap())
            .collect();
        let expected =
            periodic_metric_cubic_curl(&mesh, &moments, &a, MetricRadius3::TwoAndAHalfWidths)
                .unwrap();
        let quadratic = SharedFaceCurl3::from_validated_metric(g)
            .unwrap()
            .apply(&a)
            .unwrap();
        let error = |other: &[Vec3]| {
            sim.field()
                .iter()
                .zip(other)
                .flat_map(|(&stored, &reference)| sub(stored, add(reference, sim.model.mean_field)))
                .map(f64::abs)
                .fold(0., f64::max)
        };
        let field_error = error(&expected);
        assert!(field_error < 1e-12, "cubic endpoint residual {field_error}");
        assert!(error(&quadratic) > 1e-6);
        field_error
    }

    #[test]
    fn still_stationary_sweeps_are_reused_across_changing_dt_with_rebuilt_bytes() {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let mut sites: Vec<_> = (0..27)
            .map(|i| Generator3 {
                id: CellId::new(EntityId::new(1, i + 1)),
                position: [i % 3, (i / 3) % 3, i / 9].map(|x| (x as f64 + 0.5) / 3.),
                winding: Image3::ZERO,
            })
            .collect();
        sites[13].position = [0.5 + 1. / 128., 0.5 - 1. / 256., 0.5 + 1. / 512.];
        let velocity = BTreeMap::from_iter(sites.iter().map(|g| (g.id, [0.; 3])));
        let wave = ObliqueWave3::Travelling;
        let model = wave.model().unwrap();
        let init =
            |geometry: &ValidatedGeometry3, owner| Ok(wave.sample(geometry, owner, 0.)?.state);
        let new = || {
            PeriodicMhd3::from_conserved_integrals(domain, &sites, velocity.clone(), model, init)
                .unwrap()
        };
        let (mut reused, mut rebuilt) = (new(), new());
        let mut first = None;
        for dt in [1. / 1024., 1. / 2048., 3. / 4096., 1. / 1024.] {
            // Without a cache every step builds both catalogs for its own dt.
            rebuilt.stationary_sweeps = None;
            let (cached, _) = reused.step_with_face_ledger(dt).unwrap();
            let (baseline, _) = rebuilt.step_with_face_ledger(dt).unwrap();
            assert_eq!(cached.predictor.exchanges, baseline.predictor.exchanges);
            assert_eq!(cached.corrector.exchanges, baseline.corrector.exchanges);
            assert_eq!(
                reused.checkpoint_bytes(b"still-changing-dt").unwrap(),
                rebuilt.checkpoint_bytes(b"still-changing-dt").unwrap()
            );
            let sweeps = reused.stationary_sweeps.as_ref().unwrap();
            assert_eq!(sweeps.dt, None);
            let euler = first.get_or_insert_with(|| Arc::clone(&sweeps.euler));
            assert!(Arc::ptr_eq(euler, &sweeps.euler));
        }
    }

    #[test]
    fn stationary_irregular_steps_reuse_geometry_and_match_rebuilt_wave_bytes() {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let mut sites: Vec<_> = (0..27)
            .map(|i| Generator3 {
                id: CellId::new(EntityId::new(1, i + 1)),
                position: [i % 3, (i / 3) % 3, i / 9].map(|x| (x as f64 + 0.5) / 3.),
                winding: Image3::ZERO,
            })
            .collect();
        sites[13].position = [0.5 + 1. / 128., 0.5 - 1. / 256., 0.5 + 1. / 512.];
        let velocity = BTreeMap::from_iter(sites.iter().map(|g| (g.id, [0.; 3])));
        let wave = ObliqueWave3::Travelling;
        let model = wave.model().unwrap();
        let init =
            |geometry: &ValidatedGeometry3, owner| Ok(wave.sample(geometry, owner, 0.)?.state);
        let mut reused =
            PeriodicMhd3::from_conserved_integrals(domain, &sites, velocity.clone(), model, init)
                .unwrap();
        let mut rebuilt =
            PeriodicMhd3::from_conserved_integrals(domain, &sites, velocity.clone(), model, init)
                .unwrap();
        let mut timed =
            PeriodicMhd3::from_conserved_integrals(domain, &sites, velocity.clone(), model, init)
                .unwrap();
        let original = reused.geometry().epoch();
        let dt = 1. / 1024.;
        for _ in 0..3 {
            let (cached, ledger) = reused.step_with_face_ledger(dt).unwrap();
            let start = rebuilt.geometry().epoch();
            let next = Epoch::new(domain, &sites, &velocity, rebuilt.methods).unwrap();
            let time = rebuilt.time() + dt;
            rebuilt.check_interval(dt, time).unwrap();
            let (baseline, separate) = rebuilt
                .advance_to::<false, _>(
                    dt,
                    time,
                    Some(Arc::new(next)),
                    |_| {},
                    ledger::HeunFaceLedger3::capture,
                )
                .unwrap();
            assert_eq!(ledger.geometry_epochs(), [original; 2]);
            assert_ne!(separate.geometry_epochs()[1], start);
            assert_eq!(cached.predictor.exchanges, baseline.predictor.exchanges);
            assert_eq!(cached.corrector.exchanges, baseline.corrector.exchanges);
            let (_, _, times) = timed.step_with_certified_predictor_timed(dt, 64).unwrap();
            assert!(
                times.predictor_projection
                    + times.predictor_rates
                    + times.corrector_projection
                    + times.accepted_rates
                    <= times.heun_advance
            );
            let cached_bytes = reused
                .checkpoint_bytes(b"identical-stationary-wave")
                .unwrap();
            assert_eq!(
                cached_bytes,
                rebuilt
                    .checkpoint_bytes(b"identical-stationary-wave")
                    .unwrap()
            );
            assert_eq!(
                cached_bytes,
                timed
                    .checkpoint_bytes(b"identical-stationary-wave")
                    .unwrap(),
            );
        }
    }
}
