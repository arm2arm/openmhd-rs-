//! Joint multirate short gravity on the collisionless particles alive
//! at the opening of a G3 interval. All source transfers occur afterwards.
use super::{
    ComovingParticle, CosmicError, DistributedTreePm, Drift, EntityId, LocalLayout, NonZeroUsize,
    ParticleId, PeerLayout, Reductions, Universe,
    block_clock::{index, return_orbits},
    current, failed, noted, peers, range, shift,
};
use cosmology::BlockStepReport;

/// Which short pairs to resolve inside the next synchronized interval.
/// The two block variants take (eta, maximum bin). For all variants the
/// PM field, gas interactions and source events use the outer boundaries.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum GravityClock {
    Shared,
    Dark(f64, u8),
    Particles(f64, u8),
}

impl GravityClock {
    pub(super) fn settings(self) -> (f64, f64, u8) {
        match self {
            Self::Shared => (0., 0., 0),
            Self::Dark(eta, depth) => (1., eta, depth),
            Self::Particles(eta, depth) => (2., eta, depth),
        }
    }
}

impl From<Option<(f64, u8)>> for GravityClock {
    fn from(dark: Option<(f64, u8)>) -> Self {
        dark.map_or(Self::Shared, |(eta, depth)| Self::Dark(eta, depth))
    }
}

/// Global counts for one accepted interval, before births or seed insertion.
/// Bin zero spans the outer step, bin b has 2^b intervals in ln(a).
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ParticleStepReport {
    pub gravity: BlockStepReport,
    pub dark_per_bin: Vec<usize>,
    pub stars_per_bin: Vec<usize>,
    pub hole_bin: Option<u8>,
}

impl Universe {
    /// Advance G3 with block gravity for all dark matter, existing
    /// stars and an optional K08 sink. Cross-species short pairs follow
    /// the faster partner. The starting particle-only TreePM field sets
    /// the bins. Gas retains its Courant schedule. Births, seed assembly
    /// and feedback occur after the synchronized closing kick.
    ///
    /// Call collectively with the same arguments on all ranks. Failed
    /// trials leave the live box unchanged. Requires dark matter, stellar
    /// sources and a fixed gas catalogue. Winds require a divided box. See also [Self::step_dark_blocks].
    pub fn step_particle_blocks(
        &mut self,
        end: f64,
        eta: f64,
        maximum_bin: u8,
    ) -> Result<ParticleStepReport, CosmicError> {
        if !self.matching_step(end, GravityClock::Particles(eta, maximum_bin)) {
            return Err(CosmicError::Setup(
                "different particle block clocks across ranks",
            ));
        }
        let ready = self.sources().is_some_and(|s| {
            self.divided.is_some() || (s.config.wind.is_none() && s.wind_credits_j().is_none())
        }) && self.particles() > 0
            && self.lightest == 0.
            && self.heaviest == 0.
            && self.gas.domain.shear == Default::default()
            && self.divided.is_some() == self.gas.part().is_some()
            && (self.divided.is_some() || current().is_none_or(|p| p.size() == 1))
            && self.pull.len()
                == self.gas.own().len()
                    + self.dark.len()
                    + self.stars().len()
                    + usize::from(self.black_hole().is_some());
        if !peers::agree(ready) {
            return Err(CosmicError::Setup(
                "particle blocks require G3, dark matter, fixed cells and a divided box for winds",
            ));
        }
        if !(eta.is_finite() && eta > 0. && maximum_bin <= 16) {
            return Err(CosmicError::Setup(
                "invalid particle block accuracy or depth",
            ));
        }
        self.source_transaction(end, |trial, end| {
            let next = trial.next_epoch(end)?;
            let report = noted("particle blocks", || match current() {
                Some(p) => trial.particle_drift(&PeerLayout::new(p), next, eta, maximum_bin),
                None => {
                    let threads = NonZeroUsize::new(rayon::current_num_threads());
                    let layout = LocalLayout(threads.unwrap_or(NonZeroUsize::MIN));
                    trial.particle_drift(&layout, next, eta, maximum_bin)
                }
            })
            .map_err(CosmicError::Gravity)?;
            let site = trial.advance_to(next, end, Drift::Particles)?;
            Ok((site, report))
        })
    }

    // Only the private transaction is mutated. Its opening endpoint
    // includes the full (gas + particles) kick, exactly once.
    fn particle_drift<L: Reductions>(
        &mut self,
        layout: &L,
        next: f64,
        eta: f64,
        maximum_bin: u8,
    ) -> Result<ParticleStepReport, String> {
        let (rank, size) = (layout.rank(), layout.ranks().get());
        let dark = self.particles();
        let stars = self.sources().expect("G3").star_count();
        let sink = dark + stars;
        let has_hole = self.black_hole().is_some();
        let own_hole = has_hole && rank == 0;
        // Indices within the collisionless subset. The last index is
        // transient and only names the sink during this particular step.
        let mine = range(rank, size, dark)
            .chain((rank..stars).step_by(size).map(|i| dark + i))
            .chain(own_hole.then_some(sink));
        let (first, _, _) = self.background.step_factors(self.a, next).map_err(failed)?;
        let pull = &self.pull[self.gas.own().len()..];
        let input = self
            .dark
            .iter()
            .map(|p| (p.mass, p.position, p.velocity))
            .chain(
                self.stars()
                    .iter()
                    .map(|p| (p.mass, p.position, p.velocity)),
            )
            .chain(self.owned_hole().map(|p| (p.mass, p.position, p.velocity)));
        let rows = mine
            .clone()
            .zip(input)
            .zip(pull)
            .map(|((i, (mass, pos, u)), &g)| {
                let id = ParticleId::new(EntityId::new(0, i as u64));
                ComovingParticle::from_canonical_momentum(id, mass, pos, shift(u, first, g))
                    .map_err(failed)
            })
            .collect::<Result<Vec<_>, _>>();
        let count = self.dark.len() + self.stars().len() + usize::from(own_hole);
        let mesh = self.split();
        let valid = self.dark.len() == range(rank, size, dark).len()
            && self.stars().len() == stars.saturating_sub(rank).div_ceil(size)
            && self.stars().iter().enumerate().all(|(j, p)| {
                let name = self.gas.count() + dark + rank + j * size;
                p.id.entity() == EntityId::new(0, name as u64)
            })
            && rows.as_ref().is_ok_and(|v| v.len() == count)
            && mesh.is_ok();
        if !peers::agree(valid) {
            return Err("invalid particle clock input or catalogue".into());
        }
        let [gas] = self.sum([0.], |[start]| {
            [self.gas.cells[self.gas.own()]
                .iter()
                .fold(start, |m, q| m + q.mass)]
        });
        // Only three histograms cross the communicator, never an ID table.
        const WIDTH: usize = 17;
        let mut bins = [0i64; 3 * WIDTH];
        let (rows, gravity) = DistributedTreePm::drift_component_observed(
            layout,
            self.background,
            mesh?,
            self.a..next,
            rows?,
            gas,
            eta,
            maximum_bin,
            |p, bin| {
                let kind = usize::from(index(p) >= dark) + usize::from(index(p) >= sink);
                bins[kind * WIDTH + usize::from(bin)] += 1;
            },
        )?;
        let bins = layout.sum_words(bins);
        let n = gravity.particles_per_bin.len();
        let counts = |start: usize| {
            bins[start..start + n]
                .iter()
                .map(|&v| v as usize)
                .collect::<Vec<_>>()
        };
        let (dark_per_bin, stars_per_bin, holes) = (counts(0), counts(WIDTH), counts(2 * WIDTH));
        if dark_per_bin.iter().sum::<usize>() != dark
            || stars_per_bin.iter().sum::<usize>() != stars
            || holes.iter().sum::<usize>() != usize::from(has_hole)
            || (0..n).any(|b| {
                dark_per_bin[b] + stars_per_bin[b] + holes[b] != gravity.particles_per_bin[b]
            })
        {
            return Err("inconsistent component clock populations".into());
        }
        let hole_bin = holes.iter().position(|&n| n == 1).map(|b| b as u8);
        let rows = return_orbits(rows, mine, |i| {
            if i < dark {
                ((i + 1) * size - 1) / dark
            } else if i == sink {
                0
            } else {
                (i - dark) % size
            }
        })?;
        self.install_orbits(layout, &rows)?;
        Ok(ParticleStepReport {
            gravity,
            dark_per_bin,
            stars_per_bin,
            hole_bin,
        })
    }

    fn install_orbits<L: Reductions>(
        &mut self,
        layout: &L,
        rows: &[ComovingParticle],
    ) -> Result<(), String> {
        let masses = self
            .dark
            .iter()
            .map(|p| p.mass)
            .chain(self.stars().iter().map(|p| p.mass))
            .chain(self.owned_hole().map(|p| p.mass));
        let width = self.gas.domain.width[0];
        let valid = masses.eq(rows.iter().map(ComovingParticle::mass))
            && rows
                .iter()
                .all(|p| p.position().iter().all(|x| (0.0..width).contains(x)));
        if !peers::agree(valid) {
            return Err("invalid particle drift mass or periodic position".into());
        }
        let sources = self.sources.as_mut().expect("G3");
        let mut rows = rows.iter();
        for p in &mut self.dark {
            let row = rows.next().expect("checked dark row");
            (p.position, p.velocity) = (row.position(), row.canonical_momentum());
        }
        for p in &mut sources.stars {
            let row = rows.next().expect("checked star row");
            (p.position, p.velocity) = (row.position(), row.canonical_momentum());
        }
        if let Some(h) = sources.k08.as_mut().and_then(|m| m.hole.as_mut()) {
            let mut orbit = [0.; 6];
            if layout.rank() == 0 {
                let particle = rows.next().expect("checked sink row");
                orbit[..3].copy_from_slice(&particle.position());
                orbit[3..].copy_from_slice(&particle.canonical_momentum());
            }
            layout.broadcast_row(0, &mut orbit);
            h.position.copy_from_slice(&orbit[..3]);
            h.velocity.copy_from_slice(&orbit[3..]);
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests;
