//! Conservative adaptive edits at common clock boundaries. A batch has one
//! publication point, including child IDs and the per-cell time ceilings.
use super::*;
use crate::moving3::event::{CertifiedEventLimits3, EventRefinementReport3, EventStep3};
use moving_mesh::parallel::partition::EntityId;
use std::collections::BTreeSet;

#[cfg(test)]
mod tests;

const ADAPTIVE_FORMAT: u64 = 0x4d34_4144_0000_0001;

/// Opt-in adaptation for periodic, total-energy moving MHD. Keep the
/// adaptive checkpoint (including the allocator) throughout a run.
/// The caller supplies the same criterion after restart.
pub struct AdaptiveSteps3 {
    inner: MovingSteps3,
    namespace: u64,
    next: u64,
    seed: u64,
    round: u64,
}

impl AdaptiveSteps3 {
    /// Reserve a fresh namespace for the run, including any external species.
    /// Plane motion can share the joint checkpoint and gravity clocks with
    /// a fixed inventory. Single-site edits remain disabled for that motion.
    pub fn new(inner: MovingSteps3, namespace: u64, seed: u64) -> Result<Self> {
        if inner.active.is_some() {
            return Err("start adaptation at synchronization".into());
        }
        let run = Self {
            inner,
            namespace,
            next: 0,
            seed,
            round: 0,
        };
        run.check_allocator()?;
        Ok(run)
    }

    fn check_allocator(&self) -> Result<()> {
        if matches!(self.inner.motion, MeshMotion3::Planes(_))
            && (self.round != 0
                || self.next != 0
                || !self.synchronized().epoch.support.is_cartesian_product())
        {
            return Err("plane motion requires an unedited product grid".into());
        }
        for c in self.synchronized().geometry().cells() {
            let id = c.generator.id.entity();
            if id.namespace() == self.namespace && id.counter() >= self.next {
                return Err("adaptive ID range overlaps an existing cell".into());
            }
        }
        Ok(())
    }

    pub fn synchronized(&self) -> &PeriodicMhd3 {
        self.inner.synchronized()
    }
    pub fn is_synchronized(&self) -> bool {
        self.inner.active.is_none()
    }
    pub fn is_finished(&self) -> bool {
        self.inner.is_finished()
    }
    pub fn pending_cells(&self) -> usize {
        self.inner.pending_cells()
    }
    pub fn set_step_cap(&mut self, cap: f64) -> Result<()> {
        self.inner.set_step_cap(cap)
    }
    pub fn advance(&mut self) -> Result<MovingEvent3> {
        self.inner.advance()
    }

    pub fn advance_resolving_events(
        &mut self,
        limits: CertifiedEventLimits3,
        record: impl FnMut(u8, &EventStep3, &PeriodicMhd3) -> Result<()>,
        review: impl FnOnce(&EventRefinementReport3, &PeriodicMhd3) -> Result<()>,
    ) -> Result<MovingAdvance3> {
        self.inner.advance_resolving_events(limits, record, review)
    }

    /// Every replicated rank must apply the same edits before this collective.
    pub fn advance_with_distributed_faces(
        &mut self,
        layout: &dyn parallel::layout::Exchange,
    ) -> Result<MovingEvent3> {
        layout.agree_bytes(&mhd_io::digest(&[&self.allocator_bytes()]))?;
        self.inner.advance_with_distributed_faces(layout)
    }

    /// Hold the adaptive inventory fixed through the complete gravity
    /// block. Recompute the gravity clocks after any accepted cell edits.
    pub fn advance_kdk_block(
        &mut self,
        width: f64,
        depth: u8,
        force: impl FnMut(&PeriodicMhd3, u32) -> Result<Vec<Vec3>>,
    ) -> Result<Vec<MovingKdk3>> {
        self.inner.advance_kdk_block(width, depth, force)
    }

    /// Fixed site inventory and allocator for a full block of gravity
    /// kicks. The intervening gas ledgers may migrate between ranks.
    pub fn advance_kdk_block_with_owners<L: parallel::layout::Layout>(
        &mut self,
        width: f64,
        depth: u8,
        layout: &L,
        migrate: bool,
        force: impl FnMut(&PeriodicMhd3, u32) -> Result<Vec<Vec3>>,
    ) -> Result<Vec<MovingKdk3<OwnerTick3>>> {
        layout.agree(&mhd_io::digest(&[&self.allocator_bytes()]))?;
        self.inner
            .advance_kdk_block_with_owners(width, depth, layout, migrate, force)
    }

    /// Keep a fixed inventory during the block and distribute Lloyd
    /// prediction, path certification and geometric clipping to the owners.
    pub fn advance_kdk_block_with_local_geometry<L: parallel::layout::Layout>(
        &mut self,
        width: f64,
        depth: u8,
        layout: &L,
        migrate: bool,
        force: impl FnMut(&PeriodicMhd3, u32) -> Result<Vec<Vec3>>,
    ) -> Result<Vec<MovingKdk3<OwnerTick3>>> {
        layout.agree(&mhd_io::digest(&[&self.allocator_bytes()]))?;
        self.inner
            .advance_kdk_block_with_local_geometry(width, depth, layout, migrate, force)
    }

    pub fn advance_kdk_block_resolving_events(
        &mut self,
        width: f64,
        depth: u8,
        limits: CertifiedEventLimits3,
        force: impl FnMut(&PeriodicMhd3, u32) -> Result<Vec<Vec3>>,
        record: impl FnMut(u8, &EventStep3, &PeriodicMhd3) -> Result<()>,
        review: impl FnMut(&EventRefinementReport3, &PeriodicMhd3) -> Result<()>,
    ) -> Result<Vec<MovingKdk3<MovingAdvance3>>> {
        self.inner
            .advance_kdk_block_resolving_events(width, depth, limits, force, record, review)
    }

    pub fn advance_kdk(
        &mut self,
        dt: f64,
        force: impl FnMut(&PeriodicMhd3) -> Result<Vec<Vec3>>,
    ) -> Result<MovingKdk3> {
        self.inner.advance_kdk(dt, force)
    }

    /// Equal gas steps on one plane path, with the allocator held fixed.
    pub fn advance_kdk_on_plane_path(
        &mut self,
        width: f64,
        depth: u8,
        force: impl FnMut(&PeriodicMhd3) -> Result<Vec<Vec3>>,
    ) -> Result<MovingKdk3> {
        self.inner.advance_kdk_on_plane_path(width, depth, force)
    }

    /// As in MovingSteps3. Edit only before or after this complete window.
    pub fn advance_kdk_with_transfers(
        &mut self,
        dt: f64,
        force: impl FnMut(&PeriodicMhd3) -> Result<Vec<Vec3>>,
    ) -> Result<(MovingKdk3, MovingTransfers3)> {
        self.inner.advance_kdk_with_transfers(dt, force)
    }

    /// Keep the owner set and allocator fixed during the force window.
    /// Changes to face connectivity are certified and reviewed inside it.
    pub fn advance_kdk_resolving_events(
        &mut self,
        dt: f64,
        limits: CertifiedEventLimits3,
        force: impl FnMut(&PeriodicMhd3) -> Result<Vec<Vec3>>,
        record: impl FnMut(u8, &EventStep3, &PeriodicMhd3) -> Result<()>,
        review: impl FnMut(&EventRefinementReport3, &PeriodicMhd3) -> Result<()>,
    ) -> Result<MovingKdk3<MovingAdvance3>> {
        self.inner
            .advance_kdk_resolving_events(dt, limits, force, record, review)
    }

    /// Retain the accepted face history through certified changes of
    /// neighbours. The allocator and cell ownership stay fixed until sync.
    pub fn advance_kdk_with_event_transfers(
        &mut self,
        dt: f64,
        limits: CertifiedEventLimits3,
        force: impl FnMut(&PeriodicMhd3) -> Result<Vec<Vec3>>,
        record: impl FnMut(u8, &EventStep3, &PeriodicMhd3) -> Result<()>,
        review: impl FnMut(&EventRefinementReport3, &PeriodicMhd3) -> Result<()>,
    ) -> Result<(MovingKdk3<MovingAdvance3>, MovingTransfers3)> {
        self.inner
            .advance_kdk_with_event_transfers(dt, limits, force, record, review)
    }

    /// As in MovingSteps3, with additional agreement on the adaptive
    /// allocator, selection seed and edit epoch before the opening kick.
    pub fn advance_kdk_with_distributed_faces(
        &mut self,
        dt: f64,
        layout: &dyn parallel::layout::Exchange,
        force: impl FnMut(&PeriodicMhd3) -> Result<Vec<Vec3>>,
    ) -> Result<MovingKdk3> {
        layout.agree_bytes(&mhd_io::digest(&[&self.allocator_bytes()]))?;
        self.inner
            .advance_kdk_with_distributed_faces(dt, layout, force)
    }

    /// Bind the adaptive allocator to the same rank agreement as the gas.
    /// Rebuild the owner map from the current sites after each mesh edit.
    pub fn advance_kdk_with_owners<L: parallel::layout::Layout>(
        &mut self,
        dt: f64,
        layout: &L,
        migrate: bool,
        force: impl FnMut(&PeriodicMhd3) -> Result<Vec<Vec3>>,
    ) -> Result<MovingKdk3<OwnerTick3>> {
        layout.agree(&mhd_io::digest(&[&self.allocator_bytes()]))?;
        self.inner
            .advance_kdk_with_owners(dt, layout, migrate, force)
    }

    pub fn advance_reviewed_event(
        &mut self,
        dt: f64,
        limits: CertifiedEventLimits3,
        record: impl FnMut(u8, &EventStep3, &PeriodicMhd3) -> Result<()>,
        review: impl FnOnce(&EventRefinementReport3, &PeriodicMhd3) -> Result<()>,
    ) -> Result<EventRefinementReport3> {
        self.inner
            .advance_reviewed_event(dt, limits, record, review)
    }

    /// Cell IDs and the allocator remain fixed across the changing face graph.
    pub fn advance_reviewed_local_event(
        &mut self,
        dt: f64,
        limits: CertifiedEventLimits3,
        record: impl FnMut(u8, &EventStep3, &PeriodicMhd3) -> Result<()>,
        review: impl FnOnce(&EventRefinementReport3, &PeriodicMhd3) -> Result<()>,
    ) -> Result<EventRefinementReport3> {
        self.inner
            .advance_reviewed_local_event(dt, limits, record, review)
    }

    /// Merge cells strictly below lower and split cells strictly above upper.
    /// Use zero and positive infinity to disable the respective directions.
    pub fn adapt_mass(&mut self, lower: f64, upper: f64, limit: usize) -> Result<Vec<CellEdit3>> {
        self.adapt_mass_coupled(lower, upper, limit, |_, _| Ok(()))
            .map(|(edits, _)| edits)
    }

    /// Prepare a companion state (e.g. gravity weights) for the complete
    /// batch before publishing any edits. The callback sees the untouched
    /// parent and the final candidate and runs only for a nonempty batch.
    /// An error preserves the gas, time ceilings, selection epoch and IDs.
    /// The caller should only publish the returned companion on success.
    pub fn adapt_mass_coupled<T>(
        &mut self,
        lower: f64,
        upper: f64,
        limit: usize,
        prepare: impl FnOnce(&PeriodicMhd3, &PeriodicMhd3) -> Result<T>,
    ) -> Result<(Vec<CellEdit3>, Option<T>)> {
        if !(lower >= 0. && lower < upper) {
            return Err("invalid mass hysteresis".into());
        }
        self.adapt_batch(
            limit,
            |_, s, _| {
                if s.conserved[0] < lower {
                    CellAction3::Merge
                } else if s.conserved[0] > upper {
                    CellAction3::Split
                } else {
                    CellAction3::Keep
                }
            },
            prepare,
        )
    }

    fn priority(&self, id: CellId) -> [u8; 32] {
        mhd_io::digest(&[
            &self.seed.to_le_bytes(),
            &self.round.to_le_bytes(),
            &id.entity().namespace().to_le_bytes(),
            &id.entity().counter().to_le_bytes(),
        ])
    }

    /// Apply at most limit edits. Evaluate the criterion at the start of
    /// each phase, removal first. IDs, never dense indices, survive a rebuild.
    /// All owners must be active. A failed trial publishes no partial edits.
    pub fn adapt_with(
        &mut self,
        limit: usize,
        select: impl Fn(&CellGeometry3, &CellState3, &mhd_core::Primitive) -> CellAction3,
    ) -> Result<Vec<CellEdit3>> {
        self.adapt_batch(limit, select, |_, _| Ok(()))
            .map(|(edits, _)| edits)
    }

    fn adapt_batch<T>(
        &mut self,
        limit: usize,
        select: impl Fn(&CellGeometry3, &CellState3, &mhd_core::Primitive) -> CellAction3,
        prepare: impl FnOnce(&PeriodicMhd3, &PeriodicMhd3) -> Result<T>,
    ) -> Result<(Vec<CellEdit3>, Option<T>)> {
        if !self.is_synchronized() {
            return Err("cannot edit the mesh while a timestep is open".into());
        }
        if matches!(self.inner.motion, MeshMotion3::Planes(_)) {
            return Err("single-site adaptation cannot preserve a product of planes".into());
        }
        if limit == 0 {
            return Ok((Vec::new(), None));
        }
        let round = self
            .round
            .checked_add(1)
            .ok_or("adaptation epoch overflow")?;
        let mut next = self.next;
        let mut trial = None;
        let mut caps = self
            .synchronized()
            .geometry()
            .cells()
            .iter()
            .map(|c| c.generator.id)
            .zip(self.inner.cell_caps.iter().copied())
            .collect::<BTreeMap<_, _>>();
        let mut blocked = BTreeSet::new();
        let mut edits = Vec::new();
        for action in [CellAction3::Merge, CellAction3::Split] {
            if edits.len() == limit {
                break;
            }
            let sim = trial.as_ref().unwrap_or(self.synchronized());
            let mut candidates = sim
                .geometry()
                .cells()
                .iter()
                .zip(sim.cells())
                .zip(sim.primitives())
                .filter(|((c, s), p)| {
                    !blocked.contains(&c.generator.id) && select(c, s, p) == action
                })
                .map(|((c, _), _)| (self.priority(c.generator.id), c.generator.id))
                .collect::<Vec<_>>();
            candidates.sort_unstable();
            for (_, id) in candidates {
                if edits.len() == limit {
                    break;
                }
                if blocked.contains(&id) {
                    continue;
                }
                let sim = trial.as_ref().unwrap_or(self.synchronized());
                let g = sim.geometry();
                let c = g.cell(g.cell_by_id(id).ok_or("lost adaptation candidate")?)?;
                blocked.insert(id);
                blocked.extend(
                    c.checked_incidences()?
                        .iter()
                        .filter_map(|inc| inc.neighbour.map(|n| n.0)),
                );
                let insert = if action == CellAction3::Split {
                    let child = CellId::new(EntityId::new(self.namespace, next));
                    next = next.checked_add(1).ok_or("adaptive ID range exhausted")?;
                    Some(child)
                } else {
                    None
                };
                let (state, edit) = sim.trial_site_change(id, insert)?;
                blocked.extend(edit.overlaps.transfers.iter().map(|r| r.owner));
                if let Some(child) = insert {
                    let cap = edit
                        .overlaps
                        .transfers
                        .iter()
                        .map(|r| caps[&r.owner])
                        .fold(caps[&id], f64::min);
                    caps.insert(child, cap);
                    blocked.insert(child);
                } else {
                    caps.remove(&id);
                }
                edits.push(edit);
                trial = Some(state);
            }
        }
        let companion = if let Some(state) = trial {
            let prepared = prepare(self.synchronized(), &state)?;
            self.inner.cell_caps = state
                .geometry()
                .cells()
                .iter()
                .map(|c| caps[&c.generator.id])
                .collect();
            self.inner.parent = state.into();
            Some(prepared)
        } else {
            None
        };
        self.next = next;
        self.round = round;
        Ok((edits, companion))
    }

    fn allocator_bytes(&self) -> Vec<u8> {
        let mut w = Encoder::new();
        for n in [self.namespace, self.next, self.seed, self.round] {
            w.u64(n);
        }
        w.finish()
    }

    pub fn checkpoint_bytes(&self, metadata: &[u8]) -> Result<Vec<u8>> {
        let mut w = Encoder::new();
        w.bytes(&self.allocator_bytes());
        w.bytes(&self.inner.checkpoint_bytes(metadata)?);
        Ok(seal(ADAPTIVE_FORMAT, &w.finish()))
    }

    pub fn from_checkpoint(bytes: &[u8]) -> Result<(Self, Vec<u8>)> {
        let mut r = Decoder::new(unseal(bytes, ADAPTIVE_FORMAT)?);
        let mut ids = Decoder::new(r.bytes()?);
        let namespace = ids.u64()?;
        let next = ids.u64()?;
        let seed = ids.u64()?;
        let round = ids.u64()?;
        ids.finish()?;
        let (inner, metadata) = MovingSteps3::from_checkpoint(r.bytes()?)?;
        r.finish()?;
        let run = Self {
            inner,
            namespace,
            next,
            seed,
            round,
        };
        run.check_allocator()?;
        Ok((run, metadata))
    }

    pub fn write_checkpoint(&self, path: &std::path::Path, metadata: &[u8]) -> Result<()> {
        Ok(mhd_io::write_atomic(
            path,
            &self.checkpoint_bytes(metadata)?,
        )?)
    }

    pub fn read_checkpoint(path: &std::path::Path) -> Result<(Self, Vec<u8>)> {
        Self::from_checkpoint(&std::fs::read(path)?)
    }
}
