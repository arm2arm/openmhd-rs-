//! Dyadic owner clocks within a certified Heun face history. All physical
//! face integrals, including the two partial intervals around a contact,
//! are evaluated on the guarded grid. Only cell IDs survive between ledgers.
use super::{PeriodicMhd3, Result};
use crate::moving3::{CellState3, Rates, add, axpy, sub};
use mhd_core::Conservative;
use moving_mesh::parallel::{
    self,
    partition::{Curve, Partition, Site},
    peers::{self, Peers, Words},
};
use moving_mesh::three_d::{
    FaceKey3, Vec3,
    kinetic::clock::{DyadicClock3, HeunInterval3},
    operator_mesh::CellId,
};
use std::collections::{BTreeMap, BTreeSet};
use std::sync::Arc;

/// A common-time state is a prediction until its owner's bin closes.
/// Rows follow the stable generator order of the event parent.
#[derive(Clone, Debug)]
pub struct EventClockStep3 {
    pub committed: Vec<bool>,
    /// Zero for the cells of other ranks.
    pub pending: Vec<Conservative>,
    pub strides: Vec<u32>,
    pub births: usize,
    pub deaths: usize,
    pub mixed_faces: usize,
    /// Faces born or gone while one of their cells is inside its step.
    pub pending_changes: usize,
}

/// Cells that this rank gave away, those of them that held fluxes, and cells
/// that it received.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct CellHandover3 {
    pub sent: usize,
    pub waiting: usize,
    pub received: usize,
}

/// The clock of one cell. Every rank knows all of them.
#[derive(Clone)]
struct Slot {
    id: CellId,
    stride: u32,
    width: f64,
}

/// What a cell carries through its own step.
#[derive(Clone)]
struct Ledger {
    conserved: Conservative,
    pending: Conservative,
    raw: Vec3,
    chi: f64,
}

#[derive(Clone)]
pub(in crate::moving3) struct EventRegisters {
    slots: Vec<Slot>,
    /// Only the cells of this rank have one.
    rows: Vec<Option<Ledger>>,
    owner: Vec<usize>,
    peers: Option<Arc<dyn Peers>>,
    rank: usize,
    fine: u32,
    tick: u32,
}

/// Neighbours met on the way whose clocks differ by more than two to one.
#[derive(Debug)]
pub(super) struct UnmatchedClocks(pub BTreeSet<[CellId; 2]>);

impl std::fmt::Display for UnmatchedClocks {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "new neighbour violates the 2:1 clock limit")
    }
}

impl std::error::Error for UnmatchedClocks {}

/// The two owners of a periodic face.
pub(super) fn owners(key: FaceKey3) -> Result<[CellId; 2]> {
    match key {
        FaceKey3::Interior { lo, hi, .. } => Ok([lo, hi]),
        _ => Err("nonperiodic event face".into()),
    }
}

impl EventRegisters {
    /// `contacts` are the neighbours that the path adds to those at its start.
    /// Peers of the calling thread share the cells among them.
    pub(super) fn new(
        sim: &PeriodicMhd3,
        clock: DyadicClock3,
        level: u8,
        caps: &[f64],
        contacts: impl IntoIterator<Item = [CellId; 2]>,
    ) -> Result<Self> {
        if sim.dual.is_some()
            || sim.epoch.translation.is_some()
            || caps.len() != sim.state.len()
            || caps.iter().any(|&v| v.is_nan() || v <= 0.)
        {
            return Err(
                "event clocks require total energy, one chart and positive cell ceilings".into(),
            );
        }
        if sim.geometry().near().is_some() {
            return Err("event clocks require all faces".into());
        }
        let fine = clock
            .ticks()
            .checked_shr(u32::from(level))
            .filter(|&v| v > 0)
            .ok_or("unrepresentable event clock level")?;
        let cells = sim.geometry().cells();
        let indices: BTreeMap<_, _> = cells
            .iter()
            .enumerate()
            .map(|(i, c)| (c.generator.id, i))
            .collect();
        // Limit on the whole path, including a contact absent at both ends.
        let mut edges = BTreeSet::new();
        let start = sim.geometry().faces().iter().map(|f| owners(f.key));
        for pair in start.chain(contacts.into_iter().map(Ok)) {
            let [lo, hi] = pair?;
            edges.insert([
                *indices.get(&lo).ok_or("unknown event owner")?,
                *indices.get(&hi).ok_or("unknown event neighbour")?,
            ]);
        }
        let duration = clock.stage(clock.ticks())?.elapsed_arg;
        let limits: Vec<_> = cells
            .iter()
            .zip(caps)
            .zip(&sim.staged.cell_timestep_limits)
            .map(|((c, &cap), &limit)| {
                (
                    c.generator.id.entity(),
                    cap.min(0.875 * limit).min(duration),
                )
            })
            .collect();
        let mut width = duration;
        let min = limits.iter().map(|x| x.1).fold(duration, f64::min);
        if clock.stage(fine)?.elapsed_arg > min {
            return Err("finest nominal event step exceeds a cell ceiling".into());
        }
        while width > 8. * min {
            width *= 0.5;
        }
        let bins = moving_mesh::parallel::time_bins::dyadic_work(
            width,
            3,
            &limits,
            &edges.into_iter().collect::<Vec<_>>(),
        )?;
        let top = bins
            .iter()
            .map(|x| x.bin())
            .max()
            .ok_or("empty event schedule")?;
        let mut slots = Vec::with_capacity(cells.len());
        for (i, bin) in bins.iter().enumerate() {
            let stride = fine
                .checked_shl(u32::from(top - bin.bin()))
                .ok_or("event stride overflow")?;
            let width = clock.stage(stride)?.elapsed_arg;
            if width > limits[i].1 {
                return Err("event owner stride exceeds ceiling".into());
            }
            slots.push(Slot {
                id: cells[i].generator.id,
                stride,
                width,
            });
        }
        let peers = peers::current().filter(|p| p.size() > 1);
        let rank = peers.as_ref().map_or(0, |p| p.rank());
        let owner = match &peers {
            Some(p) => owners_by(sim, p.size(), |_| 1)?,
            None => vec![0; slots.len()],
        };
        let rows = owner
            .iter()
            .enumerate()
            .map(|(i, &r)| {
                (r == rank).then(|| Ledger {
                    conserved: sim.state[i].conserved,
                    pending: [0.; 5],
                    raw: sim.staged.raw[i],
                    chi: sim.staged.chi[i],
                })
            })
            .collect();
        Ok(Self {
            slots,
            rows,
            owner,
            peers,
            rank,
            fine,
            tick: 0,
        })
    }

    pub(super) fn begin(&mut self, interval: HeunInterval3, sim: &PeriodicMhd3) -> Result<()> {
        if self.tick != interval.begin.tick
            || interval.end.tick <= self.tick
            || self.tick / self.fine != (interval.end.tick - 1) / self.fine
        {
            return Err("event clock skipped a nominal face interval".into());
        }
        self.check_cfl(&sim.staged)?;
        self.tick = interval.end.tick;
        Ok(())
    }

    pub(in crate::moving3) fn check_cfl(&self, rates: &Rates) -> Result<()> {
        if rates.cell_timestep_limits.len() != self.slots.len()
            || self
                .slots
                .iter()
                .zip(&rates.cell_timestep_limits)
                .any(|(r, &limit)| limit.is_nan() || r.width > limit)
        {
            return Err("cell CFL exceeded inside a topology event".into());
        }
        Ok(())
    }

    fn due(&self, r: &Slot) -> bool {
        r.stride == self.fine || self.tick.is_multiple_of(r.stride)
    }

    /// The (nonlocal) screened induction increment is still applied at
    /// every geometry stage. Integrate the local raw A and cleaning scalar
    /// with the owner's predictor and one trapezoid at its own endpoint.
    fn stage(
        &self,
        i: usize,
        old: &CellState3,
        delta: &[f64; 8],
        dt: f64,
        next: Option<&Rates>,
    ) -> std::result::Result<CellState3, String> {
        let slot = &self.slots[i];
        let r = self.rows[i]
            .as_ref()
            .ok_or("cell belongs to another rank")?;
        // Fast cells retain the original Heun arithmetic, including its
        // rounding order. With a single bin the physical trace is unchanged.
        if slot.stride == self.fine {
            let (raw, chi) = next.map_or((r.raw, r.chi), |end| {
                (
                    add(r.raw, end.raw[i]).map(|v| 0.5 * v),
                    0.5 * (r.chi + end.chi[i]),
                )
            });
            return Ok(CellState3 {
                conserved: std::array::from_fn(|k| old.conserved[k] + delta[k]),
                potential: axpy(old.potential, dt, raw),
                phi: old.phi + dt * chi,
            });
        }
        let mut potential = axpy(old.potential, dt, r.raw);
        let mut phi = old.phi + dt * r.chi;
        if let Some(end) = next.filter(|_| self.due(slot)) {
            let half = 0.5 * slot.width;
            potential = axpy(potential, half, sub(end.raw[i], r.raw));
            phi += half * (end.chi[i] - r.chi);
        }
        Ok(CellState3 {
            conserved: std::array::from_fn(|k| r.conserved[k] + (r.pending[k] + delta[k])),
            potential,
            phi,
        })
    }

    /// All cells at the end of a stage. Each rank computes its own and
    /// receives the others.
    pub(in crate::moving3) fn stages(
        &self,
        old: &[CellState3],
        increments: &[[f64; 8]],
        dt: f64,
        next: Option<&Rates>,
    ) -> Result<Vec<CellState3>> {
        let one = |i: usize| self.stage(i, &old[i], &increments[i], dt, next);
        let Some(peers) = &self.peers else {
            return Ok(parallel::try_map(old.len(), one)?);
        };
        let own = |r: usize| -> Vec<usize> {
            let all = self.owner.iter().enumerate();
            all.filter(|x| *x.1 == r).map(|x| x.0).collect()
        };
        let mine = own(self.rank);
        let cells = parallel::try_map(mine.len(), |k| one(mine[k]))?;
        let message = cells.iter().flat_map(|c| {
            let [a, b, c] = [&c.conserved[..], &c.potential, std::slice::from_ref(&c.phi)];
            [a, b, c].concat()
        });
        let messages = peers::share(&**peers, message.collect())?;
        let mut all = old.to_vec();
        for (r, message) in messages.iter().enumerate() {
            let cells = own(r);
            let mut words = Words::new(message);
            for i in cells {
                all[i] = CellState3 {
                    conserved: words.floats().ok_or("missing cell state")?,
                    potential: words.floats().ok_or("missing cell state")?,
                    phi: words.float().ok_or("missing cell state")?,
                };
            }
        }
        Ok(all)
    }

    /// Divide the cells again, now by the number of steps each one takes, and
    /// hand the ledgers over. A slower cell takes its collected fluxes along.
    pub(super) fn rebalance(&mut self, sim: &PeriodicMhd3) -> Result<CellHandover3> {
        let mut report = CellHandover3::default();
        let Some(peers) = self.peers.clone() else {
            return Ok(report);
        };
        let top = self.slots.iter().map(|s| s.stride).max().unwrap_or(1);
        let next = owners_by(sim, peers.size(), |i| u64::from(top / self.slots[i].stride))?;
        let mut out = vec![Vec::new(); peers.size()];
        for (i, &to) in next.iter().enumerate() {
            if let Some(row) = self.rows[i].take_if(|_| to != self.rank) {
                report.sent += 1;
                report.waiting += usize::from(row.pending.iter().any(|&x| x != 0.));
                out[to].push(i as f64);
                out[to].extend(row.conserved);
                out[to].extend(row.pending);
                out[to].extend(row.raw);
                out[to].push(row.chi);
            }
        }
        for (from, message) in peers::exchange_sized(&*peers, out)?.iter().enumerate() {
            let mut words = Words::new(message);
            while let Some(i) = words.index() {
                if next.get(i) != Some(&self.rank) || self.owner[i] != from {
                    return Err("cell ledger sent to the wrong rank".into());
                }
                self.rows[i] = Some(Ledger {
                    conserved: words.floats().ok_or("short cell ledger")?,
                    pending: words.floats().ok_or("short cell ledger")?,
                    raw: words.floats().ok_or("short cell ledger")?,
                    chi: words.float().ok_or("short cell ledger")?,
                });
                report.received += 1;
            }
        }
        let mut rows = next.iter().zip(&self.rows);
        if !rows.all(|(&r, row)| (r == self.rank) == row.is_some()) {
            return Err("cell ledger is missing".into());
        }
        self.owner = next;
        Ok(report)
    }

    /// Record the actual corrected sweep rows once. Predictor fluxes are
    /// temporary, and must never enter a deferred register.
    pub(in crate::moving3) fn post(&mut self, increments: &[[f64; 8]]) {
        for (r, delta) in self.rows.iter_mut().zip(increments) {
            let Some(r) = r else { continue };
            for (p, d) in r.pending.iter_mut().zip(delta) {
                *p += d;
            }
        }
    }

    pub(super) fn finish(
        &mut self,
        sim: &PeriodicMhd3,
        step: &super::EventStep3,
    ) -> Result<EventClockStep3> {
        let mut status = EventClockStep3 {
            committed: Vec::new(),
            pending: Vec::new(),
            strides: Vec::new(),
            births: 0,
            deaths: 0,
            mixed_faces: 0,
            pending_changes: 0,
        };
        let indices: BTreeMap<_, _> = self.slots.iter().map(|r| (r.id, r.stride)).collect();
        let mut unmatched = BTreeSet::new();
        for (&key, face) in step.ledger.faces() {
            let [lo, hi] = &owners(key)?;
            let a = *indices.get(lo).ok_or("unknown left event owner")?;
            let b = *indices.get(hi).ok_or("unknown right event owner")?;
            if a.max(b) > 2 * a.min(b) {
                unmatched.insert([*lo, *hi]);
            }
            status.mixed_faces += usize::from(a != b);
            let birth = face.old.area == 0. && face.predictor.area > 0.;
            let death = face.old.area > 0. && face.predictor.area == 0.;
            status.births += usize::from(birth);
            status.deaths += usize::from(death);
            let waits = a.max(b) != self.fine && !self.tick.is_multiple_of(a.max(b));
            status.pending_changes += usize::from((birth || death) && waits);
        }
        if !unmatched.is_empty() {
            return Err(Box::new(UnmatchedClocks(unmatched)));
        }
        for (i, slot) in self.slots.iter().enumerate() {
            let due = self.due(slot);
            let mut pending = [0.; 5];
            if sim.geometry().cells()[i].generator.id != slot.id {
                return Err("event cell register or owner mismatch".into());
            }
            if let Some(r) = &mut self.rows[i] {
                if add(r.conserved, r.pending) != sim.state[i].conserved {
                    return Err("event cell register or owner mismatch".into());
                }
                if due {
                    r.conserved = sim.state[i].conserved;
                    r.pending = [0.; 5];
                    r.raw = sim.staged.raw[i];
                    r.chi = sim.staged.chi[i];
                }
                pending = r.pending;
            }
            status.committed.push(due);
            status.strides.push(slot.stride);
            status.pending.push(pending);
        }
        Ok(status)
    }
}

/// Rank of each cell along the Peano-Hilbert curve, for equal sums of `work`.
fn owners_by(sim: &PeriodicMhd3, ranks: usize, work: impl Fn(usize) -> u64) -> Result<Vec<usize>> {
    let g = sim.geometry();
    let sites: Vec<_> = g
        .cells()
        .iter()
        .enumerate()
        .map(|(i, c)| Site {
            id: c.generator.id.entity(),
            position: c.generator.position,
            weight: work(i),
        })
        .collect();
    let domain = g.domain();
    let parts = Partition::with_curve(
        &sites,
        domain.anchor,
        domain.width,
        ranks.try_into()?,
        Curve::PeanoHilbert,
    )?;
    Ok(sites
        .iter()
        .map(|s| parts.owner(s.id))
        .collect::<std::result::Result<Vec<_>, _>>()?)
}
