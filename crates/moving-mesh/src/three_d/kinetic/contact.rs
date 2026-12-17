//! Exact intersection of a moving Voronoi cell and one of its supporting
//! planes at a specified dyadic time. Coordinates are relative to the owner.
pub mod predicates;
pub mod topology;
use super::{
    D, Result, exact_image,
    inventory::{PlaneDecision3, owner_plane_inventory3},
};
pub use crate::three_d::oracle::indexed::{
    KineticPeriodicIndex3, OwnedKineticIndex3, PeriodicFaceTopology3, PeriodicFaceWitness3,
};
use crate::three_d::{
    Boundary3, BoundaryPatch3, Domain3, Generator3, GeometryError3, Image3, Vec3,
    clip::{self, Budget, Halfspace, Vertex},
    exact::{Point, det, dot},
};
use galaxy_types::CellId;
use std::{
    cmp::Ordering,
    collections::{BTreeMap, BTreeSet},
};

/// The image is an additional displacement of the neighbour's continuous
/// lift in this owner's chart. The two sides of a self-image stay distinct.
#[derive(Clone, Copy, Debug, Eq, PartialEq, Ord, PartialOrd)]
pub enum OwnerConstraint3 {
    Neighbour(CellId, Image3),
    Wall(BoundaryPatch3),
}

struct Equation {
    n: [D; 3],
    h: D,
}

/// Sufficient exclusion of a positive-area face on a materialized cloud.
/// Coordinates must be in one common chart. If the three projected side
/// normals positively span the bisector plane, the fourth slack decides
/// whether their triangle is empty or a point. Further sites and domain
/// constraints can only shrink this intersection. False requires clipping.
pub fn three_sides_exclude_face3(owner: Vec3, peer: Vec3, sides: [Vec3; 3]) -> Result<bool> {
    if !owner
        .into_iter()
        .chain(peer)
        .chain(sides.into_iter().flatten())
        .all(f64::is_finite)
    {
        return Err(GeometryError3::Unrepresentable(
            "nonfinite face-exclusion coordinate",
        ));
    }
    if owner == peer {
        return Err(GeometryError3::InvalidTopology("coincident face owners"));
    }
    let mut planes = Vec::with_capacity(4);
    for point in [peer, sides[0], sides[1], sides[2]] {
        let mut n = [D::zero(), D::zero(), D::zero()];
        for j in 0..3 {
            n[j] = D::from_f64(point[j]).sub(&D::from_f64(owner[j]))?;
        }
        planes.push(Equation {
            h: dot(&n, &n)?.half(),
            n,
        });
    }
    let orientation = |j: usize, k: usize| -> Result<i8> {
        Ok(det(&[
            planes[0].n.clone(),
            planes[j].n.clone(),
            planes[k].n.clone(),
        ])?
        .sign())
    };
    let sign = orientation(1, 2)?;
    if sign == 0 || orientation(2, 3)? != sign || orientation(3, 1)? != sign {
        return Ok(false);
    }
    let mut budget = Budget::default();
    let corner = clip::intersection([0, 1, 2], &planes, &mut budget)?;
    Ok(planes[3].side(&corner.point, &mut budget)? >= 0)
}

impl Halfspace for Equation {
    fn normal(&self) -> &[D; 3] {
        &self.n
    }
    fn offset(&self) -> &D {
        &self.h
    }
}

#[derive(Clone)]
enum MovingPlane {
    Box {
        axis: usize,
        positive: bool,
        offset: D,
        drift: D,
    },
    /// Boxed to keep the variants of similar size: each exact coordinate
    /// stores its short significands inline.
    Bisector {
        start: Box<[D; 3]>,
        drift: Box<[D; 3]>,
    },
}

impl MovingPlane {
    fn at(&self, s: &D) -> Result<Equation> {
        let mut n = std::array::from_fn(|_| D::zero());
        let h = match self {
            Self::Box {
                axis,
                positive,
                offset,
                drift,
            } => {
                n[*axis] = if *positive { D::one() } else { D::one().neg() };
                offset.add(&s.mul(drift)?)?
            }
            Self::Bisector { start, drift } => {
                for (k, value) in n.iter_mut().enumerate() {
                    *value = start[k].add(&s.mul(&drift[k])?)?;
                }
                dot(&n, &n)?.half()
            }
        };
        Ok(Equation { n, h })
    }
}

/// An immutable, owner-specific linear path. Its constraints are built from
/// the verified whole-interval inventory and the six enclosing box planes.
pub struct KineticCellPath3 {
    duration: f64,
    owner: CellId,
    boundary: Boundary3,
    width: [D; 3],
    sites: BTreeSet<CellId>,
    rows: Vec<MovingPlane>,
    indices: BTreeMap<OwnerConstraint3, usize>,
}

impl KineticCellPath3 {
    pub fn new(
        domain: Domain3,
        wall_velocity: Vec3,
        sites: &[Generator3],
        velocities: &[Vec3],
        owner: CellId,
        dt: f64,
        max_planes: usize,
    ) -> Result<Self> {
        let inventory = owner_plane_inventory3(
            domain,
            wall_velocity,
            sites,
            velocities,
            owner,
            dt,
            max_planes,
        )?;
        let lookup: BTreeMap<_, _> = sites
            .iter()
            .zip(velocities)
            .map(|(g, w)| (g.id, (g, w)))
            .collect();
        let (base, v0) = lookup[&owner];
        let width = domain.width.map(D::from_f64);
        let step = D::from_f64(dt);
        let periodic = domain.boundary == Boundary3::Periodic;
        let mut rows = Vec::new();
        let mut indices = BTreeMap::new();
        for (axis, length) in width.iter().enumerate() {
            for side in 0..2 {
                let positive = side != 0;
                let (key, offset, drift) = if periodic {
                    let mut wind = [0; 3];
                    wind[axis] = if positive { 1 } else { -1 };
                    (
                        OwnerConstraint3::Neighbour(owner, Image3(wind)),
                        length.half(),
                        D::zero(),
                    )
                } else {
                    let offset =
                        D::from_f64(base.position[axis]).sub(&D::from_f64(domain.anchor[axis]))?;
                    let drift = D::from_f64(v0[axis])
                        .sub(&D::from_f64(wall_velocity[axis]))?
                        .mul(&step)?;
                    let patch = OwnerConstraint3::Wall(BoundaryPatch3((2 * axis + side) as u8));
                    if positive {
                        (patch, length.sub(&offset)?, drift.neg())
                    } else {
                        (patch, offset, drift)
                    }
                };
                indices.insert(key, rows.len());
                rows.push(MovingPlane::Box {
                    axis,
                    positive,
                    offset,
                    drift,
                });
            }
        }
        for group in inventory.neighbours {
            let (other, velocity) = lookup[&group.neighbour];
            let mut relative: [D; 3] = std::array::from_fn(|_| D::zero());
            let mut drift: [D; 3] = std::array::from_fn(|_| D::zero());
            for (k, value) in relative.iter_mut().enumerate() {
                let winding =
                    exact_image(other.winding.0[k]).sub(&exact_image(base.winding.0[k]))?;
                *value = D::from_f64(other.position[k])
                    .sub(&D::from_f64(base.position[k]))?
                    .add(&winding.mul(&width[k])?)?;
                drift[k] = D::from_f64(velocity[k])
                    .sub(&D::from_f64(v0[k]))?
                    .mul(&step)?;
            }
            for (image, decision) in group.images() {
                if !matches!(
                    decision,
                    PlaneDecision3::Candidate { .. }
                        | PlaneDecision3::Bounded
                        | PlaneDecision3::SelfContact { .. }
                ) {
                    continue;
                }
                let mut start = relative.clone();
                for (k, value) in start.iter_mut().enumerate() {
                    *value = value.add(&exact_image(image.0[k]).mul(&width[k])?)?;
                }
                indices.insert(OwnerConstraint3::Neighbour(other.id, image), rows.len());
                rows.push(MovingPlane::Bisector {
                    start: Box::new(start),
                    drift: Box::new(drift.clone()),
                });
            }
        }
        Ok(Self {
            duration: dt,
            owner,
            boundary: domain.boundary,
            width,
            sites: lookup.keys().copied().collect(),
            rows,
            indices,
        })
    }

    /// Evaluate x(s) from its original words in exact arithmetic before any
    /// clipping. This is the continuous target at s, including s=0 and s=1.
    pub fn at(&self, numerator: u64, fraction_bits: u8) -> Result<KineticCell3<'_>> {
        if fraction_bits > 60 || numerator > (1_u64 << fraction_bits) {
            return Err(GeometryError3::InvalidTopology(
                "dyadic cell time outside interval",
            ));
        }
        let s = D::dyadic(numerator, fraction_bits);
        let planes = self
            .rows
            .iter()
            .map(|row| row.at(&s))
            .collect::<Result<Vec<_>>>()?;
        let (vertices, facets) = clip_equations(&planes)?;
        Ok(KineticCell3 {
            path: self,
            planes,
            vertices,
            facets,
        })
    }
}

/// Exact homogeneous owner-relative coordinate. The first three components
/// are numerators and the last is a positive denominator. Each component is
/// sign * (little-endian u32-limb magnitude) * 2^binary_exponent.
#[derive(Clone, Debug)]
pub struct ContactVertex3(Point);

impl ContactVertex3 {
    pub fn components(&self) -> [(i8, i32, &[u32]); 4] {
        let [x, y, z] = &self.0.numerator;
        [
            x.components(),
            y.components(),
            z.components(),
            self.0.denominator.components(),
        ]
    }

    pub fn owner_offset(&self) -> Result<Vec3> {
        self.0.scaled_f64(&D::one())
    }
}

/// Ordered outward polygon for a positive face. For a lower-dimensional
/// contact the output has one vertex or the two lexicographic endpoints.
#[derive(Clone, Debug)]
pub struct FaceContact3 {
    vertices: Vec<ContactVertex3>,
}

impl FaceContact3 {
    pub fn vertices(&self) -> &[ContactVertex3] {
        &self.vertices
    }
    pub fn dimension(&self) -> Option<u8> {
        match self.vertices.len() {
            0 => None,
            1 => Some(0),
            2 => Some(1),
            _ => Some(2),
        }
    }
}

fn clip_equations(planes: &[Equation]) -> Result<(Vec<Vertex>, Vec<usize>)> {
    let mut budget = Budget::default();
    let mut cache = clip::HullCache::default();
    let mut faces = clip::initial_box(planes, &mut budget, &mut cache)?;
    for new in 6..planes.len() {
        clip::clip(&mut faces, new, planes, &mut budget, &mut cache)?;
    }
    clip::validate(&faces, planes, &mut budget)?;
    let facets = faces.iter().map(|face| face.plane).collect();
    let mut vertices: Vec<Vertex> = Vec::new();
    for v in faces.into_iter().flat_map(|face| face.vertices) {
        let mut known = false;
        for prior in &vertices {
            if v.point.same(&prior.point)? {
                known = true;
                break;
            }
        }
        if !known {
            vertices.push(v);
        }
    }
    Ok((vertices, facets))
}

pub struct KineticCell3<'a> {
    path: &'a KineticCellPath3,
    planes: Vec<Equation>,
    vertices: Vec<Vertex>,
    facets: Vec<usize>,
}

impl KineticCell3<'_> {
    pub fn contact(&self, key: OwnerConstraint3) -> Result<FaceContact3> {
        let valid = match key {
            OwnerConstraint3::Wall(BoundaryPatch3(p)) => {
                self.path.boundary == Boundary3::Bounded && p < 6
            }
            OwnerConstraint3::Neighbour(id, n) => {
                self.path.sites.contains(&id)
                    && (id != self.path.owner || n != Image3::ZERO)
                    && (self.path.boundary == Boundary3::Periodic || n == Image3::ZERO)
            }
        };
        if !valid {
            return Err(GeometryError3::InvalidTopology(
                "invalid kinetic cell constraint",
            ));
        }
        let Some(&index) = self.path.indices.get(&key) else {
            // Strictly disjoint on the whole interval (or outside the closed image range).
            return Ok(FaceContact3 {
                vertices: Vec::new(),
            });
        };
        let plane = &self.planes[index];
        let mut budget = Budget::default();
        let mut on = Vec::new();
        for v in &self.vertices {
            if plane.side(&v.point, &mut budget)? == 0 {
                on.push(v.clone());
            }
        }
        if on.len() >= 3 {
            let polygon = clip::convex_loop(on.clone(), &plane.n, &mut budget)?;
            if !polygon.is_empty() {
                // Three successive strict hull corners span this plane. A
                // second physical key tight at all three would duplicate a flux.
                for (i, other) in self.planes.iter().enumerate() {
                    if i != index
                        && other.side(&polygon[0].point, &mut budget)? == 0
                        && other.side(&polygon[1].point, &mut budget)? == 0
                        && other.side(&polygon[2].point, &mut budget)? == 0
                    {
                        return Err(GeometryError3::InvalidTopology(
                            "ambiguous positive kinetic face",
                        ));
                    }
                }
                return Ok(FaceContact3 {
                    vertices: polygon
                        .into_iter()
                        .map(|v| ContactVertex3(v.point))
                        .collect(),
                });
            }
        }
        if on.len() >= 2 {
            let lex = |a: &Point, b: &Point| -> Result<Ordering> {
                for axis in 0..3 {
                    let ord = a.compare_axis(b, axis)?;
                    if ord != Ordering::Equal {
                        return Ok(ord);
                    }
                }
                Ok(Ordering::Equal)
            };
            let (mut lo, mut hi) = (&on[0].point, &on[0].point);
            for v in &on[1..] {
                if lex(&v.point, lo)? == Ordering::Less {
                    lo = &v.point;
                }
                if lex(&v.point, hi)? == Ordering::Greater {
                    hi = &v.point;
                }
            }
            return Ok(FaceContact3 {
                vertices: vec![ContactVertex3(lo.clone()), ContactVertex3(hi.clone())],
            });
        }
        Ok(FaceContact3 {
            vertices: on.into_iter().map(|v| ContactVertex3(v.point)).collect(),
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use galaxy_types::EntityId;

    fn generator(counter: u64, position: Vec3) -> Generator3 {
        Generator3 {
            id: CellId::new(EntityId::new(1, counter)),
            position,
            winding: Image3::ZERO,
        }
    }

    fn unit_box(boundary: Boundary3) -> Domain3 {
        Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary,
        }
    }

    fn clipped_box_path(half_widths: Vec3, peer: Generator3, speed: Vec3) -> KineticCellPath3 {
        let mut sites = vec![generator(1, [0.5; 3])];
        for (axis, half_width) in half_widths.into_iter().enumerate() {
            for sign in [-1., 1.] {
                let mut position = [0.5; 3];
                position[axis] += sign * 2. * half_width;
                sites.push(generator(sites.len() as u64 + 1, position));
            }
        }
        sites.push(peer);
        let mut velocities = [[0.; 3]; 8];
        velocities[7] = speed;
        KineticCellPath3::new(
            unit_box(Boundary3::Bounded),
            [0.; 3],
            &sites,
            &velocities,
            sites[0].id,
            1.,
            32,
        )
        .unwrap()
    }

    #[test]
    fn prefix_minors_match_direct_cofactor_minors_in_any_row_order() {
        use predicates::{PlaneColumn3, PrefixMinors3};
        let positions = [
            [0.5, 0.5, 0.5],
            [0.25, 0.5625, 0.4375],
            [0.75, 0.4375, 0.53125],
            [0.5625, 0.21875, 0.5],
            [0.46875, 0.8125, 0.5625],
            [0.5, 0.53125, 0.1875],
            [0.4375, 0.5, 0.84375],
            [0.6875, 0.6875, 0.6875],
        ];
        let sites: Vec<_> = positions
            .into_iter()
            .enumerate()
            .map(|(i, position)| generator(i as u64 + 1, position))
            .collect();
        let velocities: Vec<_> = (0..sites.len())
            .map(|i| {
                let k = i as f64;
                [
                    0.015625 * (k - 3.),
                    -0.015625 * (k - 2.5),
                    0.0009765625 * (k * k - 9.),
                ]
            })
            .collect();
        let path = KineticCellPath3::new(
            unit_box(Boundary3::Bounded),
            [0.03125, -0.0625, 0.],
            &sites,
            &velocities,
            sites[0].id,
            1.,
            32,
        )
        .unwrap();
        let halfspaces = path.predicate_rows(1.).unwrap();
        let keys: Vec<_> = halfspaces.constraints().collect();
        assert!(keys.len() >= 10);
        let all_columns = [
            PlaneColumn3::X,
            PlaneColumn3::Y,
            PlaneColumn3::Z,
            PlaneColumn3::Offset,
        ];
        let mut subsets = Vec::new();
        for mask in 1_u32..1 << keys.len() {
            if mask.count_ones() <= 4 {
                subsets.push(
                    (0..keys.len())
                        .filter(|i| mask & (1 << i) != 0)
                        .collect::<Vec<_>>(),
                );
            }
        }
        // Lexicographic order shares prefixes; the reversed rows in reverse
        // order change every prefix and orientation between queries.
        subsets.sort();
        let reversed: Vec<_> = subsets
            .iter()
            .rev()
            .map(|rows| rows.iter().rev().copied().collect::<Vec<_>>())
            .collect();
        let mut nonzero = 0;
        for order in [subsets, reversed] {
            let mut table = PrefixMinors3::new(&halfspaces, &keys).unwrap();
            for rows in &order {
                for mask in (1_u8..16).filter(|m| m.count_ones() as usize == rows.len()) {
                    let columns: Vec<_> = (0..4)
                        .filter(|c| mask & (1 << c) != 0)
                        .map(|c| all_columns[c])
                        .collect();
                    let row_keys: Vec<_> = rows.iter().map(|&i| keys[i]).collect();
                    let direct = halfspaces.minor(&row_keys, &columns).unwrap();
                    let shared = table.minor(rows, mask).unwrap();
                    assert!(
                        shared.coefficients().eq(direct.coefficients()),
                        "rows {rows:?} mask {mask:#06b}"
                    );
                    nonzero += usize::from(direct.coefficients().len() > 1);
                }
            }
        }
        assert!(nonzero > 1000);
        let mut table = PrefixMinors3::new(&halfspaces, &keys).unwrap();
        for (rows, mask) in [(&[0, 0][..], 0b0011), (&[0, 1], 0b0111), (&[0], 16)] {
            assert!(table.minor(rows, mask).is_err());
        }
    }

    #[test]
    fn fixed_supports_certify_a_tilting_bounded_face() {
        let sites = [
            generator(1, [0.25, 0.5, 0.5]),
            generator(2, [0.75, 0.5, 0.5]),
        ];
        for site in sites {
            let path = KineticCellPath3::new(
                unit_box(Boundary3::Bounded),
                [0.; 3],
                &sites,
                &[[0.; 3], [0., 0.125, -0.125]],
                site.id,
                1.,
                7,
            )
            .unwrap();
            assert!(path.certifies_fixed_vertex_supports().unwrap());
        }
    }

    #[test]
    fn fixed_supports_allow_persistent_periodic_vertex_contacts() {
        let site = Generator3 {
            winding: Image3([3, -2, 1]),
            ..generator(1, [0.25, 0.5, 0.75])
        };
        let path = KineticCellPath3::new(
            unit_box(Boundary3::Periodic),
            [0.; 3],
            &[site],
            &[[2., -1., 0.5]],
            site.id,
            1.,
            512,
        )
        .unwrap();
        let corner = OwnerConstraint3::Neighbour(site.id, Image3([1, 1, 1]));
        let initial = path.at(0, 0).unwrap();
        assert_eq!(initial.contact(corner).unwrap().dimension(), Some(0));
        assert!(path.certifies_fixed_vertex_supports().unwrap());
    }

    #[test]
    fn fixed_supports_reject_an_interior_transient_face() {
        let peer = generator(8, [0.625, 0.625, 0.125]);
        let path = clipped_box_path([0.125; 3], peer, [0., 0., 0.75]);
        let face = OwnerConstraint3::Neighbour(peer.id, Image3::ZERO);
        for (tag, dimension) in [None, Some(2), None].into_iter().enumerate() {
            let cell = path.at(tag as u64, 1).unwrap();
            assert_eq!(cell.contact(face).unwrap().dimension(), dimension);
        }
        assert!(!path.certifies_fixed_vertex_supports().unwrap());
    }

    #[test]
    fn fixed_supports_detect_an_interior_tangent_contact() {
        let peer = generator(8, [0.75, 0.625, 0.5625]);
        let path = clipped_box_path([0.09375, 0.0625, 0.125], peer, [0., 0., 0.125]);
        let face = OwnerConstraint3::Neighbour(peer.id, Image3::ZERO);
        for (tag, dimension) in [None, Some(0), None].into_iter().enumerate() {
            let cell = path.at(tag as u64, 1).unwrap();
            assert_eq!(cell.contact(face).unwrap().dimension(), dimension);
        }
        assert!(!path.certifies_fixed_vertex_supports().unwrap());
    }

    #[test]
    fn fixed_supports_reject_an_initial_contact_that_opens() {
        let peer = generator(8, [0.75, 0.75, 0.5]);
        let path = clipped_box_path([0.125; 3], peer, [-0.125, 0., 0.]);
        let face = OwnerConstraint3::Neighbour(peer.id, Image3::ZERO);
        for (tag, dimension) in [Some(1), Some(2)].into_iter().enumerate() {
            let cell = path.at(tag as u64, 0).unwrap();
            assert_eq!(cell.contact(face).unwrap().dimension(), dimension);
        }
        assert!(!path.certifies_fixed_vertex_supports().unwrap());
    }

    const TOPOLOGY_LIMITS: topology::FaceTopologyLimits3 = topology::FaceTopologyLimits3 {
        fraction_bits: 52,
        max_minors: 80_000,
        max_root_occurrences: 16_000,
        max_basis_checks: 20_000_000,
    };

    #[test]
    fn topology_captures_birth_and_death_between_matching_absent_endpoints() {
        let peer = generator(8, [0.625, 0.625, 0.125]);
        let key = OwnerConstraint3::Neighbour(peer.id, Image3::ZERO);
        let path = clipped_box_path([0.125; 3], peer, [0., 0., 0.75]);
        let result = path.face_topology(TOPOLOGY_LIMITS).unwrap();
        let [component] = result.components[&key].as_slice() else {
            panic!("expected exactly one positive component");
        };
        let open = &result.events[component.start];
        let close = &result.events[component.end];
        let unit = 1u64 << result.fraction_bits;
        assert!(open.bounds[1] < unit / 8 && close.bounds[0] > 7 * unit / 8);
        assert_eq!(open.bounds[1] - open.bounds[0], 1);
        assert_eq!(close.bounds[1] - close.bounds[0], 1);
        assert_eq!(open.bounds[0] + close.bounds[1], unit);
        assert!(!component.start_positive && !component.end_positive);
        assert!(!open.positive_faces.contains(&key) && !close.positive_faces.contains(&key));
        assert!(!open.members.is_empty() && !close.members.is_empty());
        for (tick, positive) in [
            (0, false),
            (open.bounds[0], false),
            (open.bounds[1], true),
            (unit / 2, true),
            (close.bounds[0], true),
            (close.bounds[1], false),
            (unit, false),
        ] {
            let at = path.at(tick, result.fraction_bits).unwrap();
            assert_eq!(at.contact(key).unwrap().dimension() == Some(2), positive);
        }
    }

    #[test]
    fn topology_retains_a_repeat_root_and_excludes_its_zero_area_contact() {
        let peer = generator(8, [0.75, 0.625, 0.5625]);
        let key = OwnerConstraint3::Neighbour(peer.id, Image3::ZERO);
        let path = clipped_box_path([0.09375, 0.0625, 0.125], peer, [0., 0., 0.125]);
        let result = path.face_topology(TOPOLOGY_LIMITS).unwrap();
        let midpoint = 1 << (result.fraction_bits - 1);
        let contact = result
            .events
            .iter()
            .find(|e| e.bounds == [midpoint; 2])
            .unwrap();
        assert!(
            contact
                .members
                .iter()
                .any(|m| m.rows.contains(&key) && m.root.multiplicity == 2)
        );
        assert!(!contact.positive_faces.contains(&key) && !result.components.contains_key(&key));
        assert_eq!(
            path.at(1, 1).unwrap().contact(key).unwrap().dimension(),
            Some(0)
        );
    }

    #[test]
    fn topology_distinguishes_open_and_closed_macro_endpoints() {
        let peer = generator(8, [0.75, 0.75, 0.5]);
        let key = OwnerConstraint3::Neighbour(peer.id, Image3::ZERO);
        let path = clipped_box_path([0.125; 3], peer, [-0.125, 0., 0.]);
        let result = path.face_topology(TOPOLOGY_LIMITS).unwrap();
        assert_eq!(
            result.components[&key],
            [topology::FacePresenceComponent3 {
                start: 0,
                end: result.events.len() - 1,
                start_positive: false,
                end_positive: true,
            }]
        );
        assert!(
            result.events[0]
                .members
                .iter()
                .filter(|p| p.rows.contains(&key))
                .count()
                > 1
        );
        assert!(!result.events[0].positive_faces.contains(&key));
        assert!(result.events.last().unwrap().positive_faces.contains(&key));
    }

    #[test]
    fn topology_keeps_periodic_self_faces_and_persistent_corner_identities() {
        let site = generator(1, [0.25, 0.5, 0.75]);
        let path = KineticCellPath3::new(
            unit_box(Boundary3::Periodic),
            [0.; 3],
            &[site],
            &[[2., -1., 0.5]],
            site.id,
            1.,
            512,
        )
        .unwrap();
        let result = path.face_topology(TOPOLOGY_LIMITS).unwrap();
        assert_eq!(result.events.len(), 2);
        assert!(
            result
                .events
                .iter()
                .all(|e| e.members.is_empty() && e.positive_faces.len() == 6)
        );
        assert_eq!(result.components.len(), 6);
        assert!(result.persistent_minors > 0);
        for axis in 0..3 {
            for sign in [-1, 1] {
                let mut image = [0; 3];
                image[axis] = sign;
                let key = OwnerConstraint3::Neighbour(site.id, Image3(image));
                assert_eq!(
                    result.components[&key],
                    [topology::FacePresenceComponent3 {
                        start: 0,
                        end: 1,
                        start_positive: true,
                        end_positive: true,
                    }]
                );
            }
        }
        let corner = OwnerConstraint3::Neighbour(site.id, Image3([1, 1, 1]));
        assert!(!result.components.contains_key(&corner));
    }

    #[test]
    fn topology_clock_places_a_compulsory_stage_and_breaks_an_exact_tie() {
        use super::predicates::clock::{DyadicClock3, MissedStage3};
        let peer = generator(8, [0.625, 0.625, 0.125]);
        let key = OwnerConstraint3::Neighbour(peer.id, Image3::ZERO);
        let path = clipped_box_path([0.125; 3], peer, [0., 0., 0.75]);
        let topology = path.face_topology(TOPOLOGY_LIMITS).unwrap();
        let clock = DyadicClock3::new(0.125, 1., 1.).unwrap();
        let center = clock.ticks() / 2;
        let selection = topology
            .choose_component_stage(key, 0, clock, |time| {
                let frame = path.at(u64::from(time.tick), time.fraction_bits)?;
                let positive = frame.contact(key)?.dimension() == Some(2);
                Ok((time.tick != center && positive).then_some(time.tick))
            })
            .unwrap();
        assert_eq!(
            selection.rejected,
            [(clock.stage(center).unwrap(), MissedStage3::CloudFaceAbsent)]
        );
        assert_eq!(
            selection.chosen,
            Some((clock.stage(center - 1).unwrap(), center - 1))
        );
        assert!(
            clock
                .branch(8, &[center - 1])
                .unwrap()
                .contains(&(center - 1))
        );

        let compact = topology.retain_component_endpoints();
        let reselected = compact
            .choose_component_stage(key, 0, clock, |time| {
                let frame = path.at(u64::from(time.tick), time.fraction_bits)?;
                let positive = frame.contact(key)?.dimension() == Some(2);
                Ok((time.tick != center && positive).then_some(time.tick))
            })
            .unwrap();
        assert_eq!(reselected.chosen, selection.chosen);
        assert_eq!(reselected.rejected, selection.rejected);
        assert!(
            compact
                .events()
                .iter()
                .all(|event| event.members.len() <= 1)
        );
    }

    #[test]
    fn face_basis_path_matches_exhaustive_components_and_stages() {
        use super::predicates::clock::{DyadicClock3, StageTime3};
        let clock = DyadicClock3::new(0.125, 1., 1.).unwrap();
        let paths = [
            clipped_box_path(
                [0.125; 3],
                generator(8, [0.625, 0.625, 0.125]),
                [0., 0., 0.75],
            ),
            clipped_box_path(
                [0.09375, 0.0625, 0.125],
                generator(8, [0.75, 0.625, 0.5625]),
                [0., 0., 0.125],
            ),
            clipped_box_path(
                [0.125; 3],
                generator(8, [0.75, 0.75, 0.5]),
                [-0.125, 0., 0.],
            ),
        ];
        for path in paths {
            let exhaustive = path
                .face_topology(TOPOLOGY_LIMITS)
                .unwrap()
                .retain_component_endpoints();
            let bases = path
                .face_components(TOPOLOGY_LIMITS)
                .unwrap()
                .retain_component_endpoints();
            assert!(0 < bases.minor_count && bases.minor_count < exhaustive.minor_count);
            assert_eq!(bases.components(), exhaustive.components());
            assert_eq!(
                bases
                    .events()
                    .iter()
                    .map(|event| event.bounds)
                    .collect::<Vec<_>>(),
                exhaustive
                    .events()
                    .iter()
                    .map(|event| event.bounds)
                    .collect::<Vec<_>>()
            );
            for (&key, spans) in exhaustive.components() {
                for component in 0..spans.len() {
                    let witness = |time: StageTime3| {
                        let cell = path.at(u64::from(time.tick), time.fraction_bits)?;
                        let has_face = cell.contact(key)?.dimension() == Some(2);
                        Ok((has_face && time.tick != clock.ticks() / 2).then_some(time.tick))
                    };
                    let all = exhaustive
                        .choose_component_stage(key, component, clock, witness)
                        .unwrap();
                    let reduced = bases
                        .choose_component_stage(key, component, clock, witness)
                        .unwrap();
                    assert_eq!(all.chosen, reduced.chosen);
                    assert_eq!(all.rejected, reduced.rejected);
                }
            }
        }
    }

    #[test]
    fn topology_clock_reports_a_positive_component_between_all_physical_ticks() {
        use super::predicates::clock::DyadicClock3;
        let peer = generator(8, [0.75, 0.625, 0.5625]);
        let key = OwnerConstraint3::Neighbour(peer.id, Image3::ZERO);
        let path = clipped_box_path(
            [0.09375 + 2.0_f64.powi(-52), 0.0625, 0.125],
            peer,
            [0., 0., 0.1875],
        );
        let topology = path
            .face_topology(topology::FaceTopologyLimits3 {
                fraction_bits: 60,
                ..TOPOLOGY_LIMITS
            })
            .unwrap();
        assert_eq!(topology.components()[&key].len(), 1);
        let clock = DyadicClock3::new(0., 1., 1.).unwrap();
        let selection = topology
            .choose_component_stage::<()>(key, 0, clock, |_| {
                panic!("there is no eligible clock tick inside this positive component")
            })
            .unwrap();
        assert!(selection.chosen.is_none() && selection.rejected.is_empty());
    }

    fn outer_contact_path(
        initial_height: f64,
        vertical_motion: f64,
    ) -> (KineticCellPath3, OwnerConstraint3, OwnerConstraint3) {
        let mut sites = vec![generator(1, [0.5; 3])];
        for axis in 0..3 {
            for shift in [-0.25, 0.25] {
                let mut x = [0.5; 3];
                x[axis] += shift;
                sites.push(generator(sites.len() as u64 + 1, x));
            }
        }
        let moving = generator(8, [0.625, 0.625, initial_height]);
        let distant = generator(9, [0.875; 3]);
        sites.extend([moving, distant]);
        let mut velocities = [[0.; 3]; 9];
        velocities[7] = [0., 0., vertical_motion];
        let path = KineticCellPath3::new(
            unit_box(Boundary3::Bounded),
            [0.; 3],
            &sites,
            &velocities,
            sites[0].id,
            1.,
            32,
        )
        .unwrap();
        (
            path,
            OwnerConstraint3::Neighbour(moving.id, Image3::ZERO),
            OwnerConstraint3::Neighbour(distant.id, Image3::ZERO),
        )
    }

    fn assert_outer_contact_reduction(
        path: &KineticCellPath3,
        distant: OwnerConstraint3,
    ) -> topology::OwnerFaceTopology3 {
        let full = path.face_topology(TOPOLOGY_LIMITS).unwrap();
        let tight = topology::FaceTopologyLimits3 {
            max_minors: 2400,
            ..TOPOLOGY_LIMITS
        };
        assert_eq!(
            path.face_topology(tight).unwrap_err(),
            GeometryError3::ResourceLimit("owner topology minor inventory")
        );
        let reduced = path.face_components(tight).unwrap();
        let partition = |proof: &topology::OwnerFaceTopology3, key| {
            proof.components()[&key]
                .iter()
                .map(|p| {
                    (
                        proof.events()[p.start].bounds,
                        proof.events()[p.end].bounds,
                        p.start_positive,
                        p.end_positive,
                    )
                })
                .collect::<Vec<_>>()
        };
        assert_eq!(
            full.components().keys().collect::<Vec<_>>(),
            reduced.components().keys().collect::<Vec<_>>()
        );
        for key in full.components().keys() {
            assert_eq!(partition(&full, *key), partition(&reduced, *key));
        }
        assert!(reduced.minor_count < full.minor_count);
        assert!(!reduced.components().contains_key(&distant));
        reduced
    }

    #[test]
    fn certified_outer_cell_prunes_a_distant_plane_but_retains_a_transient_contact() {
        let (path, moving, distant) = outer_contact_path(0.125, 0.75);
        let reduced = assert_outer_contact_reduction(&path, distant);
        let faces = &reduced.components()[&moving];
        assert_eq!(faces.len(), 1);
        assert!(!faces[0].start_positive && !faces[0].end_positive);
    }

    #[test]
    fn swept_enclosure_preserves_a_disappearing_initial_facet_under_the_exact_budget() {
        let (path, moving, distant) = outer_contact_path(0.5, 0.375);
        assert!(!path.certifies_fixed_vertex_supports().unwrap());
        let reduced = assert_outer_contact_reduction(&path, distant);
        let faces = &reduced.components()[&moving];
        assert_eq!(faces.len(), 1);
        assert!(faces[0].start_positive && !faces[0].end_positive);
    }

    #[test]
    fn topology_replays_only_changed_bases_with_the_same_exact_faces() {
        let path = clipped_box_path(
            [0.125; 3],
            generator(8, [0.625, 0.625, 0.125]),
            [0., 0., 0.75],
        );
        let report = path.face_topology(TOPOLOGY_LIMITS).unwrap();
        let n = path.indices.len();
        let full_sweep = (2 * report.events().len() - 1) * n * (n - 1) * (n - 2) / 6 * n;
        assert!(report.basis_checks < full_sweep);
        let budget = topology::FaceTopologyLimits3 {
            max_basis_checks: report.basis_checks,
            ..TOPOLOGY_LIMITS
        };
        let tight = path.face_topology(budget).unwrap();
        assert_eq!(report.components(), tight.components());
        assert_eq!(
            path.face_topology(topology::FaceTopologyLimits3 {
                max_basis_checks: report.basis_checks - 1,
                ..budget
            })
            .unwrap_err(),
            GeometryError3::ResourceLimit("owner topology basis checks")
        );

        let bits = tight.fraction_bits();
        let exact_faces = |tick| {
            let frame = path.at(tick, bits).unwrap();
            path.indices
                .iter()
                .filter(|(_, row)| frame.facets.contains(row))
                .map(|(&key, _)| key)
                .collect::<BTreeSet<_>>()
        };
        for event in tight.events() {
            if event.bounds[0] == event.bounds[1] {
                assert_eq!(event.positive_faces, exact_faces(event.bounds[0]));
            }
        }
        let mut measured_cells = 0;
        for (i, pair) in tight.events().windows(2).enumerate() {
            let a = pair[0].bounds[1];
            let b = pair[1].bounds[0];
            if b > a + 1 {
                let representative = a + (b - a) / 2;
                let advertised = tight
                    .components()
                    .iter()
                    .filter(|(_, spans)| spans.iter().any(|span| span.start <= i && i < span.end))
                    .map(|(&key, _)| key)
                    .collect::<BTreeSet<_>>();
                assert_eq!(advertised, exact_faces(representative));
                measured_cells += 1;
            }
        }
        assert!(measured_cells >= 3);
    }

    #[test]
    fn topology_rejects_exhausted_minor_root_and_basis_budgets() {
        let path = clipped_box_path(
            [0.125; 3],
            generator(8, [0.625, 0.625, 0.125]),
            [0., 0., 0.75],
        );
        let cases = [
            (
                topology::FaceTopologyLimits3 {
                    max_minors: 1,
                    ..TOPOLOGY_LIMITS
                },
                "owner topology minor inventory",
            ),
            (
                topology::FaceTopologyLimits3 {
                    max_root_occurrences: 1,
                    ..TOPOLOGY_LIMITS
                },
                "owner topology root occurrences",
            ),
            (
                topology::FaceTopologyLimits3 {
                    max_basis_checks: 1,
                    ..TOPOLOGY_LIMITS
                },
                "owner topology basis checks",
            ),
        ];
        for (limits, label) in cases {
            assert_eq!(
                path.face_topology(limits).unwrap_err(),
                GeometryError3::ResourceLimit(label)
            );
        }
    }

    #[test]
    fn target_keeps_sub_ulp_drift_in_its_exact_homogeneous_vertices() {
        let make = |i, x| Generator3 {
            id: CellId::new(EntityId::new(1, i)),
            position: [x, 0.5, 0.5],
            winding: Image3::ZERO,
        };
        let g = [make(1, 0.5), make(2, 0.75)];
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Bounded,
        };
        let build = |w| {
            KineticCellPath3::new(domain, [0.; 3], &g, &[[0.; 3], [w, 0., 0.]], g[0].id, 1., 7)
                .unwrap()
        };
        for (speed, numerator) in [(2.0_f64.powi(-54), (1_u64 << 53) + 1), (0., 1_u64 << 53)] {
            let path = build(speed);
            let f = path
                .at(1, 1)
                .unwrap()
                .contact(OwnerConstraint3::Neighbour(g[1].id, Image3::ZERO))
                .unwrap();
            assert_eq!(g[1].position[0] + 0.5 * speed, 0.75);
            assert_eq!(f.dimension(), Some(2));
            let expected = D::dyadic(numerator, 56);
            for p in f.vertices() {
                assert_eq!(
                    p.0.numerator[0]
                        .cmp(&p.0.denominator.mul(&expected).unwrap())
                        .unwrap(),
                    Ordering::Equal
                );
                let components = p.components();
                for (d, (sign, exp, limbs)) in
                    p.0.numerator
                        .iter()
                        .chain([&p.0.denominator])
                        .zip(components)
                {
                    assert_eq!(sign, d.sign());
                    assert_eq!(exp, d.components().1);
                    assert!(!limbs.is_empty() && limbs[0] & 1 == 1);
                }
                assert_eq!(components[3].0, 1);
            }
        }
    }
}
