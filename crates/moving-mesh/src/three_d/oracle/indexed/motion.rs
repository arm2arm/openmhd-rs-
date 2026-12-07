//! The static occupied-bin cover, enlarged by exact relative motion bounds.
mod topology;
use super::{CoverPhase, MAX_CANDIDATE_IMAGES, PeriodicBins, candidate_offsets};
use crate::three_d::kinetic::contact::KineticCellPath3;
use crate::three_d::oracle::{Result, checked_inputs, vector_sub};
use crate::three_d::{
    Boundary3, Domain3, Generator3, GeometryError3, HalfSpaceOracle3, Vec3,
    exact::{D, dot},
};
use galaxy_types::CellId;
use std::cmp::Ordering;
use std::collections::{BTreeMap, BTreeSet};
pub use topology::{PeriodicFaceTopology3, PeriodicFaceWitness3};

/// Spatial index shared by owner-cell certificates for a frozen affine path
/// on the periodic torus. All exclusion tests use exact input dyadics.
pub struct KineticPeriodicIndex3 {
    domain: Domain3,
    width: [D; 3],
    sites: Vec<Generator3>,
    velocities: Vec<Vec3>,
    duration: f64,
    bins: PeriodicBins,
    offsets: Vec<[i64; 3]>,
    separation_squared_limit: D,
}

impl KineticPeriodicIndex3 {
    pub fn new(
        domain: Domain3,
        catalog: &[Generator3],
        velocities: &BTreeMap<CellId, Vec3>,
        duration: f64,
    ) -> Result<Self> {
        if domain.boundary != Boundary3::Periodic || !duration.is_finite() || duration <= 0. {
            return Err(GeometryError3::InvalidDomain);
        }
        let sites = checked_inputs(domain, catalog, HalfSpaceOracle3::MAX_INDEXED_GENERATORS)?;
        if velocities.len() != sites.len() {
            return Err(GeometryError3::InvalidTopology(
                "indexed path velocity keys",
            ));
        }
        let velocities =
            sites
                .iter()
                .map(|site| {
                    let velocity = velocities.get(&site.id).copied().ok_or(
                        GeometryError3::InvalidTopology("indexed path velocity keys"),
                    )?;
                    if !velocity.into_iter().all(f64::is_finite) {
                        return Err(GeometryError3::NonFiniteGenerator { id: site.id });
                    }
                    Ok(velocity)
                })
                .collect::<Result<Vec<_>>>()?;
        let width = domain.width.map(D::from_f64);
        let bins = PeriodicBins::new(&sites, domain, &width, CoverPhase::Anchored)?;
        let step = D::from_f64(duration);
        let step_squared = step.mul(&step)?;
        let frame = velocities[0].map(D::from_f64);
        let mut speed_squared = D::zero();
        for velocity in &velocities {
            let relative = vector_sub(&velocity.map(D::from_f64), &frame)?;
            let squared = dot(&relative, &relative)?;
            if squared.cmp(&speed_squared)? == Ordering::Greater {
                speed_squared = squared;
            }
        }
        // After removing the common drift, every site moves by at most M.
        // The initial cover of radius R expands to R+M. If a peer is tight
        // at any point in the true cell, its separation from the owner is
        // at most 2(R+M) there, and at most 2R+4M at the start. Use
        // (2R+4M)^2 <= 8R^2+32M^2 to keep the exclusion entirely dyadic.
        let motion_squared = step_squared.mul(&speed_squared)?;
        let separation_squared_limit = bins
            .radius_squared
            .mul(&D::dyadic(8, 0))?
            .add(&motion_squared.mul(&D::dyadic(32, 0))?)?;
        let offsets = candidate_offsets(
            bins.size,
            &width,
            &separation_squared_limit,
            MAX_CANDIDATE_IMAGES,
        )?;
        Ok(Self {
            domain,
            width,
            sites,
            velocities,
            duration,
            bins,
            offsets,
            separation_squared_limit,
        })
    }

    fn nearby_sites(&self, owner: usize) -> Result<BTreeSet<usize>> {
        let mut nearby = BTreeSet::from([owner]);
        let mut examined = 0;
        for (image, occupants) in self.bins.candidate_bins(owner, &self.offsets) {
            examined += occupants.len();
            if examined > MAX_CANDIDATE_IMAGES {
                return Err(GeometryError3::ResourceLimit(
                    "indexed path candidate images",
                ));
            }
            for &peer in occupants {
                if nearby.contains(&peer) {
                    continue;
                }
                let relative = self.bins.displacement(owner, peer, image, &self.width)?;
                if dot(&relative, &relative)?.cmp(&self.separation_squared_limit)?
                    != Ordering::Greater
                {
                    nearby.insert(peer);
                }
            }
        }
        Ok(nearby)
    }

    /// Prove fixed vertex supports for one owner using the complete local
    /// inventory. Omitted real sites are strictly inactive on the true cell
    /// for the entire path, so the retained facets define the same cell.
    /// Resource-limit and collision errors propagate from the exact path.
    pub fn certifies_fixed_vertex_supports(
        &self,
        owner: CellId,
        max_planes: usize,
    ) -> Result<bool> {
        let index = self
            .sites
            .binary_search_by_key(&owner, |site| site.id)
            .map_err(|_| GeometryError3::InvalidTopology("unknown indexed path owner"))?;
        self.owner_path(index, max_planes)?
            .certifies_fixed_vertex_supports()
    }

    fn owner_path(&self, index: usize, max_planes: usize) -> Result<KineticCellPath3> {
        let (sites, velocities): (Vec<_>, Vec<_>) = self
            .nearby_sites(index)?
            .into_iter()
            .map(|peer| (self.sites[peer], self.velocities[peer]))
            .unzip();
        KineticCellPath3::new(
            self.domain,
            [0.; 3],
            &sites,
            &velocities,
            self.sites[index].id,
            self.duration,
            max_planes,
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::three_d::Image3;
    use galaxy_types::EntityId;

    fn grid() -> (Domain3, Vec<Generator3>) {
        let sites = (0..64)
            .map(|i| Generator3 {
                id: CellId::new(EntityId::new(1, i + 1)),
                position: [i / 16, (i / 4) % 4, i % 4].map(|x| (x as f64 + 0.5) / 4.),
                winding: Image3::ZERO,
            })
            .collect();
        (
            Domain3 {
                anchor: [0.; 3],
                width: [1.; 3],
                boundary: Boundary3::Periodic,
            },
            sites,
        )
    }

    #[test]
    fn swept_index_matches_all_pairs_on_a_wrapping_product_path() {
        let (domain, mut sites) = grid();
        let owner = sites[49].id;
        sites[49].winding = Image3([-2, 1, 0]);
        let ordered: Vec<_> = sites
            .iter()
            .map(|g| [2. + g.position[0] / 32., -0.5, 0.25])
            .collect();
        let velocities = sites
            .iter()
            .zip(&ordered)
            .map(|(g, &v)| (g.id, v))
            .collect();
        let path =
            KineticCellPath3::new(domain, [0.; 3], &sites, &ordered, owner, 0.25, 24_000).unwrap();
        let index = KineticPeriodicIndex3::new(domain, &sites, &velocities, 0.25).unwrap();
        assert!(index.nearby_sites(49).unwrap().len() < sites.len());
        assert!(path.certifies_fixed_vertex_supports().unwrap());
        assert!(
            index
                .certifies_fixed_vertex_supports(owner, 24_000)
                .unwrap()
        );
        sites.reverse();
        let reordered = KineticPeriodicIndex3::new(domain, &sites, &velocities, 0.25).unwrap();
        assert_eq!(
            index.nearby_sites(49).unwrap(),
            reordered.nearby_sites(49).unwrap()
        );
    }

    #[test]
    fn swept_index_retains_a_colliding_initially_distant_peer() {
        let (domain, sites) = grid();
        let owner = sites[0].id;
        let mut velocities: BTreeMap<_, _> = sites.iter().map(|g| (g.id, [0.; 3])).collect();
        let stationary = KineticPeriodicIndex3::new(domain, &sites, &velocities, 1.).unwrap();
        // Choose a peer opposite the owner along all three periodic axes.
        let peer = sites[42].id;
        assert!(!stationary.nearby_sites(0).unwrap().contains(&42));
        velocities.insert(peer, [-0.75; 3]);
        let moving = KineticPeriodicIndex3::new(domain, &sites, &velocities, 1.).unwrap();
        assert!(moving.nearby_sites(0).unwrap().contains(&42));
        assert!(matches!(
            moving.certifies_fixed_vertex_supports(owner, 32_000),
            Err(GeometryError3::CoincidentGenerators { first, second }) if first == owner && second == peer
        ));
    }
}
