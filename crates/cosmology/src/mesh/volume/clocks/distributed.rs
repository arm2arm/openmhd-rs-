//! Collective held kicks with disjoint FFT and slow-force storage. Only
//! the final weighted rows need reassembly in the replicated KDK driver.
use super::{
    ComovingParticle, HeldVolumeKicks, Terms, ValidatedGeometry3, VolumeCic, VolumeKick,
    VolumeKickBins,
};
use crate::mesh::slabs::{joined, slab_range};
use mhd_io::{Encoder, digest_rows};
use mhd_parallel::reduction::Reductions;

/// Fixed communicator and rank-major output ranges for one dyadic block.
/// Restart or repartition at a block boundary by starting a new history.
pub struct SlabKicks<'a, L> {
    layout: &'a L,
    history: HeldVolumeKicks<'a>,
}

impl VolumeKickBins {
    /// Initialize on all ranks using the same two ordered catalogues.
    pub fn slab_kicks<'a, L: Reductions>(&'a self, layout: &'a L) -> SlabKicks<'a, L> {
        SlabKicks {
            layout,
            history: self.held_kicks(),
        }
    }

    // Reject disagreements before entering a variable-length schedule.
    // The volume solver checks the grid, band and actual gas weights.
    fn generation(&self, tick: u32, masses: &[f64], particles: &[ComovingParticle]) -> [u8; 32] {
        let mut h = Encoder::new();
        h.bytes(b"volume-slab-kick-v1");
        h.usize(tick as usize);
        h.usize(masses.len());
        h.usize(particles.len());
        h.bytes(&self.levels);
        digest_rows(&[&h.finish()], 0..self.levels.len(), |w, i| {
            let id = if i < masses.len() {
                w.float(masses[i]);
                self.gas[i].entity()
            } else {
                let p = &particles[i - masses.len()];
                w.float(p.mass());
                w.floats(&p.position());
                p.id().entity()
            };
            w.u64(id.namespace());
            w.u64(id.counter());
        })
    }
}

impl<L: Reductions> SlabKicks<'_, L> {
    /// Count persistent force vectors, excluding the common source data.
    pub fn retained_rows(&self) -> usize {
        self.history.held.values().map(Vec::len).sum()
    }

    /// Supply the complete gas weights, positive masses and particle list
    /// on every rank. Each array in the returned kick covers only that
    /// species' `slab_range`. Empty ranks still enter every solve. A failed
    /// boundary leaves the history and its next tick unchanged on all ranks.
    pub fn evaluate(
        &mut self,
        weights: &VolumeCic<'_>,
        geometry: &ValidatedGeometry3,
        masses: &[f64],
        particles: &[ComovingParticle],
        gravity: f64,
        tick: u32,
    ) -> Result<VolumeKick, String> {
        let l = self.layout;
        let history = &mut self.history;
        let bins = history.bins;
        l.agree(b"pm-slab-held-v1")?;
        let checked = weights
            .validate(geometry, masses)
            .and_then(|_| bins.check(geometry, particles, tick))
            .and_then(|_| history.boundary(weights, gravity, tick));
        let law = joined(l, checked.map_err(|e| e.to_string()))?;
        let generation = bins.generation(tick, masses, particles);
        l.agree(&generation)?;
        let gas = slab_range(masses.len(), l);
        let dark = slab_range(particles.len(), l);
        let local = &particles[dark.clone()];
        let kick = if bins.uniform() {
            // Bypass the accumulator, just as on the serial fine clock.
            let (field, _) = weights.slab_gather(
                l,
                masses,
                local,
                local.iter().map(ComovingParticle::mass),
                gravity,
                &generation,
            )?;
            VolumeKick {
                weighted: field,
                solves: 1,
            }
        } else {
            let mut terms = Terms::new(gas.len() + dark.len());
            let mut mask = vec![0.; masses.len()];
            let solves = bins.visit(
                tick,
                gas.clone(),
                dark.clone(),
                |group| {
                    group.fill(&mut mask, masses);
                    let dm = local
                        .iter()
                        .enumerate()
                        .map(|(i, p)| group.mass(masses.len() + dark.start + i, p.mass()));
                    let mut key = [0; 33];
                    key[..32].copy_from_slice(&generation);
                    key[32] = group.source;
                    weights
                        .slab_gather(l, &mask, local, dm, gravity, &key)
                        .map(|(field, _)| field)
                },
                |i, level, a| terms.add(bins.depth, i, level, a),
            )?;
            let result = history.close(&mut terms, &masses[gas], local, tick, solves);
            let accepted = joined(l, result.map_err(|e| e.to_string()))?;
            history.held.append(&mut terms.fresh);
            accepted
        };
        history.law = Some(law);
        history.next += 1;
        Ok(kick)
    }
}
