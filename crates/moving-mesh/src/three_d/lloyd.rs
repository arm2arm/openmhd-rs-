//! Predictive Lloyd mesh motion with prescribed cell fluid velocities (Mocz et al. 2015).
use super::{
    Domain3, Generator3, GeometryError3, HalfSpaceOracle3, ValidatedGeometry3, Vec3,
    advance::endpoints, moments::norm,
};
mod owner;
use galaxy_types::CellId;
pub use owner::{
    OwnerLloyd3, predict_local_flow_lloyd_velocities3, predict_owner_lloyd_velocities3,
};
use std::collections::BTreeMap;

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct GasMotion3 {
    pub velocity: Vec3,
    pub sound_speed: f64,
}

/// Requested number of simultaneous corrections and optional maximum |w-v|/c_s.
/// The default applies only when the caller explicitly selects Lloyd motion.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct LloydConfig3 {
    pub iterations: usize,
    pub sound_speed_fraction: Option<f64>,
}

impl Default for LloydConfig3 {
    fn default() -> Self {
        Self {
            iterations: 5,
            sound_speed_fraction: Some(0.1),
        }
    }
}

#[derive(Debug)]
pub struct LloydStep3 {
    pub velocities: BTreeMap<CellId, Vec3>,
    pub geometry: ValidatedGeometry3,
}

/// Only the generator in its lifted chart and the checked centroid
/// displacement enter a predictive Lloyd iteration.
#[derive(Debug)]
pub struct LloydCentroids3 {
    pub(super) rows: Vec<(Generator3, Vec3)>,
}
impl LloydCentroids3 {
    /// Generators and checked centroid offsets in persistent-ID order.
    pub fn rows(&self) -> &[(Generator3, Vec3)] {
        &self.rows
    }
}

impl From<&ValidatedGeometry3> for LloydCentroids3 {
    fn from(g: &ValidatedGeometry3) -> Self {
        Self {
            rows: g
                .cells()
                .iter()
                .map(|c| (c.generator, c.centroid_offset))
                .collect(),
        }
    }
}

#[derive(Clone, Debug, PartialEq)]
pub enum LloydError3 {
    InvalidTimestep,
    InvalidSoundSpeedFraction,
    FlowCatalogMismatch,
    InvalidFlow(CellId),
    Geometry(GeometryError3),
    Layout(String),
}

impl From<GeometryError3> for LloydError3 {
    fn from(error: GeometryError3) -> Self {
        Self::Geometry(error)
    }
}

impl std::fmt::Display for LloydError3 {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::InvalidTimestep => f.write_str("Lloyd timestep must be finite and positive"),
            Self::InvalidSoundSpeedFraction => {
                f.write_str("Lloyd sound-speed fraction must be in [0, 1]")
            }
            Self::FlowCatalogMismatch => f.write_str("gas and mesh cell IDs differ"),
            Self::InvalidFlow(id) => {
                write!(f, "invalid gas velocity or sound speed for {}", id.entity())
            }
            Self::Geometry(error) => error.fmt(f),
            Self::Layout(error) => f.write_str(error),
        }
    }
}

impl std::error::Error for LloydError3 {
    fn source(&self) -> Option<&(dyn std::error::Error + 'static)> {
        match self {
            Self::Geometry(error) => Some(error),
            _ => None,
        }
    }
}

/// Advance mesh generators through one interval of prescribed gas motion.
/// Every iteration rebuilds the Voronoi mesh at the previous predicted endpoints.
/// Zero iterations gives pure gas advection. A failed prediction leaves the
/// supplied geometry and flow untouched. The returned geometry corresponds to
/// the final velocities, including the last correction.
pub fn predict_lloyd_step3(
    start: &ValidatedGeometry3,
    flow: &BTreeMap<CellId, GasMotion3>,
    dt: f64,
    config: LloydConfig3,
) -> Result<LloydStep3, LloydError3> {
    predict_lloyd_with(start, flow, dt, config, |domain, sites| {
        Ok(HalfSpaceOracle3::build(domain, sites)?)
    })
}

/// Predict using the same physical iteration with a caller-supplied geometry rebuild.
/// Each prediction must use precisely its supplied sites, including periodic windings.
pub fn predict_lloyd_with(
    start: &ValidatedGeometry3,
    flow: &BTreeMap<CellId, GasMotion3>,
    dt: f64,
    config: LloydConfig3,
    rebuild: impl FnMut(Domain3, &[Generator3]) -> Result<ValidatedGeometry3, LloydError3>,
) -> Result<LloydStep3, LloydError3> {
    let (velocities, geometry) = iterate(start, flow, dt, config, rebuild, |g, i| {
        let cell = &g.cells()[i];
        (cell.generator, cell.centroid_offset)
    })?;
    Ok(LloydStep3 {
        velocities,
        geometry,
    })
}

/// The same correction loop when the temporary mesh has already been
/// checked by its owners. No complete face catalogue is required here.
pub fn predict_lloyd_velocities3(
    start: &ValidatedGeometry3,
    flow: &BTreeMap<CellId, GasMotion3>,
    dt: f64,
    config: LloydConfig3,
    mut rebuild: impl FnMut(Domain3, &[Generator3]) -> Result<LloydCentroids3, LloydError3>,
) -> Result<BTreeMap<CellId, Vec3>, LloydError3> {
    let (velocities, _) = iterate(
        start,
        flow,
        dt,
        config,
        |domain, sites| {
            let centroids = rebuild(domain, sites)?;
            if !centroids.rows.iter().map(|(site, _)| site).eq(sites) {
                return Err(LloydError3::FlowCatalogMismatch);
            }
            Ok(centroids)
        },
        |g, i| g.rows[i],
    )?;
    Ok(velocities)
}

fn iterate<T: Sync>(
    start: &ValidatedGeometry3,
    flow: &BTreeMap<CellId, GasMotion3>,
    dt: f64,
    config: LloydConfig3,
    mut rebuild: impl FnMut(Domain3, &[Generator3]) -> Result<T, LloydError3>,
    centroid: impl Fn(&T, usize) -> (Generator3, Vec3) + Sync + Send,
) -> Result<(BTreeMap<CellId, Vec3>, T), LloydError3> {
    check_inputs(start, flow, dt, config)?;
    let mut velocities: Vec<_> = flow.values().map(|g| g.velocity).collect();
    let advected = endpoints(start, velocities.iter().copied(), dt)?;
    let domain = start.domain();
    let mut geometry = rebuild(domain, &advected)?;
    let gas: Vec<_> = flow.values().collect();
    for _ in 0..config.iterations {
        let next: Vec<_> = crate::parallel::map(advected.len(), |i| {
            let (site, offset) = centroid(&geometry, i);
            let adv = &advected[i];
            let gas = gas[i];
            correct(domain, site, offset, *adv, *gas, dt, config)
        })
        .into_iter()
        .collect::<Result<_, _>>()?;
        if velocities == next {
            break;
        }
        velocities = next;
        let sites = endpoints(start, velocities.iter().copied(), dt)?;
        geometry = rebuild(domain, &sites)?;
    }
    Ok((flow.keys().copied().zip(velocities).collect(), geometry))
}

fn check_inputs(
    start: &ValidatedGeometry3,
    flow: &BTreeMap<CellId, GasMotion3>,
    dt: f64,
    config: LloydConfig3,
) -> Result<(), LloydError3> {
    check_flow(
        start.cells().iter().map(|c| &c.generator.id),
        flow,
        dt,
        config,
    )
}

fn check_flow<'a>(
    ids: impl Iterator<Item = &'a CellId>,
    flow: &BTreeMap<CellId, GasMotion3>,
    dt: f64,
    config: LloydConfig3,
) -> Result<(), LloydError3> {
    if !dt.is_finite() || dt <= 0.0 {
        return Err(LloydError3::InvalidTimestep);
    }
    if config
        .sound_speed_fraction
        .is_some_and(|f| !(0.0..=1.0).contains(&f))
    {
        return Err(LloydError3::InvalidSoundSpeedFraction);
    }
    if !ids.eq(flow.keys()) {
        return Err(LloydError3::FlowCatalogMismatch);
    }
    for (&id, gas) in flow {
        if gas.velocity.iter().any(|v| !v.is_finite())
            || !gas.sound_speed.is_finite()
            || gas.sound_speed < 0.0
        {
            return Err(LloydError3::InvalidFlow(id));
        }
    }
    Ok(())
}

fn correct(
    domain: Domain3,
    site: Generator3,
    offset: Vec3,
    adv: Generator3,
    gas: GasMotion3,
    dt: f64,
    config: LloydConfig3,
) -> Result<Vec3, LloydError3> {
    let mut velocity = [0.0; 3];
    // Target the predicted centroid in the continuous chart of the
    // *fluid-advected* site. Subtract integer windings before conversion.
    let mut correction: Vec3 = std::array::from_fn(|axis| {
        let wraps = i128::from(site.winding.0[axis]) - i128::from(adv.winding.0[axis]);
        (wraps as f64).mul_add(domain.width[axis], site.position[axis] - adv.position[axis])
            + offset[axis]
    });
    let length = norm(correction);
    if !length.is_finite() {
        return Err(GeometryError3::Unrepresentable("Lloyd centroid displacement").into());
    }
    if let Some(fraction) = config.sound_speed_fraction {
        let limit = (fraction * gas.sound_speed) * dt;
        if length > limit {
            correction = correction.map(|c| (c / length) * limit);
        }
    }
    for (axis, c) in correction.into_iter().enumerate() {
        velocity[axis] = gas.velocity[axis] + c / dt;
        if !velocity[axis].is_finite() {
            return Err(GeometryError3::Unrepresentable("Lloyd mesh velocity").into());
        }
    }
    Ok(velocity)
}
