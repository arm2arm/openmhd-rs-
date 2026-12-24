//! Rank-local cell clocks on a fixed-incidence moving window. Geometry
//! remains replicated. Owner-local rollback is optional. The mixed magnetic solve
//! can use the same local ownership as the cell ledger. Only the owner predicts and closes a cell. In particular a
//! passive cell is never overwritten by the instantaneous predictor.
use super::*;
mod balance;
mod close;
mod field;
mod history;
mod output;
mod predict;
mod restart;
mod rollback;
mod subscriptions;
use balance::Charge;
pub(super) use balance::Placement;
pub use balance::{BalancePolicy3, BalanceReport3};
use parallel::{
    halo::{HaloPlan, HaloRows, RowRoutes},
    layout::{Exchange, Layout},
    partition::{Partition, Site},
};
pub use restart::MovingRestartProfile3;
pub(super) use rollback::Parent;
use stage::routing::{CellPlan, Delivery, Incident, Transport};

#[derive(Clone, Copy, PartialEq, Eq)]
enum Sweeps {
    Volumes,
    Incident,
    Columns,
    OwnerLloyd,
    PartitionedMean,
    PartitionedGas,
}
impl Sweeps {
    fn columns(self) -> bool {
        !matches!(self, Self::Volumes | Self::Incident)
    }
    fn owner_lloyd(self) -> bool {
        matches!(
            self,
            Self::OwnerLloyd | Self::PartitionedMean | Self::PartitionedGas
        )
    }
    fn split_mean(self) -> bool {
        matches!(self, Self::PartitionedMean | Self::PartitionedGas)
    }
}
type SweepAdapter<L> = (fn(&L) -> &dyn metric::SweepTransport, Sweeps);

/// A collective session. All ranks call the same methods in the same order.
/// The layout is borrowed so a pending ledger cannot be accidentally used
/// on a different communicator. To change rank count use a native checkpoint.
pub struct DistributedMovingSteps3<'a, L, const LOCAL: bool = false> {
    run: MovingSteps3,
    layout: &'a L,
    placement: Placement,
    lloyd_close: bool,
    incident_close: bool,
    replay_planes: bool,
    owner_parent: bool,
    stencil_open: bool,
    compact_columns: bool,
    writer_rates: bool,
    owner_gas_close: bool,
    owner_close_matrix: bool,
    owner_close_field: bool,
    closing_samples: ClosingSamples,
    tight_path: bool,
    path_halo: bool,
    cap_clock: bool,
    sweep_transport: Option<SweepAdapter<L>>,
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
    pub(in super::super) owner: Vec<usize>,
    pub(in super::super) incident: Option<Incident>,
    pub(super) ids: [u8; 32],
    decision: Option<BalanceReport3>,
    pub(in super::super) committed: usize,
    pub(in super::super) global: Vec<usize>,
    pub(in super::super) slot: parallel::ordinals::OrdinalIndex,
}

// [global ordinal, tick, bin, state(9), pending(6), dA/dt(3), dphi/dt].
// The ordinal addresses the agreed permanent-ID catalogue. Never transport
// a 64-bit entity ID by casting it to a double.
type Row = [f64; 22];

/// A ledger row moves to one successor or one checkpoint writer. Stream
/// the source ordinals, retaining peer lists only on direct transports.
/// Other layouts keep the independent dense plan.
fn to_one<const N: usize>(
    layout: &impl Layout,
    stage: &str,
    sources: impl Iterator<Item = usize>,
    receiver: impl Fn(usize) -> usize,
    compute: impl Fn(usize) -> std::result::Result<[f64; N], String> + Sync + Send,
) -> Result<HaloRows<N>> {
    if layout.local_face_routes() {
        let jobs = sources.enumerate().map(|(i, r)| (r, [receiver(i); 2]));
        let plan = RowRoutes::new(layout.rank(), layout.ranks().get(), jobs);
        layout.agree(&[u8::from(plan.is_ok())])?;
        Ok(layout.face_rows(stage, &plan?, compute)?)
    } else {
        let owners: Vec<_> = sources.collect();
        let count = owners.len();
        let plan = HaloPlan::new(owners, (0..count).map(|i| (i, receiver(i))))?;
        Ok(layout.halo_rows(stage, &plan, compute)?)
    }
}

/// Bind the ordered set of per-owner digests to the exact bytes each
/// producer supplied. An empty rank has a contribution of its own.
fn owner_digests(
    layout: &(impl Exchange + ?Sized),
    rank: usize,
    hash: [u8; 32],
) -> Result<Vec<[u8; 32]>> {
    let ranks: Vec<_> = (0..layout.rank_count().get()).collect();
    let packets = layout.exchange(&ranks, &|_| Ok(hash.to_vec()))?;
    let checked = (|| -> Result<Vec<[u8; 32]>> {
        if packets.len() != ranks.len()
            || packets.get(rank).map(Vec::as_slice) != Some(hash.as_slice())
        {
            return Err("unmatched closing owner digest".into());
        }
        packets
            .iter()
            .map(|p| Ok(p.as_slice().try_into()?))
            .collect()
    })();
    let key = checked
        .as_ref()
        .map(|v| mhd_io::digest(&[v.as_flattened()]));
    layout.agree_bytes(key.as_ref().map_or(&[][..], |v| &v[..]))?;
    checked
}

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
    pub(super) fn previous(ids: [u8; 32], owners: &[usize], indices: &[usize]) -> Result<Self> {
        let slot = parallel::ordinals::OrdinalIndex::new(indices, owners.len())
            .ok_or("invalid previous cell ordinals")?;
        Ok(Self {
            owner: owners.to_vec(),
            incident: None,
            ids,
            decision: None,
            committed: 0,
            global: indices.to_vec(),
            slot,
        })
    }

    fn migrate_cells(&self, layout: &impl Layout, h: &Hierarchy, next: &Self) -> Result<Vec<Row>> {
        let incoming = to_one(
            layout,
            "moving-ledger",
            self.owner.iter().copied(),
            |i| next.owner[i],
            |i| {
                let s = self
                    .slot
                    .get(i)
                    .ok_or("migration requested from non-owner")?;
                Ok(pack(h, i, s))
            },
        )?;
        let checked = (|| -> Result<Vec<Row>> {
            if incoming.len() != next.global.len() {
                return Err("incomplete moving owner migration".into());
            }
            next.global
                .iter()
                .map(|&i| {
                    let row = incoming.get(&i).ok_or("missing moving owner")?;
                    check(h, i, row)?;
                    Ok(*row)
                })
                .collect()
        })();
        layout.agree(&[u8::from(checked.is_ok())])?;
        checked
    }

    pub(in super::super) fn open_cells(
        &self,
        layout: &impl Layout,
        h: &mut Hierarchy,
        next: &Self,
    ) -> Result<()> {
        if self.owner != next.owner {
            let rows = self.migrate_cells(layout, h, next)?;
            install(h, &rows);
        }
        Ok(())
    }

    fn new(
        t: &Trial,
        rank: usize,
        layout: &dyn Exchange,
        charge: Option<Charge>,
        routed: bool,
        placement: Option<&Placement>,
    ) -> Result<Self> {
        // A retained endpoint has no replicated cell geometry. A manual
        // repartition uses the same lifted drift as the last accepted tick.
        let path = &t.start.origin.path;
        let domain = path.domain();
        let advanced;
        let cloud = if t.h.tick == 0 {
            path.sites()
        } else {
            advanced = path.endpoints(t.start.input().velocity, t.h.elapsed(t.h.tick)?)?;
            advanced.as_slice()
        };
        let bins = &t.h.schedule.bins;
        if rank >= layout.rank_count().get()
            || bins.len() as u64 > 1 << 53
            || cloud.len() != bins.len()
        {
            return Err("unsupported moving cell layout".into());
        }
        let mut sites = Vec::with_capacity(bins.len());
        let mut ids = Encoder::new();
        for (i, c) in cloud.iter().enumerate() {
            if c.id != t.start.origin.path.sites()[i].id {
                return Err("moving ledger lost its permanent cell order".into());
            }
            ids.u64(c.id.entity().namespace());
            ids.u64(c.id.entity().counter());
            sites.push(Site {
                id: c.id.entity(),
                position: c.position,
                // Use the entire window even for a pending restart.
                weight: charge.map_or(1, |c| c.units(bins[i], t.h.schedule.finest)),
            });
        }
        let ids = mhd_io::digest(&[&ids.finish()]);
        let propose = || -> Result<Vec<usize>> {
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
        };
        let (owner, decision) =
            if let Some((state, policy)) = placement.and_then(|s| s.policy.map(|p| (s, p))) {
                let previous = state
                    .previous
                    .as_ref()
                    .filter(|(signature, _)| *signature == ids)
                    .map(|(_, owners)| owners.as_slice());
                let (owners, report) =
                    balance::choose(policy, rank, layout.rank_count(), &sites, previous, propose)?;
                (owners, Some(report))
            } else {
                (propose()?, None)
            };
        let mut global = Vec::new();
        let mut catalogue = Encoder::new();
        catalogue.bytes(&ids);
        for (i, &r) in owner.iter().enumerate() {
            catalogue.usize(r);
            catalogue.u64(u64::from(bins[i]));
            if r == rank {
                global.push(i);
            }
        }
        layout.agree_bytes(&mhd_io::digest(&[&catalogue.finish()]))?;
        let slot = parallel::ordinals::OrdinalIndex::new(&global, owner.len())
            .ok_or("invalid cell ordinals")?;
        let incident = routed
            .then(|| t.h.schedule.faces.incident(&owner, rank))
            .transpose()?;
        Ok(Self {
            owner,
            incident,
            ids,
            decision,
            committed: 0,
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
            let s = self
                .slot
                .get(i)
                .ok_or("predictor requested from non-owner")?;
            let c = cells[s];
            let posted: Conservative =
                std::array::from_fn(|k| h.cells[s].conserved[k] + h.pending[s][k]);
            if tick.is_multiple_of(h.clock.ticks() >> h.schedule.bins[i]) && posted != c.conserved {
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

    pub(super) fn checkpoint(
        &self,
        layout: &dyn Exchange,
        h: &Hierarchy,
        metric: &MovingMetric,
        witness: &mut Encoder,
    ) -> Result<()> {
        let packets = layout.exchange(&self.owner, &|i| {
            let s = self
                .slot
                .get(i)
                .ok_or("checkpoint requested from non-owner")?;
            let mut w = Encoder::new();
            w.floats(&pack(h, i, s));
            self.write_left(h, metric, i, &mut w)?;
            Ok(w.finish())
        })?;
        if packets.len() != self.owner.len() {
            return Err("incomplete moving checkpoint".into());
        }
        let mut rows = Vec::with_capacity(packets.len());
        let mut readers: Vec<_> = packets.iter().map(|b| Decoder::new(b)).collect();
        for (i, r) in readers.iter_mut().enumerate() {
            let row = r.floats()?;
            check(h, i, &row)?;
            rows.push(row);
        }
        let records = if self.incident.is_some() {
            Some(self.restore_faces(h, metric, &mut readers)?)
        } else {
            None
        };
        for r in readers {
            r.finish()?;
        }
        encode_witness(h, metric, &rows, records, witness);
        Ok(())
    }
}

fn encode_witness(
    h: &Hierarchy,
    metric: &MovingMetric,
    rows: &[Row],
    records: Option<history::Records>,
    witness: &mut Encoder,
) {
    let mut full = h.clone();
    install(&mut full, rows);
    if let Some(records) = records {
        let rows = records.install(&mut full);
        full.encode(witness);
        witness.float(metric.max_gcl);
        for r in rows {
            witness.floats(&r);
        }
    } else {
        full.encode(witness);
        metric.encode(witness);
    }
}

impl Trial {
    pub(super) fn distribute(
        &mut self,
        state: &Placement,
        layout: &dyn Exchange,
        previous: Option<&[usize]>,
        work: &mut Work<'_>,
    ) -> Result<()> {
        let map = CellMap::new(
            self,
            state.rank,
            layout,
            state.policy.map(|_| state.charge),
            state.routed,
            Some(state),
        )?;
        let closing = self.map.take();
        if closing.is_none() {
            let rows: Vec<_> = map.global.iter().map(|&i| pack(&self.h, i, i)).collect();
            install(&mut self.h, &rows);
        }
        if let Some(old) = previous {
            let before = self.h.face_sample.len();
            work.sweeps.ok_or("no Lloyd opening transport")?.reopen(
                &mut self.h,
                &mut self.metric,
                old,
                &map,
                closing.as_ref(),
            )?;
            if let Some(profile) = &mut work.profile {
                profile.reopened_faces = Some([
                    before,
                    self.h.face_sample.len(),
                    old.iter().zip(&map.owner).filter(|(a, b)| a != b).count(),
                    self.h.schedule.faces.len(),
                ]);
            }
        } else if let Some(set) = &map.incident {
            self.metric.retain(&set.ordinals);
            self.h.face_cursor = set
                .ordinals
                .iter()
                .map(|&j| self.h.face_cursor[j])
                .collect();
            self.h.face_sample = set
                .ordinals
                .iter()
                .map(|&j| self.h.face_sample[j])
                .collect();
        }
        if work.closing_samples.first_ring() {
            let schedule = &mut self.h.schedule;
            let shared = schedule
                .faces
                .share(&self.start.origin.keys, schedule.bins.len());
            layout.agree_bytes(&[u8::from(shared.is_ok())])?;
            schedule.faces = shared?;
        }
        self.map = Some(map);
        Ok(())
    }
}

impl MovingSteps3 {
    /// Enter owner-local subcycling from a synchronized state or a verified
    /// native pending restart. Every rank must supply the same initial bytes.
    pub fn distribute<L: Layout>(self, layout: &L) -> Result<DistributedMovingSteps3<'_, L>> {
        self.enter(layout, None, false, Delivery::Faces)
    }

    /// Begin weighted and retain the accepted owners across mixed windows.
    /// The first pending restart is weighted directly on its new layout.
    /// Ownership is session-local and never enters a scientific checkpoint.
    pub fn distribute_balanced<L: Layout>(
        self,
        layout: &L,
        policy: BalancePolicy3,
    ) -> Result<DistributedMovingSteps3<'_, L>> {
        self.enter(layout, Some(policy), false, Delivery::Faces)
    }

    /// Route each mixed-window face solution to the two incident owners.
    /// Use a sparse layout for point-to-point payloads. A missing policy
    /// starts with equal weights and permits manual redistribution.
    pub fn distribute_routed<L: Layout>(
        self,
        layout: &L,
        policy: Option<BalancePolicy3>,
    ) -> Result<DistributedMovingSteps3<'_, L>> {
        self.enter(layout, policy, true, Delivery::Faces)
    }

    /// During mixed subcycling exchange gas predictors only to incident
    /// and reconstruction ranks. Use with a sparse layout. The magnetic
    /// field, projection and synchronization parent remain common.
    pub fn distribute_stencils<L: Layout>(
        self,
        layout: &L,
        policy: Option<BalancePolicy3>,
    ) -> Result<DistributedMovingSteps3<'_, L>> {
        self.enter(layout, policy, true, Delivery::Stencil)
    }

    /// Use owner-local Krylov vectors and distributed sparse actions at
    /// intermediate stages. A Fourier candidate and the synchronized
    /// rates still use the common parent layout. Use a sparse transport.
    pub fn distribute_projection<L: Layout>(
        self,
        layout: &L,
        policy: Option<BalancePolicy3>,
    ) -> Result<DistributedMovingSteps3<'_, L>> {
        self.enter(layout, policy, true, Delivery::Projection)
    }

    /// Distribute physical field prediction and quadratic moving-curl
    /// derivatives as well as the iterative projection. Only the transient
    /// operators are restricted. Synchronization publishes a full parent.
    pub fn distribute_metric<L: Layout>(
        self,
        layout: &L,
        policy: Option<BalancePolicy3>,
    ) -> Result<DistributedMovingSteps3<'_, L>> {
        self.enter(layout, policy, true, Delivery::Metric)
    }

    /// In addition to distributed assembly, certify each irregular
    /// periodic cell on its current ledger owner at every mixed drift.
    /// The exact supports, common geometry and rollback parent remain
    /// available on every rank. Cartesian products retain their fast path.
    pub fn distribute_clipped<L: Layout>(
        self,
        layout: &L,
        policy: Option<BalancePolicy3>,
    ) -> Result<DistributedMovingSteps3<'_, L>> {
        self.enter(layout, policy, true, Delivery::Clipped)
    }

    /// Distribute the fluid Lloyd prediction and continuous path proof
    /// before the normal clipped subcycle. Opening tasks have their own
    /// geometric cut since the updated cell bins are not yet available.
    pub fn distribute_window<L: Layout>(
        self,
        layout: &L,
        policy: Option<BalancePolicy3>,
    ) -> Result<DistributedMovingSteps3<'_, L>> {
        self.enter(layout, policy, true, Delivery::Window)
    }

    /// Keep transient quadratic fits only for the local owner and face
    /// stencils. Uses the window path for all other geometry and operators.
    pub fn distribute_fits<L: Layout>(
        self,
        layout: &L,
        policy: Option<BalancePolicy3>,
    ) -> Result<DistributedMovingSteps3<'_, L>> {
        self.enter(layout, policy, true, Delivery::Fitted)
    }

    /// In addition to the local quadratic fits, restrict the paired
    /// linear fits to cells owned here or incident on a local face solve.
    /// The synchronized endpoint still rebuilds all fits.
    pub fn distribute_linear_fits<L: Layout>(
        self,
        layout: &L,
        policy: Option<BalancePolicy3>,
    ) -> Result<DistributedMovingSteps3<'_, L>> {
        self.enter(layout, policy, true, Delivery::Linear)
    }

    /// Route predicted vector potentials and cleaning scalars to the ranks
    /// that need them for the moving curl, limiter and gas shadow. Uses
    /// local linear and quadratic fits. Synchronization keeps a full parent.
    pub fn distribute_potential_halo<L: Layout>(
        self,
        layout: &L,
        policy: Option<BalancePolicy3>,
    ) -> Result<DistributedMovingSteps3<'_, L>> {
        self.enter(layout, policy, true, Delivery::Potential)
    }

    /// Also restrict intermediate gas reconstruction to local face
    /// endpoints and quadratic matrix assembly to owned rows and
    /// columns. A spectral candidate keeps the complete matrix.
    pub fn distribute_assembly<L: Layout>(
        self,
        layout: &L,
        policy: Option<BalancePolicy3>,
    ) -> Result<DistributedMovingSteps3<'_, L>> {
        self.enter(layout, policy, true, Delivery::Assembly)
    }

    /// Balance the assembly path by closes plus one derivative and one
    /// magnetic prediction per cell on each intermediate tick. Face work
    /// is separate. This counts scheduled rows, not their measured cost.
    /// No partition decision depends on elapsed time or stored rank state.
    pub fn distribute_assembly_work<L: Layout>(
        self,
        layout: &L,
        policy: BalancePolicy3,
    ) -> Result<DistributedMovingSteps3<'_, L>> {
        self.enter_with_charge(
            layout,
            Some(policy),
            true,
            Delivery::Assembly,
            Charge::WithPredictions,
            None,
        )
    }

    /// Use the potential halo and evaluate each synchronized topological
    /// curl derivative on its cell owner. The complete physical state and
    /// checkpoint format are unchanged. Other stencils keep their full maps.
    pub fn distribute_synchronized_rows<L: Layout>(
        self,
        layout: &L,
        policy: Option<BalancePolicy3>,
    ) -> Result<DistributedMovingSteps3<'_, L>> {
        self.enter(layout, policy, true, Delivery::Synchronized)
    }

    /// Keep synchronized owner rows and omit derivative support only
    /// on the temporary Lloyd prediction. Accepted drift epochs and
    /// restart state retain the complete geometry.
    pub fn distribute_compact_lloyd<L: Layout>(
        self,
        layout: &L,
        policy: Option<BalancePolicy3>,
    ) -> Result<DistributedMovingSteps3<'_, L>> {
        self.enter(layout, policy, true, Delivery::CompactLloyd)
    }

    /// Keep compact Lloyd prediction and communicate the first path
    /// failure per participating rank and tile. Every cell is still tested.
    pub fn distribute_owner_proofs<L: Layout>(
        self,
        layout: &L,
        policy: Option<BalancePolicy3>,
    ) -> Result<DistributedMovingSteps3<'_, L>> {
        self.enter(layout, policy, true, Delivery::OwnerProofs)
    }

    /// Assemble only incident geometry during compact Lloyd iterations.
    /// The accepted mesh and the synchronized parent remain replicated.
    pub fn distribute_local_lloyd<L: Layout>(
        self,
        layout: &L,
        policy: Option<BalancePolicy3>,
    ) -> Result<DistributedMovingSteps3<'_, L>> {
        self.enter(layout, policy, true, Delivery::LocalLloyd)
    }

    /// Keep the local Lloyd path and solve the geometric conservation
    /// correction on incident faces at every tick in a mixed window.
    /// The common Heun fallback and native checkpoint format are unchanged.
    pub fn distribute_local_sweeps<L: parallel::reduction::Reductions>(
        self,
        layout: &L,
        policy: Option<BalancePolicy3>,
    ) -> Result<DistributedMovingSteps3<'_, L>> {
        self.enter_with_charge(
            layout,
            policy,
            true,
            Delivery::LocalLloyd,
            Charge::Closes,
            Some((|l| l, Sweeps::Volumes)),
        )
    }

    /// Keep exact vertex supports and differentiated polygons only on
    /// incident ranks for mixed topological stages. The quadratic curl also
    /// keeps surface moments for remote transpose columns. Common endpoints and
    /// full-stencil methods keep the complete catalogue.
    pub fn distribute_incident_supports<L: parallel::reduction::Reductions>(
        self,
        layout: &L,
        policy: Option<BalancePolicy3>,
    ) -> Result<DistributedMovingSteps3<'_, L>> {
        self.enter_with_charge(
            layout,
            policy,
            true,
            Delivery::LocalLloyd,
            Charge::Closes,
            Some((|l| l, Sweeps::Incident)),
        )
    }

    /// Assemble only owned projection rows on mixed topological steps.
    /// Route the off-rank terms to the owners of the transpose columns.
    pub fn distribute_owner_columns<L: parallel::reduction::Reductions>(
        self,
        layout: &L,
        policy: Option<BalancePolicy3>,
    ) -> Result<DistributedMovingSteps3<'_, L>> {
        self.enter_with_charge(
            layout,
            policy,
            true,
            Delivery::LocalLloyd,
            Charge::Closes,
            Some((|l| l, Sweeps::Columns)),
        )
    }

    /// Form intermediate Lloyd trial coordinates and velocity corrections
    /// on the owning ranks of an irregular fluid window. Keep the incident
    /// support and routed column path for its mixed ticks. The synchronized parent and final
    /// velocity map remain replicated for restaging and native restart.
    pub fn distribute_owner_lloyd<L: parallel::reduction::Reductions>(
        self,
        layout: &L,
        policy: Option<BalancePolicy3>,
    ) -> Result<DistributedMovingSteps3<'_, L>> {
        self.enter_with_charge(
            layout,
            policy,
            true,
            Delivery::LocalLloyd,
            Charge::Closes,
            Some((|l| l, Sweeps::OwnerLloyd)),
        )
    }

    /// Use the owner Lloyd pipeline with a distributed check of the mean
    /// magnetic field on mixed ticks. Transfer the running sum in cell order.
    /// Requires direct peer messages when using more than one rank.
    pub fn distribute_partitioned_mean<L: parallel::reduction::Reductions>(
        self,
        layout: &L,
        policy: Option<BalancePolicy3>,
    ) -> Result<DistributedMovingSteps3<'_, L>> {
        self.enter_with_charge(
            layout,
            policy,
            true,
            Delivery::LocalLloyd,
            Charge::Closes,
            Some((|l| l, Sweeps::PartitionedMean)),
        )
    }

    /// Also distribute mixed-tick gas totals and ordered deposition.
    /// The transport must support a collective ordered fold. The accepted
    /// common-time parent and native checkpoint format are unchanged.
    pub fn distribute_partitioned_gas<L: parallel::reduction::Reductions>(
        self,
        layout: &L,
        policy: Option<BalancePolicy3>,
    ) -> Result<DistributedMovingSteps3<'_, L>> {
        self.enter_with_charge(
            layout,
            policy,
            true,
            Delivery::LocalLloyd,
            Charge::Closes,
            Some((|l| l, Sweeps::PartitionedGas)),
        )
    }

    fn enter<L: Layout>(
        self,
        layout: &L,
        policy: Option<BalancePolicy3>,
        routed: bool,
        delivery: Delivery,
    ) -> Result<DistributedMovingSteps3<'_, L>> {
        self.enter_with_charge(layout, policy, routed, delivery, Charge::Closes, None)
    }

    fn enter_with_charge<L: Layout>(
        mut self,
        layout: &L,
        policy: Option<BalancePolicy3>,
        routed: bool,
        delivery: Delivery,
        charge: Charge,
        sweep_transport: Option<SweepAdapter<L>>,
    ) -> Result<DistributedMovingSteps3<'_, L>> {
        let mut setup = Encoder::new();
        setup.boolean(routed);
        setup.boolean(sweep_transport.is_some());
        setup.boolean(sweep_transport.is_some_and(|(_, mode)| mode != Sweeps::Volumes));
        setup.boolean(sweep_transport.is_some_and(|(_, mode)| mode.columns()));
        setup.boolean(sweep_transport.is_some_and(|(_, mode)| mode.owner_lloyd()));
        setup.boolean(sweep_transport.is_some_and(|(_, mode)| mode.split_mean()));
        setup.boolean(sweep_transport.is_some_and(|(_, mode)| mode == Sweeps::PartitionedGas));
        if sweep_transport.is_some() {
            setup.boolean(layout.peer_halos());
        }
        setup.boolean(delivery != Delivery::Faces);
        setup.boolean(delivery == Delivery::Clipped);
        setup.boolean(delivery == Delivery::Window);
        setup.boolean(delivery == Delivery::Fitted);
        setup.boolean(delivery == Delivery::Linear);
        setup.boolean(delivery == Delivery::Potential);
        setup.boolean(delivery == Delivery::Synchronized);
        setup.boolean(delivery == Delivery::CompactLloyd);
        setup.boolean(delivery == Delivery::OwnerProofs);
        setup.boolean(delivery == Delivery::LocalLloyd);
        setup.boolean(delivery == Delivery::Projection);
        setup.boolean(delivery == Delivery::Metric);
        setup.boolean(delivery == Delivery::Assembly);
        setup.boolean(charge == Charge::WithPredictions);
        if let Some(p) = policy {
            setup.u64(p.imbalance_percent.into());
            setup.u64(p.change_cost.into());
        }
        layout.agree(&mhd_io::digest(&[
            &self.checkpoint_bytes(&[])?,
            &setup.finish(),
        ]))?;
        if sweep_transport.is_some() && layout.ranks().get() > 1 && !layout.peer_halos() {
            return Err("distributed sweeps require peer halos".into());
        }
        let mut placement = Placement::initial(layout.rank(), policy, routed);
        placement.delivery = delivery;
        placement.charge = charge;
        if let Some(t) = &mut self.active {
            t.distribute(&placement, layout, None, &mut Work::default())?;
        }
        Ok(DistributedMovingSteps3 {
            run: self,
            layout,
            sweep_transport,
            lloyd_close: false,
            incident_close: false,
            replay_planes: false,
            owner_parent: false,
            stencil_open: false,
            compact_columns: false,
            writer_rates: false,
            owner_gas_close: false,
            owner_close_matrix: false,
            owner_close_field: false,
            closing_samples: ClosingSamples::Gathered,
            tight_path: false,
            path_halo: false,
            cap_clock: false,
            placement,
        })
    }
}

impl<L: Layout> DistributedMovingSteps3<'_, L> {
    pub(super) fn into_synchronized(self) -> Result<PeriodicMhd3> {
        self.run.into_synchronized()
    }

    /// Most recent accepted common-time state on this rank. During a mixed
    /// window this is the rollback parent, without any pending updates.
    pub fn synchronized(&self) -> &PeriodicMhd3 {
        self.run.synchronized()
    }
}

impl<'a, L: Layout, const LOCAL: bool> DistributedMovingSteps3<'a, L, LOCAL> {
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

    /// Pending canonical face samples retained on this rank. Repeated
    /// incidences of the same periodic face require only one sample.
    pub fn local_face_samples(&self) -> usize {
        self.run
            .active
            .as_ref()
            .map_or(0, |t| t.h.face_sample.len())
    }

    /// Cell volumes and face measures left on this rank between ticks.
    /// A synchronized state or a fresh serial replay has no saved sweep.
    pub fn retained_sweep_storage(&self) -> Option<[usize; 2]> {
        self.run.active.as_ref()?.metric.sweep_storage()
    }

    pub fn advance(&mut self) -> Result<MovingEvent3> {
        self.advance_using(&mut self.step_work())
    }

    /// Run CPU-only portions of a tick on the caller's existing rank
    /// team. Use None for the unthreaded comparison on the same layout.
    pub fn advance_profiled(
        &mut self,
        team: Option<&parallel::RankTeam>,
    ) -> Result<(MovingEvent3, MovingProfile3)> {
        let mut work = Work {
            team,
            profile: Some(MovingProfile3::default()),
            ..self.step_work()
        };
        let event = self.advance_using(&mut work)?;
        Ok((event, work.profile.unwrap()))
    }

    fn step_work(&self) -> Work<'a> {
        let mode = self.sweep_transport.map(|(_, mode)| mode);
        Work {
            sweeps: self.sweep_transport.map(|(adapt, _)| adapt(self.layout)),
            incident_supports: mode.is_some_and(|m| m != Sweeps::Volumes),
            owner_columns: mode.is_some_and(Sweeps::columns),
            owner_lloyd: mode.is_some_and(Sweeps::owner_lloyd),
            partitioned_mean: mode.is_some_and(Sweeps::split_mean),
            partitioned_gas: mode == Some(Sweeps::PartitionedGas),
            lloyd_close: self.lloyd_close,
            incident_close: self.incident_close,
            replay_planes: self.replay_planes,
            owner_parent: self.owner_parent,
            stencil_open: self.stencil_open,
            compact_columns: self.compact_columns,
            writer_rates: self.writer_rates,
            owner_gas_close: self.owner_gas_close,
            owner_close_matrix: self.owner_close_matrix,
            owner_close_field: self.owner_close_field,
            closing_samples: self.closing_samples,
            tight_path: self.tight_path,
            path_halo: self.path_halo,
            cap_clock: self.cap_clock,
            gas_halo: None,
            ..Work::default()
        }
    }

    fn advance_using(&mut self, work: &mut Work<'_>) -> Result<MovingEvent3> {
        self.placement.committed = 0;
        let transport = self
            .placement
            .routed
            .then_some(self.layout as &dyn Transport);
        let result = self
            .run
            .advance_inner(
                Some(self.layout),
                None,
                Some(&mut self.placement),
                transport,
                work,
            )
            .and_then(|event| {
                self.store_parent()?;
                Ok(event)
            });
        if LOCAL && result.is_err() {
            self.rollback_window()?;
        }
        result
    }

    /// Counts actual writes at the local mixed-clock close. Fully
    /// synchronized, replicated Heun steps have no owner ledger.
    pub fn local_commits(&self) -> usize {
        self.placement.committed
    }

    /// Forecast for the currently open mixed window. An explicit manual
    /// migration supersedes the policy for the rest of that window.
    pub fn balance_report(&self) -> Option<BalanceReport3> {
        self.run.active.as_ref()?.map.as_ref()?.decision
    }

    /// Collectively replace the next cell ceilings in permanent ID order.
    /// A disagreement or a pending register leaves every clock untouched.
    pub fn set_cell_step_caps(&mut self, caps: Vec<f64>) -> Result<()> {
        let mut w = Encoder::new();
        w.boolean(self.run.active.is_some());
        for &cap in &caps {
            w.float(cap);
        }
        self.layout.agree(&mhd_io::digest(&[&w.finish()]))?;
        self.run.set_cell_step_caps(caps)
    }

    /// Repartition using the session's weights (dyadic closes for an
    /// initially unweighted session). Pack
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
        let next = CellMap::new(
            t,
            rank,
            self.layout,
            Some(self.placement.charge),
            self.placement.routed,
            None,
        )?;
        let rows = old.migrate_cells(self.layout, &t.h, &next)?;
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
        // Stage every transfer before installing any part of the new cut.
        let history = old.migrate_faces(self.layout, &t.h, &t.metric, &next)?;
        t.metric.migrate_supports(
            self.layout,
            t.h.tick,
            &t.h.schedule.faces,
            &old.owner,
            &next.owner,
        )?;
        if let Some(records) = history {
            t.metric.replace(records.install(&mut t.h));
        }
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
