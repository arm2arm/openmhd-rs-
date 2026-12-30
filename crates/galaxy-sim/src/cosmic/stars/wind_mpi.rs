//! Distributed equivalent of the stable-ID greedy wind launch.
//! Each owner keeps its own credits. The only cell data exchanged are
//! through the gas halo that already covers all incident faces.

use super::{CosmicError, StellarSources, sum};
use crate::{
    gas::{Conserved, Gas},
    system::wind::{self, Launch, State, Units},
    vector::{dot, sub},
    voronoi::WALL,
};
use galaxy_ism::{IsmError, wind::Wind};
use mhd_parallel::peers::{Part, Peers, agree, current, profile::phase};

#[cfg(test)]
mod tests;

const LOST: CosmicError = CosmicError::Setup("lost communication during wind pairing");
const INVALID: CosmicError = CosmicError::Wind(IsmError::InvalidInput("divided wind state"));

fn together<T>(local: Result<T, CosmicError>) -> Result<T, CosmicError> {
    if agree(local.is_ok()) {
        local
    } else {
        Err(local.err().unwrap_or(INVALID))
    }
}

pub(super) fn total(p: &dyn Peers, values: impl Iterator<Item = f64>) -> Result<f64, CosmicError> {
    sum::nonnegative(Some(p), values, LOST, INVALID)
}

struct Funding {
    available: Vec<[f64; 1]>,
    earned: Vec<f64>,
    balances: Vec<f64>,
}

fn fund(
    gas: &Gas,
    state: &State,
    active: &[(usize, f64)],
    units: Units,
) -> Result<Funding, CosmicError> {
    let own = gas.own();
    if state.credits_j.len() != own.len()
        || state.credits_j.iter().any(|&v| !(v >= 0. && v.is_finite()))
        || gas
            .cells
            .iter()
            .any(|c| !(c.mass > 0. && c.mass.is_finite()))
        || [units.mass_kg, units.velocity_m_s, units.length_m]
            .iter()
            .any(|&v| !(v > 0. && v.is_finite()))
    {
        return Err(INVALID);
    }
    let mut available = vec![[0.]; gas.len()];
    let mut earned = Vec::with_capacity(active.len());
    let mut balances = state.credits_j.clone();
    let mut next = own.start;
    for &(i, locked) in active {
        if i < next || i >= own.end || locked <= 0. {
            return Err(INVALID);
        }
        next = i + 1;
        let new = state
            .model
            .credit(StellarSources::original(), locked)
            .map_err(CosmicError::Wind)?;
        let credit = &mut balances[i - own.start];
        *credit += new;
        if !credit.is_finite() {
            return Err(INVALID);
        }
        available[i] = [*credit];
        earned.push(new);
    }
    Ok(Funding {
        available,
        earned,
        balances,
    })
}

// A funded endpoint offers to an unfunded one. When both can initiate,
// the smaller name makes the first possible offer. An existing edge
// never becomes cheaper before it is retired: all pairs are disjoint.
fn orient(gas: &Gas, credits: &[[f64; 1]], i: usize, j: usize) -> [usize; 2] {
    if credits[i][0] > 0. && (credits[j][0] == 0. || gas.name(i) < gas.name(j)) {
        [i, j]
    } else {
        [j, i]
    }
}

fn candidates(
    gas: &Gas,
    credits: &[[f64; 1]],
    model: Wind,
    units: Units,
) -> Result<Vec<Vec<usize>>, CosmicError> {
    let mut rows = Vec::with_capacity(gas.own().len());
    let original = StellarSources::original();
    for i in gas.own() {
        let mut order = Vec::new();
        for &face in gas.mesh.faces_of(i) {
            let face = &gas.mesh.faces[face as usize];
            let j = if face.left as usize == i {
                face.right
            } else {
                face.left
            };
            if j == WALL || j as usize == i {
                continue;
            }
            let j = j as usize;
            let available = credits[i][0] + credits[j][0];
            if available == 0. {
                continue;
            }
            let [first, second] = orient(gas, credits, i, j);
            let mass =
                gas.cells[first].mass * units.mass_kg + gas.cells[second].mass * units.mass_kg;
            let cost = model
                .event_energy(original, mass)
                .map_err(CosmicError::Wind)?;
            if available < cost {
                continue;
            }
            let apart = gas
                .domain
                .nearest_image(sub(gas.center(second), gas.center(first)));
            let distance = dot(apart, apart);
            if !distance.is_finite() {
                return Err(INVALID);
            }
            order.push((gas.name(first), distance.to_bits(), gas.name(second), j));
        }
        // Reverse for constant-time removal from the end. IDs break exact
        // distance ties and repeated periodic faces give only one edge.
        order.sort_unstable_by(|a, b| b.cmp(a));
        order.dedup();
        rows.push(order.into_iter().map(|(_, _, _, j)| j).collect());
    }
    Ok(rows)
}

// The least remaining edge at BOTH endpoints must also win the serial
// scan. All such pairs commute. Remove their endpoints and repeat.
// Every nonempty graph has a global minimum, so stalling is an error.
fn matching(
    p: &dyn Peers,
    part: &Part,
    mut rows: Vec<Vec<usize>>,
) -> Result<Vec<Option<usize>>, CosmicError> {
    let mut taken = vec![[0.]; part.len()];
    let mut choice = vec![[-1.]; part.len()];
    let mut matched = vec![None; part.own().len()];
    loop {
        let mut proposals = 0;
        for (i, row) in part.own().zip(&mut rows) {
            if taken[i][0] != 0. {
                row.clear();
            }
            while row.last().is_some_and(|&j| taken[j][0] != 0.) {
                row.pop();
            }
            choice[i][0] = row.last().map_or(-1., |&j| part.name(j) as f64);
            proposals += i64::from(!row.is_empty());
        }
        if agree(proposals == 0) {
            break;
        }
        phase("wind offers", || part.fill(p, &mut choice)).map_err(|_| LOST)?;
        let mut hits = [0_i64];
        for ((i, row), result) in part.own().zip(&rows).zip(&mut matched) {
            if let Some(&j) = row.last()
                && choice[j][0] == part.name(i) as f64
            {
                *result = Some(j);
                taken[i] = [1.];
                hits[0] += 1;
            }
        }
        p.sum(&mut hits).map_err(|_| LOST)?;
        if hits[0] <= 0 || hits[0] % 2 != 0 {
            return Err(INVALID);
        }
        part.fill(p, &mut taken).map_err(|_| LOST)?;
    }
    Ok(matched)
}

struct Plan {
    updates: Vec<(usize, Conserved)>,
    // Only the initiator's owner accounts for an event.
    launches: Vec<(f64, f64)>,
}

fn plan(
    gas: &Gas,
    funds: &mut Funding,
    matched: Vec<Option<usize>>,
    model: Wind,
    units: Units,
) -> Result<Plan, CosmicError> {
    let mut updates = Vec::new();
    let mut launches = Vec::new();
    let own = gas.own();
    for (i, mate) in own.clone().zip(matched) {
        let Some(j) = mate else { continue };
        let ids = orient(gas, &funds.available, i, j);
        let masses = ids.map(|k| gas.cells[k].mass * units.mass_kg);
        let cost = model
            .event_energy(StellarSources::original(), masses[0] + masses[1])
            .map_err(CosmicError::Wind)?;
        let apart = gas
            .domain
            .nearest_image(sub(gas.center(ids[1]), gas.center(ids[0])));
        let (after, left) = wind::pair(
            ids.map(|k| gas.cells[k]),
            ids.map(|k| funds.available[k][0]),
            masses,
            cost,
            apart,
            units,
        )
        .map_err(CosmicError::Wind)?;
        let side = usize::from(i != ids[0]);
        updates.push((i, after[side]));
        if funds.available[i][0] > 0. {
            funds.balances[i - own.start] = left[side];
        }
        if side == 0 {
            launches.push((masses[0] + masses[1], cost));
        }
    }
    Ok(Plan { updates, launches })
}

pub(super) fn apply(
    gas: &mut Gas,
    state: &mut State,
    active: &[(usize, f64)],
    units: Units,
) -> Result<(Launch, f64), CosmicError> {
    let peers = current().ok_or(LOST)?;
    let p = &*peers;
    let part = gas.part().ok_or(INVALID)?;
    let mut funds = together(fund(gas, state, active, units))?;
    part.fill(p, &mut funds.available).map_err(|_| LOST)?;
    let rows = together(candidates(gas, &funds.available, state.model, units))?;
    let matched = matching(p, part, rows)?;
    let plan = together(plan(gas, &mut funds, matched, state.model, units))?;
    let mut counts = [plan.launches.len() as i64, plan.updates.len() as i64];
    p.sum(&mut counts).map_err(|_| LOST)?;
    if counts[0] * 2 != counts[1] {
        return Err(INVALID);
    }
    let kicked = Launch {
        events: counts[0] as u64,
        launched_kg: total(p, plan.launches.iter().map(|x| x.0))?,
        spent_j: total(p, plan.launches.iter().map(|x| x.1))?,
    };
    let pending = total(p, funds.balances.iter().copied())?;
    let credited = state.credited_j + total(p, funds.earned.into_iter())?;
    let launched = Launch {
        events: state
            .launched
            .events
            .checked_add(kicked.events)
            .ok_or(INVALID)?,
        launched_kg: state.launched.launched_kg + kicked.launched_kg,
        spent_j: state.launched.spent_j + kicked.spent_j,
    };
    if !(credited.is_finite() && launched.launched_kg.is_finite() && launched.spent_j.is_finite()) {
        return Err(INVALID);
    }
    for (i, after) in plan.updates {
        gas.cells[i] = after;
    }
    state.credits_j = funds.balances;
    state.launched = launched;
    state.credited_j = credited;
    gas.refresh();
    Ok((kicked, pending))
}
