//! Serial periodic 2.5D coupled reference with explicitly named gauge profiles.
//! See docs/VECTOR_POTENTIAL_REFERENCE.md for sources, engineering choices and gates.
use crate::auxiliary::{Projection, SmoothVelocity, VelocitySample};
use crate::gauge::{Cleaning, CleaningStage};
use crate::operators::{
    MagneticFit, PotentialLimiter, PotentialStage, PrimitiveGradient, components, face_velocity,
    gradients_with, predict,
};
use mhd_core::{
    Conservative, FaceCompletion, FaceFlux, FluxMethod, IdealGas, Primitive, RiemannSolver, Vec3,
    cross, riemann_with_pressure_blend, riemann_with_shock_sensor, riemann_with_solver,
};
use moving_mesh::{
    Derivatives, Mesh, ValidMesh, Vec2, dot,
    quadratic_jet::{Compact, Quadratic},
    timing,
};
use std::{f64::consts::PI, sync::Arc};

mod rate_audit;
pub use rate_audit::FrozenRate;
mod shock_sensor;
pub use shock_sensor::ShockFaceAudit;
#[path = "checkpoint.rs"]
pub(crate) mod checkpoint;
pub(crate) mod parallel;
use self::parallel::StageLayout;
use moving_mesh::parallel::layout::Exchange;
mod pressure_blend;

/// A checkpoint observer may stop cleanly after an accepted timestep.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum StepControl {
    Continue,
    Stop,
}

#[derive(Clone, Debug)]
pub enum Motion {
    Fixed,
    Rigid(Vec2),
    Fluid,
    /// Persistent cell IDs; velocities held fixed throughout each attempted step.
    Prescribed(Vec<Vec2>),
}
/// Named algorithms: the original paper profile remains the default.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Profile {
    #[default]
    PaperGlobalV2,
    /// Paper endpoint sequence with literal Riemann-state Eq. (69) source.
    PaperStateEmfV1,
    /// Explicit gauge psi=u dot a with A=a+C, Cdot=Vref cross mean_B.
    BulkFrameV1,
    /// Bulk-frame gauge with signal-weighted A-face completion.
    BulkFrameSignalV1,
    /// Fully reevaluated semidiscrete Heun; fixed/rigid meshes only.
    BulkFrameHeunV1,
    /// Heun with continuous cubic auxiliary deposition; engineering comparator.
    BulkFrameHeunSplineV1,
    /// Experimental least-squares projection of the comoving induction rate.
    BulkFrameHeunProjectedV1,
    /// Projected rate with a double-neighbour quadratic A/phi derivative.
    BulkFrameHeunQuadraticV1,
    /// arm2arm/M0: bulk-frame gauge with continuous symmetric-fan A-face completion.
    BulkFrameHllV1,
    /// arm2arm/M0: optional quadratic A reconstruction; other choices retained.
    BulkFrameHllQuadraticV1,
    /// arm2arm/M0: quadratic A fit, affine-exact source, quadratic-consistent advection.
    BulkFrameHllConsistentV1,
    /// arm2arm/M0: consistent rate with the same quadratic derivative for phi and A.
    BulkFrameHllMatchedV1,
    /// arm2arm/M0: direct-neighbour derivative with quadratic moments removed.
    BulkFrameHllCompactV1,
    /// arm2arm/M0: compact raw derivative with continuous bounded quadratic-jet projection.
    BulkFrameHllProjectedV1,
}
impl Profile {
    pub fn name(self) -> &'static str {
        match self {
            Self::PaperGlobalV2 => "paper-global-v2",
            Self::PaperStateEmfV1 => "paper-state-emf-v1",
            Self::BulkFrameV1 => "bulk-frame-v1",
            Self::BulkFrameSignalV1 => "bulk-frame-signal-v1",
            Self::BulkFrameHeunV1 => "bulk-frame-heun-v1",
            Self::BulkFrameHeunSplineV1 => "bulk-frame-heun-spline-v1",
            Self::BulkFrameHeunProjectedV1 => "bulk-frame-heun-projected-v1",
            Self::BulkFrameHeunQuadraticV1 => "bulk-frame-heun-quadratic-v1",
            Self::BulkFrameHllV1 => "bulk-frame-hll-v1",
            Self::BulkFrameHllQuadraticV1 => "bulk-frame-hll-quadratic-v1",
            Self::BulkFrameHllConsistentV1 => "bulk-frame-hll-consistent-v1",
            Self::BulkFrameHllMatchedV1 => "bulk-frame-hll-matched-v1",
            Self::BulkFrameHllCompactV1 => "bulk-frame-hll-compact-v1",
            Self::BulkFrameHllProjectedV1 => "bulk-frame-hll-projected-v1",
        }
    }
    /// The six arm2arm/M0 profiles (2026-11-05): the original endpoint
    /// sequence with symmetric-fan completion and optional quadratic jets.
    pub fn is_m0(self) -> bool {
        matches!(self, Self::BulkFrameHllV1) || self.quadratic_jet()
    }
    fn quadratic_jet(self) -> bool {
        matches!(
            self,
            Self::BulkFrameHllQuadraticV1
                | Self::BulkFrameHllConsistentV1
                | Self::BulkFrameHllMatchedV1
                | Self::BulkFrameHllCompactV1
                | Self::BulkFrameHllProjectedV1
        )
    }
    fn consistent(self) -> bool {
        matches!(
            self,
            Self::BulkFrameHllConsistentV1
                | Self::BulkFrameHllMatchedV1
                | Self::BulkFrameHllCompactV1
                | Self::BulkFrameHllProjectedV1
        )
    }
    fn matched(self) -> bool {
        matches!(
            self,
            Self::BulkFrameHllMatchedV1
                | Self::BulkFrameHllCompactV1
                | Self::BulkFrameHllProjectedV1
        )
    }
    fn compact(self) -> bool {
        matches!(
            self,
            Self::BulkFrameHllCompactV1 | Self::BulkFrameHllProjectedV1
        )
    }
    fn projected(self) -> bool {
        self == Self::BulkFrameHllProjectedV1
    }
    fn completion(self) -> FaceCompletion {
        match self {
            Self::BulkFrameSignalV1
            | Self::BulkFrameHeunV1
            | Self::BulkFrameHeunSplineV1
            | Self::BulkFrameHeunProjectedV1
            | Self::BulkFrameHeunQuadraticV1 => FaceCompletion::SignalWeighted,
            _ if self.is_m0() => FaceCompletion::SymmetricHll,
            _ => FaceCompletion::Intermediate,
        }
    }
    fn potential_rate(self, stage: PotentialStage<'_>) -> Result<Vec<Vec3>, String> {
        if self == Self::PaperStateEmfV1 {
            stage.rate_from_states()
        } else {
            stage.rate()
        }
    }
    pub fn is_heun(self) -> bool {
        matches!(
            self,
            Self::BulkFrameHeunV1
                | Self::BulkFrameHeunSplineV1
                | Self::BulkFrameHeunProjectedV1
                | Self::BulkFrameHeunQuadraticV1
        )
    }
}
#[derive(Clone, Debug)]
pub struct Config {
    pub profile: Profile,
    /// Explicit diagnostic flux selection; default HLLD is unchanged.
    pub riemann_solver: RiemannSolver,
    pub gamma: f64,
    pub mean_magnetic: Vec3,
    pub motion: Motion,
    pub cfl: f64,
    pub max_dt: f64,
    pub limited: bool,
    /// Explicit limiter of the A-advection gradients only. `None` keeps the
    /// historical coupling to `limited`; see docs/M1_STANDING_WAVE_PLAN.md.
    pub potential_limiter: Option<PotentialLimiter>,
    /// Fixed initial field scale for dimensionless divergence diagnostics.
    pub magnetic_scale: f64,
    /// Optional characteristic isolation diagnostic in a fixed/rigid x frame.
    pub track_signal_travel: bool,
    /// Opt-in cached preconditioner; projection equations and tolerances unchanged.
    pub accelerated_projection: bool,
    /// Opt-in damping kappa >= 0 of the projected-rate correction: solves
    /// (C^T V C + kappa D) delta = rhs. Zero is the original exact projection.
    pub projection_screening: f64,
    /// Opt-in fraction s in (0, 1] of the old state's bound used as the first
    /// trial step; a rejected trial is still halved. One, the default, is the
    /// historical controller. An engineering measurement option: a smaller
    /// fraction changes the step sequence and therefore every result.
    pub trial_step_fraction: f64,
}
impl Default for Config {
    fn default() -> Self {
        Self {
            profile: Profile::PaperGlobalV2,
            riemann_solver: RiemannSolver::Hlld,
            gamma: 5. / 3.,
            mean_magnetic: [0.; 3],
            motion: Motion::Fixed,
            cfl: 0.3,
            max_dt: f64::INFINITY,
            limited: true,
            potential_limiter: None,
            magnetic_scale: 1.,
            track_signal_travel: false,
            accelerated_projection: false,
            projection_screening: 0.,
            trial_step_fraction: 1.,
        }
    }
}
impl Config {
    /// Limiter actually applied to the A-advection gradients.
    pub fn effective_potential_limiter(&self) -> PotentialLimiter {
        self.potential_limiter.unwrap_or(if self.limited {
            PotentialLimiter::NeighbourExtrema
        } else {
            PotentialLimiter::Unlimited
        })
    }
}
#[derive(Clone, Copy, Debug)]
pub struct Initial {
    pub density: f64,
    pub pressure: f64,
    pub velocity: Vec3,
    pub potential: Vec3,
    pub phi: f64,
}
/// Instantaneous fixed/rigid-cell energy closure. The finite-volume induction
/// rate is an independent diagnostic, not an additional evolved magnetic field.
#[derive(Clone, Copy, Debug)]
pub struct EnergyRate {
    pub thermal: f64,
    pub kinetic: f64,
    pub magnetic: f64,
    pub total_rate: f64,
    pub kinetic_rate: f64,
    pub magnetic_rate: f64,
    pub magnetic_rate_fv: f64,
    pub pressure_rate: f64,
}
#[derive(Clone, Debug)]
pub struct State {
    pub mesh: Mesh,
    /// Reduced a; total periodic potential is a + gauge_offset. V2 offset is zero.
    pub potential: Vec<Vec3>,
    pub gauge_offset: Vec3,
    pub phi: Vec<f64>,
    /// Cell-integrated (mass, momentum3, total energy); never a density here.
    pub conserved: Vec<Conservative>,
    pub auxiliary_origin: Vec2,
}
#[derive(Clone, Debug, Default)]
pub struct Counters {
    pub steps: usize,
    pub rejected_geometry: usize,
    pub rejected_state: usize,
    pub rejected_cfl: usize,
    /// Successful HLL face results used by accepted stages.
    pub hll_fallbacks: usize,
    /// All successful HLL results, including discarded/partially failed sweeps.
    pub hll_fallbacks_attempted: usize,
    pub auxiliary_coarsenings: usize,
    pub auxiliary_roots: Vec<usize>,
    /// Reevaluated Heun endpoint stages only; historical profiles leave these empty.
    pub endpoint_auxiliary_roots: Vec<usize>,
    pub endpoint_auxiliary_coarsenings: usize,
    pub min_dt: Option<f64>,
    pub max_dt: f64,
    /// Max accepted per-step |V1-V0-dt/2*(Vdot0+Vdot1)|/V0.
    pub geometric_conservation_max: f64,
    /// Sum dt * max x-characteristic speed over accepted stages and closure.
    pub signal_travel_x: f64,
    /// arm2arm/M0 profiles only: max x-characteristic speed in accepted
    /// old/predicted/closed cell states.
    pub max_signal_x: f64,
    /// arm2arm/M0 profiles only: max face-rest fan bound in accepted fluid sweeps.
    pub max_face_signal: f64,
    /// arm2arm/M0 profiles only: sum of accepted dt times max(cell x speed,
    /// face-rest fan speed); a seam bound for the fixed-grid Brio strip.
    pub integrated_signal_travel: f64,
}
#[derive(Clone, Debug)]
pub struct Simulation {
    state: State,
    // Only shared immutable state is exposed; rebuild on every deformation.
    geometry: Arc<Geometry>,
    config: Config,
    time: f64,
    reference_velocity: Vec3,
    counters: Counters,
    pub(crate) initial_totals: Conservative,
    pub(crate) budget_scales: Conservative,
    pub(crate) initial_mean: Vec3,
    // Curl closure of `state`, already computed when its step was accepted.
    closure: Option<Closure>,
    /// Opt-in dual-energy closure (`docs/DUAL_ENERGY.md`); `None` by default.
    pub(crate) dual: Option<DualState2>,
}

/// Accepted entropy of the opt-in dual-energy closure.
#[derive(Clone, Debug)]
pub(crate) struct DualState2 {
    params: crate::dual_energy::DualEnergy,
    /// Cell-integrated ∫ρA dV.
    entropy: Vec<f64>,
    /// Total energy added by entropy-branch resets in accepted steps.
    injected: f64,
    /// The predictor and final closures of the last accepted step.
    last: Option<[DualStage2; 2]>,
}

/// What the dual-energy switch did at one closure of an accepted step.
#[derive(Clone, Debug, Default)]
pub struct DualStage2 {
    /// Pressure from the entropy (true) or from the total energy.
    pub entropy_branch: Vec<bool>,
    /// Post-shock side of a detected shock face in the rates of this stage.
    pub shocked: Vec<bool>,
    /// Pre-shock side of a detected shock face (reported only).
    pub pre_shock: Vec<bool>,
    pub cold: Vec<bool>,
    pub invalid_entropy: usize,
    pub shock_faces: usize,
    /// Total energy added by the resets of this closure.
    pub injected: f64,
}

/// Entropy rate and shock flags of one stage evaluation.
#[derive(Clone, Debug)]
struct DualRate2 {
    /// d/dt ∫ρA dV from the mass fluxes and upwind face values of A.
    rate: Vec<f64>,
    shocked: Vec<bool>,
    pre_shock: Vec<bool>,
    shock_faces: usize,
}
/// Stencils are immutable and shared: a rigid translation leaves them unchanged,
/// so a translated geometry reuses them instead of copying every sample.
#[derive(Clone, Debug)]
struct Geometry {
    mesh: ValidMesh,
    neighbours: Arc<Derivatives>,
    faces: Arc<Derivatives>,
    quadratic: Option<Arc<Derivatives>>,
    projection_preconditioner: Option<Arc<crate::projected_rate::Preconditioner>>,
    // Flat curl and Jacobi diagonal of the projected-rate profiles.
    projection_operator: Option<Arc<crate::projected_rate::Operator>>,
    // arm2arm/M0 quadratic jets and compact moments; rebuilt with the mesh.
    quadratic_jet: Option<Arc<Quadratic>>,
    compact: Option<Arc<Compact>>,
}
impl Geometry {
    fn new(mesh: Mesh) -> Result<Self, String> {
        let mesh = ValidMesh::new(mesh)?;
        let neighbours = Arc::new(mesh.derivatives(false)?);
        let faces = Arc::new(mesh.derivatives(true)?);
        Ok(Self {
            mesh,
            neighbours,
            faces,
            quadratic: None,
            projection_preconditioner: None,
            projection_operator: None,
            quadratic_jet: None,
            compact: None,
        })
    }
    /// Adds the arm2arm/M0 jet stencils that a profile, or the old geometry, uses.
    fn with_jets(mut self, quadratic: bool, compact: bool) -> Result<Self, String> {
        if quadratic {
            self.quadratic_jet = Some(Arc::new(Quadratic::build(&self.mesh)?));
        }
        if compact {
            self.compact = Some(Arc::new(Compact::build(&self.mesh, &self.neighbours)?));
        }
        Ok(self)
    }
    /// The arm2arm/M0 profiles' fit; `None` selects the unchanged fit of
    /// every other profile.
    fn jet_fit(
        &self,
        profile: Profile,
        (potential, phi): (&[Vec3], &[f64]),
        mean: Vec3,
        limited: bool,
    ) -> Option<Result<MagneticFit, String>> {
        profile.is_m0().then(|| {
            MagneticFit::with_projection(
                &self.mesh,
                (
                    &self.neighbours,
                    self.quadratic_jet.as_deref(),
                    self.compact.as_deref(),
                    profile.consistent(),
                    profile.matched(),
                ),
                potential,
                phi,
                mean,
                limited,
                profile.projected(),
            )
        })
    }
    fn magnetic_stencil(&self) -> &Derivatives {
        self.quadratic.as_deref().unwrap_or(&self.neighbours)
    }
    fn shared_magnetic_stencil(&self) -> &Arc<Derivatives> {
        self.quadratic.as_ref().unwrap_or(&self.neighbours)
    }
}
/// Fit and primitives that close one state. The same inputs give the same
/// values, so the closure of an accepted step serves the next evaluation.
#[derive(Clone, Debug)]
struct Closure {
    fit: MagneticFit,
    primitive: Vec<Primitive>,
}
struct FluidRate {
    q: Vec<Conservative>,
    fluxes: Vec<FaceFlux>,
    waves: Vec<f64>,
    fallbacks: usize,
    volume_rate: Vec<f64>,
    max_signal_x: f64,
    dual: Option<DualRate2>,
}
struct Prepared {
    geometry: Arc<Geometry>,
    primitive: Vec<Primitive>,
    gradients: Vec<PrimitiveGradient>,
    generator_velocity: Vec<Vec2>,
    auxiliary: SmoothVelocity,
    fluid: FluidRate,
    potential_rate: Vec<Vec3>,
    cleaning: Vec<CleaningStage>,
    sound: Vec<f64>,
    bound: f64,
}
#[derive(Debug)]
enum TrialError {
    Geometry(String),
    State(String),
    Cfl,
}
impl From<String> for TrialError {
    fn from(s: String) -> Self {
        Self::State(s)
    }
}
/// A stage evaluation either fails or, for a trial, is cut short by its CFL bound.
#[derive(Debug)]
enum StageError {
    State(String),
    Cfl,
}
impl From<String> for StageError {
    fn from(s: String) -> Self {
        Self::State(s)
    }
}
struct Accepted {
    state: State,
    /// Entropy, injection and the two closure reports of a dual-energy step.
    dual: Option<(Vec<f64>, [DualStage2; 2])>,
    closure: Closure,
    geometry: Arc<Geometry>,
    fallbacks: usize,
    geometric_error: f64,
    endpoint_auxiliary: Option<(usize, usize)>,
    max_signal_x: f64,
    /// arm2arm/M0 profiles: (max cell x speed, max face fan speed); else zero.
    jet_signal: (f64, f64),
}

/// Profile label only: how far below a rejected trial step its bound was.
fn rejection_margin(bound_over_step: f64) -> &'static str {
    if bound_over_step >= 0.999 {
        "trial/rejected/bound-above-0.999-step"
    } else if bound_over_step >= 0.99 {
        "trial/rejected/bound-above-0.99-step"
    } else if bound_over_step >= 0.95 {
        "trial/rejected/bound-above-0.95-step"
    } else if bound_over_step >= 0.9 {
        "trial/rejected/bound-above-0.9-step"
    } else if bound_over_step >= 0.5 {
        "trial/rejected/bound-above-0.5-step"
    } else {
        "trial/rejected/bound-below-0.5-step"
    }
}
/// First trial step of the controller. A fraction of one multiplies exactly,
/// so the default is the historical `bound.min(cap).min(remaining)`.
fn eos_for_dual(gamma: f64) -> Result<IdealGas, TrialError> {
    IdealGas::new(gamma).map_err(TrialError::State)
}
fn first_trial(bound: f64, fraction: f64, cap: f64, remaining: f64) -> f64 {
    (fraction * bound).min(cap).min(remaining)
}
fn radius(volume: f64) -> f64 {
    (volume / PI).sqrt()
}
fn sound(eos: IdealGas, q: Primitive) -> f64 {
    (eos.gamma() * q.pressure / q.density).sqrt()
}
fn recover(eos: IdealGas, state: &State, fit: &MagneticFit) -> Result<Vec<Primitive>, String> {
    let _timer = timing::scope("recover");
    moving_mesh::parallel::try_map(state.conserved.len(), |i| {
        eos.recover(
            state.conserved[i].map(|x| x / state.mesh.cells[i].volume),
            fit.magnetic[i],
        )
        .map_err(|error| {
            format!(
                "cell {i} at {:?}: conservative/curl closure: {error}",
                state.mesh.cells[i].centroid
            )
        })
    })
}
fn signal_x(eos: IdealGas, q: Primitive, frame: f64) -> Result<f64, String> {
    let speed = (q.velocity[0] - frame).abs() + eos.fast_speed(q, [1., 0., 0.]);
    if !speed.is_finite() || speed < 0. {
        return Err("nonfinite x-characteristic diagnostic".into());
    }
    Ok(speed)
}
#[allow(clippy::too_many_arguments)]
fn fluid_rate(
    physics: (
        IdealGas,
        FaceCompletion,
        bool,
        RiemannSolver,
        Option<&StageLayout<'_>>,
    ),
    geometry: &Geometry,
    primitive_data: (&[Primitive], &[PrimitiveGradient]),
    generator_velocity: &[Vec2],
    cell_paths: &[Vec2],
    dt: f64,
    attempted_fallbacks: &mut usize,
    dual_energy: Option<crate::dual_energy::DualEnergy>,
) -> Result<FluidRate, String> {
    let _timer = timing::scope("fluid/rate");
    let (eos, completion, track_signal, solver, distribution) = physics;
    let (old, grad) = primitive_data;
    let mesh = &geometry.mesh;
    let mut q = vec![[0.; 5]; mesh.cells.len()];
    let mut waves = vec![0.; mesh.cells.len()];
    let mut volume_rate = vec![0.; mesh.cells.len()];
    let mut fluxes = Vec::with_capacity(mesh.faces.len());
    let mut fallbacks = 0;
    // One pass over the cells instead of the two-cell stencil at every face.
    let pressure_ratios =
        (solver == RiemannSolver::HlldPressure).then(|| pressure_blend::cell_ratios(mesh, old));
    let compute = |f: usize| {
        let face = &mesh.faces[f];
        let reconstruct = |i| {
            let d = mesh.displacement(face, i);
            predict(
                eos,
                old[i],
                grad[i],
                [cell_paths[i][0] + d[0], cell_paths[i][1] + d[1]],
                dt,
            )
        };
        let wf = face_velocity(mesh, face, generator_velocity)?;
        let volume_flux = face.area * (wf[0] * face.normal[0] + wf[1] * face.normal[1]);
        let left = reconstruct(face.left)?;
        let right = reconstruct(face.right)?;
        let max_signal_x = if track_signal {
            signal_x(eos, left, generator_velocity[0][0])?.max(signal_x(
                eos,
                right,
                generator_velocity[0][0],
            )?)
        } else {
            0.
        };
        let normal = [face.normal[0], face.normal[1], 0.];
        let flux = if solver == RiemannSolver::HlldShock {
            riemann_with_shock_sensor(
                eos,
                left,
                right,
                normal,
                wf,
                completion,
                shock_sensor::face_sensor(mesh, face, old)?,
            )?
        } else if let Some(ratios) = &pressure_ratios {
            riemann_with_pressure_blend(
                eos,
                left,
                right,
                normal,
                wf,
                completion,
                pressure_blend::weight(ratios, face)?,
            )?
        } else {
            riemann_with_solver(eos, left, right, normal, wf, completion, solver)?
        };
        Ok::<_, String>((volume_flux, flux, max_signal_x))
    };
    let computed = if let Some(layout) = distribution {
        layout.fluxes(compute)?
    } else {
        moving_mesh::parallel::map(mesh.faces.len(), compute)
    };
    // Resolve errors and accumulate in the original face order. In particular,
    // fallback counts on a failed sweep retain the serial prefix semantics.
    let _accumulate = timing::scope("fluid/rate/accumulate");
    let mut max_signal_x = 0.0_f64;
    for (face, result) in mesh.faces.iter().zip(computed) {
        let (volume_flux, flux, speed_x) = result?;
        max_signal_x = max_signal_x.max(speed_x);
        volume_rate[face.left] += volume_flux;
        volume_rate[face.right] -= volume_flux;
        for k in 0..5 {
            let exchange = face.area * flux.fluid[k];
            q[face.left][k] -= exchange;
            q[face.right][k] += exchange;
        }
        for i in [face.left, face.right] {
            waves[i] += face.area * flux.max_speed;
        }
        let fallback = usize::from(flux.method == FluxMethod::HllFallback);
        fallbacks += fallback;
        *attempted_fallbacks += fallback;
        fluxes.push(flux);
    }
    if !q
        .iter()
        .flatten()
        .chain(&waves)
        .chain(&volume_rate)
        .all(|x| x.is_finite())
    {
        return Err("fluid rate overflow".into());
    }
    // Dual energy: a separate pass over the same face traces. The entropy flux
    // is the mass flux times A = P/ρ^γ of the upwind trace; the detector uses
    // the two cell states. The pass leaves every other rate unchanged.
    let dual = dual_energy
        .map(|params| -> Result<DualRate2, String> {
            if distribution.is_some() {
                return Err("dual energy is serial only".into());
            }
            let gamma = eos.gamma();
            let entropy_flux = |f: usize| -> Result<_, String> {
                let face = &mesh.faces[f];
                let trace = |i| -> Result<f64, String> {
                    let d = mesh.displacement(face, i);
                    let q = predict(
                        eos,
                        old[i],
                        grad[i],
                        [cell_paths[i][0] + d[0], cell_paths[i][1] + d[1]],
                        dt,
                    )?;
                    Ok(q.pressure / q.density.powf(gamma))
                };
                let mass = fluxes[f].fluid[0];
                let upwind = if mass >= 0. {
                    trace(face.left)?
                } else {
                    trace(face.right)?
                };
                let cell = |q: Primitive| crate::dual_energy::ShockState {
                    density: q.density,
                    velocity: q.velocity,
                    pressure: q.pressure,
                };
                let side = crate::dual_energy::shock_side(
                    gamma,
                    params.shock_mach,
                    cell(old[face.left]),
                    cell(old[face.right]),
                    [face.normal[0], face.normal[1], 0.],
                );
                Ok((face.area * mass * upwind, side))
            };
            let n = mesh.cells.len();
            let mut rate = DualRate2 {
                rate: vec![0.; n],
                shocked: vec![false; n],
                pre_shock: vec![false; n],
                shock_faces: 0,
            };
            let computed = moving_mesh::parallel::map(mesh.faces.len(), entropy_flux);
            for (face, result) in mesh.faces.iter().zip(computed) {
                let (flux, side) = result?;
                rate.rate[face.left] -= flux;
                rate.rate[face.right] += flux;
                if let Some(right_high) = side {
                    let (high, low) = if right_high {
                        (face.right, face.left)
                    } else {
                        (face.left, face.right)
                    };
                    rate.shocked[high] = true;
                    rate.pre_shock[low] = true;
                    rate.shock_faces += 1;
                }
            }
            if !rate.rate.iter().all(|x| x.is_finite()) {
                return Err("entropy rate overflow".into());
            }
            Ok(rate)
        })
        .transpose()?;
    Ok(FluidRate {
        q,
        fluxes,
        waves,
        fallbacks,
        volume_rate,
        max_signal_x,
        dual,
    })
}

struct Bound<'a> {
    geometry: &'a Geometry,
    auxiliary: &'a SmoothVelocity,
    generator_velocity: &'a [Vec2],
    advection_velocity: &'a [Vec2],
    waves: &'a [f64],
    sound: &'a [f64],
    tau: f64,
}
impl Bound<'_> {
    fn value(&self, cfl: f64) -> Result<f64, String> {
        let _timer = timing::scope("bound");
        let mesh = &self.geometry.mesh;
        let bounds = moving_mesh::parallel::try_map(mesh.cells.len(), |i| {
            let cell = &mesh.cells[i];
            let mut bound = f64::INFINITY;
            let r = radius(cell.volume);
            let cleaning = Cleaning::default().bounds(self.sound[i], r)?;
            bound = bound.min(cleaning.hyperbolic).min(cleaning.diffusive);
            if self.waves[i] > 0. {
                bound = bound.min(cell.volume / self.waves[i]);
            }
            let aux = self.auxiliary.sample(cell.centroid, self.tau)?;
            let b = [
                self.advection_velocity[i][0] - aux.velocity[0],
                self.advection_velocity[i][1] - aux.velocity[1],
            ];
            let advection: f64 = self.geometry.faces.samples[i]
                .iter()
                .map(|s| dot(b, s.weight).abs())
                .sum();
            if advection > 0. {
                bound = bound.min(1. / advection);
            }
            let distortion = (0..3)
                .map(|k| (0..3).map(|a| aux.jacobian[a][k].abs()).sum::<f64>())
                .fold(0., f64::max);
            if distortion > 0. {
                bound = bound.min(1. / distortion);
            }
            for &(f, _) in &cell.faces {
                let j = mesh.neighbour(&mesh.faces[f], i).0;
                let relative = (self.generator_velocity[i][0] - self.generator_velocity[j][0])
                    .hypot(self.generator_velocity[i][1] - self.generator_velocity[j][1]);
                if relative > 0. {
                    bound = bound.min(r / relative);
                }
            }
            Ok(bound)
        })?;
        let result = cfl * bounds.into_iter().fold(f64::INFINITY, f64::min);
        if !result.is_finite() || result <= 0. {
            return Err("invalid global timestep bound".into());
        }
        Ok(result)
    }
}

type Endpoint = (Arc<Geometry>, Vec<Vec2>, Vec<Vec2>);

/// Preserve winding through generator motion plus changes of centroid offsets.
fn endpoint(
    old: &Arc<Geometry>,
    w: &[Vec2],
    dt: f64,
    rigid: bool,
    ranks: Option<&dyn Exchange>,
) -> Result<Endpoint, String> {
    let _timer = timing::scope("endpoint");
    let mesh = &old.mesh;
    if rigid {
        // Translation leaves all metric data and LS weights invariant. Translate
        // local images with the left generator and update right-image identities.
        let shift = [dt * w[0][0], dt * w[0][1]];
        if shift == [0.; 2] {
            return Ok((Arc::clone(old), vec![shift; w.len()], w.to_vec()));
        }
        let wrapped: Vec<Vec2> = mesh
            .generators
            .iter()
            .map(|g| std::array::from_fn(|k| (g[k] + shift[k]).rem_euclid(mesh.lengths[k])))
            .collect();
        let local_shift: Vec<Vec2> = wrapped
            .iter()
            .zip(&mesh.generators)
            .map(|(new, old)| [new[0] - old[0], new[1] - old[1]])
            .collect();
        let mut translated = Mesh::clone(mesh);
        translated.generators = wrapped;
        for (cell, s) in translated.cells.iter_mut().zip(&local_shift) {
            for (coordinate, shift) in cell.centroid.iter_mut().zip(s) {
                *coordinate += shift;
            }
        }
        for face in &mut translated.faces {
            let s = local_shift[face.left];
            for (k, shift) in s.iter().enumerate() {
                face.centroid[k] += shift;
                let image = f64::from(face.image[k])
                    + (s[k] - local_shift[face.right][k]) / mesh.lengths[k];
                if !image.is_finite() || image.round().abs() > 1. {
                    return Err("invalid translated periodic image".into());
                }
                face.image[k] = image.round() as i32;
            }
        }
        let next = Geometry {
            mesh: ValidMesh::new(translated)?,
            neighbours: Arc::clone(&old.neighbours),
            faces: Arc::clone(&old.faces),
            quadratic: old.quadratic.clone(),
            projection_preconditioner: old.projection_preconditioner.clone(),
            projection_operator: old.projection_operator.clone(),
            quadratic_jet: old.quadratic_jet.clone(),
            compact: old.compact.clone(),
        };
        return Ok((Arc::new(next), vec![shift; w.len()], w.to_vec()));
    }
    let points = mesh
        .generators
        .iter()
        .zip(w)
        .map(|(g, w)| [g[0] + dt * w[0], g[1] + dt * w[1]])
        .collect();
    let next = Geometry::new(if let Some(r) = ranks {
        Mesh::build_on(points, mesh.lengths, r)?
    } else {
        Mesh::build(points, mesh.lengths)?
    })?
    .with_jets(old.quadratic_jet.is_some(), old.compact.is_some())?;
    let mut paths = Vec::with_capacity(w.len());
    let mut what = Vec::with_capacity(w.len());
    for (i, wi) in w.iter().enumerate() {
        let delta: Vec2 = std::array::from_fn(|k| {
            (next.mesh.cells[i].centroid[k] - next.mesh.generators[i][k])
                - (mesh.cells[i].centroid[k] - mesh.generators[i][k])
        });
        paths.push(std::array::from_fn(|k| dt * wi[k] + delta[k]));
        what.push(std::array::from_fn(|k| wi[k] + 2. * delta[k] / dt));
    }
    Ok((Arc::new(next), paths, what))
}

impl Config {
    fn validate(&self) -> Result<(), String> {
        let config = self;
        if !config.cfl.is_finite()
            || config.cfl <= 0.
            || config.cfl > 0.3
            || config.max_dt.is_nan()
            || config.max_dt <= 0.
            || !config.magnetic_scale.is_finite()
            || config.magnetic_scale <= 0.
            || !config.mean_magnetic.iter().all(|x| x.is_finite())
        {
            return Err("invalid general reference configuration".into());
        }
        if config.riemann_solver != RiemannSolver::Hlld
            && config.profile != Profile::BulkFrameHeunQuadraticV1
        {
            return Err("explicit flux comparator requires bulk-frame-heun-quadratic-v1".into());
        }
        if config.profile.is_heun() && !matches!(config.motion, Motion::Fixed | Motion::Rigid(_)) {
            return Err(format!(
                "{} supports only fixed or rigid mesh motion",
                config.profile.name()
            ));
        }
        if config.accelerated_projection
            && !matches!(
                config.profile,
                Profile::BulkFrameHeunProjectedV1 | Profile::BulkFrameHeunQuadraticV1
            )
        {
            return Err("accelerated projection requires a projected-rate profile".into());
        }
        if !config.projection_screening.is_finite() || config.projection_screening < 0. {
            return Err("projection screening must be finite and nonnegative".into());
        }
        if !(config.trial_step_fraction > 0. && config.trial_step_fraction <= 1.) {
            return Err("trial step fraction must be in (0, 1]".into());
        }
        if config.projection_screening > 0.
            && !matches!(
                config.profile,
                Profile::BulkFrameHeunProjectedV1 | Profile::BulkFrameHeunQuadraticV1
            )
        {
            return Err("projection screening requires a projected-rate profile".into());
        }
        if config.profile.is_m0() && config.potential_limiter.is_some() {
            return Err(format!(
                "{} has no explicit potential-limiter option",
                config.profile.name()
            ));
        }
        if config.track_signal_travel && !matches!(config.motion, Motion::Fixed | Motion::Rigid(_))
        {
            return Err("signal-travel diagnostic requires fixed or rigid motion".into());
        }
        Ok(())
    }
}

impl Simulation {
    pub fn new(
        mesh: Mesh,
        config: Config,
        initial: impl Fn(Vec2) -> Initial,
    ) -> Result<Self, String> {
        mesh.validate()?;
        let eos = IdealGas::new(config.gamma)?;
        config.validate()?;
        let data: Vec<_> = mesh.cells.iter().map(|c| initial(c.centroid)).collect();
        let potential: Vec<_> = data.iter().map(|q| q.potential).collect();
        let phi: Vec<_> = data.iter().map(|q| q.phi).collect();
        let mut geometry = Geometry::new(mesh.clone())?;
        if config.profile == Profile::BulkFrameHeunQuadraticV1 {
            geometry.quadratic = Some(Arc::new(geometry.mesh.quadratic_derivatives()?));
        }
        if config.accelerated_projection {
            geometry.projection_preconditioner =
                Some(Arc::new(crate::projected_rate::Preconditioner::build(
                    &mesh,
                    geometry.magnetic_stencil(),
                    config.projection_screening,
                )?));
        }
        if matches!(
            config.profile,
            Profile::BulkFrameHeunProjectedV1 | Profile::BulkFrameHeunQuadraticV1
        ) {
            geometry.projection_operator = crate::projected_rate::Operator::build(
                &geometry.mesh,
                geometry.shared_magnetic_stencil(),
            )
            .map(Arc::new);
        }
        let geometry =
            Arc::new(geometry.with_jets(config.profile.quadratic_jet(), config.profile.compact())?);
        let fit = match geometry.jet_fit(
            config.profile,
            (&potential, &phi),
            config.mean_magnetic,
            config.limited,
        ) {
            Some(fit) => fit?,
            None => MagneticFit::with_limiter(
                &mesh,
                geometry.magnetic_stencil(),
                &potential,
                &phi,
                config.mean_magnetic,
                config.effective_potential_limiter(),
            )?,
        };
        let primitive: Vec<_> = data
            .iter()
            .zip(&fit.magnetic)
            .map(|(q, &b)| Primitive {
                density: q.density,
                pressure: q.pressure,
                velocity: q.velocity,
                magnetic: b,
            })
            .collect();
        let conserved: Vec<Conservative> = primitive
            .iter()
            .zip(&mesh.cells)
            .map(|(&q, c)| eos.conservative(q).map(|v| v.map(|x| x * c.volume)))
            .collect::<Result<_, _>>()?;
        let volume: f64 = mesh.cells.iter().map(|c| c.volume).sum();
        let initial_totals: Conservative =
            std::array::from_fn(|k| conserved.iter().map(|q| q[k]).sum());
        let reference_velocity: Vec3 = match config.profile {
            Profile::PaperGlobalV2 | Profile::PaperStateEmfV1 => [0.; 3],
            Profile::BulkFrameV1
            | Profile::BulkFrameSignalV1
            | Profile::BulkFrameHeunV1
            | Profile::BulkFrameHeunSplineV1
            | Profile::BulkFrameHeunProjectedV1
            | Profile::BulkFrameHeunQuadraticV1
            | Profile::BulkFrameHllV1
            | Profile::BulkFrameHllQuadraticV1
            | Profile::BulkFrameHllConsistentV1
            | Profile::BulkFrameHllMatchedV1
            | Profile::BulkFrameHllCompactV1
            | Profile::BulkFrameHllProjectedV1 => {
                std::array::from_fn(|k| initial_totals[k + 1] / initial_totals[0])
            }
        };
        if !reference_velocity.iter().all(|v| v.is_finite()) {
            return Err("nonfinite gauge reference velocity".into());
        }
        let rho = primitive.iter().map(|q| q.density).fold(0., f64::max);
        let speed = primitive
            .iter()
            .map(|q| {
                q.velocity[0]
                    .hypot(q.velocity[1])
                    .hypot(q.velocity[2])
                    .max(sound(eos, *q))
            })
            .fold(0., f64::max);
        let energy = conserved
            .iter()
            .zip(&mesh.cells)
            .map(|(q, c)| q[4] / c.volume)
            .fold(0., f64::max);
        let scales = [rho, rho * speed, rho * speed, rho * speed, energy];
        let budget_scales = std::array::from_fn(|k| {
            conserved
                .iter()
                .map(|q| q[k].abs())
                .sum::<f64>()
                .max(volume * scales[k])
                .max(1e-30)
        });
        let initial_mean = std::array::from_fn(|k| {
            fit.magnetic
                .iter()
                .zip(&mesh.cells)
                .map(|(b, c)| b[k] * c.volume)
                .sum::<f64>()
                / volume
        });
        let result = Self {
            geometry,
            state: State {
                mesh,
                potential,
                phi,
                conserved,
                auxiliary_origin: [0.; 2],
                gauge_offset: [0.; 3],
            },
            config,
            time: 0.,
            reference_velocity,
            counters: Counters::default(),
            initial_totals,
            budget_scales,
            initial_mean,
            closure: None,
            dual: None,
        };
        result.generator_velocities(&primitive)?;
        Ok(result)
    }

    /// Enable the opt-in dual-energy closure on a Heun profile
    /// (`docs/DUAL_ENERGY.md`). The entropy ∫ρA dV starts from the pressure of
    /// every cell. Serial runs only; it has no checkpoint format.
    pub fn with_dual_energy(
        mut self,
        params: crate::dual_energy::DualEnergy,
    ) -> Result<Self, String> {
        params.validate()?;
        if !self.config.profile.is_heun() {
            return Err("dual energy requires a Heun profile".into());
        }
        if !matches!(self.config.motion, Motion::Fixed | Motion::Rigid(_)) {
            return Err("dual energy requires fixed or rigid generator motion".into());
        }
        if self.dual.is_some() {
            return Err("dual energy is already enabled".into());
        }
        let gamma = self.config.gamma;
        let entropy: Vec<f64> = self
            .primitives()?
            .iter()
            .zip(&self.state.mesh.cells)
            .map(|(q, c)| {
                c.volume * crate::dual_energy::entropy_density(gamma, q.density, q.pressure)
            })
            .collect();
        if !entropy.iter().all(|s| s.is_finite() && *s > 0.) {
            return Err("initial entropy must be finite and positive".into());
        }
        self.dual = Some(DualState2 {
            params,
            entropy,
            injected: 0.,
            last: None,
        });
        Ok(self)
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

    /// The predictor and final closures of the last accepted dual-energy step.
    pub fn dual_last_step(&self) -> Option<&[DualStage2; 2]> {
        self.dual.as_ref().and_then(|d| d.last.as_ref())
    }

    /// Apply the switch to every cell of a closed stage. `rates` are the
    /// stage evaluations whose fluxes produced `state`; their shock flags are
    /// combined. Entropy-branch cells get E = e_S + K + M.
    fn dual_closure(
        &self,
        params: crate::dual_energy::DualEnergy,
        state: &mut State,
        entropy: &mut [f64],
        magnetic: &[Vec3],
        frame: &[Vec2],
        rates: &[&DualRate2],
    ) -> Result<DualStage2, String> {
        use crate::dual_energy::{Branch, select};
        let n = state.conserved.len();
        let mut report = DualStage2 {
            shock_faces: rates.iter().map(|r| r.shock_faces).sum(),
            ..DualStage2::default()
        };
        for i in 0..n {
            let volume = state.mesh.cells[i].volume;
            let shocked = rates.iter().any(|r| r.shocked[i]);
            let choice = select(
                params,
                self.config.gamma,
                state.conserved[i].map(|x| x / volume),
                magnetic[i],
                entropy[i] / volume,
                [frame[i][0], frame[i][1], 0.],
                shocked,
            );
            if choice.branch == Branch::Entropy {
                let before = state.conserved[i][4];
                state.conserved[i][4] = choice.energy * volume;
                report.injected += state.conserved[i][4] - before;
            }
            entropy[i] = choice.entropy * volume;
            report.entropy_branch.push(choice.branch == Branch::Entropy);
            report.shocked.push(shocked);
            report.pre_shock.push(rates.iter().any(|r| r.pre_shock[i]));
            report.cold.push(choice.cold);
            report.invalid_entropy += usize::from(choice.invalid_entropy);
        }
        if !report.injected.is_finite() || !entropy.iter().all(|s| s.is_finite()) {
            return Err("nonfinite dual-energy closure".into());
        }
        Ok(report)
    }

    /// The magnetic fit of a stage state, as the stage evaluation computes it.
    fn stage_fit(&self, state: &State, geometry: &Geometry) -> Result<MagneticFit, String> {
        match geometry.jet_fit(
            self.config.profile,
            (&state.potential, &state.phi),
            self.config.mean_magnetic,
            self.config.limited,
        ) {
            Some(fit) => fit,
            None => MagneticFit::with_valid_mesh(
                &geometry.mesh,
                geometry.magnetic_stencil(),
                &state.potential,
                &state.phi,
                self.config.mean_magnetic,
                self.config.effective_potential_limiter(),
            ),
        }
    }
    pub fn state(&self) -> &State {
        &self.state
    }
    pub fn config(&self) -> &Config {
        &self.config
    }
    /// Actual diagonal shift of the cached factor, absent for uncached solves.
    pub fn projection_preconditioner_shift(&self) -> Option<f64> {
        self.geometry
            .projection_preconditioner
            .as_ref()
            .map(|factor| factor.shift)
    }
    /// Fixed initial mass-weighted velocity, used only by the gauge comparator.
    pub fn reference_velocity(&self) -> Vec3 {
        self.reference_velocity
    }
    pub fn total_potential(&self) -> Vec<Vec3> {
        self.state
            .potential
            .iter()
            .map(|a| std::array::from_fn(|k| a[k] + self.state.gauge_offset[k]))
            .collect()
    }
    pub fn time(&self) -> f64 {
        self.time
    }
    pub fn counters(&self) -> &Counters {
        &self.counters
    }
    /// Worst arm2arm/M0 quadratic-jet fit condition, for its profiles only.
    pub fn quadratic_condition(&self) -> Option<f64> {
        self.geometry
            .quadratic_jet
            .as_ref()
            .map(|q| q.worst_condition)
    }
    pub fn magnetic_fit(&self) -> Result<MagneticFit, String> {
        if let Some(fit) = self.geometry.jet_fit(
            self.config.profile,
            (&self.state.potential, &self.state.phi),
            self.config.mean_magnetic,
            self.config.limited,
        ) {
            return fit;
        }
        MagneticFit::with_valid_mesh(
            &self.geometry.mesh,
            self.geometry.magnetic_stencil(),
            &self.state.potential,
            &self.state.phi,
            self.config.mean_magnetic,
            self.config.effective_potential_limiter(),
        )
    }
    pub fn primitives(&self) -> Result<Vec<Primitive>, String> {
        recover(
            IdealGas::new(self.config.gamma)?,
            &self.state,
            &self.magnetic_fit()?,
        )
    }
    pub fn energy_rates(&self) -> Result<Vec<EnergyRate>, String> {
        if !matches!(self.config.motion, Motion::Fixed | Motion::Rigid(_)) {
            return Err("energy-rate diagnostic requires fixed or rigid geometry".into());
        }
        let old = self.prepare(&mut 0)?;
        let zeros = vec![0.; self.state.phi.len()];
        let curl_rate = match self.geometry.jet_fit(
            self.config.profile,
            (&old.potential_rate, &zeros),
            [0.; 3],
            false,
        ) {
            Some(fit) => fit?,
            None => MagneticFit::with_stencil(
                &self.geometry.mesh,
                self.geometry.magnetic_stencil(),
                &old.potential_rate,
                &zeros,
                [0.; 3],
                false,
            )?,
        }
        .magnetic;
        let mut induction_rate = vec![[0.; 3]; old.primitive.len()];
        for (face, flux) in self.geometry.mesh.faces.iter().zip(&old.fluid.fluxes) {
            for k in 0..3 {
                let exchange = face.area * flux.induction[k];
                induction_rate[face.left][k] -= exchange;
                induction_rate[face.right][k] += exchange;
            }
        }
        Ok(old
            .primitive
            .iter()
            .enumerate()
            .map(|(i, q)| {
                let volume = self.state.mesh.cells[i].volume;
                let rate = old.fluid.q[i].map(|r| r / volume);
                let speed2 = mhd_core::dot(q.velocity, q.velocity);
                let kinetic_rate = (0..3).map(|k| q.velocity[k] * rate[k + 1]).sum::<f64>()
                    - 0.5 * speed2 * rate[0];
                let magnetic_rate = mhd_core::dot(q.magnetic, curl_rate[i]);
                EnergyRate {
                    thermal: q.pressure / (self.config.gamma - 1.),
                    kinetic: 0.5 * q.density * speed2,
                    magnetic: 0.5 * mhd_core::dot(q.magnetic, q.magnetic),
                    total_rate: rate[4],
                    kinetic_rate,
                    magnetic_rate,
                    magnetic_rate_fv: mhd_core::dot(q.magnetic, induction_rate[i]) / volume,
                    pressure_rate: (self.config.gamma - 1.)
                        * (rate[4] - kinetic_rate - magnetic_rate),
                }
            })
            .collect())
    }
    fn generator_velocities(&self, q: &[Primitive]) -> Result<Vec<Vec2>, String> {
        let n = q.len();
        let w = match &self.config.motion {
            Motion::Fixed => vec![[0.; 2]; n],
            Motion::Rigid(v) => vec![*v; n],
            Motion::Fluid => q.iter().map(|q| [q.velocity[0], q.velocity[1]]).collect(),
            Motion::Prescribed(v) => v.clone(),
        };
        if w.len() != n || !w.iter().flatten().all(|x| x.is_finite()) {
            return Err("invalid generator velocities".into());
        }
        Ok(w)
    }
    fn prepare(&self, attempted: &mut usize) -> Result<Prepared, String> {
        self.prepare_reusing(attempted, None, None)
    }
    /// Full evaluation at the current state; an available closure is not recomputed.
    fn prepare_reusing(
        &self,
        attempted: &mut usize,
        closure: Option<Closure>,
        ranks: Option<&dyn Exchange>,
    ) -> Result<Prepared, String> {
        match self.prepare_state(&self.state, &self.geometry, attempted, None, closure, ranks) {
            Ok(prepared) => Ok(prepared),
            Err(StageError::State(error)) => Err(error),
            // Without a trial step there is no bound to exceed.
            Err(StageError::Cfl) => Err("stage evaluation stopped without a trial step".into()),
        }
    }
    /// `trial_dt` is the step of a Heun trial that evaluates its predictor here.
    /// The endpoint bound depends only on the mesh, the primitives, the auxiliary
    /// field and the fluxes, so it is known before the A-rate projection. A trial
    /// that exceeds it is rejected at that point: the rejected rate was never
    /// used, and its projection is the most expensive part of the evaluation.
    /// One consequence is visible in the counters only: a trial that exceeds the
    /// bound and whose discarded projection would also have failed now counts
    /// as a CFL rejection instead of a state rejection. The retried step is the
    /// same.
    fn prepare_state(
        &self,
        state: &State,
        geometry: &Arc<Geometry>,
        attempted: &mut usize,
        trial_dt: Option<f64>,
        closure: Option<Closure>,
        ranks: Option<&dyn Exchange>,
    ) -> Result<Prepared, StageError> {
        let _timer = timing::scope("stage");
        let eos = IdealGas::new(self.config.gamma)?;
        let geometry = Arc::clone(geometry);
        let distribution = ranks
            .map(|x| StageLayout::new(&geometry.mesh, x))
            .transpose()?;
        let halo = distribution
            .as_ref()
            .map(|stage| stage.state_halo(state))
            .transpose()?;
        let state = halo.as_ref().unwrap_or(state);
        let Closure { fit, primitive } = match closure {
            Some(closure) => closure,
            None => {
                let fit = self.stage_fit(state, &geometry)?;
                let primitive = recover(eos, state, &fit)?;
                Closure { fit, primitive }
            }
        };
        let gradients = {
            let _timer = timing::scope("stage/primitive-gradients");
            let guard = self.config.limited.then(|| geometry.mesh.reconstruction());
            gradients_with(
                geometry.mesh.cells.len(),
                &geometry.neighbours,
                &primitive.iter().map(|q| components(*q)).collect::<Vec<_>>(),
                guard.as_ref(),
            )?
        };
        let generator_velocity = self.generator_velocities(&primitive)?;
        let auxiliary = {
            let _timer = timing::scope("stage/auxiliary");
            let samples: Vec<_> = primitive
                .iter()
                .zip(&geometry.mesh.cells)
                .map(|(q, c)| VelocitySample {
                    position: c.centroid,
                    volume: c.volume,
                    velocity: q.velocity,
                })
                .collect();
            let projection = if matches!(
                self.config.profile,
                Profile::BulkFrameHeunSplineV1
                    | Profile::BulkFrameHeunProjectedV1
                    | Profile::BulkFrameHeunQuadraticV1
            ) {
                Projection::CubicSpline
            } else {
                Projection::NearestBin
            };
            SmoothVelocity::build_with_projection(
                geometry.mesh.lengths,
                &samples,
                state.auxiliary_origin,
                projection,
            )?
        };
        let fluid = fluid_rate(
            (
                eos,
                self.config.profile.completion(),
                self.config.track_signal_travel,
                self.config.riemann_solver,
                distribution.as_ref(),
            ),
            &geometry,
            (&primitive, &gradients),
            &generator_velocity,
            &vec![[0.; 2]; primitive.len()],
            0.,
            attempted,
            self.dual.as_ref().map(|d| d.params),
        )?;
        let sound: Vec<_> = primitive.iter().map(|&q| sound(eos, q)).collect();
        let bound = || {
            Bound {
                geometry: &geometry,
                auxiliary: &auxiliary,
                generator_velocity: &generator_velocity,
                advection_velocity: &generator_velocity,
                waves: &fluid.waves,
                sound: &sound,
                tau: 0.,
            }
            .value(self.config.cfl)
        };
        // An invalid bound keeps its historical place after the rate and the
        // cleaning stage; only a valid, exceeded bound ends the trial here.
        let early_bound = trial_dt.map(|dt| {
            let bound = bound();
            (
                matches!(bound, Ok(limit) if dt > limit * (1. + 1e-12)),
                bound,
            )
        });
        if let (Some(dt), Some((true, Ok(limit)))) = (trial_dt, &early_bound) {
            timing::count("trial/rejected-before-projection", 1);
            timing::count(rejection_margin(limit / dt), 1);
            return Err(StageError::Cfl);
        }
        let rate_timer = timing::scope("stage/potential-rate");
        let mut potential_rate = self.config.profile.potential_rate(PotentialStage {
            mesh: &geometry.mesh,
            face_stencil: &geometry.faces,
            potential: &state.potential,
            fit: &fit,
            faces: &fluid.fluxes,
            auxiliary: &auxiliary,
            advection_velocity: &generator_velocity,
            mean: self.config.mean_magnetic,
            reference_velocity: self.reference_velocity,
            tau: 0.,
            centered: self.config.profile.consistent(),
        })?;
        drop(rate_timer);
        if matches!(
            self.config.profile,
            Profile::BulkFrameHeunProjectedV1 | Profile::BulkFrameHeunQuadraticV1
        ) {
            let _timer = timing::scope("stage/projection");
            // Recover the induction flux in a jointly boosted rigid frame.
            // z has no mesh coordinate; use the bulk gauge's fixed z reference.
            // This changes only the target for the A-rate projection, not Q.
            let mut target = vec![[0.; 3]; primitive.len()];
            for (face, flux) in geometry.mesh.faces.iter().zip(&fluid.fluxes) {
                let bn = flux.magnetic[0] * face.normal[0] + flux.magnetic[1] * face.normal[1];
                for (i, sign) in [(face.left, -1.), (face.right, 1.)] {
                    for k in 0..3 {
                        let w = if k < 2 {
                            generator_velocity[0][k]
                        } else {
                            self.reference_velocity[2]
                        };
                        target[i][k] += sign * face.area * (flux.induction[k] + bn * w)
                            / geometry.mesh.cells[i].volume;
                    }
                }
            }
            potential_rate = crate::projected_rate::project_distributed(
                &geometry.mesh,
                geometry.magnetic_stencil(),
                (&potential_rate, &target),
                geometry.projection_preconditioner.as_deref(),
                geometry.projection_operator.as_deref(),
                self.config.projection_screening,
                distribution.as_ref(),
            )?;
        }
        let cleaning = (0..primitive.len())
            .map(|i| {
                Cleaning::default().begin(
                    state.phi[i],
                    fit.divergence_a[i],
                    sound[i],
                    radius(geometry.mesh.cells[i].volume),
                )
            })
            .collect::<Result<_, _>>()?;
        let bound = match early_bound {
            Some((_, bound)) => bound?,
            None => bound()?,
        };
        Ok(Prepared {
            geometry,
            primitive,
            gradients,
            generator_velocity,
            auxiliary,
            fluid,
            potential_rate,
            cleaning,
            sound,
            bound,
        })
    }
    fn trial(
        &self,
        old: &Prepared,
        dt: f64,
        attempted: &mut usize,
        ranks: Option<&dyn Exchange>,
    ) -> Result<Accepted, TrialError> {
        let _timer = timing::scope("trial");
        if self.config.profile.is_heun() {
            return self.trial_heun(old, dt, attempted, ranks);
        }
        let eos = IdealGas::new(self.config.gamma)?;
        let rigid = matches!(self.config.motion, Motion::Fixed | Motion::Rigid(_));
        let (geometry, paths, what) =
            endpoint(&old.geometry, &old.generator_velocity, dt, rigid, ranks)
                .map_err(TrialError::Geometry)?;
        let star: Vec<Vec3> = self
            .state
            .potential
            .iter()
            .zip(&old.potential_rate)
            .map(|(a, r)| std::array::from_fn(|k| a[k] + dt * r[k]))
            .collect();
        let phi_star = old
            .cleaning
            .iter()
            .map(|c| c.predicted_phi(dt))
            .collect::<Result<Vec<_>, _>>()?;
        let fit = match geometry.jet_fit(
            self.config.profile,
            (&star, &phi_star),
            self.config.mean_magnetic,
            self.config.limited,
        ) {
            Some(fit) => fit,
            None => MagneticFit::with_valid_mesh(
                &geometry.mesh,
                geometry.magnetic_stencil(),
                &star,
                &phi_star,
                self.config.mean_magnetic,
                self.config.effective_potential_limiter(),
            ),
        }
        .map_err(TrialError::State)?;
        let distribution = ranks
            .map(|x| StageLayout::new(&geometry.mesh, x))
            .transpose()?;
        let fluid = fluid_rate(
            (
                eos,
                self.config.profile.completion(),
                self.config.track_signal_travel,
                self.config.riemann_solver,
                distribution.as_ref(),
            ),
            &geometry,
            (&old.primitive, &old.gradients),
            &old.generator_velocity,
            &paths,
            dt,
            attempted,
            None,
        )?;
        let rate = self.config.profile.potential_rate(PotentialStage {
            mesh: &geometry.mesh,
            face_stencil: &geometry.faces,
            potential: &star,
            fit: &fit,
            faces: &fluid.fluxes,
            auxiliary: &old.auxiliary,
            advection_velocity: &what,
            mean: self.config.mean_magnetic,
            reference_velocity: self.reference_velocity,
            tau: dt,
            centered: self.config.profile.consistent(),
        })?;
        let predicted = old
            .primitive
            .iter()
            .enumerate()
            .map(|(i, &q)| predict(eos, q, old.gradients[i], paths[i], dt))
            .collect::<Result<Vec<_>, _>>()?;
        let mut sound_bound: Vec<_> = predicted
            .iter()
            .enumerate()
            .map(|(i, &q)| sound(eos, q).max(old.sound[i]))
            .collect();
        let bound = |cs: &[f64]| {
            Bound {
                geometry: &geometry,
                auxiliary: &old.auxiliary,
                generator_velocity: &old.generator_velocity,
                advection_velocity: &what,
                waves: &fluid.waves,
                sound: cs,
                tau: dt,
            }
            .value(self.config.cfl)
        };
        if dt > bound(&sound_bound)? * (1. + 1e-12) {
            return Err(TrialError::Cfl);
        }
        let potential = self
            .state
            .potential
            .iter()
            .enumerate()
            .map(|(i, a)| {
                std::array::from_fn(|k| a[k] + 0.5 * dt * (old.potential_rate[i][k] + rate[i][k]))
            })
            .collect();
        let phi = old
            .cleaning
            .iter()
            .enumerate()
            .map(|(i, c)| c.finish_phi(dt, radius(geometry.mesh.cells[i].volume)))
            .collect::<Result<_, _>>()?;
        let conserved = self
            .state
            .conserved
            .iter()
            .enumerate()
            .map(|(i, q)| {
                std::array::from_fn(|k| q[k] + 0.5 * dt * (old.fluid.q[i][k] + fluid.q[i][k]))
            })
            .collect();
        let offset_rate = cross(self.reference_velocity, self.config.mean_magnetic);
        let next = State {
            mesh: Mesh::clone(&geometry.mesh),
            potential,
            phi,
            conserved,
            auxiliary_origin: old.auxiliary.advanced_origin(dt)?,
            gauge_offset: std::array::from_fn(|k| self.state.gauge_offset[k] + dt * offset_rate[k]),
        };
        if !next.gauge_offset.iter().all(|x| x.is_finite())
            || next
                .potential
                .iter()
                .any(|a| (0..3).any(|k| !(a[k] + next.gauge_offset[k]).is_finite()))
        {
            return Err(TrialError::State(
                "total potential/gauge offset overflow".into(),
            ));
        }
        // `next.mesh` is a copy of the validated endpoint mesh.
        let final_fit = match geometry.jet_fit(
            self.config.profile,
            (&next.potential, &next.phi),
            self.config.mean_magnetic,
            self.config.limited,
        ) {
            Some(fit) => fit?,
            None => MagneticFit::with_valid_mesh(
                &geometry.mesh,
                geometry.magnetic_stencil(),
                &next.potential,
                &next.phi,
                self.config.mean_magnetic,
                self.config.effective_potential_limiter(),
            )?,
        };
        let closed = recover(eos, &next, &final_fit)?;
        for (i, &q) in closed.iter().enumerate() {
            sound_bound[i] = sound_bound[i].max(sound(eos, q));
        }
        if dt > bound(&sound_bound)? * (1. + 1e-12) {
            return Err(TrialError::Cfl);
        }
        let geometric_error = next
            .mesh
            .cells
            .iter()
            .enumerate()
            .map(|(i, c)| {
                let v0 = self.state.mesh.cells[i].volume;
                (c.volume - v0 - 0.5 * dt * (old.fluid.volume_rate[i] + fluid.volume_rate[i])).abs()
                    / v0
            })
            .fold(0., f64::max);
        if !geometric_error.is_finite() {
            return Err(TrialError::Geometry(
                "nonfinite geometric conservation error".into(),
            ));
        }
        let max_signal_x = if self.config.track_signal_travel {
            closed
                .iter()
                .try_fold(
                    old.fluid.max_signal_x.max(fluid.max_signal_x),
                    |speed, &q| {
                        signal_x(eos, q, old.generator_velocity[0][0]).map(|s| speed.max(s))
                    },
                )
                .map_err(TrialError::State)?
        } else {
            0.
        };
        let jet_signal = if self.config.profile.is_m0() {
            (
                old.primitive
                    .iter()
                    .chain(&predicted)
                    .chain(&closed)
                    .map(|&q| q.velocity[0].abs() + eos.fast_speed(q, [1., 0., 0.]))
                    .fold(0., f64::max),
                old.fluid
                    .fluxes
                    .iter()
                    .chain(&fluid.fluxes)
                    .map(|f| f.max_speed)
                    .fold(0., f64::max),
            )
        } else {
            (0., 0.)
        };
        Ok(Accepted {
            dual: None,
            state: next,
            closure: Closure {
                fit: final_fit,
                primitive: closed,
            },
            geometry,
            fallbacks: fluid.fallbacks,
            geometric_error,
            endpoint_auxiliary: None,
            max_signal_x,
            jet_signal,
        })
    }
    /// Engineering method-of-lines comparator, not the paper endpoint sequence.
    /// Geometry is fixed/rigid; every state-dependent rate is reevaluated at Y*.
    fn trial_heun(
        &self,
        old: &Prepared,
        dt: f64,
        attempted: &mut usize,
        ranks: Option<&dyn Exchange>,
    ) -> Result<Accepted, TrialError> {
        let (geometry, _, _) = endpoint(&old.geometry, &old.generator_velocity, dt, true, ranks)
            .map_err(TrialError::Geometry)?;
        let offset_rate = cross(self.reference_velocity, self.config.mean_magnetic);
        let mut next = State {
            mesh: Mesh::clone(&geometry.mesh),
            potential: self
                .state
                .potential
                .iter()
                .zip(&old.potential_rate)
                .map(|(a, r)| std::array::from_fn(|k| a[k] + dt * r[k]))
                .collect(),
            phi: old
                .cleaning
                .iter()
                .map(|c| c.predicted_phi(dt))
                .collect::<Result<_, _>>()?,
            conserved: self
                .state
                .conserved
                .iter()
                .zip(&old.fluid.q)
                .map(|(q, r)| std::array::from_fn(|k| q[k] + dt * r[k]))
                .collect(),
            auxiliary_origin: old.auxiliary.advanced_origin(dt)?,
            gauge_offset: std::array::from_fn(|k| self.state.gauge_offset[k] + dt * offset_rate[k]),
        };
        // Closure uses Q*/V and curl(A*), including refreshed limiting and auxiliary
        // samples. No continuum primitive predictor or frozen cleaning source.
        // Dual energy closes Y* here, after the switch, with the same fit.
        let mut dual_stages = None;
        let star_closure = match &self.dual {
            None => None,
            Some(accepted) => {
                let rates = old
                    .fluid
                    .dual
                    .as_ref()
                    .ok_or_else(|| TrialError::State("dual-energy rates are missing".into()))?;
                let mut entropy: Vec<f64> = accepted
                    .entropy
                    .iter()
                    .zip(&rates.rate)
                    .map(|(s, r)| s + dt * r)
                    .collect();
                let predictor = |e: String| TrialError::State(format!("Heun predictor: {e}"));
                let fit = self.stage_fit(&next, &geometry).map_err(predictor)?;
                let report = self
                    .dual_closure(
                        accepted.params,
                        &mut next,
                        &mut entropy,
                        &fit.magnetic,
                        &old.generator_velocity,
                        &[rates],
                    )
                    .map_err(predictor)?;
                let primitive =
                    recover(eos_for_dual(self.config.gamma)?, &next, &fit).map_err(predictor)?;
                dual_stages = Some((entropy, report));
                Some(Closure { fit, primitive })
            }
        };
        let star =
            match self.prepare_state(&next, &geometry, attempted, Some(dt), star_closure, ranks) {
                Ok(star) => star,
                Err(StageError::Cfl) => return Err(TrialError::Cfl),
                Err(StageError::State(e)) => {
                    return Err(TrialError::State(format!("Heun predictor: {e}")));
                }
            };
        // Already decided inside the evaluation; kept as the stated condition.
        if dt > star.bound * (1. + 1e-12) {
            return Err(TrialError::Cfl);
        }
        for (i, a) in next.potential.iter_mut().enumerate() {
            *a = std::array::from_fn(|k| {
                self.state.potential[i][k]
                    + 0.5 * dt * (old.potential_rate[i][k] + star.potential_rate[i][k])
            });
        }
        for (i, q) in next.conserved.iter_mut().enumerate() {
            *q = std::array::from_fn(|k| {
                self.state.conserved[i][k] + 0.5 * dt * (old.fluid.q[i][k] + star.fluid.q[i][k])
            });
        }
        for (i, phi) in next.phi.iter_mut().enumerate() {
            *phi = self.state.phi[i]
                + 0.5 * dt * (old.cleaning[i].initial_rate() + star.cleaning[i].initial_rate());
        }
        let origin: Vec2 = std::array::from_fn(|k| {
            self.state.auxiliary_origin[k]
                + 0.5 * dt * (old.auxiliary.mean_velocity[k] + star.auxiliary.mean_velocity[k])
        });
        if !origin
            .iter()
            .chain(&next.gauge_offset)
            .all(|x| x.is_finite())
            || next
                .potential
                .iter()
                .any(|a| (0..3).any(|k| !(a[k] + next.gauge_offset[k]).is_finite()))
        {
            return Err(TrialError::State("Heun origin/potential overflow".into()));
        }
        next.auxiliary_origin = std::array::from_fn(|k| origin[k].rem_euclid(next.mesh.lengths[k]));
        // `next.mesh` is a copy of the validated endpoint mesh.
        let fit = MagneticFit::with_valid_mesh(
            &geometry.mesh,
            geometry.magnetic_stencil(),
            &next.potential,
            &next.phi,
            self.config.mean_magnetic,
            self.config.effective_potential_limiter(),
        )?;
        let eos = IdealGas::new(self.config.gamma)?;
        let dual = match (&self.dual, dual_stages) {
            (Some(accepted), Some((_, predictor))) => {
                let missing = || TrialError::State("dual-energy rates are missing".into());
                let initial = old.fluid.dual.as_ref().ok_or_else(missing)?;
                let staged = star.fluid.dual.as_ref().ok_or_else(missing)?;
                let mut entropy: Vec<f64> = accepted
                    .entropy
                    .iter()
                    .enumerate()
                    .map(|(i, s)| s + 0.5 * dt * (initial.rate[i] + staged.rate[i]))
                    .collect();
                let report = self
                    .dual_closure(
                        accepted.params,
                        &mut next,
                        &mut entropy,
                        &fit.magnetic,
                        &old.generator_velocity,
                        &[initial, staged],
                    )
                    .map_err(|e| TrialError::State(format!("Heun final: {e}")))?;
                Some((entropy, [predictor, report]))
            }
            (None, None) => None,
            _ => return Err(TrialError::State("dual-energy stage mismatch".into())),
        };
        let closed =
            recover(eos, &next, &fit).map_err(|e| TrialError::State(format!("Heun final: {e}")))?;
        let sound_bound: Vec<_> = closed
            .iter()
            .enumerate()
            .map(|(i, &q)| sound(eos, q).max(old.sound[i]).max(star.sound[i]))
            .collect();
        let bound = Bound {
            geometry: &geometry,
            auxiliary: &star.auxiliary,
            generator_velocity: &star.generator_velocity,
            advection_velocity: &star.generator_velocity,
            waves: &star.fluid.waves,
            sound: &sound_bound,
            tau: 0.,
        }
        .value(self.config.cfl)?;
        if dt > bound * (1. + 1e-12) {
            timing::count("trial/rejected-after-closure", 1);
            return Err(TrialError::Cfl);
        }
        let geometric_error = next
            .mesh
            .cells
            .iter()
            .enumerate()
            .map(|(i, c)| {
                let v0 = self.state.mesh.cells[i].volume;
                (c.volume - v0 - 0.5 * dt * (old.fluid.volume_rate[i] + star.fluid.volume_rate[i]))
                    .abs()
                    / v0
            })
            .fold(0., f64::max);
        if !geometric_error.is_finite() {
            return Err(TrialError::Geometry(
                "nonfinite Heun geometric conservation error".into(),
            ));
        }
        let max_signal_x = if self.config.track_signal_travel {
            closed
                .iter()
                .try_fold(
                    old.fluid.max_signal_x.max(star.fluid.max_signal_x),
                    |speed, &q| {
                        signal_x(eos, q, old.generator_velocity[0][0]).map(|s| speed.max(s))
                    },
                )
                .map_err(TrialError::State)?
        } else {
            0.
        };
        Ok(Accepted {
            state: next,
            dual,
            closure: Closure {
                fit,
                primitive: closed,
            },
            geometry,
            fallbacks: star.fluid.fallbacks,
            geometric_error,
            endpoint_auxiliary: Some((star.auxiliary.intervals(), star.auxiliary.coarsenings)),
            max_signal_x,
            jet_signal: (0., 0.),
        })
    }
    pub fn advance_to(&mut self, target: f64) -> Result<(), String> {
        self.advance_to_observed(target, |_| Ok(()))
    }
    /// Observe accepted states without adding output landing times or changing dt.
    pub fn advance_to_observed(
        &mut self,
        target: f64,
        mut observe: impl FnMut(&Self) -> Result<(), String>,
    ) -> Result<(), String> {
        self.advance_with_observer(target, |sim| observe(sim).map(|()| StepControl::Continue))?;
        Ok(())
    }
    /// Calls the observer after the entire accepted state and counters are
    /// committed. No extra timestep boundaries are introduced. Returns false
    /// when the observer stops early.
    pub fn advance_with_observer(
        &mut self,
        target: f64,
        mut observe: impl FnMut(&Self) -> Result<StepControl, String>,
    ) -> Result<bool, String> {
        self.advance_impl(target, &mut observe, None)
    }
    /// Advance the existing solver with spatially owned finite-volume faces and
    /// projected-rate rows. Checkpoint bytes include the mesh, state, clock and configuration.
    pub fn advance_on(&mut self, target: f64, exchange: &dyn Exchange) -> Result<(), String> {
        if self.dual.is_some() {
            return Err("dual energy is serial only".into());
        }
        let state = self.parallel_checkpoint_bytes(&target.to_bits().to_le_bytes())?;
        exchange.agree_bytes(&mhd_io::digest(&[&state]))?;
        self.advance_impl(target, |_| Ok(StepControl::Continue), Some(exchange))?;
        Ok(())
    }
    fn advance_impl(
        &mut self,
        target: f64,
        mut observe: impl FnMut(&Self) -> Result<StepControl, String>,
        ranks: Option<&dyn Exchange>,
    ) -> Result<bool, String> {
        if !target.is_finite() || target < self.time {
            return Err("invalid target time".into());
        }
        while self.time < target {
            let _step = timing::scope("step");
            let mut attempted = 0;
            // The closure of the accepted step is the closure of this state.
            let closure = self.closure.take();
            let preparation = self.prepare_reusing(&mut attempted, closure, ranks);
            self.counters.hll_fallbacks_attempted += attempted;
            let old = preparation?;
            let trial_bound = self.config.trial_step_fraction * old.bound;
            let mut dt = first_trial(
                old.bound,
                self.config.trial_step_fraction,
                self.config.max_dt,
                target - self.time,
            );
            // Profile label only: which of the three limits set the first trial.
            timing::count(
                if dt == trial_bound {
                    "step/first-trial-at-bound"
                } else {
                    "step/first-trial-capped"
                },
                1,
            );
            let mut accepted = None;
            let mut last_error = String::new();
            for _ in 0..16 {
                if !dt.is_finite()
                    || dt <= 0.
                    || self.time + dt == self.time
                    || self.counters.steps >= 1_000_000
                {
                    return Err("timestep underflow or step limit".into());
                }
                let mut attempted = 0;
                let trial = self.trial(&old, dt, &mut attempted, ranks);
                self.counters.hll_fallbacks_attempted += attempted;
                match trial {
                    Ok(next) => {
                        accepted = Some(next);
                        break;
                    }
                    Err(e) => {
                        last_error = match e {
                            TrialError::Geometry(s) => {
                                self.counters.rejected_geometry += 1;
                                s
                            }
                            TrialError::State(s) => {
                                self.counters.rejected_state += 1;
                                s
                            }
                            TrialError::Cfl => {
                                self.counters.rejected_cfl += 1;
                                "endpoint CFL bound".into()
                            }
                        };
                        dt *= 0.5;
                    }
                }
            }
            let next =
                accepted.ok_or_else(|| format!("step failed at t={}: {last_error}", self.time))?;
            let signal_travel_x = self.counters.signal_travel_x + dt * next.max_signal_x;
            if !signal_travel_x.is_finite() {
                return Err("x-characteristic travel overflow".into());
            }
            self.counters.max_signal_x = self.counters.max_signal_x.max(next.jet_signal.0);
            self.counters.max_face_signal = self.counters.max_face_signal.max(next.jet_signal.1);
            self.counters.integrated_signal_travel += dt * next.jet_signal.0.max(next.jet_signal.1);
            if let (Some(accepted), Some((entropy, stages))) = (self.dual.as_mut(), next.dual) {
                accepted.entropy = entropy;
                accepted.injected += stages[1].injected;
                accepted.last = Some(stages);
            }
            self.state = next.state;
            self.closure = Some(next.closure);
            self.geometry = next.geometry;
            self.time = (self.time + dt).min(target);
            self.counters.steps += 1;
            self.counters.min_dt = Some(self.counters.min_dt.map_or(dt, |d| d.min(dt)));
            self.counters.max_dt = self.counters.max_dt.max(dt);
            self.counters.signal_travel_x = signal_travel_x;
            self.counters.geometric_conservation_max = self
                .counters
                .geometric_conservation_max
                .max(next.geometric_error);
            self.counters.hll_fallbacks += old.fluid.fallbacks + next.fallbacks;
            self.counters
                .auxiliary_roots
                .push(old.auxiliary.intervals());
            self.counters.auxiliary_coarsenings += old.auxiliary.coarsenings;
            if let Some((root, coarsenings)) = next.endpoint_auxiliary {
                self.counters.endpoint_auxiliary_roots.push(root);
                self.counters.endpoint_auxiliary_coarsenings += coarsenings;
            }
            if observe(self)? == StepControl::Stop {
                return Ok(false);
            }
        }
        Ok(true)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::f64::consts::TAU;
    fn initial(_: Vec2) -> Initial {
        Initial {
            density: 1.,
            pressure: 1.,
            velocity: [0.2, -0.1, 0.3],
            potential: [0.1, -0.2, 0.4],
            phi: 0.,
        }
    }
    #[test]
    fn endpoint_winding_topology_and_rejected_trial_are_consistent() {
        let mesh = Mesh::lattice(6, 6, [1.; 2], 0.).unwrap();
        let w: Vec<_> = mesh
            .generators
            .iter()
            .map(|p| [0.1 * (TAU * p[1]).sin(), 0.1 * (TAU * p[0]).cos()])
            .collect();
        let sim = Simulation::new(
            mesh.clone(),
            Config {
                motion: Motion::Prescribed(w.clone()),
                ..Config::default()
            },
            initial,
        )
        .unwrap();
        let old = sim.prepare(&mut 0).unwrap();
        let (end, _, _) = endpoint(&old.geometry, &w, 0.04, false, None).unwrap();
        assert_ne!(old.geometry.mesh.faces.len(), end.mesh.faces.len());
        let before = format!("{:?}", sim.state);
        let auxiliary_before = format!("{:?}", old.auxiliary);
        assert!(sim.trial(&old, 1., &mut 0, None).is_err());
        assert_eq!(before, format!("{:?}", sim.state));
        assert_eq!(auxiliary_before, format!("{:?}", old.auxiliary));
        // A later good trial remains possible from exactly the same old data.
        assert!(sim.trial(&old, 0.1 * old.bound, &mut 0, None).is_ok());
        let rigid = vec![[200., -300.]; mesh.cells.len()];
        let (end, paths, what) = endpoint(&old.geometry, &rigid, 0.017, true, None).unwrap();
        for i in 0..paths.len() {
            assert!((paths[i][0] - 3.4).abs() < 1e-12);
            assert!((paths[i][1] + 5.1).abs() < 1e-12);
            assert_eq!(what[i], rigid[i]);
            for k in 0..2 {
                let residual = (end.mesh.generators[i][k] - mesh.generators[i][k] - paths[i][k]
                    + 0.5)
                    .rem_euclid(1.)
                    - 0.5;
                assert!(residual.abs() < 1e-12);
            }
        }
    }
    #[test]
    fn literal_profile_shock_keeps_bx_and_pressure_on_y_invariant_nonuniform_mesh() {
        let brio = |x| crate::benchmarks::brio_initial(x, [0.; 3]);
        let config = Config {
            gamma: 2.,
            mean_magnetic: [0.75, 0., 0.],
            ..Config::default()
        };
        let bx_error = |sim: &Simulation| {
            sim.primitives()
                .unwrap()
                .iter()
                .fold(0.0_f64, |m, q| m.max((q.magnetic[0] - 0.75).abs()))
        };
        let mesh = Mesh::lattice_columns(64, 4, [2., 0.125], 0.15).unwrap();
        let mut sim = Simulation::new(mesh, config.clone(), brio).unwrap();
        assert!(bx_error(&sim) < 1e-13);
        sim.advance_to(0.01).unwrap();
        assert!(sim.counters().steps > 5 && sim.counters().rejected_state == 0);
        assert!(bx_error(&sim) < 1e-12);
        assert!(sim.primitives().unwrap().iter().all(|q| q.pressure > 0.));
        // Same data on the registered planar jitter: the neighbour curl already
        // misrepresents Bx at initialization, before any evolution.
        let planar = Mesh::lattice(64, 4, [2., 0.125], 0.15).unwrap();
        assert!(bx_error(&Simulation::new(planar, config, brio).unwrap()) > 1e-2);
    }
    #[test]
    fn bulk_gauge_offset_and_geometry_survive_rejected_trial() {
        let mut sim = Simulation::new(
            Mesh::lattice(6, 6, [1.; 2], 0.15).unwrap(),
            Config {
                profile: Profile::BulkFrameV1,
                mean_magnetic: [0.3, 0.2, 0.1],
                max_dt: 0.001,
                ..Config::default()
            },
            initial,
        )
        .unwrap();
        sim.advance_to(0.002).unwrap();
        assert_ne!(sim.state.gauge_offset, [0.; 3]);
        let old = sim.prepare(&mut 0).unwrap();
        let before = format!("{:?}", sim);
        assert!(sim.trial(&old, 1., &mut 0, None).is_err());
        assert_eq!(before, format!("{:?}", sim));
        assert!(Arc::ptr_eq(&old.geometry, &sim.geometry));
        let dt = 0.1 * old.bound;
        let accepted = sim.trial(&old, dt, &mut 0, None).unwrap();
        let rate = cross(sim.reference_velocity, sim.config.mean_magnetic);
        for (k, rate) in rate.iter().enumerate() {
            assert_eq!(
                accepted.state.gauge_offset[k],
                sim.state.gauge_offset[k] + dt * rate
            );
        }
    }

    #[test]
    fn cached_geometry_matches_rebuilt_clipping_evolution() {
        for jitter in [0., 0.15] {
            for motion in [
                Motion::Fixed,
                Motion::Rigid([2., -1.]),
                Motion::Rigid([0.2, -0.1]),
                Motion::Fluid,
            ] {
                let mesh = Mesh::lattice(6, 8, [1.3, 0.7], jitter).unwrap();
                let original =
                    Mesh::build_all_pairs(mesh.generators.clone(), mesh.lengths).unwrap();
                let config = Config {
                    motion: motion.clone(),
                    max_dt: 0.0005,
                    ..Config::default()
                };
                let data = |x: Vec2| Initial {
                    velocity: [0.2 + 0.03 * (TAU * x[1] / 0.7).sin(), -0.1, 0.04],
                    potential: [
                        0.001 * (TAU * x[1] / 0.7).sin(),
                        0.001 * (TAU * x[0] / 1.3).cos(),
                        0.001 * (TAU * x[0] / 1.3).sin(),
                    ],
                    phi: 0.0001 * (TAU * x[0] / 1.3).sin(),
                    ..initial(x)
                };
                let mut fast = Simulation::new(mesh, config.clone(), data).unwrap();
                let mut reference = Simulation::new(original, config, data).unwrap();
                for step in 1..=6 {
                    // Reproduce the old preparation path, rebuilding stencils every step.
                    reference.geometry =
                        Arc::new(Geometry::new(reference.state.mesh.clone()).unwrap());
                    let target = step as f64 * 0.0005;
                    fast.advance_to(target).unwrap();
                    reference.advance_to(target).unwrap();
                    for (a, b) in fast
                        .state
                        .conserved
                        .iter()
                        .flatten()
                        .zip(reference.state.conserved.iter().flatten())
                    {
                        assert!(
                            (a - b).abs() < 1e-11,
                            "jitter={jitter} motion={motion:?} step={step} a={a:e} b={b:e} error={:e}",
                            (a - b).abs()
                        );
                    }
                    for (a, b) in fast
                        .state
                        .potential
                        .iter()
                        .flatten()
                        .chain(&fast.state.phi)
                        .zip(
                            reference
                                .state
                                .potential
                                .iter()
                                .flatten()
                                .chain(&reference.state.phi),
                        )
                    {
                        assert!(
                            (a - b).abs() < 1e-11,
                            "jitter={jitter} motion={motion:?} step={step} a={a:e} b={b:e} error={:e}",
                            (a - b).abs()
                        );
                    }
                    for (a, b) in fast
                        .magnetic_fit()
                        .unwrap()
                        .magnetic
                        .iter()
                        .flatten()
                        .zip(reference.magnetic_fit().unwrap().magnetic.iter().flatten())
                    {
                        assert!(
                            (a - b).abs() < 1e-11,
                            "jitter={jitter} motion={motion:?} step={step} a={a:e} b={b:e} error={:e}",
                            (a - b).abs()
                        );
                    }
                }
            }
        }
    }

    #[test]
    fn default_trial_step_is_the_historical_first_trial_bit_for_bit() {
        let values = [
            1e-300,
            3.2e-7,
            2.4412247328193734e-4,
            0.1,
            0.30000000000000004,
            1.,
            7.5e3,
        ];
        for bound in values {
            for cap in values.iter().copied().chain([f64::INFINITY]) {
                for remaining in values {
                    assert_eq!(
                        first_trial(bound, 1., cap, remaining).to_bits(),
                        bound.min(cap).min(remaining).to_bits()
                    );
                    let smaller = first_trial(bound, 0.9, cap, remaining);
                    assert_eq!(
                        smaller.to_bits(),
                        (0.9 * bound).min(cap).min(remaining).to_bits()
                    );
                    assert!(smaller <= first_trial(bound, 1., cap, remaining));
                }
            }
        }
    }

    #[test]
    fn trial_step_fraction_is_validated_and_shortens_only_the_first_trial() {
        let with = |fraction: f64| {
            Simulation::new(
                Mesh::lattice(8, 8, [1.; 2], 0.15).unwrap(),
                Config {
                    max_dt: f64::INFINITY,
                    trial_step_fraction: fraction,
                    ..projected_config()
                },
                projected_initial,
            )
        };
        for bad in [0., -0.5, 1.5, f64::NAN, f64::INFINITY] {
            assert!(with(bad).is_err(), "{bad}");
        }
        assert_eq!(Config::default().trial_step_fraction, 1.);
        // Bound of the initial state, first accepted step and its rejections.
        let first_step = |fraction| {
            let mut sim = with(fraction).unwrap();
            let bound = sim.prepare(&mut 0).unwrap().bound;
            let stop = sim.advance_to_observed(1., |s| {
                if s.counters().steps == 1 {
                    Err("first step".into())
                } else {
                    Ok(())
                }
            });
            assert_eq!(stop.unwrap_err(), "first step");
            let c = sim.counters();
            (
                bound,
                sim.time(),
                c.rejected_cfl + c.rejected_state + c.rejected_geometry,
            )
        };
        // The historical controller tries the bound and halves a rejected trial.
        let (bound, time, rejected) = first_step(1.);
        assert!((time == bound && rejected == 0) || (time == 0.5 * bound && rejected == 1));
        // Half the bound is accepted for this state (see the trial test below),
        // so a fraction of one half takes exactly that step at the first try.
        let (same, time, rejected) = first_step(0.5);
        assert_eq!(same.to_bits(), bound.to_bits());
        assert_eq!((time.to_bits(), rejected), ((0.5 * bound).to_bits(), 0));
    }

    fn projected_config() -> Config {
        Config {
            profile: Profile::BulkFrameHeunQuadraticV1,
            accelerated_projection: true,
            projection_screening: 1.,
            mean_magnetic: [0.3, 0.2, 0.1],
            motion: Motion::Rigid([0.2, -0.1]),
            potential_limiter: Some(PotentialLimiter::SmoothExtrema),
            // Well below the CFL bound: several accepted steps, none rejected.
            max_dt: 0.0005,
            ..Config::default()
        }
    }
    fn projected_initial(x: Vec2) -> Initial {
        Initial {
            density: 1. + 0.05 * (TAU * x[0]).sin(),
            velocity: [
                0.2 + 0.03 * (TAU * x[1]).sin(),
                -0.1 + 0.02 * (TAU * x[0]).cos(),
                0.04,
            ],
            potential: [
                0.01 * (TAU * x[1]).sin(),
                0.01 * (TAU * x[0]).cos(),
                0.01 * (TAU * x[0]).sin() * (TAU * x[1]).cos(),
            ],
            ..initial(x)
        }
    }
    fn projected_candidate() -> Simulation {
        Simulation::new(
            Mesh::lattice(8, 8, [1.; 2], 0.15).unwrap(),
            projected_config(),
            projected_initial,
        )
        .unwrap()
    }

    fn state_bits(sim: &Simulation) -> Vec<u64> {
        sim.state
            .conserved
            .iter()
            .flatten()
            .chain(sim.state.potential.iter().flatten())
            .chain(&sim.state.phi)
            .chain(&sim.state.gauge_offset)
            .chain(&sim.state.auxiliary_origin)
            .chain(sim.primitives().unwrap().iter().map(|q| &q.pressure))
            .chain([&sim.time])
            .map(|x| x.to_bits())
            .collect()
    }

    #[test]
    fn dual_energy_without_cold_cells_keeps_every_default_bit() {
        let mut plain = projected_candidate();
        let mut dual = projected_candidate()
            .with_dual_energy(crate::dual_energy::DualEnergy::V1)
            .unwrap();
        assert!(dual.checkpoint_bytes(b"dual").is_err());
        assert!(plain.entropy().is_none());
        plain.advance_to(0.002).unwrap();
        let mut stages = 0;
        dual.advance_to_observed(0.002, |s| {
            for stage in s.dual_last_step().unwrap() {
                assert!(stage.entropy_branch.iter().all(|&e| !e));
                assert!(stage.cold.iter().all(|&c| !c));
                assert_eq!(stage.injected, 0.);
                stages += 1;
            }
            Ok(())
        })
        .unwrap();
        assert!(stages >= 8);
        assert_eq!(state_bits(&plain), state_bits(&dual));
        assert_eq!(plain.counters().steps, dual.counters().steps);
        assert_eq!(dual.injected_energy(), 0.);
        let gamma = dual.config.gamma;
        for ((s, q), c) in dual
            .entropy()
            .unwrap()
            .iter()
            .zip(dual.primitives().unwrap())
            .zip(&dual.state.mesh.cells)
        {
            let expected = c.volume * q.pressure * q.density.powf(1. - gamma);
            assert!((s - expected).abs() <= 1e-14 * expected);
        }
    }

    #[test]
    fn cold_supersonic_flow_takes_the_entropy_pressure() {
        let cold = |x: Vec2| Initial {
            pressure: 0.001,
            velocity: [
                3. + 0.03 * (TAU * x[1]).sin(),
                -2. + 0.02 * (TAU * x[0]).cos(),
                0.04,
            ],
            ..projected_initial(x)
        };
        let config = Config {
            motion: Motion::Fixed,
            max_dt: 0.0002,
            ..projected_config()
        };
        let mut sim = Simulation::new(Mesh::lattice(8, 8, [1.; 2], 0.15).unwrap(), config, cold)
            .unwrap()
            .with_dual_energy(crate::dual_energy::DualEnergy::V1)
            .unwrap();
        let initial: Conservative =
            std::array::from_fn(|k| sim.state.conserved.iter().map(|q| q[k]).sum());
        let gamma = sim.config.gamma;
        let mut entropy_cells = 0;
        sim.advance_to_observed(0.001, |s| {
            let [_, last] = s.dual_last_step().unwrap();
            entropy_cells += last.entropy_branch.iter().filter(|&&e| e).count();
            for (((&e, &shocked), q), (entropy, c)) in last
                .entropy_branch
                .iter()
                .zip(&last.shocked)
                .zip(s.primitives().unwrap())
                .zip(s.entropy().unwrap().iter().zip(&s.state.mesh.cells))
            {
                assert!(!(e && shocked));
                let from_entropy = entropy / c.volume * q.density.powf(gamma - 1.);
                if e {
                    assert!((q.pressure - from_entropy).abs() <= 1e-11 * from_entropy);
                }
            }
            Ok(())
        })
        .unwrap();
        assert!(entropy_cells > 0);
        let now: Conservative =
            std::array::from_fn(|k| sim.state.conserved.iter().map(|q| q[k]).sum());
        for k in 0..4 {
            assert!((now[k] - initial[k]).abs() <= 1e-12 * sim.budget_scales[k]);
        }
        let injected = sim.injected_energy();
        assert!((now[4] - initial[4] - injected).abs() <= 1e-12 * sim.budget_scales[4]);
    }

    #[test]
    fn trial_stage_stops_at_its_bound_and_otherwise_equals_the_full_evaluation() {
        let sim = projected_candidate();
        let full = sim.prepare(&mut 0).unwrap();
        let stage = |dt| sim.prepare_state(&sim.state, &sim.geometry, &mut 0, Some(dt), None, None);
        // Within the bound, including the registered 1e-12 tolerance, a trial
        // evaluates everything and agrees bit for bit with the full evaluation.
        for dt in [0.5 * full.bound, full.bound, full.bound * (1. + 5e-13)] {
            let within = stage(dt).unwrap();
            assert_eq!(within.bound, full.bound);
            assert_eq!(within.potential_rate, full.potential_rate);
            assert_eq!(within.fluid.q, full.fluid.q);
            assert_eq!(within.sound, full.sound);
        }
        // Beyond it the stage is a CFL rejection before any rate is projected.
        for dt in [full.bound * (1. + 1e-11), 2. * full.bound] {
            assert!(matches!(stage(dt), Err(StageError::Cfl)));
        }
        // A trial evaluates its predictor state, whose bound is close to this
        // one: twice the bound is rejected for CFL, half of it is accepted.
        assert!(matches!(
            sim.trial(&full, 2. * full.bound, &mut 0, None),
            Err(TrialError::Cfl)
        ));
        assert!(sim.trial(&full, 0.5 * full.bound, &mut 0, None).is_ok());
    }

    #[test]
    fn accepted_closure_is_the_closure_a_fresh_evaluation_computes() {
        let mut sim = projected_candidate();
        assert!(sim.closure.is_none());
        sim.advance_to(0.004).unwrap();
        assert!(sim.counters().steps >= 2);
        let closure = sim
            .closure
            .clone()
            .expect("an accepted step keeps its closure");
        let fit = sim.magnetic_fit().unwrap();
        assert_eq!(closure.fit.raw, fit.raw);
        assert_eq!(closure.fit.limited, fit.limited);
        assert_eq!(closure.fit.magnetic, fit.magnetic);
        assert_eq!(closure.fit.divergence_a, fit.divergence_a);
        assert_eq!(closure.fit.gradient_phi, fit.gradient_phi);
        let fresh_primitive: Vec<_> = sim
            .primitives()
            .unwrap()
            .into_iter()
            .map(components)
            .collect();
        let kept: Vec<_> = closure.primitive.iter().map(|q| components(*q)).collect();
        assert_eq!(kept, fresh_primitive);
        // Reusing it gives the evaluation that recomputes it, bit for bit.
        let reused = sim.prepare_reusing(&mut 0, Some(closure), None).unwrap();
        let fresh = sim.prepare(&mut 0).unwrap();
        assert_eq!(reused.bound, fresh.bound);
        assert_eq!(reused.potential_rate, fresh.potential_rate);
        assert_eq!(reused.fluid.q, fresh.fluid.q);
        assert_eq!(reused.gradients, fresh.gradients);
    }

    #[test]
    fn face_exchanges_cancel_at_both_geometries() {
        let mesh = Mesh::lattice(6, 6, [1.; 2], 0.15).unwrap();
        let mut sim = Simulation::new(
            mesh,
            Config {
                motion: Motion::Fluid,
                ..Config::default()
            },
            |x| Initial {
                density: 1. + 0.01 * (TAU * x[0]).sin(),
                velocity: [0.2 + 0.02 * (TAU * x[1]).cos(), -0.1, 0.3],
                ..initial(x)
            },
        )
        .unwrap();
        let old = sim.prepare(&mut 0).unwrap();
        for k in 0..5 {
            assert!(old.fluid.q.iter().map(|q| q[k]).sum::<f64>().abs() < 1e-12);
        }
        let next = sim.trial(&old, 0.1 * old.bound, &mut 0, None).unwrap();
        for k in 0..5 {
            let a: f64 = sim.state.conserved.iter().map(|q| q[k]).sum();
            let b: f64 = next.state.conserved.iter().map(|q| q[k]).sum();
            assert!((a - b).abs() < 1e-12);
        }
        sim.advance_to(0.002).unwrap();
        assert!(
            sim.diagnostics()
                .unwrap()
                .normalized_budget
                .iter()
                .all(|x| x.abs() < 1e-12)
        );
    }
}

#[cfg(test)]
mod endpoint_cleaning_test {
    use super::*;
    use std::f64::consts::TAU;
    #[test]
    fn endpoint_uses_phi_star_but_frozen_initial_cleaning_source() {
        let mesh = Mesh::lattice(8, 8, [1.; 2], 0.).unwrap();
        let sim = Simulation::new(mesh, Config::default(), |x| Initial {
            density: 1.,
            pressure: 0.6,
            velocity: [0.; 3],
            potential: [0.; 3],
            phi: 0.001 * (TAU * x[0]).sin(),
        })
        .unwrap();
        let old = sim.prepare(&mut 0).unwrap();
        let dt = 0.001;
        let next = sim.trial(&old, dt, &mut 0, None).unwrap();
        let damping = 0.15 / radius(1. / 64.); // cs=1
        let keff = (TAU / 8.).sin() * 8.;
        for (i, c) in sim.state.mesh.cells.iter().enumerate() {
            let x = TAU * c.centroid[0];
            let expected_a = dt * (1. - 0.5 * dt * damping) * 0.001 * keff * x.cos();
            let expected_phi = 0.001 * x.sin() * (1. - dt * damping + 0.5 * (dt * damping).powi(2));
            assert!((next.state.potential[i][0] - expected_a).abs() < 1e-14);
            assert!((next.state.phi[i] - expected_phi).abs() < 1e-14);
        }
    }
}

#[cfg(test)]
mod fallback_accounting_test {
    use super::*;
    #[test]
    fn partial_failed_sweep_keeps_successful_hll_counts() {
        let geometry = Geometry::new(Mesh::lattice(4, 4, [1.; 2], 0.).unwrap()).unwrap();
        let n = geometry.mesh.cells.len();
        let first = &geometry.mesh.faces[0];
        let q = Primitive {
            density: 1.,
            pressure: 1e-6,
            velocity: [0.; 3],
            magnetic: [first.normal[0], first.normal[1], 0.],
        };
        let mut primitive = vec![q; n];
        let invalid = (0..n)
            .rev()
            .find(|&i| i != first.left && i != first.right)
            .unwrap();
        primitive[invalid].pressure = -1.;
        let mut attempted = 0;
        let result = fluid_rate(
            (
                IdealGas::new(1.4).unwrap(),
                FaceCompletion::Intermediate,
                false,
                RiemannSolver::Hlld,
                None,
            ),
            &geometry,
            (&primitive, &vec![[[0.; 2]; 8]; n]),
            &vec![[0.; 2]; n],
            &vec![[0.; 2]; n],
            0.,
            &mut attempted,
            None,
        );
        assert!(result.is_err());
        assert!(
            attempted > 0,
            "first face is the degenerate parallel-field HLL fixture"
        );
    }
}
