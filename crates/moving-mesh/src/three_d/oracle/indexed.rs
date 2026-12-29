//! Periodic occupied boxes certify a covering radius for the entire torus.
//! Every point of a true owner cell lies within that radius of its generator.
//! A bisector at distance greater than the radius cannot support even a vertex.
use super::*;
use mhd_parallel::peers::{Peers, timed};
use std::num::NonZeroUsize;
mod discovery;
pub use discovery::{OwnedKineticIndex3, PeriodicSitePatch3};
mod motion;
mod share;
pub use motion::{KineticPeriodicIndex3, PeriodicFaceTopology3, PeriodicFaceWitness3};

const MAX_CANDIDATE_IMAGES: usize = 65_536;
const MAX_CACHED_OWNER_VERTICES: usize = 1024;

/// Sites or boxes that one thread takes at a time.
const SITE_GRAIN: NonZeroUsize = NonZeroUsize::new(256).unwrap();

enum CoverPhase {
    Anchored,
    Shifted,
}

/// Sorted mapping for a rank-local catalogue. Only the wire and the
/// published geometry use global ordinals. All geometric predicates
/// and exact owner pairing use contiguous slots within this rank.
pub(super) struct SiteOrder {
    pub(super) global: Vec<usize>,
    pub(super) total: usize,
    pub(super) probe: bool,
}

pub(super) struct PeriodicBins {
    pub(super) order: Option<SiteOrder>,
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

fn centered_edges(edges: &[D], point: &D, index: usize) -> Result<Vec<D>> {
    let half_width = edges[index + 1].sub(&edges[index])?.half();
    let shift = point.sub(&edges[index])?.sub(&half_width)?;
    edges.iter().map(|edge| edge.add(&shift)).collect()
}

fn wrap_to_cover(point: &D, edges: &[D], width: &D) -> Result<D> {
    if point.cmp(&edges[0])? == Ordering::Less {
        point.add(width)
    } else if point.cmp(edges.last().expect("nonempty box edges"))? != Ordering::Less {
        point.sub(width)
    } else {
        Ok(point.clone())
    }
}

fn shifted_cover_radius(
    points: &[[D; 3]],
    shifted: &[Vec<D>; 3],
    width: &[D; 3],
    size: i64,
) -> Result<Option<D>> {
    let mut witnesses: Vec<Option<D>> = vec![None; size.pow(3) as usize];
    let found = crate::parallel::map_indexed(points.len(), SITE_GRAIN, |i| -> Result<_> {
        let point = &points[i];
        let p = [
            wrap_to_cover(&point[0], &shifted[0], &width[0])?,
            wrap_to_cover(&point[1], &shifted[1], &width[1])?,
            wrap_to_cover(&point[2], &shifted[2], &width[2])?,
        ];
        let address = [
            interval(&shifted[0], &p[0])? as i64,
            interval(&shifted[1], &p[1])? as i64,
            interval(&shifted[2], &p[2])? as i64,
        ];
        Ok((flatten(address, size), corner_radius(&p, address, shifted)?))
    });
    for found in found {
        let (index, radius) = found?;
        let witness = &mut witnesses[index];
        let better = match witness.as_ref() {
            Some(previous) => radius.cmp(previous)? == Ordering::Less,
            None => true,
        };
        if better {
            *witness = Some(radius);
        }
    }
    let mut radius = D::zero();
    for witness in witnesses {
        let Some(witness) = witness else {
            return Ok(None);
        };
        if witness.cmp(&radius)? == Ordering::Greater {
            radius = witness;
        }
    }
    Ok(Some(radius))
}

fn first_site_cover_radius(
    points: &[[D; 3]],
    edges: &[Vec<D>; 3],
    width: &[D; 3],
    reference_bin: [i64; 3],
    size: i64,
) -> Result<Option<D>> {
    let shifted = [
        centered_edges(&edges[0], &points[0][0], reference_bin[0] as usize)?,
        centered_edges(&edges[1], &points[0][1], reference_bin[1] as usize)?,
        centered_edges(&edges[2], &points[0][2], reference_bin[2] as usize)?,
    ];
    shifted_cover_radius(points, &shifted, width, size)
}

/// Propose a grid phase by putting its edges in the widest gap between site
/// residues. The proposal only chooses the dyadic translation. Acceptance
/// still requires an actual site in every shifted box and an exact radius.
fn gap_centered_edges(
    sites: &[Generator3],
    domain: Domain3,
    edges: &[D],
    size: i64,
    axis: usize,
) -> Result<Vec<D>> {
    let step = domain.width[axis] / size as f64;
    let mut phases = Vec::with_capacity(sites.len());
    for site in sites {
        let phase = ((site.position[axis] - domain.anchor[axis]) / step).rem_euclid(1.);
        if !phase.is_finite() {
            return Err(GeometryError3::Unrepresentable("periodic cover phase"));
        }
        phases.push(phase);
    }
    phases.sort_unstable_by(f64::total_cmp);
    let last = *phases.last().expect("checked nonempty generator list");
    let mut left = last;
    let mut largest_gap = 1. - last + phases[0];
    for pair in phases.windows(2) {
        let gap = pair[1] - pair[0];
        if gap > largest_gap {
            left = pair[0];
            largest_gap = gap;
        }
    }
    let shift = D::from_f64((left + largest_gap * 0.5).rem_euclid(1.) * step);
    edges.iter().map(|edge| edge.add(&shift)).collect()
}

fn gap_centered_cover_radius(
    sites: &[Generator3],
    domain: Domain3,
    points: &[[D; 3]],
    edges: &[Vec<D>; 3],
    width: &[D; 3],
    size: i64,
) -> Result<Option<D>> {
    let shifted = [
        gap_centered_edges(sites, domain, &edges[0], size, 0)?,
        gap_centered_edges(sites, domain, &edges[1], size, 1)?,
        gap_centered_edges(sites, domain, &edges[2], size, 2)?,
    ];
    shifted_cover_radius(points, &shifted, width, size)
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

/// Covering radius when some boxes are empty. The farthest corner of an empty
/// box from any site bounds the distance of all its points to that site, so
/// the sites of the 26 boxes around it can cover it. Occupied boxes use their
/// own sites. `None` if an empty box has only empty neighbours.
fn neighbour_cover_radius(
    points: &[[D; 3]],
    owners: &[Vec<usize>],
    edges: &[Vec<D>; 3],
    width: &[D; 3],
    size: i64,
) -> Result<Option<D>> {
    let nearest = |index: usize| -> Result<Option<D>> {
        let (occupants, index) = (&owners[index], index as i64);
        let address = [index / (size * size), index / size % size, index % size];
        let mut best: Option<D> = None;
        let mut consider = |point: &[D; 3]| -> Result<()> {
            let squared = corner_radius(point, address, edges)?;
            let closer = |old: &D| Ok(squared.cmp(old)? == Ordering::Less);
            if best.as_ref().map_or(Ok(true), closer)? {
                best = Some(squared);
            }
            Ok(())
        };
        for &owner in occupants {
            consider(&points[owner])?;
        }
        if occupants.is_empty() {
            for k in 0..27 {
                let near = [k / 9 - 1, k / 3 % 3 - 1, k % 3 - 1];
                let target: [i64; 3] = std::array::from_fn(|i| address[i] + near[i]);
                let inside = target.map(|a| a.rem_euclid(size));
                for &owner in &owners[flatten(inside, size)] {
                    let mut point = points[owner].clone();
                    for (axis, value) in point.iter_mut().enumerate() {
                        match target[axis].div_euclid(size) {
                            -1 => *value = value.sub(&width[axis])?,
                            1 => *value = value.add(&width[axis])?,
                            _ => {}
                        }
                    }
                    consider(&point)?;
                }
            }
        }
        Ok(best)
    };
    let mut radius = D::zero();
    for best in crate::parallel::map_indexed(owners.len(), SITE_GRAIN, nearest) {
        let Some(best) = best? else {
            return Ok(None);
        };
        if best.cmp(&radius)? == Ordering::Greater {
            radius = best;
        }
    }
    Ok(Some(radius))
}

impl PeriodicBins {
    fn new(
        sites: &[Generator3],
        domain: Domain3,
        width: &[D; 3],
        phase: CoverPhase,
    ) -> Result<Self> {
        let points = crate::parallel::map_indexed(sites.len(), SITE_GRAIN, |i| {
            sites[i].position.map(D::from_f64)
        });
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
            let address = |owner: usize| -> Result<[i64; 3]> {
                let point = &points[owner];
                Ok([
                    interval(&edges[0], &point[0])? as i64,
                    interval(&edges[1], &point[1])? as i64,
                    interval(&edges[2], &point[2])? as i64,
                ])
            };
            let addresses = crate::parallel::map_indexed(points.len(), SITE_GRAIN, address);
            let addresses = addresses.into_iter().collect::<Result<Vec<_>>>()?;
            for (owner, &address) in addresses.iter().enumerate() {
                owners[flatten(address, size)].push(owner);
            }
            let mut radius_squared = if owners.iter().any(Vec::is_empty) {
                match phase {
                    CoverPhase::Anchored => None,
                    CoverPhase::Shifted => {
                        // An unavailable shifted certificate leaves the
                        // original coarser-cover fallback in effect.
                        first_site_cover_radius(&points, &edges, width, addresses[0], size)
                            .ok()
                            .flatten()
                    }
                }
            } else {
                let nearest = |index: usize| -> Result<D> {
                    let occupants = &owners[index];
                    let witness = occupants[0];
                    let address = addresses[witness];
                    let mut best = corner_radius(&points[witness], address, &edges)?;
                    for &other in &occupants[1..] {
                        let squared = corner_radius(&points[other], address, &edges)?;
                        if squared.cmp(&best)? == Ordering::Less {
                            best = squared;
                        }
                    }
                    Ok(best)
                };
                let mut radius = D::zero();
                for best in crate::parallel::map_indexed(owners.len(), SITE_GRAIN, nearest) {
                    let best = best?;
                    if best.cmp(&radius)? == Ordering::Greater {
                        radius = best;
                    }
                }
                Some(radius)
            };
            if matches!(phase, CoverPhase::Shifted) {
                let tighter =
                    gap_centered_cover_radius(sites, domain, &points, &edges, width, size)
                        .ok()
                        .flatten()
                        .filter(|shifted| {
                            radius_squared
                                .as_ref()
                                .is_none_or(|old| shifted.cmp(old) == Ok(Ordering::Less))
                        });
                radius_squared = tighter.or(radius_squared);
                if radius_squared.is_none() {
                    radius_squared = neighbour_cover_radius(&points, &owners, &edges, width, size)
                        .ok()
                        .flatten();
                }
            }
            let Some(radius_squared) = radius_squared else {
                size /= 2;
                continue;
            };
            let twice_radius_squared = radius_squared.add(&radius_squared)?;
            let limit = twice_radius_squared.add(&twice_radius_squared)?;
            return Ok(Self {
                order: None,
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

/// The most recent left owner clipped on one immutable cloud. Consecutive
/// canonical faces share it. Use one value per cloud and per worker.
#[derive(Default)]
pub struct LeftOwner3(Option<(usize, OwnerAssembly)>);

impl IndexedPeriodicFaces3 {
    pub fn new(domain: Domain3, sites: &[Generator3]) -> Result<Self> {
        if domain.boundary != Boundary3::Periodic {
            return Err(GeometryError3::InvalidDomain);
        }
        let sites = checked_inputs(domain, sites, HalfSpaceOracle3::MAX_INDEXED_GENERATORS)?;
        let width = domain.width.map(D::from_f64);
        let length = domain.width.into_iter().fold(0.0_f64, f64::max);
        let bins = PeriodicBins::new(&sites, domain, &width, CoverPhase::Shifted)?;
        Ok(Self {
            sites,
            domain,
            width,
            length,
            bins,
        })
    }

    #[cfg(test)]
    pub(super) fn order_mut(&mut self) -> &mut SiteOrder {
        self.bins.order.as_mut().unwrap()
    }

    pub(super) fn clipping(&self, supported: bool) -> OwnerClipping<'_> {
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
        let owners = self.face_owners(key)?;
        let mut piece = OwnerAssembly::default();
        self.clipping(false).append_owner(owners.0, &mut piece)?;
        self.finish_query(key, owners, piece)
    }

    /// Reuse the most recent left owner on this immutable cloud. Each query
    /// starts with an independent copy of the exact clip and its work budgets.
    pub fn positive_face_reusing_left(&self, last: &mut LeftOwner3, key: FaceKey3) -> Result<bool> {
        let owners = self.face_owners(key)?;
        let left = owners.0;
        if let Some((owner, piece)) = &last.0
            && *owner == left
        {
            return self.finish_query(key, owners, piece.clone());
        }

        last.0 = None;
        let mut piece = OwnerAssembly::default();
        self.clipping(false).append_owner(left, &mut piece)?;
        if piece.retained_vertices <= MAX_CACHED_OWNER_VERTICES {
            last.0 = Some((left, piece.clone()));
        }
        self.finish_query(key, owners, piece)
    }

    fn face_owners(&self, key: FaceKey3) -> Result<(usize, usize)> {
        let FaceKey3::Interior { lo, hi, .. } = key else {
            return Err(GeometryError3::InvalidDomain);
        };
        let owner = |id| {
            self.sites
                .binary_search_by_key(&id, |site| site.id)
                .map_err(|_| GeometryError3::InvalidTopology("indexed face owner is absent"))
        };
        Ok((owner(lo)?, owner(hi)?))
    }

    fn finish_query(
        &self,
        key: FaceKey3,
        (left, right): (usize, usize),
        mut piece: OwnerAssembly,
    ) -> Result<bool> {
        if left != right {
            self.clipping(false).append_owner(right, &mut piece)?;
        }
        let Some(sides) = piece.raw.remove(&key) else {
            return Ok(false);
        };
        assembly::ClosedFace::from_owners(key, sides, &self.sites, &self.width, self.length)?;
        Ok(true)
    }
}

/// What a process keeps of a mesh that several build together.
#[derive(Clone, Copy, PartialEq, Eq)]
enum Keep {
    Everything,
    /// All faces, but polygons and supports of the own cells only.
    OwnPolygons,
    /// As above, without the faces away from the own cells.
    NearFaces,
}

impl HalfSpaceOracle3 {
    pub const MAX_INDEXED_GENERATORS: usize = if cfg!(feature = "large-geometry-budget") {
        128 * 128 * 128
    } else {
        Self::MAX_GENERATORS
    };

    /// Clip an irregular periodic epoch with exact bin exclusion, retaining all
    /// active vertex planes, including non-facet and diagonal self contacts.
    pub fn build_supported_indexed_periodic(
        domain: Domain3,
        sites: &[Generator3],
    ) -> Result<SupportedGeometry3> {
        Self::build_supported_indexed_periodic_with(domain, sites, None)
    }

    /// The same geometry clipped jointly by processes that hold the same
    /// sites. Each of them calls this on its communicating thread.
    pub fn build_supported_indexed_periodic_with(
        domain: Domain3,
        sites: &[Generator3],
        peers: Option<&dyn Peers>,
    ) -> Result<SupportedGeometry3> {
        Self::build_supported_among(domain, sites, peers, Keep::Everything)
    }

    /// As [`Self::build_supported_indexed_periodic_with`], but a process
    /// keeps polygons and supports only for the faces of its own cells, those
    /// of [`mhd_parallel::peers::range`].
    pub fn build_supported_indexed_periodic_divided(
        domain: Domain3,
        sites: &[Generator3],
        peers: &dyn Peers,
    ) -> Result<SupportedGeometry3> {
        Self::build_supported_among(domain, sites, Some(peers), Keep::OwnPolygons)
    }

    /// As [`Self::build_supported_indexed_periodic_divided`], but a process
    /// also drops the faces that touch neither its own cells nor their
    /// neighbours. The others are numbered in their usual order. See
    /// [`ValidatedGeometry3::near`].
    pub fn build_supported_indexed_periodic_near(
        domain: Domain3,
        sites: &[Generator3],
        peers: &dyn Peers,
    ) -> Result<SupportedGeometry3> {
        Self::build_supported_among(domain, sites, Some(peers), Keep::NearFaces)
    }

    fn build_supported_among(
        domain: Domain3,
        sites: &[Generator3],
        peers: Option<&dyn Peers>,
        keep: Keep,
    ) -> Result<SupportedGeometry3> {
        let mut support = Vec::new();
        let (geometry, own) =
            Self::clip_indexed_periodic(domain, sites, Some(&mut support), peers, keep)?;
        Ok(SupportedGeometry3 {
            geometry,
            support,
            support_ordinals: None,
            own_faces: own.map(Into::into),
            cartesian_product: false,
        })
    }

    /// Rebuild the periodic cell and shared-face geometry using exact bin exclusion.
    /// Volume and face-motion calculations need no vertex-plane support catalog.
    pub fn build_indexed_periodic(
        domain: Domain3,
        sites: &[Generator3],
    ) -> Result<ValidatedGeometry3> {
        Ok(Self::clip_indexed_periodic(domain, sites, None, None, Keep::Everything)?.0)
    }

    fn clip_indexed_periodic(
        domain: Domain3,
        sites: &[Generator3],
        support: Option<&mut Vec<FaceSupport3>>,
        peers: Option<&dyn Peers>,
        keep: Keep,
    ) -> Result<(ValidatedGeometry3, Option<Vec<usize>>)> {
        let cloud = timed(peers, "cell search", || {
            IndexedPeriodicFaces3::new(domain, sites)
        })?;
        let work = cloud.clipping(support.is_some());
        if let Some(peers) = peers.filter(|p| p.size() > 1) {
            let shared = share::build(&work, peers, keep)
                .map_err(|_| GeometryError3::InvalidTopology("shared cells"))?;
            if let Some((parts, all_faces)) = shared {
                return timed(Some(peers), "cell faces", || {
                    if keep != Keep::Everything {
                        let near = (keep == Keep::NearFaces).then_some(all_faces);
                        return share::publish(domain, cloud.length, parts, support, peers, near)
                            .map(|(geometry, own)| (geometry, Some(own)));
                    }
                    assembly::publish_closed(domain, cloud.length, parts, support)
                        .map(|geometry| (geometry, None))
                });
            }
        }
        let mut assembly = assembly::PeriodicAssembly::default();
        // Give each worker many independent owners before the ordered
        // assembly barrier. Clipping budgets vary substantially by owner.
        let batch = NonZeroUsize::new(crate::parallel::team_size().saturating_mul(64)).unwrap();
        timed(peers, "cell joining", || {
            crate::parallel::visit_ordered(
                cloud.sites.len(),
                batch,
                NonZeroUsize::MIN,
                |owner| {
                    let mut piece = OwnerAssembly::default();
                    work.append_owner(owner, &mut piece).map(|()| piece)
                },
                |owner, piece| {
                    assembly.append(owner, piece?, &cloud.sites, &cloud.width, cloud.length)
                },
            )
        })?;
        timed(peers, "cell faces", || {
            assembly
                .finish(domain, cloud.length, support)
                .map(|geometry| (geometry, None))
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use galaxy_types::EntityId;

    /// Displaced sites of an n³ box in the unit cube.
    pub(super) fn displaced(n: usize) -> (Domain3, Vec<Generator3>) {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let sites = (0..n.pow(3))
            .map(|i| {
                let shift = |k: usize| ((37 * i + 11 * k) % 64) as f64 / 640.;
                let cell = [i / (n * n), (i / n) % n, i % n];
                let position = std::array::from_fn(|k| {
                    (cell[k] as f64 + 0.3) / n as f64 + shift(k) / n as f64
                });
                Generator3 {
                    id: CellId::new(EntityId::new(4, i as u64)),
                    position,
                    winding: Image3::ZERO,
                }
            })
            .collect();
        (domain, sites)
    }

    #[test]
    fn teams_report_the_first_disagreeing_pair_of_a_serial_assembly() {
        let (domain, sites) = displaced(5);
        let cloud = IndexedPeriodicFaces3::new(domain, &sites).unwrap();
        // `altered` owners return faces of a slightly different area; `cut`
        // truncates the catalogue so that the unmatched sides are an error too.
        let assemble = |altered: &[usize], cut: usize| {
            let work = cloud.clipping(false);
            let mut assembly = assembly::PeriodicAssembly::default();
            for owner in 0..cut {
                let mut piece = OwnerAssembly::default();
                work.append_owner(owner, &mut piece)?;
                if altered.contains(&owner) {
                    for side in piece.raw.values_mut().flatten() {
                        side.integral.area *= 1. + 1e-6;
                    }
                }
                assembly.append(owner, piece, &cloud.sites, &cloud.width, cloud.length)?;
            }
            assembly.finish(domain, cloud.length, None)
        };
        let team = |altered: &[usize], cut| {
            crate::parallel::with_threads(4, || assemble(altered, cut)).unwrap()
        };
        // Every build has its own epoch number; the contents must agree.
        let contents = |mesh: ValidatedGeometry3| {
            let quality = format!("{:?}", mesh.quality());
            (format!("{:?} {:?}", mesh.cells(), mesh.faces()), quality)
        };
        let serial = contents(assemble(&[], 125).unwrap());
        assert!(serial == contents(team(&[], 125).unwrap()));
        for (altered, cut) in [(&[40, 90][..], 125), (&[90], 125), (&[40], 100), (&[], 100)] {
            let expected = assemble(altered, cut).unwrap_err();
            assert!(matches!(expected, GeometryError3::FaceMismatch { .. }));
            let found = team(altered, cut).unwrap_err();
            assert_eq!(format!("{expected:?}"), format!("{found:?}"));
        }
    }

    #[test]
    fn nearest_first_cuts_give_the_cells_of_the_stored_order() {
        let (domain, sites) = displaced(5);
        // Regular cells touch many planes in their corners only.
        let regular = |i: usize| [i / 25, (i / 5) % 5, i % 5].map(|k| (k as f64 + 0.5) / 5.);
        let mut uniform = sites.clone();
        for (i, site) in uniform.iter_mut().enumerate() {
            site.position = regular(i);
        }
        for sites in [sites, uniform] {
            let cloud = IndexedPeriodicFaces3::new(domain, &sites).unwrap();
            let work = cloud.clipping(false);
            for owner in 0..sites.len() {
                let planes = work.planes(owner).unwrap();
                let mut budgets = [Budget::default(), Budget::default()];
                let near = work.clip(&planes, &mut budgets[0]).unwrap();
                let mut stored = clip::initial_box(&planes, &mut budgets[1]).unwrap();
                for new in 6..planes.len() {
                    clip::clip(&mut stored, new, &planes, &mut budgets[1]).unwrap();
                }
                clip::validate(&near, &planes, &mut Budget::default()).unwrap();
                assert_eq!(budgets[0].planes, budgets[1].planes);
                assert!(budgets[0].predicates < budgets[1].predicates);
                assert_eq!(near.len(), stored.len());
                for face in &near {
                    let other = stored.iter().find(|f| f.plane == face.plane).unwrap();
                    assert_eq!(face.vertices.len(), other.vertices.len());
                    for (a, b) in face.vertices.iter().zip(&other.vertices) {
                        assert!(a.point.same(&b.point).unwrap());
                    }
                }
            }
        }
    }

    #[test]
    fn shifted_cover_keeps_fine_search_bins_through_a_rigid_translation() {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let sites: Vec<_> = (0..64)
            .map(|i| {
                let x = i / 16;
                let y = (i / 4) % 4;
                let z = i % 4;
                let jitter = (1 + y % 2) as f64 / 128.;
                let offset = if x % 2 == 0 { jitter } else { -jitter };
                Generator3 {
                    id: CellId::new(EntityId::new(4, i)),
                    position: [
                        ((x + 1) as f64 / 4. + offset).rem_euclid(1.),
                        (y as f64 + 0.5) / 4.,
                        (z as f64 + 0.5) / 4.,
                    ],
                    winding: Image3::ZERO,
                }
            })
            .collect();
        let cloud = IndexedPeriodicFaces3::new(domain, &sites).unwrap();
        let original =
            PeriodicBins::new(&cloud.sites, domain, &cloud.width, CoverPhase::Anchored).unwrap();
        assert_eq!(original.size, 2);
        assert_eq!(cloud.bins.size, 4);
        assert!(cloud.bins.owners.iter().any(Vec::is_empty));
        assert_eq!(
            cloud
                .bins
                .radius_squared
                .cmp(&original.radius_squared)
                .unwrap(),
            Ordering::Less
        );
        let independent = HalfSpaceOracle3::build(domain, &sites).unwrap();
        let rebuilt = HalfSpaceOracle3::build_indexed_periodic(domain, &sites).unwrap();
        assert_eq!(
            rebuilt
                .faces()
                .iter()
                .map(|face| face.key)
                .collect::<Vec<_>>(),
            independent
                .faces()
                .iter()
                .map(|face| face.key)
                .collect::<Vec<_>>()
        );
    }

    /// Sites that drift apart leave boxes empty for every shift of the grid.
    /// The neighbours then cover them, and the geometry stays the same.
    #[test]
    fn neighbouring_sites_cover_empty_boxes() {
        let (domain, mut sites) = displaced(8);
        for site in &mut sites {
            let [x, _, z] = site.position;
            let wave = (std::f64::consts::TAU * (z + 0.37 * x)).sin();
            site.position[1] = (site.position[1] + 0.11 * wave).rem_euclid(1.);
        }
        let cloud = IndexedPeriodicFaces3::new(domain, &sites).unwrap();
        let coarse =
            PeriodicBins::new(&cloud.sites, domain, &cloud.width, CoverPhase::Anchored).unwrap();
        assert!(coarse.size < 8 && cloud.bins.size == 8);
        assert!(cloud.bins.owners.iter().any(Vec::is_empty));
        let closer = cloud.bins.radius_squared.cmp(&coarse.radius_squared);
        assert_eq!(closer.unwrap(), Ordering::Less);
        let near = HalfSpaceOracle3::build_indexed_periodic(domain, &sites).unwrap();
        // The coarser certified search retains more candidate planes.
        let cloud = IndexedPeriodicFaces3 {
            bins: coarse,
            ..cloud
        };
        let mut assembly = assembly::PeriodicAssembly::default();
        for owner in 0..sites.len() {
            let mut piece = OwnerAssembly::default();
            cloud
                .clipping(false)
                .append_owner(owner, &mut piece)
                .unwrap();
            assembly
                .append(owner, piece, &cloud.sites, &cloud.width, cloud.length)
                .unwrap();
        }
        let far = assembly.finish(domain, cloud.length, None).unwrap();
        assert_eq!(format!("{:?}", near.cells()), format!("{:?}", far.cells()));
        assert_eq!(format!("{:?}", near.faces()), format!("{:?}", far.faces()));
    }

    #[test]
    fn gap_centered_cover_tightens_an_already_full_index() {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let sites: Vec<_> = (0..64)
            .map(|i| Generator3 {
                id: CellId::new(EntityId::new(4, i)),
                position: std::array::from_fn(|axis| {
                    let cell = (i >> (2 * axis)) % 4;
                    let jitter = ((3 * i + 5 * axis as u64) % 7) as f64 / 256.;
                    (cell as f64 + 0.125 + jitter) / 4.
                }),
                winding: Image3::ZERO,
            })
            .collect();
        let cloud = IndexedPeriodicFaces3::new(domain, &sites).unwrap();
        let anchored =
            PeriodicBins::new(&cloud.sites, domain, &cloud.width, CoverPhase::Anchored).unwrap();
        assert_eq!(anchored.size, 4);
        assert_eq!(cloud.bins.size, anchored.size);
        assert!(anchored.owners.iter().all(|bin| bin.len() == 1));
        assert_eq!(cloud.bins.addresses, anchored.addresses);
        assert_eq!(
            cloud
                .bins
                .radius_squared
                .cmp(&anchored.radius_squared)
                .unwrap(),
            Ordering::Less
        );
        assert!(cloud.bins.offsets.len() < anchored.offsets.len());
        let independent = HalfSpaceOracle3::build(domain, &sites).unwrap();
        let rebuilt = HalfSpaceOracle3::build_indexed_periodic(domain, &sites).unwrap();
        assert!(
            rebuilt
                .faces()
                .iter()
                .map(|face| face.key)
                .eq(independent.faces().iter().map(|face| face.key))
        );
        for (candidate, original) in rebuilt.cells().iter().zip(independent.cells()) {
            assert!((candidate.volume - original.volume).abs() < 1e-12);
        }
    }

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
            let mut last = LeftOwner3::default();
            for face in reference.faces() {
                assert!(candidate.positive_face(face.key).unwrap());
                assert!(
                    candidate
                        .positive_face_reusing_left(&mut last, face.key)
                        .unwrap()
                );
                assert!(
                    candidate
                        .positive_face_reusing_left(&mut last, face.key)
                        .unwrap()
                );
            }
            let absent = FaceKey3::Interior {
                lo: cloud[0].id,
                hi: cloud[0].id,
                hi_image: Image3([7, 0, 0]),
            };
            assert!(!candidate.positive_face(absent).unwrap());
            assert!(
                !candidate
                    .positive_face_reusing_left(&mut last, absent)
                    .unwrap()
            );
            let unknown = FaceKey3::Interior {
                lo: cloud[0].id,
                hi: CellId::new(EntityId::new(4, 8)),
                hi_image: Image3::ZERO,
            };
            assert_eq!(
                candidate.positive_face_reusing_left(&mut last, unknown),
                candidate.positive_face(unknown)
            );
        }
    }
}
