//! Rank-local cell clocks on a fixed-incidence moving window. The rollback
//! parent, geometry, face quadratures, and common-time magnetic solve remain
//! replicated. Only the owner predicts and closes a cell. In particular a
//! passive cell is never overwritten by the instantaneous predictor.
use super::*;
use parallel::{
    halo::HaloPlan,
    layout::{Exchange, Layout},
    partition::{Partition, Site},
};

/// A collective session. All ranks call the same methods in the same order.
/// The layout is borrowed so a pending ledger cannot be accidentally used
/// on a different communicator. To change rank count use a native checkpoint.
pub struct DistributedMovingSteps3<'a, L> {
    run: MovingSteps3,
    layout: &'a L,
}

/// Migration counts on the sending rank. A cell can carry accepted flux
/// while its own clock is still waiting for the next local close.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Migration3 {
    pub sent: usize,
    pub sent_pending: usize,
    pub received: usize,
}

#[derive(Debug)]
pub(in super::super) struct CellMap {
    owner: Vec<usize>,
    pub(in super::super) global: Vec<usize>,
    pub(in super::super) slot: Vec<Option<usize>>,
}

// [global ordinal, tick, bin, state(9), pending(6), dA/dt(3), dphi/dt].
// The ordinal addresses the agreed permanent-ID catalogue. Never transport
// a 64-bit entity ID by casting it to a double.
type Row = [f64; 22];

fn pack(h: &Hierarchy, i: usize, s: usize) -> Row {
    let c = h.cells[s];
    let mut row = [0.; 22];
    row[0] = i as f64;
    row[1] = f64::from(h.tick);
    row[2] = f64::from(h.schedule.bins[i]);
    row[3..8].copy_from_slice(&c.conserved);
    row[8..11].copy_from_slice(&c.potential);
    row[11] = c.phi;
    row[12..18].copy_from_slice(&h.pending[s]);
    row[18..21].copy_from_slice(&h.potential_rate[s]);
    row[21] = h.cleaning_rate[s];
    row
}

fn check(h: &Hierarchy, i: usize, row: &Row) -> Result<()> {
    if row[0] != i as f64
        || row[1] != f64::from(h.tick)
        || row[2] != f64::from(h.schedule.bins[i])
        || row[3] <= 0.
        || row[17] != 0.
        || !row.iter().all(|v| v.is_finite())
    {
        return Err("invalid moving cell identity, clock or payload".into());
    }
    Ok(())
}

fn install(h: &mut Hierarchy, rows: &[Row]) {
    h.cells = rows
        .iter()
        .map(|r| CellState3 {
            conserved: r[3..8].try_into().unwrap(),
            potential: r[8..11].try_into().unwrap(),
            phi: r[11],
        })
        .collect();
    h.pending = rows.iter().map(|r| r[12..18].try_into().unwrap()).collect();
    h.potential_rate = rows.iter().map(|r| r[18..21].try_into().unwrap()).collect();
    h.cleaning_rate = rows.iter().map(|r| r[21]).collect();
    // MovingSteps3 admits total energy only.
    h.shocked = vec![false; rows.len()];
}

impl CellMap {
    fn new(t: &Trial, rank: usize, layout: &dyn Exchange, weighted: bool) -> Result<Self> {
        let mesh = t.metric.epoch.support.geometry();
        let domain = mesh.domain();
        let bins = &t.h.schedule.bins;
        if rank >= layout.rank_count().get()
            || bins.len() as u64 > 1 << 53
            || mesh.cells().len() != bins.len()
            || t.sim.dual.is_some()
        {
            return Err("unsupported moving cell layout".into());
        }
        let mut sites = Vec::with_capacity(bins.len());
        for (i, c) in mesh.cells().iter().enumerate() {
            if c.generator.id != t.sim.geometry().cells()[i].generator.id {
                return Err("moving ledger lost its permanent cell order".into());
            }
            sites.push(Site {
                id: c.generator.id.entity(),
                position: c.generator.position,
                // Face solves have a separate partition. Here charge only
                // the scheduled cell closes in one complete macro interval.
                weight: if weighted { 1 << bins[i] } else { 1 },
            });
        }
        let parts = Partition::with_curve(
            &sites,
            domain.anchor,
            domain.width,
            layout.rank_count(),
            layout.rank_curve(),
        )?;
        let owner = sites
            .iter()
            .map(|s| parts.owner(s.id))
            .collect::<std::result::Result<Vec<_>, _>>()?;
        let mut global = Vec::new();
        let mut slot = vec![None; owner.len()];
        let mut catalogue = Encoder::new();
        for (i, &r) in owner.iter().enumerate() {
            catalogue.u64(sites[i].id.namespace());
            catalogue.u64(sites[i].id.counter());
            catalogue.usize(r);
            catalogue.u64(u64::from(bins[i]));
            if r == rank {
                slot[i] = Some(global.len());
                global.push(i);
            }
        }
        layout.agree_bytes(&mhd_io::digest(&[&catalogue.finish()]))?;
        Ok(Self {
            owner,
            global,
            slot,
        })
    }

    /// Communicate the predicted state for the still-global closure and
    /// just the five posted totals for the ID-ordered budget. No passive
    /// time derivatives or unconsumed registers are gathered here.
    pub(in super::super) fn predict(
        &self,
        layout: &dyn Exchange,
        h: &Hierarchy,
        tick: u32,
        cells: &[CellState3],
    ) -> Result<(Vec<CellState3>, Conservative)> {
        let packets = layout.exchange(&self.owner, &|i| {
            let s = self.slot[i].ok_or("predictor requested from non-owner")?;
            let c = cells[s];
            let posted: Conservative =
                std::array::from_fn(|k| h.cells[s].conserved[k] + h.pending[s][k]);
            if tick % (h.clock.ticks() >> h.schedule.bins[i]) == 0 && posted != c.conserved {
                return Err("due moving owner still has an open face".into());
            }
            let mut w = Encoder::new();
            w.usize(i);
            w.u64(u64::from(tick));
            w.floats(&c.conserved);
            w.floats(&c.potential);
            w.float(c.phi);
            w.floats(&posted);
            Ok(w.finish())
        })?;
        if packets.len() != self.owner.len() {
            return Err("incomplete moving predictor".into());
        }
        let mut shadow = Vec::with_capacity(packets.len());
        let mut total = [0.; 5];
        for (i, bytes) in packets.iter().enumerate() {
            let mut r = Decoder::new(bytes);
            if r.usize()? != i || r.u64()? != u64::from(tick) {
                return Err("incorrect moving predictor identity or time".into());
            }
            let state = CellState3 {
                conserved: r.floats()?,
                potential: r.floats()?,
                phi: r.float()?,
            };
            let posted: Conservative = r.floats()?;
            r.finish()?;
            if !state
                .conserved
                .iter()
                .chain(&state.potential)
                .chain(&posted)
                .all(|x| x.is_finite())
                || !state.phi.is_finite()
            {
                return Err("nonfinite moving predictor".into());
            }
            shadow.push(state);
            total = add(total, posted);
        }
        Ok((shadow, total))
    }

    pub(super) fn checkpoint(&self, layout: &dyn Exchange, h: &Hierarchy) -> Result<Hierarchy> {
        let packets = layout.exchange(&self.owner, &|i| {
            let s = self.slot[i].ok_or("checkpoint requested from non-owner")?;
            let mut w = Encoder::new();
            w.floats(&pack(h, i, s));
            Ok(w.finish())
        })?;
        if packets.len() != self.owner.len() {
            return Err("incomplete moving checkpoint".into());
        }
        let mut rows = Vec::with_capacity(packets.len());
        for (i, bytes) in packets.iter().enumerate() {
            let mut r = Decoder::new(bytes);
            let row = r.floats()?;
            r.finish()?;
            check(h, i, &row)?;
            rows.push(row);
        }
        let mut full = h.clone();
        install(&mut full, &rows);
        Ok(full)
    }
}

impl Trial {
    pub(super) fn distribute(&mut self, rank: usize, layout: &dyn Exchange) -> Result<()> {
        let map = CellMap::new(self, rank, layout, false)?;
        let rows: Vec<_> = map.global.iter().map(|&i| pack(&self.h, i, i)).collect();
        install(&mut self.h, &rows);
        self.map = Some(map);
        Ok(())
    }
}

impl MovingSteps3 {
    /// Enter owner-local subcycling from a synchronized state or a verified
    /// native pending restart. Every rank must supply the same initial bytes.
    pub fn distribute<L: Layout>(mut self, layout: &L) -> Result<DistributedMovingSteps3<'_, L>> {
        layout.agree(&mhd_io::digest(&[&self.checkpoint_bytes(&[])?]))?;
        if let Some(t) = &mut self.active {
            t.distribute(layout.rank(), layout)?;
        }
        Ok(DistributedMovingSteps3 { run: self, layout })
    }
}

impl<L: Layout> DistributedMovingSteps3<'_, L> {
    pub fn is_finished(&self) -> bool {
        self.run.is_finished()
    }

    /// Number of cell records in the local, in-flight ledger. Zero at
    /// synchronization and on ranks without cell work.
    pub fn local_cells(&self) -> usize {
        self.run.active.as_ref().map_or(0, |t| t.h.cells.len())
    }

    pub fn local_pending_cells(&self) -> usize {
        self.run.pending_cells()
    }

    pub fn advance(&mut self) -> Result<MovingEvent3> {
        self.run
            .advance_inner(Some(self.layout), None, Some(self.layout.rank()))
    }

    /// Repartition in the current chart by dyadic update frequency. Pack
    /// the old state and all unresolved updates together. The old ledger
    /// remains authoritative until every recipient accepts its complete set.
    pub fn rebalance(&mut self) -> Result<Migration3> {
        let t = self
            .run
            .active
            .as_mut()
            .ok_or("rebalance requires an open moving window")?;
        let old = t.map.as_ref().ok_or("missing moving ledger owners")?;
        let rank = self.layout.rank();
        let next = CellMap::new(t, rank, self.layout, true)?;
        let plan = HaloPlan::new(old.owner.clone(), next.owner.iter().copied().enumerate())?;
        let incoming = self.layout.halo_rows("moving-ledger", &plan, |i| {
            let s = old.slot[i].ok_or("migration requested from non-owner")?;
            Ok(pack(&t.h, i, s))
        })?;
        let checked = (|| -> Result<Vec<Row>> {
            if incoming.len() != next.global.len() {
                return Err("incomplete moving owner migration".into());
            }
            next.global
                .iter()
                .map(|&i| {
                    let row = incoming.get(&i).ok_or("missing moving owner")?;
                    check(&t.h, i, row)?;
                    Ok(*row)
                })
                .collect()
        })();
        self.layout.agree(&[u8::from(checked.is_ok())])?;
        let rows = checked?;
        let mut report = Migration3::default();
        for (s, &i) in old.global.iter().enumerate() {
            if next.owner[i] != rank {
                report.sent += 1;
                report.sent_pending += usize::from(t.h.pending[s].iter().any(|&x| x != 0.));
            }
        }
        report.received = next
            .global
            .iter()
            .filter(|&&i| old.owner[i] != rank)
            .count();
        install(&mut t.h, &rows);
        t.map = Some(next);
        Ok(report)
    }

    /// Explicit validation / output boundary. Preserve the existing native
    /// restart format, including its replay check and layout independence.
    pub fn checkpoint_bytes(&self, metadata: &[u8]) -> Result<Vec<u8>> {
        let bytes = self.run.checkpoint_inner(metadata, Some(self.layout))?;
        self.layout.agree(&mhd_io::digest(&[&bytes]))?;
        Ok(bytes)
    }
}
