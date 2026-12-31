//! Multirate short-range dark gravity between ordinary gas-box endpoints.

use super::{
    ComovingParticle, CosmicError, Dark, DistributedTreePm, Drift, EntityId, GravityClock,
    LocalLayout, NonZeroUsize, ParticleId, PeerLayout, Reductions, Universe, Vec3, current,
    exchange_sized, failed, noted, peers, range, shift,
};
use cosmology::BlockStepReport;

impl Universe {
    /// Advance one synchronized step, resolving dark self-gravity on
    /// additional dyadic clocks. The outer bound is unchanged from
    /// [Self::step]. The component uses its own starting acceleration and
    /// accuracy `eta` (fraction of the softening), up to `maximum_bin` ≤ 16.
    /// If this depth is insufficient, the box is unchanged.
    ///
    /// For gas and dark matter with optional G3 and one K08 sink, either
    /// one process or an explicitly [divided](Self::divided) box. Paired
    /// winds with this clock require a divided box.
    /// Gas, stars, the sink and all source transfers use the outer clock.
    /// The seed epoch and Eddington bound still apply. Call on every rank with
    /// identical arguments. The global report covers only the additional
    /// dark solver, including one starting mesh evaluation for bin choice.
    /// All clocks synchronize at return. With G3 the complete step is
    /// transactional. A divided field requires the clock selected by
    /// [Self::carry_divided_with_clock] and also rolls back the full step.
    /// In other source-free boxes, errors in the subsequent gas flow or
    /// final solve require a restart, as in [Self::step].
    pub fn step_dark_blocks(
        &mut self,
        end: f64,
        eta: f64,
        maximum_bin: u8,
    ) -> Result<BlockStepReport, CosmicError> {
        if !self.matching_step(end, GravityClock::Dark(eta, maximum_bin)) {
            return Err(CosmicError::Setup(
                "different dark block clocks across ranks",
            ));
        }
        let peers = current();
        let supported_sources = self.divided.is_some()
            || self
                .sources()
                .is_none_or(|s| s.config.wind.is_none() && s.wind_credits_j().is_none());
        let supported = supported_sources
            && self.lightest == 0.
            && self.heaviest == 0.
            && self.gas.domain.shear == Default::default()
            && self.steps < u64::MAX
            && self.pull.len()
                == self.gas.own().len()
                    + self.dark.len()
                    + self.stars().len()
                    + usize::from(self.black_hole().is_some())
            && self.particles() > 0
            && self.divided.is_some() == self.gas.part().is_some()
            && (self.divided.is_some() || peers.as_ref().is_none_or(|p| p.size() == 1));
        if !peers::agree(supported) {
            return Err(CosmicError::Setup(
                "dark blocks require gas and dark matter without adaptation, divided for winds or multiple ranks",
            ));
        }
        if !(end.is_finite() && end > self.a && eta.is_finite() && eta > 0. && maximum_bin <= 16) {
            return Err(CosmicError::Setup(
                "invalid dark block interval, accuracy or depth",
            ));
        }
        if self.field_ids.is_some() && self.sources.is_none() {
            if end > 1. {
                return Err(CosmicError::Setup("unsupported divided magnetic step"));
            }
            // A field trial can fail after the dark drift or a new ghost
            // exchange. Commit both catalogues only at the common endpoint.
            let mut trial = self.clone();
            let (_, report) = trial.advance_blocks(end, eta, maximum_bin)?;
            trial.gas.refresh();
            *self = trial;
            Ok(report)
        } else if self.sources.is_some() {
            self.source_transaction(end, |trial, end| {
                trial.advance_blocks(end, eta, maximum_bin)
            })
        } else {
            self.advance_blocks(end, eta, maximum_bin)
                .map(|(_, report)| report)
        }
    }

    fn advance_blocks(
        &mut self,
        end: f64,
        eta: f64,
        maximum_bin: u8,
    ) -> Result<(Option<Vec3>, BlockStepReport), CosmicError> {
        let peers = current();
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
        let site = self.advance_to(next, end, Drift::Dark(dark))?;
        Ok((site, report))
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
        // Gas converted at earlier boundaries still belongs in the
        // non-dark share of the background density.
        let [other_mass] = self.sum([0.], |[start]| {
            let gas = self.gas.cells[self.gas.own()]
                .iter()
                .fold(start, |m, q| m + q.mass);
            // Count the replicated sink once, just as in the main solve.
            let stars = self.stars().iter().fold(gas, |m, p| m + p.mass);
            [self.owned_hole().map_or(stars, |hole| stars + hole.mass)]
        });
        let (rows, report) = DistributedTreePm::drift_component(
            layout,
            self.background,
            self.split()?,
            self.a..next,
            particles?,
            other_mass,
            eta,
            maximum_bin,
        )?;
        let size = layout.ranks().get();
        let dark = return_orbits(rows, mine, |i| ((i + 1) * size - 1) / count)?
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

// The Hilbert partitions can change at every drift. Send each
// particle once to its original catalogue owner. The owner's expected
// ID sequence can include noncontiguous (cyclic) stellar records.
pub(super) fn return_orbits(
    mut rows: Vec<ComovingParticle>,
    mine: impl Iterator<Item = usize>,
    owner: impl Fn(usize) -> usize,
) -> Result<Vec<ComovingParticle>, String> {
    let messages = if let Some(peers) = current().filter(|p| p.size() > 1) {
        let mut out = vec![Vec::new(); peers.size()];
        rows.retain(|p| {
            let i = index(p);
            let dest = owner(i);
            if dest == peers.rank() {
                return true;
            }
            let row = &mut out[dest];
            row.extend([i as f64, p.mass()]);
            row.extend(p.position());
            row.extend(p.canonical_momentum());
            false
        });
        exchange_sized(&*peers, out)?
    } else {
        Vec::new()
    };
    receive_drift(rows, messages, mine)
}

pub(super) fn index(p: &ComovingParticle) -> usize {
    p.id().entity().counter() as usize
}

// Keep the trial private. Even if one receiver cannot reconstruct a
// particle, every rank must reach the same vote before the closing kick.
fn receive_drift(
    mut rows: Vec<ComovingParticle>,
    messages: Vec<Vec<f64>>,
    mine: impl Iterator<Item = usize>,
) -> Result<Vec<ComovingParticle>, String> {
    let valid = messages.into_iter().all(|words| {
        let (particles, tail) = words.as_chunks::<8>();
        tail.is_empty()
            && particles.iter().all(|&[name, mass, x, y, z, u, v, w]| {
                let i = name as usize;
                if name != i as f64 {
                    return false;
                }
                let id = ParticleId::new(EntityId::new(0, i as u64));
                let Ok(p) =
                    ComovingParticle::from_canonical_momentum(id, mass, [x, y, z], [u, v, w])
                else {
                    return false;
                };
                rows.push(p);
                true
            })
    });
    rows.sort_unstable_by_key(index);
    if !peers::agree(valid && rows.iter().map(index).eq(mine)) {
        return Err("invalid or incomplete particle drift returns".into());
    }
    Ok(rows)
}

#[cfg(test)]
mod tests {
    use super::*;
    use mhd_parallel::peers::local;

    fn particle(i: usize) -> ComovingParticle {
        let id = ParticleId::new(EntityId::new(0, i as u64));
        ComovingParticle::from_canonical_momentum(
            id,
            1.0 + i as f64,
            [0.1, 0.2, 0.3],
            [4.0, -5.0, 6.0],
        )
        .unwrap()
    }

    #[test]
    fn reject_bad_drift_rows_together_and_retry() {
        local::run(2, |rank| {
            let mine = range(rank, 2, 6);
            let mut messages = vec![vec![], vec![]];
            // The middle particle stayed on this owner. Receive the other
            // two in reverse catalogue order.
            for i in [mine.start + 2, mine.start] {
                messages[1 - rank].extend([i as f64, 1. + i as f64, 0.1, 0.2, 0.3, 4., -5., 6.]);
            }
            let check =
                |messages| receive_drift(vec![particle(mine.start + 1)], messages, mine.clone());
            for (slot, bad) in [
                (0, 0.), // duplicate incoming row
                (0, 1.), // duplicate retained row
                (0, 3.), // another owner
                (0, 2.5),
                (8, -0.5),
                (8, f64::NAN),
                (0, f64::INFINITY),
                (1, 0.),
                (1, -1.),
                (1, f64::NAN),
                (2, f64::INFINITY),
                (7, f64::NEG_INFINITY),
            ] {
                let mut changed = messages.clone();
                if rank == 0 {
                    changed[1][slot] = bad;
                }
                assert!(check(changed).is_err());
            }
            for length in [8, 15, 17] {
                let mut changed = messages.clone();
                if rank == 0 {
                    changed[1].resize(length, 0.);
                }
                assert!(check(changed).is_err());
            }
            assert_eq!(
                check(messages).unwrap(),
                mine.map(particle).collect::<Vec<_>>()
            );
        });
    }

    #[test]
    fn empty_owner_rejects_an_unexpected_drift_return() {
        local::run(2, |rank| {
            let mine = range(rank, 2, 1);
            let own: Vec<_> = mine.clone().map(particle).collect();
            let mut messages = vec![vec![], vec![]];
            if mine.is_empty() {
                messages[1] = vec![0., 1., 0.1, 0.2, 0.3, 4., -5., 6.];
            }
            assert!(receive_drift(own.clone(), messages, mine.clone()).is_err());
            assert_eq!(
                receive_drift(own.clone(), vec![vec![], vec![]], mine).unwrap(),
                own
            );
        });
    }
}
