//! Multirate short-range dark gravity between ordinary gas-box endpoints.

use super::{
    ComovingParticle, CosmicError, Dark, DistributedTreePm, EntityId, LocalLayout, NonZeroUsize,
    ParticleId, PeerLayout, Reductions, Universe, current, exchange_sized, failed, noted, peers,
    range, shift,
};
use cosmology::BlockStepReport;

impl Universe {
    /// Advance one synchronized step, resolving dark self-gravity on
    /// additional dyadic clocks. The outer bound is unchanged from
    /// [Self::step]. The component uses its own starting acceleration and
    /// accuracy `eta` (fraction of the softening), up to `maximum_bin` ≤ 16.
    /// If this depth is insufficient, the box is unchanged.
    ///
    /// For source-free gas and dark matter, either one process or an
    /// explicitly [divided](Self::divided) box. Call on every rank with
    /// identical arguments. The global report covers only the additional
    /// dark solver, including one starting mesh evaluation for bin choice.
    /// All clocks synchronize at return. As in [Self::step], errors during
    /// the subsequent gas flow or final gravity solve require a restart.
    pub fn step_dark_blocks(
        &mut self,
        end: f64,
        eta: f64,
        maximum_bin: u8,
    ) -> Result<BlockStepReport, CosmicError> {
        let peers = current();
        let supported = self.sources.is_none()
            && self.lightest == 0.
            && self.heaviest == 0.
            && self.gas.domain.shear == Default::default()
            && self.steps < u64::MAX
            && self.pull.len() == self.gas.own().len() + self.dark.len()
            && self.particles() > 0
            && self.divided.is_some() == self.gas.part().is_some()
            && (self.divided.is_some() || peers.as_ref().is_none_or(|p| p.size() == 1));
        if !peers::agree(supported) {
            return Err(CosmicError::Setup(
                "dark blocks require a source-free gas and dark box without cell adaptation, divided for multiple ranks",
            ));
        }
        if !peers::alike(&[
            self.a,
            end,
            eta,
            f64::from(maximum_bin),
            self.particles() as f64,
            self.accuracy.mesh as f64,
            self.accuracy.softening,
            self.accuracy.opening,
            self.accuracy.longest,
            self.accuracy.fall,
            self.accuracy.courant,
            f64::from(self.accuracy.gas_steps),
            self.accuracy.cool,
        ]) {
            return Err(CosmicError::Setup(
                "different dark block clocks across ranks",
            ));
        }
        if !(end.is_finite() && end > self.a && eta.is_finite() && eta > 0. && maximum_bin <= 16) {
            return Err(CosmicError::Setup(
                "invalid dark block interval, accuracy or depth",
            ));
        }
        let next = self.next_epoch(end)?;
        let (first, _, _) = self
            .background
            .step_factors(self.a, next)
            .map_err(|error| CosmicError::Gravity(failed(error)))?;
        let (dark, report) = noted("dark blocks", || match peers {
            Some(peers) => self.dark_drift(&PeerLayout::new(peers), first, next, eta, maximum_bin),
            None => {
                let threads = NonZeroUsize::new(rayon::current_num_threads());
                let layout = LocalLayout(threads.unwrap_or(NonZeroUsize::MIN));
                self.dark_drift(&layout, first, next, eta, maximum_bin)
            }
        })
        .map_err(CosmicError::Gravity)?;
        self.advance_to(next, end, Some(dark))?;
        Ok(report)
    }

    fn dark_drift<L: Reductions>(
        &self,
        layout: &L,
        first: f64,
        next: f64,
        eta: f64,
        maximum_bin: u8,
    ) -> Result<(Vec<Dark>, BlockStepReport), String> {
        let count = self.particles();
        let mine = range(layout.rank(), layout.ranks().get(), count);
        let pull = &self.pull[self.gas.own().len()..];
        let particles = self
            .dark
            .iter()
            .zip(pull)
            .enumerate()
            .map(|(i, (p, &g))| {
                let id = ParticleId::new(EntityId::new(0, (mine.start + i) as u64));
                ComovingParticle::from_canonical_momentum(
                    id,
                    p.mass,
                    p.position,
                    shift(p.velocity, first, g),
                )
                .map_err(failed)
            })
            .collect::<Result<Vec<_>, _>>();
        if !peers::agree(
            particles
                .as_ref()
                .is_ok_and(|rows| rows.len() == mine.len()),
        ) {
            return Err(particles
                .err()
                .unwrap_or_else(|| "invalid dark block inputs".into()));
        }
        let (mut rows, report) = DistributedTreePm::drift_component(
            layout,
            self.background,
            self.split()?,
            self.a..next,
            particles?,
            self.cell_masses()[2],
            eta,
            maximum_bin,
        )?;
        let name = |p: &ComovingParticle| p.id().entity().counter() as usize;
        // The Hilbert partitions can change at every drift. Send each
        // particle once to the owner of its original catalogue index.
        if let Some(peers) = current().filter(|p| p.size() > 1) {
            let mut out = vec![Vec::new(); peers.size()];
            rows.retain(|p| {
                let i = name(p);
                if mine.contains(&i) {
                    return true;
                }
                let row = &mut out[((i + 1) * peers.size() - 1) / count];
                row.extend([i as f64, p.mass()]);
                row.extend(p.position());
                row.extend(p.canonical_momentum());
                false
            });
            for words in exchange_sized(&*peers, out)? {
                for &[i, mass, x, y, z, u, v, w] in words.as_chunks::<8>().0 {
                    let id = ParticleId::new(EntityId::new(0, i as u64));
                    rows.push(
                        ComovingParticle::from_canonical_momentum(id, mass, [x, y, z], [u, v, w])
                            .map_err(failed)?,
                    );
                }
            }
        }
        rows.sort_unstable_by_key(name);
        if !peers::agree(rows.iter().map(name).eq(mine)) {
            return Err("dark drift lost particles or changed their IDs".into());
        }
        let dark = rows
            .into_iter()
            .map(|p| Dark {
                mass: p.mass(),
                position: p.position(),
                velocity: p.canonical_momentum(),
            })
            .collect();
        Ok((dark, report))
    }
}
