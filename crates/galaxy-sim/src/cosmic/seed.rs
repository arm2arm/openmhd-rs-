//! A read-only K08 query on a synchronized gravity endpoint. The distributed
//! mesh gives its potential in global name slices, the tree in Hilbert order.
use super::{
    ComovingParticle, CosmicError, K08, K08Config, Peers, Reductions, Universe, Vec3,
    exchange_sized, peers, range,
};
use crate::{
    vector::{norm, sub},
    voronoi::Domain,
};

impl Universe {
    /// Locate the minimum of the self-subtracted TreePM potential in one
    /// designated halo without changing the box. Call on all ranks after the
    /// seed epoch has been reached. This does a weighed solve at the current
    /// positions. It does not enable sinks or consume any gas.
    pub fn k08_seed_site(&self, config: K08Config) -> Result<Vec3, CosmicError> {
        let eligible = self.a.is_finite()
            && self.a >= config.seed_a
            && self.black_hole().is_none()
            && config
                .validate(
                    0.0,
                    self.gas.domain.width[0],
                    self.particles(),
                    self.gas.count(),
                )
                .is_ok();
        if !peers::agree(eligible)
            || !peers::alike(&[
                self.a,
                config.seed_a,
                config.anchor as f64,
                config.radius_kpc_h,
            ])
        {
            return Err(CosmicError::Setup(
                "invalid, premature or inconsistent K08 seed query",
            ));
        }
        self.gravity_for(true, Some(&K08::new(config)))?
            .seed_site
            .ok_or(CosmicError::Setup("missing seed potential"))
    }
}

// Inverse of peers::range, including empty owners.
fn owner(name: usize, size: usize, count: usize) -> usize {
    ((name + 1) * size - 1) / count
}

/// Join one short-range potential per name, without gathering a catalogue.
/// Only the seed endpoint pays for these messages. A missing, nonfinite,
/// misrouted or duplicate term invalidates the solve on every rank.
pub(super) fn add_short<'a>(
    peers: &dyn Peers,
    count: usize,
    specific: &mut [f64],
    local: impl Iterator<Item = (&'a ComovingParticle, f64)>,
) -> Result<(), String> {
    let (rank, size) = (peers.rank(), peers.size());
    let mine = range(rank, size, count);
    let mut valid = specific.len() == mine.len();
    let mut out = vec![Vec::new(); size];
    for (p, value) in local {
        let name = p.id().entity().counter() as usize;
        if name >= count || !value.is_finite() {
            valid = false;
            continue;
        }
        out[owner(name, size, count)].extend([name as f64, value]);
    }
    let home = std::mem::take(&mut out[rank]);
    let mut found = exchange_sized(peers, out)?;
    found[rank] = home;
    let mut seen = vec![false; specific.len()];
    for words in found {
        let (rows, rest) = words.as_chunks::<2>();
        valid &= rest.is_empty();
        for &[name, value] in rows {
            let i = name as usize;
            if !mine.contains(&i) || i as f64 != name || i - mine.start >= specific.len() {
                valid = false;
                continue;
            }
            let j = i - mine.start;
            valid &= !seen[j];
            seen[j] = true;
            specific[j] += value;
            valid &= specific[j].is_finite();
        }
    }
    if !peers::agree(valid && seen.into_iter().all(|v| v)) {
        return Err("invalid TreePM seed potential row".into());
    }
    Ok(())
}

pub(super) struct Aperture {
    pub domain: Domain,
    pub anchor: usize,
    pub radius: f64,
    pub count: usize,
}

impl Aperture {
    pub fn minimum(
        &self,
        layout: &impl Reductions,
        matter: &[ComovingParticle],
        specific: &[f64],
    ) -> Result<Vec3, String> {
        let (rank, size) = (layout.rank(), layout.ranks().get());
        let mine = range(rank, size, self.count);
        let valid = self.anchor < self.count
            && mine.len() == matter.len()
            && mine.len() == specific.len()
            && specific.iter().all(|v| v.is_finite())
            && matter
                .iter()
                .zip(mine.clone())
                .all(|(p, name)| p.id().entity().counter() == name as u64);
        if layout.sum_words([i64::from(!valid)]) != [0] {
            return Err("invalid rows at the seed minimum".into());
        }
        let position = |name| {
            if mine.contains(&name) {
                matter[name - mine.start].position()
            } else {
                [0.; 3]
            }
        };
        let mut centre = position(self.anchor);
        layout.broadcast_row(owner(self.anchor, size, self.count), &mut centre);
        let candidates = matter.iter().zip(specific).zip(mine.clone());
        let best = candidates
            .filter(|((p, _), _)| {
                norm(self.domain.nearest_image(sub(p.position(), centre))) <= self.radius
            })
            .map(|((_, v), name)| (*v, name))
            .min_by(|a, b| a.0.total_cmp(&b.0));
        // Preserve the serial total ordering of signed zeros. Among ties,
        // select the smallest global ID, independent of the tree partition.
        let (v, name) = best.unwrap_or((f64::INFINITY, self.count));
        let [minus_min, has_minus_zero] =
            layout.maxima([-v, f64::from(v.to_bits() == (-0.0f64).to_bits())]);
        let tied = -v == minus_min && (v != 0. || has_minus_zero == 0. || v.is_sign_negative());
        let [minus_name] = layout.maxima([-(if tied { name } else { self.count } as f64)]);
        let winner = (-minus_name) as usize;
        if winner >= self.count {
            return Err("no TreePM samples in the seed region".into());
        }
        let mut site = position(winner);
        layout.broadcast_row(owner(winner, size, self.count), &mut site);
        Ok(site)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use cosmology::{EntityId, ParticleId};
    use mhd_parallel::peers::{PeerLayout, current, local};

    fn sample(name: usize) -> ComovingParticle {
        let id = ParticleId::new(EntityId::new(0, name as u64));
        let x = [0.98, 0.5, 0.03, 0.01][name];
        ComovingParticle::from_canonical_momentum(id, 1., [x, 0.5, 0.5], [0.; 3]).unwrap()
    }

    const REGION: Aperture = Aperture {
        domain: Domain::cube(1.0, true),
        anchor: 3,
        radius: 0.1,
        count: 4,
    };

    #[test]
    fn periodic_minimum_and_ties() {
        for size in [1, 2, 3, 7] {
            local::run(size, |rank| {
                let peers = current().unwrap();
                let layout = PeerLayout::new(peers.clone());
                let mine = range(rank, size, 4);
                let matter: Vec<_> = mine.clone().map(sample).collect();
                let other: Vec<_> = range(size - rank - 1, size, 4).map(sample).collect();
                for (values, winner) in [
                    ([-1., -99., -1., 2.], 0),
                    ([0., -99., -0., 2.], 2),
                    ([3., -99., 1., -3.], 3),
                ] {
                    let mut phi = vec![-0.; mine.len()];
                    let tree = other
                        .iter()
                        .map(|p| (p, values[p.id().entity().counter() as usize]));
                    add_short(&*peers, 4, &mut phi, tree).unwrap();
                    let got = REGION.minimum(&layout, &matter, &phi).unwrap();
                    assert_eq!(got, sample(winner).position());
                }
            });
        }
    }

    #[test]
    fn bad_row_rejected_on_every_rank() {
        local::run(3, |rank| {
            let peers = current().unwrap();
            let layout = PeerLayout::new(peers.clone());
            let mine = range(rank, 3, 4);
            let matter: Vec<_> = mine.clone().map(sample).collect();
            for wrong in [vec![0, 1, 2], vec![0, 1, 2, 3, 3], vec![0, 1, 2, 4]] {
                let bad: Vec<_> = wrong
                    .into_iter()
                    .filter(|n| n % 3 == rank)
                    .map(sample_or_invalid)
                    .collect();
                let mut phi = vec![0.; mine.len()];
                assert!(add_short(&*peers, 4, &mut phi, bad.iter().map(|p| (p, 1.))).is_err());
            }
            let mut phi = vec![0.; mine.len()];
            if rank == 1 {
                phi[0] = f64::NAN;
            }
            assert!(REGION.minimum(&layout, &matter, &phi).is_err());
        });
    }

    fn sample_or_invalid(name: usize) -> ComovingParticle {
        let id = ParticleId::new(EntityId::new(0, name as u64));
        ComovingParticle::from_canonical_momentum(id, 1., [0.5; 3], [0.; 3]).unwrap()
    }
}
