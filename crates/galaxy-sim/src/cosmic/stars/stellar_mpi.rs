//! G3 on rank-owned cells. Reduce fixed-size exact budgets, gather the
//! birth counts and send each new particle once to its permanent owner.

use super::{CellTransfers, CosmicError, SourceBudget, Star, StarConfig, StellarSources, Universe};
use crate::{
    cosmic::{Background, K08, K08Config, ThermalHistory},
    gas::Gas,
};
use galaxy_types::{CellId, EntityId, ParticleId};
use mhd_parallel::peers::{Peers, agree, alike, current, exchange_sized};
use std::io::Write;

const INCONSISTENT: CosmicError = CosmicError::Setup("inconsistent divided stellar source");
const LOST: CosmicError = CosmicError::Setup("lost communication in divided stellar source");

// IDs also travel as binary64 in the divided gravity solver.
const MAX_COUNT: usize = 1 << 53;

impl Universe {
    /// Enable G3 with optional paired kinetic feedback on an initial [`Universe::divided`] box. Call
    /// collectively with the same configuration. Advance with [`Universe::step`].
    /// [`Universe::enable_divided_k08`] adds one sink. Use the divided
    /// checkpoint to preserve rank-owned gas and wind reserves.
    ///
    /// Stars receive consecutive IDs after all gas and dark matter, in order
    /// of step then global parent ID. For P ranks the nth star (from zero)
    /// belongs to rank n % P, at local index n / P. Expected masses follow
    /// [`Gas::own`] order, while both source budgets describe the full box.
    pub fn enable_divided_stars(&mut self, config: StarConfig) -> Result<(), CosmicError> {
        self.enable_divided_stars_with_radiation(config, Background::zero())
    }

    /// As [Self::enable_divided_stars], requiring the same UV history on all owners.
    pub fn enable_divided_stars_with_radiation(
        &mut self,
        config: StarConfig,
        thermal: impl Into<ThermalHistory>,
    ) -> Result<(), CosmicError> {
        let thermal = thermal.into();
        let peers = current().ok_or(INCONSISTENT)?;
        let ready = self.divided.is_some()
            && self
                .gas
                .part()
                .is_some_and(|p| p.bounds().len() == peers.size() + 1)
            && self.gas.count() > 0
            && self.gas.domain.shear == Default::default()
            && self.steps == 0
            && self.carried.is_none()
            && self.sources.is_none()
            && self.adapts().is_ok_and(|adapts| !adapts);
        if !agree(ready) {
            return Err(CosmicError::Setup(
                "divided stars need an initial unsheared fixed catalogue",
            ));
        }
        let mut profile = vec![self.a, config.h, config.target_mass];
        profile.extend(config.seed.map(f64::from));
        profile.extend(thermal.uv.identity().map(f64::from));
        profile.extend(
            thermal
                .pressure_identity()
                .unwrap_or_default()
                .map(f64::from),
        );
        profile.extend(thermal.table_identity().unwrap_or_default().map(f64::from));
        if let Some(model) = config.wind {
            profile.extend([model.fraction(), model.loading()]);
        }
        if !alike(&profile) {
            return Err(INCONSISTENT);
        }
        let mut sources = StellarSources::local(config, self.a, self.gas.own().len(), thermal)?;
        sources.divided_stars = Some(0);
        sources.check_enriched(&self.gas, self.a)?;
        self.sources = Some(Box::new(sources));
        Ok(())
    }

    /// Enable one gas-funded central sink after [`Self::enable_divided_stars`].
    /// Every peer supplies the same halo selection before the first step.
    /// The orbit is replicated. Only rank zero contributes the sink to the
    /// gravity solve, kinetic energy and momentum.
    pub fn enable_divided_k08(&mut self, config: K08Config) -> Result<(), CosmicError> {
        let _peers = current().ok_or(INCONSISTENT)?;
        let model = K08::for_box(
            config,
            self.a,
            self.gas.domain.width[0],
            self.particles(),
            self.gas.count(),
        );
        let ready = self.divided.is_some()
            && self.steps == 0
            && model.is_ok()
            && self
                .sources()
                .is_some_and(|s| s.divided_stars == Some(0) && s.k08.is_none());
        if !agree(ready)
            || !alike(&[
                self.a,
                config.seed_a,
                config.anchor as f64,
                config.radius_kpc_h,
            ])
        {
            return Err(CosmicError::Setup(
                "divided K08 needs a common halo and initial divided G3 sources",
            ));
        }
        self.sources
            .as_mut()
            .expect("checked divided G3 sources")
            .k08 = Some(model?);
        Ok(())
    }

    pub(super) fn check_divided_step(&self, end: f64) -> Result<(), CosmicError> {
        let peers = current().ok_or(INCONSISTENT)?;
        let sources = self.sources().expect("enabled stellar sources");
        let count = sources.star_count();
        let same_partition = self.gas.part().is_some_and(|p| {
            let r = peers.rank();
            p.bounds().len() == peers.size() + 1
                && p.own().len() == p.bounds()[r + 1] - p.bounds()[r]
                && self.gas.own().len() == sources.expected_by_cell.len()
        });
        // Reserve room for the largest possible number of new IDs. All
        // ranks must reject bad inputs before any begins the trial flow.
        let ready = same_partition
            && sources.magnetic_seed.is_some() == self.carried.is_some()
            && sources.magnetic_seed.is_some() == self.field_ids.is_some()
            && self.gas.domain.shear == Default::default()
            && self.adapts().is_ok_and(|adapts| !adapts)
            && sources.wind.as_ref().map(|w| w.model) == sources.config.wind
            && sources
                .wind
                .as_ref()
                .is_none_or(|w| w.credits_j.len() == self.gas.own().len())
            && sources.divided_stars.is_some()
            && self
                .particles()
                .saturating_add(count)
                .saturating_add(2 * self.gas.count())
                .saturating_add(usize::from(sources.k08.is_some()))
                <= MAX_COUNT;
        let mut clock = vec![
            self.a,
            end,
            f64::from_bits(self.steps),
            sources.total.seconds,
            count as f64,
            f64::from(sources.k08.is_some()),
            f64::from(self.black_hole().is_some()),
        ];
        if let Some(w) = &sources.wind {
            clock.extend([
                w.model.fraction(),
                w.model.loading(),
                w.credited_j,
                sources.divided_pending,
                w.launched.spent_j,
                w.launched.launched_kg,
                f64::from_bits(w.launched.events),
            ]);
        }
        if !agree(ready) || !alike(&clock) {
            return Err(INCONSISTENT);
        }
        Ok(())
    }

    pub(super) fn divided_trial(&self) -> Result<Gas, CosmicError> {
        let old = &self.gas;
        let own = old.own();
        let volumes = old.mesh.shapes[own.clone()]
            .iter()
            .map(|s| s.volume)
            .collect::<Vec<_>>();
        let rows = (old.sites[own.clone()].to_vec(), old.cells[own].to_vec());
        Ok(Gas::divided(
            old.domain,
            old.gamma,
            old.motion,
            old.count(),
            rows,
            &volumes,
        )?)
    }

    pub(super) fn share_births(
        &mut self,
        old: usize,
        transfers: Result<CellTransfers, CosmicError>,
    ) -> Result<CellTransfers, CosmicError> {
        // A peer can abort MPI as soon as the vote returns. Emit the specific
        // owner error first, while the rejected cell still holds the input
        // to the source step. A broken stderr must never skip the vote.
        if let Err(error) = &transfers
            && let Some(peers) = current()
        {
            let mut context = String::new();
            if let CosmicError::Source { cell, .. } = error
                && let Some(i) = self.gas.own().find(|&i| self.gas.name(i) == *cell)
            {
                let q = self.gas.cells[i];
                context = format!(
                    " m={:e} volume={:e} thermal={:e} metals={:e} cold={:e}",
                    q.mass,
                    self.gas.mesh.shapes[i].volume,
                    q.thermal(),
                    q.tracers[0],
                    q.tracers[1]
                );
            }
            let _ = writeln!(
                std::io::stderr().lock(),
                "rejected source rank={} step={} a={:e}{context}: {error}",
                peers.rank(),
                self.steps,
                self.a
            );
        }
        // The rejected cells and provisional births are in the trial, never
        // in the live universe. All ranks leave the trial together on error.
        if !agree(transfers.is_ok()) {
            return Err(transfers
                .err()
                .unwrap_or(CosmicError::Setup("another rank rejected a stellar source")));
        }
        let mut transfers = transfers?;
        let peers = current().ok_or(INCONSISTENT)?;
        let (rank, size) = (peers.rank(), peers.size());
        let base = self.gas.count() + self.particles();
        let s = self.sources.as_mut().expect("enabled stellar sources");
        let prior = s.star_count();
        let columns = transfers.columns.take().expect("divided source columns");
        let (skip, added) = transfers
            .budget
            .combine(&*peers, s.stars.len() - old, columns)?;
        if added > 0 {
            let mut out = vec![Vec::new(); size];
            for (i, p) in s.stars.drain(old..).enumerate() {
                let n = prior + skip + i;
                let row = &mut out[n % size];
                row.extend([
                    n as f64,
                    p.parent.entity().counter() as f64,
                    p.mass,
                    p.metals,
                    p.thermal,
                ]);
                row.extend(p.position);
                row.extend(p.velocity);
            }
            let home = std::mem::take(&mut out[rank]);
            let mut rows = exchange_sized(&*peers, out).map_err(|_| LOST)?;
            rows[rank] = home;
            // Each sender owns a consecutive range of global cells. Visiting
            // senders in rank order preserves global birth order without a sort.
            let mut valid = true;
            for words in rows {
                let (particles, tail) = words.as_chunks::<11>();
                valid &= tail.is_empty();
                for &[n, parent, mass, metals, thermal, x, y, z, u, v, w] in particles {
                    valid &= n as usize == rank + size * s.stars.len();
                    s.stars.push(Star {
                        id: ParticleId::new(EntityId::new(0, (base + n as usize) as u64)),
                        parent: CellId::new(EntityId::new(0, parent as u64)),
                        step: self.steps,
                        birth_a: self.a,
                        birth_seconds: s.total.seconds + transfers.budget.seconds,
                        mass,
                        metals,
                        thermal,
                        position: [x, y, z],
                        velocity: [u, v, w],
                    });
                }
            }
            let total = prior + added;
            if !agree(valid && s.stars.len() == total.saturating_sub(rank).div_ceil(size)) {
                return Err(CosmicError::Setup("inconsistent stellar transfer"));
            }
            s.divided_stars = Some(total);
            // Old TreePM work estimates have no rows for new particles.
            self.loads.clear();
        }
        self.gas.refresh();
        Ok(transfers)
    }
}

impl SourceBudget {
    // Excludes the common duration and scaled terms computed afterwards.
    pub(super) fn extensive(&self) -> [f64; 14] {
        [
            self.formed,
            self.returned,
            self.expected,
            self.drawn,
            self.new_metals,
            self.stellar_metals,
            self.cooled,
            self.heated,
            self.supernovae,
            self.stellar_thermal,
            self.stellar_kinetic,
            self.stellar_momentum[0],
            self.stellar_momentum[1],
            self.stellar_momentum[2],
        ]
    }

    fn combine(
        &mut self,
        peers: &dyn Peers,
        births: usize,
        columns: super::sum::Columns<14>,
    ) -> Result<(usize, usize), CosmicError> {
        let [
            formed,
            returned,
            expected,
            drawn,
            new_metals,
            stellar_metals,
            cooled,
            heated,
            supernovae,
            stellar_thermal,
            stellar_kinetic,
            x,
            y,
            z,
        ] = columns.reduce(peers, LOST)?;
        // Only counts need rank prefixes. ID bounds guarantee these
        // integers are exact as binary64 on the wire.
        let mut counts = vec![1; peers.size()];
        counts[peers.rank()] = 0;
        let rows = peers
            .broadcast(vec![births as f64], &counts)
            .map_err(|_| LOST)?;
        let (mut skip, mut added) = (0, 0);
        for (r, row) in rows.iter().enumerate() {
            let &[n] = row.as_slice() else {
                return Err(LOST);
            };
            if r < peers.rank() {
                skip += n as usize;
            }
            added += n as usize;
        }
        *self = Self {
            seconds: self.seconds,
            formed,
            returned,
            expected,
            drawn,
            new_metals,
            stellar_metals,
            cooled,
            heated,
            supernovae,
            stellar_thermal,
            stellar_kinetic,
            stellar_momentum: [x, y, z],
            ..Self::default()
        };
        Ok((skip, added))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use mhd_parallel::peers::local;

    #[test]
    fn empty_owners_keep_time_and_share_the_birth_prefix() {
        let answers = local::run(4, |rank| {
            let peers = current().unwrap();
            let n = [0, 3, 0, 2][rank];
            let mut budget = SourceBudget {
                seconds: 2.5,
                expected: (rank + 1) as f64,
                drawn: n as f64,
                stellar_momentum: [n as f64, -2.0 * n as f64, 0.0],
                ..SourceBudget::default()
            };
            let mut columns = super::super::sum::Columns::new();
            columns.push(budget.extensive()).unwrap();
            let counts = budget.combine(&*peers, n, columns).unwrap();
            (counts, budget)
        });
        for (rank, (counts, budget)) in answers.into_iter().enumerate() {
            assert_eq!(counts, ([0, 0, 3, 3][rank], 5));
            assert_eq!(budget.seconds, 2.5);
            assert_eq!(budget.expected, 10.0);
            assert_eq!(budget.drawn, 5.0);
            assert_eq!(budget.stellar_momentum, [5.0, -10.0, 0.0]);
        }
    }

    #[test]
    fn all_fields_cross_batch_and_owner_boundaries_without_rounding() {
        fn contribution(x: f64) -> SourceBudget {
            SourceBudget {
                formed: x * 2.,
                returned: x * 0.5,
                expected: x,
                drawn: x * 4.,
                new_metals: x * 0.125,
                stellar_metals: x * 0.25,
                cooled: x * 4194304.,
                heated: x * 8.,
                supernovae: x * 16.,
                stellar_thermal: x * 32.,
                stellar_kinetic: x * 64.,
                stellar_momentum: [x * 128., -x * 256., x * 512.],
                ..SourceBudget::default()
            }
        }
        let tiny = f64::EPSILON * 0.5;
        let cells = |i| {
            contribution(match i {
                0 => 1.,
                1023 | 1024 => tiny,
                _ => 0.,
            })
        };
        let thermal = |b: SourceBudget| {
            0.501 * 0.501 * (b.supernovae + b.heated - b.cooled - b.stellar_thermal)
        };
        let expected = contribution(1_f64.next_up());
        // Directly demonstrate the old loss of the two half-ULP terms.
        let legacy = |cuts: &[usize]| {
            cuts.windows(2)
                .map(|w| (w[0]..w[1]).map(|i| cells(i).cooled).sum::<f64>())
                .sum::<f64>()
        };
        assert_ne!(legacy(&[0, 2051]), legacy(&[0, 1023, 2051]));
        for cuts in [
            &[0, 2051][..],
            &[0, 1023, 2051],
            &[0, 1024, 1025, 2051],
            &[0, 1, 1, 1024, 1025, 2051],
        ] {
            let answers = local::run(cuts.len() - 1, |rank| {
                let peers = current().unwrap();
                let mut columns = super::super::sum::Columns::new();
                for i in cuts[rank]..cuts[rank + 1] {
                    columns.push(cells(i).extensive()).unwrap();
                }
                let mut budget = SourceBudget {
                    seconds: 2.5,
                    ..SourceBudget::default()
                };
                let counts = budget
                    .combine(&*peers, cuts[rank + 1] - cuts[rank], columns)
                    .unwrap();
                (budget, counts)
            });
            for (rank, (b, counts)) in answers.into_iter().enumerate() {
                assert_eq!(counts, (cuts[rank], 2051));
                assert_eq!(b.seconds, 2.5);
                assert_eq!(
                    b.extensive().map(f64::to_bits),
                    expected.extensive().map(f64::to_bits)
                );
                assert_eq!(thermal(b).to_bits(), thermal(expected).to_bits());
            }
        }
    }
}
