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
    motion_squared: D,
}

/// For cover radius R and maximum frame-relative displacement M, a
/// competitor that ever touches the true cell starts at d <= 2R + 4M.
/// With q = d² - 4R² - 16M², the residual test q² <= 256 R² M² is
/// equivalent only on the positive branch. Equality must be retained.
struct SweptBound {
    base: D,
    cross_squared: D,
}

impl SweptBound {
    fn new(radius_squared: &D, motion_squared: &D) -> Result<Self> {
        Ok(Self {
            base: radius_squared
                .mul(&D::dyadic(4, 0))?
                .add(&motion_squared.mul(&D::dyadic(16, 0))?)?,
            cross_squared: radius_squared
                .mul(motion_squared)?
                .mul(&D::dyadic(256, 0))?,
        })
    }

    fn includes(&self, distance_squared: &D) -> Result<bool> {
        if distance_squared.cmp(&self.base)? != Ordering::Greater {
            return Ok(true);
        }
        let q = distance_squared.sub(&self.base)?;
        Ok(q.mul(&q)?.cmp(&self.cross_squared)? != Ordering::Greater)
    }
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
        Self::from_bins(domain, sites, velocities, duration, bins, motion_squared)
    }

    pub(super) fn broad_limit(radius_squared: &D, motion_squared: &D) -> Result<D> {
        radius_squared
            .mul(&D::dyadic(8, 0))?
            .add(&motion_squared.mul(&D::dyadic(32, 0))?)
    }

    pub(super) fn from_bins(
        domain: Domain3,
        sites: Vec<Generator3>,
        velocities: Vec<Vec3>,
        duration: f64,
        bins: PeriodicBins,
        motion_squared: D,
    ) -> Result<Self> {
        let width = domain.width.map(D::from_f64);
        let separation_squared_limit = Self::broad_limit(&bins.radius_squared, &motion_squared)?;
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
            motion_squared,
        })
    }

    fn nearby_sites(&self, owner: usize) -> Result<BTreeSet<usize>> {
        Ok(self.sites_for_path(owner, None)?.0)
    }

    fn sites_for_path(
        &self,
        owner: usize,
        bound: Option<&SweptBound>,
    ) -> Result<(BTreeSet<usize>, usize)> {
        let mut nearby = BTreeSet::from([owner]);
        let mut excluded = BTreeSet::new();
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
                let distance = dot(&relative, &relative)?;
                if distance.cmp(&self.separation_squared_limit)? == Ordering::Greater {
                    continue;
                }
                // A later periodic image of the same peer may be closer.
                // Only a retained image can end the search for that site.
                if let Some(bound) = bound {
                    if !bound.includes(&distance)? {
                        excluded.insert(peer);
                        continue;
                    }
                    excluded.remove(&peer);
                }
                nearby.insert(peer);
            }
        }
        Ok((nearby, excluded.len()))
    }

    /// Check the same fixed-support predicate with the sharper swept cover.
    /// The two counts include the owner and count each real site once.
    /// The broad bin search, image cap and exact contact checks still apply.
    pub fn certify_tight_path(
        &self,
        owner: CellId,
        max_planes: usize,
    ) -> Result<(bool, [usize; 2])> {
        let index = self
            .sites
            .binary_search_by_key(&owner, |site| site.id)
            .map_err(|_| GeometryError3::InvalidTopology("unknown indexed path owner"))?;
        let limit = SweptBound::new(&self.bins.radius_squared, &self.motion_squared)?;
        let (nearby, omitted) = self.sites_for_path(index, Some(&limit))?;
        let counts = [nearby.len() + omitted, nearby.len()];
        let path = self.path_from_sites(index, nearby, max_planes)?;
        Ok((path.certifies_fixed_vertex_supports()?, counts))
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
        self.path_from_sites(index, self.nearby_sites(index)?, max_planes)
    }

    fn path_from_sites(
        &self,
        index: usize,
        nearby: BTreeSet<usize>,
        max_planes: usize,
    ) -> Result<KineticCellPath3> {
        let (sites, velocities): (Vec<_>, Vec<_>) = nearby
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
    fn exact_swept_cover_includes_ties_and_rejects_the_next_dyadic() {
        for (r, m) in [(0, 0), (1, 0), (0, 1), (3, 1), (1, 13), (7, 4)] {
            let b = SweptBound::new(&D::dyadic(r * r, 0), &D::dyadic(m * m, 0)).unwrap();
            let limit = D::dyadic((2 * r + 4 * m).pow(2), 0);
            let eps = D::dyadic(1, 100);
            assert!(b.includes(&D::zero()).unwrap());
            assert!(b.includes(&limit).unwrap());
            assert!(!b.includes(&limit.add(&eps).unwrap()).unwrap());
            if r + m > 0 {
                assert!(b.includes(&limit.sub(&eps).unwrap()).unwrap());
            }
        }
    }

    #[test]
    fn exact_index_keeps_every_tied_corner_in_a_wrapped_grid() {
        let (domain, sites) = grid();
        let speeds = sites.iter().map(|g| (g.id, [4., -3., 2.])).collect();
        let index = KineticPeriodicIndex3::new(domain, &sites, &speeds, 0.125).unwrap();
        let bound = SweptBound::new(&index.bins.radius_squared, &index.motion_squared).unwrap();
        for owner in [0, 21, 42, 63] {
            let old = index.nearby_sites(owner).unwrap();
            let (new, rejected) = index.sites_for_path(owner, Some(&bound)).unwrap();
            assert!(new.is_subset(&old));
            assert_eq!(new.len() + rejected, old.len());
            assert!(rejected > 0);
            let point = |i: usize| [i / 16, i / 4 % 4, i % 4];
            for peer in 0..64 {
                let corner = point(owner)
                    .into_iter()
                    .zip(point(peer))
                    .all(|(i, j)| i.abs_diff(j) != 2);
                if corner {
                    assert!(new.contains(&peer));
                }
            }
            let (verdict, counts) = index.certify_tight_path(sites[owner].id, 24_000).unwrap();
            assert_eq!(counts, [old.len(), new.len()]);
            assert!(verdict);
        }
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
        let (fixed, counts) = index.certify_tight_path(owner, 24_000).unwrap();
        assert!(fixed && counts[0] >= counts[1]);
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
            moving.certify_tight_path(owner, 32_000),
            Err(GeometryError3::CoincidentGenerators { first, second }) if first == owner && second == peer
        ));
        assert!(matches!(
            moving.certifies_fixed_vertex_supports(owner, 32_000),
            Err(GeometryError3::CoincidentGenerators { first, second }) if first == owner && second == peer
        ));
    }
}
