//! Adapt the solver's object-safe collective interface on the calling thread.
use super::*;
use moving_mesh::three_d::kinetic::contact::OwnedKineticIndex3;

struct Route<'a> {
    layout: &'a dyn Exchange,
    rank: usize,
}

impl parallel::layout::Layout for Route<'_> {
    fn rank(&self) -> usize {
        self.rank
    }
    fn ranks(&self) -> NonZeroUsize {
        self.layout.rank_count()
    }
    fn agree(&self, key: &[u8]) -> std::result::Result<(), String> {
        self.layout.agree_bytes(key)
    }
    fn packets<F>(&self, owners: &[usize], compute: F) -> std::result::Result<Vec<Vec<u8>>, String>
    where
        F: Fn(usize) -> std::result::Result<Vec<u8>, String> + Send + Sync,
    {
        self.layout.exchange(owners, &compute)
    }
    fn peer_messages(&self, out: &[Vec<u8>]) -> std::result::Result<Vec<Vec<u8>>, String> {
        self.layout.direct_messages(out)
    }
}

pub(super) enum Search {
    Full(Box<KineticPeriodicIndex3>),
    Halo(Box<OwnedKineticIndex3>),
}

impl Search {
    pub(super) fn check(
        &self,
        id: CellId,
        budget: usize,
        tight: bool,
    ) -> std::result::Result<(bool, [usize; 2]), GeometryError3> {
        match self {
            Self::Full(index) if !tight => {
                Ok((index.certifies_fixed_vertex_supports(id, budget)?, [0; 2]))
            }
            Self::Full(index) => index.certify_tight_path(id, budget),
            Self::Halo(index) => index.certify_tight_path(id, budget),
        }
    }
}

impl Plan<'_> {
    pub(super) fn search(
        &self,
        g: &ValidatedGeometry3,
        velocity: &BTreeMap<CellId, Vec3>,
        dt: f64,
        budget: usize,
        epoch: [u8; 32],
        work: &mut Work<'_>,
    ) -> Result<Option<Search>> {
        if !work.path_halo {
            return Ok(work
                .compute(|| PeriodicMhd3::path_for_velocity(g, velocity, dt, Some(budget)))?
                .map(|(index, _)| Search::Full(Box::new(index))));
        }
        if !work.tight_path || !self.owner_proofs {
            return Err("trajectory patches require tight owner proofs".into());
        }
        // The upstream accepted state still holds the full coordinates.
        // Preserve the cheap translation and noncrossing product test.
        if work.compute(|| smooth_path(g, velocity, dt).is_ok()) {
            return Ok(None);
        }
        let mut directory = Vec::with_capacity(self.owners.len());
        let mut local = Vec::new();
        for (c, &rank) in g.cells().iter().zip(&self.owners) {
            let site = c.generator;
            directory.push((site.id, rank));
            if rank == self.rank {
                local.push((site, velocity[&site.id]));
            }
        }
        let route = Route {
            layout: self.layout,
            rank: self.rank,
        };
        let index = OwnedKineticIndex3::discover(
            g.domain(),
            epoch,
            &directory,
            &local,
            velocity[&directory[0].0],
            dt,
            &route,
        )?;
        if let Some(p) = &mut work.profile {
            p.path_index[0] += directory.len();
            p.path_index[1] += index.retained();
        }
        Ok(Some(Search::Halo(Box::new(index))))
    }
}
