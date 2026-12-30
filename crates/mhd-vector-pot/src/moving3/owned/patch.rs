//! Interface to the certified owned cells and faces of #554. That
//! certificate does not cover the wider metric-curl derivative stencil.
use super::*;

impl Cut<'_> {
    /// Bind the owner and producer sets to the new generation before any
    /// field subscription. Rebuild from absolute sampled positions, never
    /// repeatedly drift a rounded parent. The sole rank already owns all.
    pub(super) fn certify(&mut self, g: &ValidatedGeometry3) -> Result<()> {
        if self.peers.size() == 1 {
            return Ok(());
        }
        let _stage = parallel::profile::stage("wave_patch");
        let sites: Vec<_> = self.cells[self.own.clone()]
            .iter()
            .map(|c| c.generator)
            .collect();
        let patch = OwnedGeometry3::build(
            g.domain(),
            self.stamp.generation,
            &sites,
            self.peers.clone(),
        )?;
        let stats = patch.stats();
        parallel::profile::metric("tmp.patch_sites", parallel::profile::capacity(&sites));
        parallel::profile::metric("tmp.patch", stats.retained_bytes);
        parallel::profile::metric("tmp.patch_work", stats.temporary_bytes);
        parallel::profile::metric("patch_ghosts", stats.ghosts);
        let faces = (0..g.faces().len())
            .filter(|&j| g.face_touches(j, &self.own))
            .map(|j| g.faces()[j].key);
        let (rows, generation) = self.check_patch(&patch, g.domain(), faces)?;
        self.own = rows;
        self.stamp.generation = generation;
        Ok(())
    }

    pub(super) fn check_patch(
        &self,
        patch: &OwnedGeometry3,
        domain: Domain3,
        faces: impl Iterator<Item = FaceKey3>,
    ) -> Result<(Range<usize>, u64)> {
        let rank = self.peers.rank();
        let mut counts = vec![0_i64; self.peers.size()];
        counts[rank] = patch.owned_cells().count() as i64;
        self.peers.sum(&mut counts)?;
        self.vote((|| {
            let first = counts[..rank].iter().sum::<i64>() as usize;
            let rows = first..first + counts[rank] as usize;
            if rows != self.own
                || !counts
                    .iter()
                    .zip(self.bounds.windows(2))
                    .all(|(&n, r)| n as usize == r[1] - r[0])
                || patch.generation() != self.stamp.generation
                || patch.domain() != domain
                || !patch.owned_cells().enumerate().all(|(k, (slot, c))| {
                    // Local slots include ghosts. Only k advances the compact row.
                    patch.owners()[slot] == rank && c.generator.id == self.id(first + k)
                })
                || !patch.faces().iter().map(|f| f.key).eq(faces)
            {
                return Err("wrong wave geometry generation, owners or incident faces".into());
            }
            for (cell, &owner) in patch.cells().iter().zip(patch.owners()) {
                let i = self.ordinal(cell.generator.id)?;
                let expected = &self.cells[i];
                if self.owner(i) != owner
                    || expected.generator.winding != cell.generator.winding
                    || expected.generator.position.map(f64::to_bits)
                        != cell.generator.position.map(f64::to_bits)
                    || expected.volume.to_bits() != cell.volume.to_bits()
                    || expected.centroid_offset.map(f64::to_bits)
                        != cell.centroid_offset.map(f64::to_bits)
                {
                    return Err("unmatched wave geometry slot".into());
                }
            }
            Ok((rows, patch.generation()))
        })())
    }
}

impl OwnedWave3 {
    /// Collectively verify the current #554 patch before handing off any
    /// accepted rows. Check both owned and imported measures against the
    /// epoch that supplied this stage's wider curl and reconstruction fits.
    pub fn check_geometry(&self, patch: &OwnedGeometry3) -> Result<()> {
        let p = peers::current().ok_or("wave geometry outside peer scope")?;
        let (_, cut) = self.diagnostic_cut(&p)?;
        cut.check_patch(
            patch,
            self.path.base.domain(),
            self.accepted.rates.face_flux.keys().copied(),
        )
        .map(|_| ())
    }
}
