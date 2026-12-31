//! Experimental hydrodynamically coupled stellar feedback.
//!
//! A launch is one kick of two interacting gas cells. Neither the launched
//! mass nor its rate measures escape. The same gas can launch in later steps.

use crate::{
    gas::{Conserved, Gas},
    vector::{Vec3, dot, scale, shift, sub},
    voronoi::WALL,
};
pub use galaxy_ism::wind::Wind;
use galaxy_ism::{IsmError, closure::Parameters, wind::impulse};

/// Physical SI value of one simulation unit at the time of the kick.
#[derive(Clone, Copy, Debug)]
pub struct Units {
    pub mass_kg: f64,
    pub velocity_m_s: f64,
    pub length_m: f64,
}

/// Sums over the disjoint gas pairs kicked by a call to [`launch`].
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Launch {
    pub events: u64,
    pub launched_kg: f64,
    pub spent_j: f64,
}

/// Cumulative budget since the initial conditions. Only spent energy has
/// entered the gas. Pending energy stays with individual moving cells.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Budget {
    pub credited_j: f64,
    pub pending_j: f64,
    pub launched: Launch,
}

/// Configuration and cell-local reservoir of the stellar feedback model.
#[derive(Clone)]
pub(crate) struct State {
    pub model: Wind,
    pub seed: [u8; 32],
    pub target: f64,
    pub credits_j: Vec<f64>,
    pub credited_j: f64,
    pub launched: Launch,
}

impl State {
    pub fn budget(&self) -> Budget {
        Budget {
            credited_j: self.credited_j,
            pending_j: self.credits_j.iter().sum(),
            launched: self.launched,
        }
    }

    /// Only cells with a successful, nonzero smooth formation interval can
    /// fund a kick this step. An inactive neighbour can receive the opposite
    /// impulse, but its own reserve stays put until it forms stars again.
    pub fn apply(
        &mut self,
        gas: &mut Gas,
        names: &[u64],
        sources: &[(usize, f64)],
    ) -> Result<(), IsmError> {
        let units = Units {
            mass_kg: super::MASS,
            velocity_m_s: 1.0e3,
            length_m: super::LENGTH,
        };
        self.apply_at(gas, names, sources, super::Stars::original(), units)?;
        Ok(())
    }

    /// The expanding box supplies physical units at the accepted epoch.
    /// The returned debit belongs to this epoch, even for an older credit.
    pub fn apply_at(
        &mut self,
        gas: &mut Gas,
        names: &[u64],
        sources: &[(usize, f64)],
        original: Parameters,
        units: Units,
    ) -> Result<Launch, IsmError> {
        if sources.is_empty() {
            return Ok(Launch::default());
        }
        let mut available = vec![0.0; gas.len()];
        let mut earned = 0.0;
        for &(i, expected_kg) in sources {
            let credit = self.model.credit(original, expected_kg)?;
            earned += credit;
            available[i] = self.credits_j[i] + credit;
        }
        let kicked = launch(gas, names, &mut available, self.model, original, units)?;
        let launched = Launch {
            events: self
                .launched
                .events
                .checked_add(kicked.events)
                .ok_or(IsmError::InvalidInput("wind event count"))?,
            launched_kg: self.launched.launched_kg + kicked.launched_kg,
            spent_j: self.launched.spent_j + kicked.spent_j,
        };
        let credited_j = self.credited_j + earned;
        if !(credited_j.is_finite()
            && launched.spent_j.is_finite()
            && launched.launched_kg.is_finite())
        {
            return Err(IsmError::InvalidInput("cumulative wind budget"));
        }
        for &(i, _) in sources {
            self.credits_j[i] = available[i];
        }
        self.credited_j = credited_j;
        self.launched = launched;
        Ok(kicked)
    }
}

/// Spend cell-local SI credits on a united, unsheared Voronoi mesh. Supply
/// the original, unsplit supernova parameters. On replicated MPI state call
/// once on each replica and use its totals directly, without a rank sum.
///
/// In ascending stable ID order each funded cell selects its closest
/// affordable, still free face neighbour (ties by ID). Both cells pay in
/// proportion to their available credits. A cell participates at most once
/// per source step. A rejected plan leaves all gas and credits unchanged.
pub fn launch(
    gas: &mut Gas,
    names: &[u64],
    credits_j: &mut [f64],
    wind: Wind,
    original: Parameters,
    units: Units,
) -> Result<Launch, IsmError> {
    let count = gas.len();
    if gas.part().is_some()
        || gas.domain.shear != Default::default()
        || names.len() != count
        || credits_j.len() != count
        || credits_j.iter().any(|c| !c.is_finite() || *c < 0.0)
        || gas
            .cells
            .iter()
            .any(|q| !q.mass.is_finite() || q.mass <= 0.0)
        || [units.mass_kg, units.velocity_m_s, units.length_m]
            .iter()
            .any(|u| !u.is_finite() || *u <= 0.0)
    {
        return Err(IsmError::InvalidInput("wind mesh, credits or units"));
    }
    let mut order: Vec<_> = (0..count).collect();
    order.sort_unstable_by_key(|&i| names[i]);
    if order.windows(2).any(|p| names[p[0]] == names[p[1]]) {
        return Err(IsmError::InvalidInput("duplicate wind cell ID"));
    }
    let mut busy = vec![false; count];
    let mut updates = Vec::new();
    let mut total = Launch::default();
    for i in order {
        if busy[i] || credits_j[i] == 0.0 {
            continue;
        }
        let mut best = None;
        for &face in gas.mesh.faces_of(i) {
            let face = &gas.mesh.faces[face as usize];
            let other = if face.left as usize == i {
                face.right
            } else {
                face.left
            };
            let j = other as usize;
            if other == WALL || i == j || busy[j] {
                continue;
            }
            let masses = [i, j].map(|k| gas.cells[k].mass * units.mass_kg);
            let cost = wind.event_energy(original, masses[0] + masses[1])?;
            if credits_j[i] + credits_j[j] < cost {
                continue;
            }
            let apart = gas.domain.nearest_image(sub(gas.center(j), gas.center(i)));
            let key = (dot(apart, apart), names[j]);
            if best.is_none_or(|(previous, _, _, _, _)| key < previous) {
                best = Some((key, j, masses, cost, apart));
            }
        }
        let Some((_, j, masses, cost, apart)) = best else {
            continue;
        };
        let (after, left) = pair(
            [gas.cells[i], gas.cells[j]],
            [credits_j[i], credits_j[j]],
            masses,
            cost,
            apart,
            units,
        )?;
        for (k, (cell, balance)) in [i, j].into_iter().zip(after.into_iter().zip(left)) {
            updates.push((k, cell, balance));
            busy[k] = true;
        }
        total.events += 1;
        total.launched_kg += masses[0] + masses[1];
        total.spent_j += cost;
    }
    if !total.launched_kg.is_finite() || !total.spent_j.is_finite() {
        return Err(IsmError::InvalidInput("wind launch totals"));
    }
    for (i, cell, balance) in updates {
        gas.cells[i] = cell;
        credits_j[i] = balance;
    }
    Ok(total)
}

/// The same checked two-cell update for an undivided mesh and both owners
/// of a shared pair. The initiating cell comes first in every calculation.
pub(crate) fn pair(
    cells: [Conserved; 2],
    credits: [f64; 2],
    masses: [f64; 2],
    cost: f64,
    apart: Vec3,
    units: Units,
) -> Result<([Conserved; 2], [f64; 2]), IsmError> {
    let available = credits[0] + credits[1];
    let left = available - cost;
    if !available.is_finite() || left >= available {
        return Err(IsmError::InvalidInput("unresolvable wind debit"));
    }
    // Compute the smaller balance directly. Subtracting the larger one
    // from the total can erase an otherwise representable small credit.
    let (first, second) = if credits[0] < credits[1] {
        let first = credits[0] * (left / available);
        (first, left - first)
    } else {
        let second = credits[1] * (left / available);
        (left - second, second)
    };
    let velocities = cells.map(|q| scale(units.velocity_m_s, q.velocity()));
    let p = impulse(masses, velocities, scale(units.length_m, apart), cost)?;
    let change = scale(1.0 / (units.mass_kg * units.velocity_m_s), p);
    let mut work = 0.0;
    let mut energy_scale = 0.0;
    let mut result = cells;
    for (k, sign) in [(0, -1.0), (1, 1.0)] {
        let before = cells[k];
        let after = kicked(before, sign, change)?;
        work += after.energy - before.energy;
        energy_scale += before.energy + after.energy;
        result[k] = after;
    }
    // Even a valid SI impulse can disappear in a very large bulk
    // velocity, or when converting back to the stored total energies.
    let wanted = cost / units.mass_kg / units.velocity_m_s.powi(2);
    if !(work > 0.0
        && energy_scale.is_finite()
        && (work - wanted).abs() <= 64.0 * f64::EPSILON * energy_scale)
    {
        return Err(IsmError::InvalidInput("unresolved wind work"));
    }
    Ok((result, [first, second]))
}

fn kicked(mut q: Conserved, sign: f64, change: Vec3) -> Result<Conserved, IsmError> {
    let heat = q.thermal();
    let updated = shift(q.momentum, sign, change);
    if updated == q.momentum {
        return Err(IsmError::InvalidInput("unresolved wind momentum"));
    }
    q.momentum = updated;
    q.energy = heat + 0.5 * dot(q.momentum, q.momentum) / q.mass;
    if !(q.energy.is_finite() && q.thermal() > 0.0) {
        return Err(IsmError::InvalidInput("wind kick thermal energy"));
    }
    Ok(q)
}
