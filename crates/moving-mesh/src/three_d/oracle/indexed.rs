//! Periodic occupied boxes certify a covering radius for the entire torus.
//! Every point of a true owner cell lies within that radius of its generator.
//! A bisector at distance greater than the radius cannot support even a vertex.
use super::*;
use std::num::NonZeroUsize;
mod motion;
pub use motion::{KineticPeriodicIndex3, PeriodicFaceTopology3, PeriodicFaceWitness3};

const MAX_CANDIDATE_IMAGES: usize = 65_536;

pub(super) struct PeriodicBins {
    size: i64,
    owners: Vec<Vec<usize>>,
    addresses: Vec<[i64; 3]>,
    points: Vec<[D; 3]>,
    offsets: Vec<[i64; 3]>,
    radius_squared: D,
    twice_radius_squared: D,
}

fn flatten([x, y, z]: [i64; 3], size: i64) -> usize {
    ((x * size + y) * size + z) as usize
}

fn interval(edges: &[D], point: &D) -> Result<usize> {
    let mut lo = 0;
    let mut hi = edges.len() - 1;
    while hi - lo > 1 {
        let mid = (lo + hi) / 2;
        if point.cmp(&edges[mid])? == Ordering::Less {
            hi = mid;
        } else {
            lo = mid;
        }
    }
    Ok(lo)
}

fn edges(low: f64, width: &D, size: i64) -> Result<Vec<D>> {
    let anchor = D::from_f64(low);
    (0..=size)
        .map(|i| anchor.add(&width.mul(&D::dyadic(i as u64, size.trailing_zeros() as u8))?))
        .collect()
}

fn corner_radius(point: &[D; 3], address: [i64; 3], edges: &[Vec<D>; 3]) -> Result<D> {
    let mut squared = D::zero();
    for (axis, &bin) in address.iter().enumerate() {
        let low = point[axis].sub(&edges[axis][bin as usize])?;
        let high = edges[axis][bin as usize + 1].sub(&point[axis])?;
        let far = if low.cmp(&high)? == Ordering::Greater {
            low
        } else {
            high
        };
        squared = squared.add(&far.mul(&far)?)?;
    }
    Ok(squared)
}

// A periodic owner/peer pair in the original +/-1 image inventory has an
// unwrapped bin-index difference of at most 2*n-1 in each coordinate.
fn candidate_offsets(
    size: i64,
    width: &[D; 3],
    limit: &D,
    max_offsets: usize,
) -> Result<Vec<[i64; 3]>> {
    let mut axes: [Vec<(i64, D)>; 3] = std::array::from_fn(|_| Vec::new());
    for (extent, axis) in width.iter().zip(&mut axes) {
        let step = extent.mul(&D::dyadic(1, size.trailing_zeros() as u8))?;
        for k in 0..2 * size {
            let gap = step.mul(&D::dyadic((k - 1).max(0) as u64, 0))?;
            let squared = gap.mul(&gap)?;
            if squared.cmp(limit)? == Ordering::Greater {
                break;
            }
            if k != 0 {
                axis.push((-k, squared.clone()));
            }
            axis.push((k, squared));
        }
    }
    let mut offsets = Vec::new();
    for (x, dx) in &axes[0] {
        for (y, dy) in &axes[1] {
            let xy = dx.add(dy)?;
            if xy.cmp(limit)? == Ordering::Greater {
                continue;
            }
            for (z, dz) in &axes[2] {
                if xy.add(dz)?.cmp(limit)? != Ordering::Greater {
                    if offsets.len() == max_offsets {
                        return Err(GeometryError3::ResourceLimit("indexed candidate offsets"));
                    }
                    offsets.push([*x, *y, *z]);
                }
            }
        }
    }
    Ok(offsets)
}

impl PeriodicBins {
    fn new(sites: &[Generator3], domain: Domain3, width: &[D; 3]) -> Result<Self> {
        let points: Vec<_> = sites.iter().map(|s| s.position.map(D::from_f64)).collect();
        let mut size = 1_i64;
        while (2 * size).pow(3) <= sites.len() as i64 {
            size *= 2;
        }
        loop {
            let edges = [
                edges(domain.anchor[0], &width[0], size)?,
                edges(domain.anchor[1], &width[1], size)?,
                edges(domain.anchor[2], &width[2], size)?,
            ];
            let mut owners = vec![Vec::new(); size.pow(3) as usize];
            let mut addresses = Vec::with_capacity(points.len());
            for (owner, point) in points.iter().enumerate() {
                let address = [
                    interval(&edges[0], &point[0])? as i64,
                    interval(&edges[1], &point[1])? as i64,
                    interval(&edges[2], &point[2])? as i64,
                ];
                owners[flatten(address, size)].push(owner);
                addresses.push(address);
            }
            if owners.iter().any(Vec::is_empty) {
                size /= 2;
                continue;
            }
            let mut radius_squared = D::zero();
            for occupants in &owners {
                let witness = occupants[0];
                let address = addresses[witness];
                let mut best = corner_radius(&points[witness], address, &edges)?;
                for &other in &occupants[1..] {
                    let squared = corner_radius(&points[other], address, &edges)?;
                    if squared.cmp(&best)? == Ordering::Less {
                        best = squared;
                    }
                }
                if best.cmp(&radius_squared)? == Ordering::Greater {
                    radius_squared = best;
                }
            }
            let twice_radius_squared = radius_squared.add(&radius_squared)?;
            let limit = twice_radius_squared.add(&twice_radius_squared)?;
            return Ok(Self {
                size,
                owners,
                addresses,
                points,
                offsets: candidate_offsets(size, width, &limit, usize::MAX)?,
                radius_squared,
                twice_radius_squared,
            });
        }
    }

    fn candidate_bins<'a>(
        &'a self,
        owner: usize,
        offsets: &'a [[i64; 3]],
    ) -> impl Iterator<Item = (Image3, &'a [usize])> + 'a {
        offsets.iter().filter_map(move |shift| {
            let target: [i64; 3] = std::array::from_fn(|i| self.addresses[owner][i] + shift[i]);
            let image = Image3(target.map(|a| a.div_euclid(self.size)));
            if image.0.iter().any(|v| !(-1..=1).contains(v)) {
                return None;
            }
            let address = target.map(|a| a.rem_euclid(self.size));
            Some((image, self.owners[flatten(address, self.size)].as_slice()))
        })
    }

    fn displacement(
        &self,
        owner: usize,
        peer: usize,
        image: Image3,
        width: &[D; 3],
    ) -> Result<[D; 3]> {
        let mut d = vector_sub(&self.points[peer], &self.points[owner])?;
        for ((value, wrap), extent) in d.iter_mut().zip(image.0).zip(width) {
            match wrap {
                1 => *value = value.add(extent)?,
                -1 => *value = value.sub(extent)?,
                _ => {}
            }
        }
        Ok(d)
    }

    pub(super) fn planes(
        &self,
        owner: usize,
        sites: &[Generator3],
        domain: Domain3,
        width: &[D; 3],
    ) -> Result<Vec<Plane>> {
        let mut planes = box_planes(owner, sites, domain, width)?;
        let mut examined = 0;
        for (image, occupants) in self.candidate_bins(owner, &self.offsets) {
            examined += occupants.len();
            if examined > MAX_CANDIDATE_IMAGES {
                return Err(GeometryError3::ResourceLimit(
                    "indexed candidate images per owner",
                ));
            }
            for &peer in occupants {
                if owner == peer && image.0.iter().filter(|v| **v != 0).count() <= 1 {
                    continue;
                }
                let d = self.displacement(owner, peer, image, width)?;
                let h = exact_dot(&d, &d)?.half();
                if h.cmp(&self.twice_radius_squared)? != Ordering::Greater {
                    planes.push(plane_from_bisector(
                        sites[owner],
                        sites[peer],
                        peer,
                        image,
                        d,
                        h,
                    )?);
                }
            }
        }
        // Preserve the all-pairs clipping order for the retained constraints.
        planes[6..].sort_unstable_by_key(|p| (p.neighbour, p.wrapped_image));
        Ok(planes)
    }

    pub(super) fn check_radius(&self, point: &Point) -> Result<()> {
        let limit = self
            .radius_squared
            .mul(&point.denominator.mul(&point.denominator)?)?;
        if exact_dot(&point.numerator, &point.numerator)?.cmp(&limit)? == Ordering::Greater {
            return Err(GeometryError3::InvalidTopology(
                "indexed vertex outside covering radius",
            ));
        }
        Ok(())
    }
}

/// Exact indexed face queries on one represented periodic cloud. A positive
/// query validates both clips, including their common lifted polygon.
pub struct IndexedPeriodicFaces3 {
    sites: Vec<Generator3>,
    domain: Domain3,
    width: [D; 3],
    length: f64,
    bins: PeriodicBins,
}

impl IndexedPeriodicFaces3 {
    pub fn new(domain: Domain3, sites: &[Generator3]) -> Result<Self> {
        if domain.boundary != Boundary3::Periodic {
            return Err(GeometryError3::InvalidDomain);
        }
        let sites = checked_inputs(domain, sites, HalfSpaceOracle3::MAX_INDEXED_GENERATORS)?;
        let width = domain.width.map(D::from_f64);
        let length = domain.width.into_iter().fold(0.0_f64, f64::max);
        let bins = PeriodicBins::new(&sites, domain, &width)?;
        Ok(Self {
            sites,
            domain,
            width,
            length,
            bins,
        })
    }

    fn clipping(&self, supported: bool) -> OwnerClipping<'_> {
        OwnerClipping {
            generators: &self.sites,
            domain: self.domain,
            width: &self.width,
            length: self.length,
            motion_bounds: false,
            bins: Some(&self.bins),
            supported,
        }
    }

    pub fn positive_face(&self, key: FaceKey3) -> Result<bool> {
        let FaceKey3::Interior { lo, hi, .. } = key else {
            return Err(GeometryError3::InvalidDomain);
        };
        let owner = |id| {
            self.sites
                .binary_search_by_key(&id, |site| site.id)
                .map_err(|_| GeometryError3::InvalidTopology("indexed face owner is absent"))
        };
        let (left, right) = (owner(lo)?, owner(hi)?);
        let work = self.clipping(false);
        let mut piece = OwnerAssembly::default();
        work.append_owner(left, &mut piece)?;
        if left != right {
            work.append_owner(right, &mut piece)?;
        }
        let Some(sides) = piece.raw.remove(&key) else {
            return Ok(false);
        };
        assembly::ClosedFace::from_owners(key, sides, &self.sites, &self.width, self.length)?;
        Ok(true)
    }
}

impl HalfSpaceOracle3 {
    pub const MAX_INDEXED_GENERATORS: usize = if cfg!(feature = "large-geometry-budget") {
        64 * 64 * 64
    } else {
        Self::MAX_GENERATORS
    };

    /// Clip an irregular periodic epoch with exact bin exclusion, retaining all
    /// active vertex planes, including non-facet and diagonal self contacts.
    pub fn build_supported_indexed_periodic(
        domain: Domain3,
        sites: &[Generator3],
    ) -> Result<SupportedGeometry3> {
        let mut support = Vec::new();
        let geometry = Self::clip_indexed_periodic(domain, sites, Some(&mut support))?;
        Ok(SupportedGeometry3 {
            geometry,
            support,
            cartesian_product: false,
        })
    }

    /// Rebuild the periodic cell and shared-face geometry using exact bin exclusion.
    /// Volume and face-motion calculations need no vertex-plane support catalog.
    pub fn build_indexed_periodic(
        domain: Domain3,
        sites: &[Generator3],
    ) -> Result<ValidatedGeometry3> {
        Self::clip_indexed_periodic(domain, sites, None)
    }

    fn clip_indexed_periodic(
        domain: Domain3,
        sites: &[Generator3],
        support: Option<&mut Vec<FaceSupport3>>,
    ) -> Result<ValidatedGeometry3> {
        let cloud = IndexedPeriodicFaces3::new(domain, sites)?;
        let work = cloud.clipping(support.is_some());
        let mut assembly = assembly::PeriodicAssembly::default();
        crate::parallel::visit_ordered(
            cloud.sites.len(),
            NonZeroUsize::new(crate::parallel::team_size()).unwrap(),
            NonZeroUsize::MIN,
            |owner| {
                let mut piece = OwnerAssembly::default();
                work.append_owner(owner, &mut piece).map(|()| piece)
            },
            |owner, piece| assembly.append(owner, piece, &cloud.sites, &cloud.width, cloud.length),
        )?;
        assembly.complete_pairs(&cloud.sites, &cloud.width, cloud.length)?;
        assembly.finish(domain, cloud.length, support)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use galaxy_types::EntityId;

    #[test]
    fn local_face_queries_match_the_all_pairs_polygons_and_self_images() {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let mut sites: Vec<_> = (0..8)
            .map(|i| Generator3 {
                id: CellId::new(EntityId::new(4, i)),
                position: [i / 4, (i / 2) % 2, i % 2].map(|j| 0.25 + 0.5 * j as f64),
                winding: Image3::ZERO,
            })
            .collect();
        sites[0].position[0] += 1. / 64.;
        sites[7].winding = Image3([-2, 1, 0]);
        for cloud in [&sites[..1], &sites[..]] {
            let reference = HalfSpaceOracle3::build(domain, cloud).unwrap();
            let candidate = IndexedPeriodicFaces3::new(domain, cloud).unwrap();
            for face in reference.faces() {
                assert!(candidate.positive_face(face.key).unwrap());
            }
            assert!(
                !candidate
                    .positive_face(FaceKey3::Interior {
                        lo: cloud[0].id,
                        hi: cloud[0].id,
                        hi_image: Image3([7, 0, 0]),
                    })
                    .unwrap()
            );
        }
    }
}
