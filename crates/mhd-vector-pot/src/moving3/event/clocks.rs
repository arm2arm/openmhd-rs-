//! Dyadic owner clocks within a certified Heun face history. All physical
//! face integrals, including the two partial intervals around a contact,
//! are evaluated on the guarded grid. Only cell IDs survive between ledgers.
use super::{PeriodicMhd3, Result, SampledRanks3};
use crate::moving3::{CellState3, Rates, add, axpy, local_steps::Migration3, sub};
use mhd_core::Conservative;
use moving_mesh::parallel::{
    self,
    layout::Exchange,
    partition::{Partition, Site},
};
use moving_mesh::three_d::{
    FaceKey3, Vec3,
    kinetic::clock::{DyadicClock3, HeunInterval3},
    operator_mesh::CellId,
};
use std::collections::{BTreeMap, BTreeSet};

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
    pub(super) fn new(
        sim: &PeriodicMhd3,
        clock: DyadicClock3,
        level: u8,
        caps: &[f64],
        contacts: impl IntoIterator<Item = [CellId; 2]>,
        ranks: Option<SampledRanks3<'_>>,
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
        let (owner, rank) = match ranks {
            Some(r) => (owners_by(sim, r.layout, |_| 1)?, r.rank),
            None => (vec![0; slots.len()], 0),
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
        r.stride == self.fine || self.tick % r.stride == 0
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
        layout: Option<&dyn Exchange>,
    ) -> Result<Vec<CellState3>> {
        let one = |i: usize| self.stage(i, &old[i], &increments[i], dt, next);
        let Some(layout) = layout else {
            let cells = parallel::map(old.len(), one);
            return Ok(cells
                .into_iter()
                .collect::<std::result::Result<Vec<_>, _>>()?);
        };
        let packets = layout.exchange(&self.owner, &|i| {
            let c = one(i)?;
            let mut out = mhd_io::Encoder::new();
            out.floats(&c.conserved);
            out.floats(&c.potential);
            out.float(c.phi);
            Ok(out.finish())
        })?;
        packets
            .iter()
            .map(|bytes| {
                let v: [f64; 9] = floats(bytes)?;
                Ok(CellState3 {
                    conserved: std::array::from_fn(|k| v[k]),
                    potential: std::array::from_fn(|k| v[5 + k]),
                    phi: v[8],
                })
            })
            .collect()
    }

    /// Divide the cells again, now by the number of steps each one takes, and
    /// hand the ledgers over. A slower cell takes its collected fluxes along.
    pub(super) fn rebalance(
        &mut self,
        sim: &PeriodicMhd3,
        layout: &dyn Exchange,
    ) -> Result<Migration3> {
        let top = self.slots.iter().map(|s| s.stride).max().unwrap_or(1);
        let next = owners_by(sim, layout, |i| u64::from(top / self.slots[i].stride))?;
        let mut report = Migration3::default();
        let mut out = vec![Vec::new(); layout.rank_count().get()];
        for (i, &to) in next.iter().enumerate() {
            if let Some(row) = self.rows[i].take_if(|_| to != self.rank) {
                report.sent += 1;
                report.sent_pending += usize::from(row.pending.iter().any(|&x| x != 0.));
                out[to].extend((i as u64).to_le_bytes());
                let values = [&row.conserved[..], &row.pending, &row.raw, &[row.chi]].concat();
                out[to].extend(values.iter().flat_map(|x| x.to_le_bytes()));
            }
        }
        let packets = if out.len() > 1 {
            layout.direct_messages(&out)?
        } else {
            Vec::new()
        };
        let mut install = || -> Result<()> {
            for (from, bytes) in packets.iter().enumerate() {
                for row in bytes.chunks(8 * 15) {
                    let (index, values) = row.split_at_checked(8).ok_or("short cell ledger")?;
                    let i = u64::from_le_bytes(index.try_into()?) as usize;
                    let v: [f64; 14] = floats(values)?;
                    if next.get(i) != Some(&self.rank)
                        || self.owner[i] != from
                        || self.rows[i].is_some()
                    {
                        return Err("cell ledger sent to the wrong rank".into());
                    }
                    self.rows[i] = Some(Ledger {
                        conserved: std::array::from_fn(|k| v[k]),
                        pending: std::array::from_fn(|k| v[5 + k]),
                        raw: std::array::from_fn(|k| v[10 + k]),
                        chi: v[13],
                    });
                    report.received += 1;
                }
            }
            let complete = next
                .iter()
                .zip(&self.rows)
                .all(|(&r, row)| (r == self.rank) == row.is_some());
            complete
                .then_some(())
                .ok_or("cell ledger is missing".into())
        };
        let result = install();
        layout.agree_bytes(&[u8::from(result.is_ok())])?;
        result?;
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
            let waits = a.max(b) != self.fine && self.tick % a.max(b) != 0;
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

fn floats<const N: usize>(bytes: &[u8]) -> Result<[f64; N]> {
    if bytes.len() != 8 * N {
        return Err("wrong length of a cell record".into());
    }
    let mut out = [0.; N];
    for (x, b) in out.iter_mut().zip(bytes.chunks_exact(8)) {
        *x = f64::from_le_bytes(b.try_into()?);
    }
    Ok(out)
}

/// Rank of each cell along the curve of the layout, for equal sums of `work`.
fn owners_by(
    sim: &PeriodicMhd3,
    layout: &dyn Exchange,
    work: impl Fn(usize) -> u64,
) -> Result<Vec<usize>> {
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
        layout.rank_count(),
        layout.rank_curve(),
    )?;
    Ok(sites
        .iter()
        .map(|s| parts.owner(s.id))
        .collect::<std::result::Result<Vec<_>, _>>()?)
}
