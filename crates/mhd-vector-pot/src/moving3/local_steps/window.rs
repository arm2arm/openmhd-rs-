//! Inputs that outlive the opening of a mixed window. Hierarchy and
//! MovingMetric already own its samples and ledger. Do not retain a second
//! copy of the fluid, closure, and face and cell rates until the close.
use super::*;

#[derive(Clone, Copy)]
pub(super) struct Parameters {
    pub model: Model3,
    pub methods: CoupledMethods3,
    pub intervals: usize,
    pub initial_totals: Conservative,
    pub scales: Conservative,
    pub gauge: Vec3,
}

impl From<&PeriodicMhd3> for Parameters {
    fn from(sim: &PeriodicMhd3) -> Self {
        Self {
            model: sim.model,
            methods: sim.methods,
            intervals: sim.closure.auxiliary.intervals(),
            initial_totals: sim.initial_totals,
            scales: sim.budget_scales,
            gauge: sim.gauge_offset,
        }
    }
}

/// A moving trial keeps its opening sites and velocities. The cell IDs and
/// original coordinates are needed to certify the path at every fine tick.
pub(super) struct Start {
    params: Parameters,
    pub origin: PathStart,
    velocity: BTreeMap<CellId, Vec3>,
}

#[derive(Clone, Copy)]
enum Geometry<'a> {
    Stationary(&'a Arc<Epoch>),
    Moving(&'a PathStart),
}

/// The stationary hierarchy borrows the same inputs from its accepted
/// state and may also carry entropy. Moving windows require total energy.
pub(super) struct Input<'a> {
    pub params: Parameters,
    geometry: Geometry<'a>,
    pub velocity: &'a BTreeMap<CellId, Vec3>,
    pub dual: Option<&'a DualState3>,
}

impl<'a> From<&'a PeriodicMhd3> for Input<'a> {
    fn from(sim: &'a PeriodicMhd3) -> Self {
        Self {
            params: sim.into(),
            geometry: Geometry::Stationary(&sim.epoch),
            velocity: &sim.velocity,
            dual: sim.dual.as_ref(),
        }
    }
}

impl Input<'_> {
    pub(super) fn origin(&self) -> Result<&PathStart> {
        match self.geometry {
            Geometry::Moving(start) => Ok(start),
            Geometry::Stationary(_) => Err("moving path requires its opening sites".into()),
        }
    }

    pub(super) fn stage(&self, moving: Option<&metric::MovingMetric>) -> Result<Arc<Epoch>> {
        match (self.geometry, moving) {
            (Geometry::Stationary(epoch), None) => Ok(Arc::clone(epoch)),
            (Geometry::Moving(_), Some(path)) => Ok(Arc::clone(path.live()?)),
            _ => Err("inconsistent window geometry".into()),
        }
    }
}

/// Produced only after all fine clocks and pending face exchanges close.
pub(super) struct Close {
    pub state: Vec<CellState3>,
    pub epoch: Arc<Epoch>,
    pub staged: Rates,
    pub closure: Closure,
    pub time: f64,
    pub origin: AuxiliaryOrigin3,
    pub gauge: Vec3,
}

impl Start {
    pub(super) fn take(sim: PeriodicMhd3, first_ring: bool) -> Result<Self> {
        if sim.dual.is_some() {
            return Err("moving windows require total energy".into());
        }
        let params = Parameters::from(&sim);
        // Release the obsolete maps now. They can dwarf the local ledger.
        drop(sim.staged);
        Ok(Self {
            params,
            origin: PathStart::for_window(
                &sim.epoch,
                first_ring && sim.methods.magnetic == MagneticReconstruction3::Topological,
            )?,
            velocity: sim.velocity,
        })
    }

    pub(super) fn owned(
        params: Parameters,
        origin: PathStart,
        velocity: BTreeMap<CellId, Vec3>,
    ) -> Self {
        Self {
            params,
            origin,
            velocity,
        }
    }

    pub(super) fn input(&self) -> Input<'_> {
        Input {
            params: self.params,
            geometry: Geometry::Moving(&self.origin),
            velocity: &self.velocity,
            dual: None,
        }
    }

    pub(super) fn finish(self, end: Close) -> PeriodicMhd3 {
        PeriodicMhd3 {
            model: self.params.model,
            methods: self.params.methods,
            initial_totals: self.params.initial_totals,
            budget_scales: self.params.scales,
            velocity: self.velocity,
            epoch: end.epoch,
            state: end.state,
            closure: end.closure,
            staged: end.staged,
            time: end.time,
            origin: end.origin,
            gauge_offset: end.gauge,
            dual: None,
            earlier: None,
            stationary_sweeps: None,
        }
    }
}
