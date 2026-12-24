//! Dyadic owner clocks within a certified Heun face history. All physical
//! face integrals, including the two partial intervals around a contact,
//! are evaluated on the guarded grid. Only cell IDs survive between ledgers.
use super::{PeriodicMhd3, Result};
use crate::moving3::{CellState3, Rates, add, axpy, sub};
use mhd_core::Conservative;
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
    pub pending: Vec<Conservative>,
    pub strides: Vec<u32>,
    pub births: usize,
    pub deaths: usize,
    pub mixed_faces: usize,
    /// Faces born or gone while one of their cells is inside its step.
    pub pending_changes: usize,
}

#[derive(Clone)]
struct Owner {
    id: CellId,
    stride: u32,
    width: f64,
    conserved: Conservative,
    pending: Conservative,
    raw: Vec3,
    chi: f64,
}

#[derive(Clone)]
pub(in crate::moving3) struct EventRegisters {
    rows: Vec<Owner>,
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
        let mut rows = Vec::with_capacity(cells.len());
        for (i, bin) in bins.iter().enumerate() {
            let stride = fine
                .checked_shl(u32::from(top - bin.bin()))
                .ok_or("event stride overflow")?;
            let width = clock.stage(stride)?.elapsed_arg;
            if width > limits[i].1 {
                return Err("event owner stride exceeds ceiling".into());
            }
            rows.push(Owner {
                id: cells[i].generator.id,
                stride,
                width,
                conserved: sim.state[i].conserved,
                pending: [0.; 5],
                raw: sim.staged.raw[i],
                chi: sim.staged.chi[i],
            });
        }
        Ok(Self {
            rows,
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
        if rates.cell_timestep_limits.len() != self.rows.len()
            || self
                .rows
                .iter()
                .zip(&rates.cell_timestep_limits)
                .any(|(r, &limit)| limit.is_nan() || r.width > limit)
        {
            return Err("cell CFL exceeded inside a topology event".into());
        }
        Ok(())
    }

    fn due(&self, r: &Owner) -> bool {
        r.stride == self.fine || self.tick % r.stride == 0
    }

    /// The (nonlocal) screened induction increment is still applied at
    /// every geometry stage. Integrate the local raw A and cleaning scalar
    /// with the owner's predictor and one trapezoid at its own endpoint.
    pub(in crate::moving3) fn stage(
        &self,
        i: usize,
        old: &CellState3,
        delta: &[f64; 8],
        dt: f64,
        next: Option<&Rates>,
    ) -> CellState3 {
        let r = &self.rows[i];
        // Fast cells retain the original Heun arithmetic, including its
        // rounding order. With a single bin the physical trace is unchanged.
        if r.stride == self.fine {
            let (raw, chi) = next.map_or((r.raw, r.chi), |end| {
                (
                    add(r.raw, end.raw[i]).map(|v| 0.5 * v),
                    0.5 * (r.chi + end.chi[i]),
                )
            });
            return CellState3 {
                conserved: std::array::from_fn(|k| old.conserved[k] + delta[k]),
                potential: axpy(old.potential, dt, raw),
                phi: old.phi + dt * chi,
            };
        }
        let mut potential = axpy(old.potential, dt, r.raw);
        let mut phi = old.phi + dt * r.chi;
        if let Some(end) = next.filter(|_| self.due(r)) {
            let half = 0.5 * r.width;
            potential = axpy(potential, half, sub(end.raw[i], r.raw));
            phi += half * (end.chi[i] - r.chi);
        }
        CellState3 {
            conserved: std::array::from_fn(|k| r.conserved[k] + (r.pending[k] + delta[k])),
            potential,
            phi,
        }
    }

    /// Record the actual corrected sweep rows once. Predictor fluxes are
    /// temporary, and must never enter a deferred register.
    pub(in crate::moving3) fn post(&mut self, increments: &[[f64; 8]]) {
        for (r, delta) in self.rows.iter_mut().zip(increments) {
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
        let indices: BTreeMap<_, _> = self.rows.iter().map(|r| (r.id, r.stride)).collect();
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
        for (i, r) in self.rows.iter_mut().enumerate() {
            if sim.geometry().cells()[i].generator.id != r.id
                || add(r.conserved, r.pending) != sim.state[i].conserved
            {
                return Err("event cell register or owner mismatch".into());
            }
            let due = r.stride == self.fine || self.tick % r.stride == 0;
            if due {
                r.conserved = sim.state[i].conserved;
                r.pending = [0.; 5];
                r.raw = sim.staged.raw[i];
                r.chi = sim.staged.chi[i];
            }
            status.committed.push(due);
            status.strides.push(r.stride);
            status.pending.push(r.pending);
        }
        Ok(status)
    }
}
