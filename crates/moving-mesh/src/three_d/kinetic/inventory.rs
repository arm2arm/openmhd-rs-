//! Complete candidate bisector and wall inventory on one linear generator path.
//! A kept plane can still be inactive after clipping by the other planes.
use super::{D, Result, exact_image};
use crate::three_d::{
    Boundary3, BoundaryPatch3, Domain3, Generator3, GeometryError3, Image3, Vec3,
};
use galaxy_types::CellId;
use std::cmp::Ordering;

mod active;
pub(super) use active::path_planes;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum MinimumAt3 {
    Start,
    End,
    Interior,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum PlaneDecision3 {
    /// One of the six axis image constraints defining the owner's box.
    AxisSelf,
    /// Redundant own copy touching only an edge or a vertex.
    SelfContact { dimension: u8 },
    /// Strictly outside the entire box for all times.
    DistantSelf,
    /// Every box-corner slack has a strictly positive minimum. Bit c names
    /// corner c; minima outside the two masks are at the start.
    StrictBox { at_end: u8, interior: u8 },
    /// This corner reaches zero or negative slack somewhere on the path.
    Candidate { corner: u8, minimum: MinimumAt3 },
    /// All real competitors are retained in a bounded domain.
    Bounded,
}

impl PlaneDecision3 {
    pub fn kept(self) -> bool {
        matches!(
            self,
            Self::AxisSelf | Self::Candidate { .. } | Self::Bounded
        )
    }
}

/// Images are in ascending x/y/z order in this closed integer product, with
/// z changing fastest. Only the zero image of the owner is skipped.
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct NeighbourPlanes3 {
    pub neighbour: CellId,
    pub lower: Image3,
    pub upper: Image3,
    pub decisions: Vec<PlaneDecision3>,
    skip_zero_image: bool,
}

impl NeighbourPlanes3 {
    pub fn images(&self) -> impl Iterator<Item = (Image3, PlaneDecision3)> + '_ {
        image_box(self.lower, self.upper)
            .filter(move |&n| !self.skip_zero_image || n != Image3::ZERO)
            .zip(self.decisions.iter().copied())
    }
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct OwnerPlanes3 {
    pub owner: CellId,
    pub neighbours: Vec<NeighbourPlanes3>,
    pub walls: Vec<BoundaryPatch3>,
}

fn image_box(lower: Image3, upper: Image3) -> impl Iterator<Item = Image3> {
    (lower.0[0]..=upper.0[0]).flat_map(move |x| {
        (lower.0[1]..=upper.0[1])
            .flat_map(move |y| (lower.0[2]..=upper.0[2]).map(move |z| Image3([x, y, z])))
    })
}

/// Exact comparison with integer multiples; ceil(x) = -floor(-x).
/// i128 supplies both sentinel endpoints just beyond the i64 image range.
pub(crate) fn image_bound(value: &D, width: &D, ceiling: bool) -> Result<i64> {
    let (num, mut lo, mut hi) = if ceiling {
        (value.neg(), -i128::from(i64::MAX), 1 - i128::from(i64::MIN))
    } else {
        (
            value.clone(),
            i128::from(i64::MIN),
            i128::from(i64::MAX) + 1,
        )
    };
    let multiple = |k: i128| {
        let magnitude = D::dyadic(k.unsigned_abs() as u64, 0);
        width.mul(&if k < 0 { magnitude.neg() } else { magnitude })
    };
    if num.cmp(&multiple(lo)?)? == Ordering::Less || num.cmp(&multiple(hi)?)? != Ordering::Less {
        return Err(GeometryError3::ImageOverflow);
    }
    while hi - lo > 1 {
        let mid = lo + (hi - lo) / 2;
        if multiple(mid)?.cmp(&num)? == Ordering::Greater {
            hi = mid;
        } else {
            lo = mid;
        }
    }
    i64::try_from(if ceiling { -lo } else { lo }).map_err(|_| GeometryError3::ImageOverflow)
}

type Point = [D; 3];

fn dot(a: &Point, b: &Point) -> Result<D> {
    let mut sum = D::zero();
    for (x, y) in a.iter().zip(b) {
        sum = sum.add(&x.mul(y)?)?;
    }
    Ok(sum)
}

fn collision(start: &Point, drift: &Point) -> Result<bool> {
    let Some(axis) = drift.iter().position(|v| v.sign() != 0) else {
        return Ok(start.iter().all(|x| x.sign() == 0));
    };
    let (n, den) = if drift[axis].sign() > 0 {
        (start[axis].neg(), drift[axis].clone())
    } else {
        (start[axis].clone(), drift[axis].neg())
    };
    if n.sign() < 0 || n.cmp(&den)? == Ordering::Greater {
        return Ok(false);
    }
    for (x, w) in start.iter().zip(drift) {
        if x.mul(&den)?.add(&w.mul(&n)?)?.sign() != 0 {
            return Ok(false);
        }
    }
    Ok(true)
}

fn self_decision(img: Image3) -> PlaneDecision3 {
    if img.0.iter().any(|v| v.unsigned_abs() >= 2) {
        PlaneDecision3::DistantSelf
    } else {
        match img.0.iter().filter(|&&v| v != 0).count() {
            1 => PlaneDecision3::AxisSelf,
            n => PlaneDecision3::SelfContact {
                dimension: (3 - n) as u8,
            },
        }
    }
}

/// For Q(s) = a*s²+b*s+c, a >= 0, decide if its closed-interval
/// minimum is strictly positive. At an interior minimizer use 4ac-b².
fn minimum(a: &D, b: &D, c: &D) -> Result<(MinimumAt3, bool)> {
    if b.sign() >= 0 {
        Ok((MinimumAt3::Start, c.sign() > 0))
    } else if b.add(&a.add(a)?)?.sign() <= 0 {
        Ok((MinimumAt3::End, a.add(b)?.add(c)?.sign() > 0))
    } else {
        let ac = a.mul(c)?;
        let twice = ac.add(&ac)?;
        Ok((
            MinimumAt3::Interior,
            twice.add(&twice)?.cmp(&b.mul(b)?)? == Ordering::Greater,
        ))
    }
}

fn classify(
    start: &Point,
    drift: &Point,
    width: &Point,
    acceleration: &D,
) -> Result<PlaneDecision3> {
    // On the enclosed own-image box a linear functional is maximized at a
    // corner. Examine all eight quadratics; equality must keep the plane.
    let c0 = dot(start, start)?;
    if acceleration.sign() == 0 {
        let mut slack = c0;
        let mut corner = 0;
        for (k, (x, length)) in start.iter().zip(width).enumerate() {
            let product = x.mul(length)?;
            if x.sign() > 0 {
                corner |= 1 << k;
                slack = slack.sub(&product)?;
            } else {
                slack = slack.add(&product)?;
            }
        }
        return Ok(if slack.sign() > 0 {
            PlaneDecision3::StrictBox {
                at_end: 0,
                interior: 0,
            }
        } else {
            PlaneDecision3::Candidate {
                corner,
                minimum: MinimumAt3::Start,
            }
        });
    }
    let xu = dot(start, drift)?;
    let b0 = xu.add(&xu)?;
    let mut wstart: Point = std::array::from_fn(|_| D::zero());
    let mut wdrift: Point = std::array::from_fn(|_| D::zero());
    for k in 0..3 {
        wstart[k] = width[k].mul(&start[k])?;
        wdrift[k] = width[k].mul(&drift[k])?;
    }
    let mut at_end = 0;
    let mut interior = 0;
    for corner in 0..8 {
        let mut c = c0.clone();
        let mut b = b0.clone();
        for k in 0..3 {
            if corner & (1 << k) != 0 {
                c = c.sub(&wstart[k])?;
                b = b.sub(&wdrift[k])?;
            } else {
                c = c.add(&wstart[k])?;
                b = b.add(&wdrift[k])?;
            }
        }
        let (where_, positive) = minimum(acceleration, &b, &c)?;
        if !positive {
            return Ok(PlaneDecision3::Candidate {
                corner,
                minimum: where_,
            });
        }
        match where_ {
            MinimumAt3::End => at_end |= 1 << corner,
            MinimumAt3::Interior => interior |= 1 << corner,
            MinimumAt3::Start => (),
        }
    }
    Ok(PlaneDecision3::StrictBox { at_end, interior })
}

fn count_box(lower: Image3, upper: Image3, exclude_origin: bool) -> Result<usize> {
    let too_many = || GeometryError3::ResourceLimit("continuous path image inventory");
    let mut n = 1_usize;
    for (&l, &h) in lower.0.iter().zip(&upper.0) {
        let len = usize::try_from(i128::from(h) - i128::from(l) + 1).map_err(|_| too_many())?;
        n = n.checked_mul(len).ok_or_else(too_many)?;
    }
    n.checked_sub(usize::from(exclude_origin))
        .ok_or_else(too_many)
}

/// Inventory for one owner over s in [0,1]. Each generator starts at its
/// primary-box position plus winding * width and drifts by dt * velocity.
/// Image keys are additional integer shifts of those continuous lifts.
/// Anchor velocity applies to bounded walls; a translating torus anchor is
/// a display choice. The plane budget includes walls and pruned raw images.
/// Collision certification covers every pair involving this owner.
pub fn owner_plane_inventory3(
    domain: Domain3,
    anchor_velocity: Vec3,
    sites: &[Generator3],
    velocities: &[Vec3],
    owner: CellId,
    dt: f64,
    max_planes: usize,
) -> Result<OwnerPlanes3> {
    let (neighbours, walls) = inventory(
        domain,
        anchor_velocity,
        sites,
        velocities,
        owner,
        dt,
        max_planes,
        |group| group.audit(),
    )?;
    Ok(OwnerPlanes3 {
        owner,
        neighbours,
        walls,
    })
}

// Both the public inventory and the kinetic cell use this validated
// sequence of complete image boxes. Charge the original plane budget
// before evaluating any sufficient condition for strict separation.
struct Group<'a> {
    owner: CellId,
    peer: CellId,
    periodic: bool,
    width: &'a Point,
    lower: Image3,
    upper: Image3,
    count: usize,
    start: Point,
    drift: Point,
    speed_square: D,
}

impl Group<'_> {
    fn shifted(&self, image: Image3) -> Result<Point> {
        let mut shifted = self.start.clone();
        for (k, coord) in shifted.iter_mut().enumerate() {
            *coord = coord.add(&exact_image(image.0[k]).mul(&self.width[k])?)?;
        }
        Ok(shifted)
    }

    fn decide(&self, shifted: &Point) -> Result<PlaneDecision3> {
        if collision(shifted, &self.drift)? {
            return Err(GeometryError3::CoincidentGenerators {
                first: self.owner,
                second: self.peer,
            });
        }
        if self.periodic {
            classify(shifted, &self.drift, self.width, &self.speed_square)
        } else {
            Ok(PlaneDecision3::Bounded)
        }
    }

    fn audit(&self) -> Result<NeighbourPlanes3> {
        let mut decisions = Vec::new();
        decisions
            .try_reserve(self.count)
            .map_err(|_| GeometryError3::ResourceLimit("continuous path image inventory"))?;
        for image in image_box(self.lower, self.upper) {
            if self.peer == self.owner {
                if image != Image3::ZERO {
                    decisions.push(self_decision(image));
                }
            } else {
                decisions.push(self.decide(&self.shifted(image)?)?);
            }
        }
        Ok(NeighbourPlanes3 {
            neighbour: self.peer,
            lower: self.lower,
            upper: self.upper,
            decisions,
            skip_zero_image: self.peer == self.owner,
        })
    }
}

#[allow(clippy::too_many_arguments)]
fn inventory<T>(
    domain: Domain3,
    anchor_velocity: Vec3,
    sites: &[Generator3],
    velocities: &[Vec3],
    owner: CellId,
    dt: f64,
    max_planes: usize,
    mut collect: impl FnMut(Group<'_>) -> Result<T>,
) -> Result<(Vec<T>, Vec<BoundaryPatch3>)> {
    if !dt.is_finite()
        || dt <= 0.
        || !domain
            .anchor
            .iter()
            .chain(&anchor_velocity)
            .all(|v| v.is_finite())
        || domain.width.iter().any(|&v| !v.is_finite() || v <= 0.)
    {
        return Err(GeometryError3::InvalidDomain);
    }
    if sites.is_empty() {
        return Err(GeometryError3::EmptyCatalog);
    }
    if sites.len() > 512 {
        return Err(GeometryError3::TooManyGenerators {
            count: sites.len(),
            limit: 512,
        });
    }
    if sites.len() != velocities.len() {
        return Err(GeometryError3::InvalidTopology(
            "moving generator velocity count",
        ));
    }
    let width = domain.width.map(D::from_f64);
    let anchor = domain.anchor.map(D::from_f64);
    let step = D::from_f64(dt);
    let periodic = domain.boundary == Boundary3::Periodic;
    let mut sorted: Vec<_> = sites.iter().zip(velocities).collect();
    sorted.sort_by_key(|(site, _)| site.id);
    for pair in sorted.windows(2) {
        if pair[0].0.id == pair[1].0.id {
            return Err(GeometryError3::DuplicateId { id: pair[0].0.id });
        }
    }
    for &(site, velocity) in &sorted {
        if !site.position.iter().chain(velocity).all(|v| v.is_finite()) {
            return Err(GeometryError3::NonFiniteGenerator { id: site.id });
        }
        if !periodic && site.winding != Image3::ZERO {
            return Err(GeometryError3::BoundedWinding { id: site.id });
        }
        for (k, &pos) in site.position.iter().enumerate() {
            let offset = D::from_f64(pos).sub(&anchor[k])?;
            let outside = offset.sign() < 0 || offset.cmp(&width[k])? != Ordering::Less;
            if outside {
                return Err(GeometryError3::GeneratorOutside { id: site.id });
            }
            if !periodic {
                let end = offset.add(
                    &D::from_f64(velocity[k])
                        .sub(&D::from_f64(anchor_velocity[k]))?
                        .mul(&step)?,
                )?;
                if offset.sign() == 0 || end.sign() <= 0 || end.cmp(&width[k])? != Ordering::Less {
                    return Err(GeometryError3::GeneratorOutside { id: site.id });
                }
            }
        }
    }
    let base = sorted
        .binary_search_by_key(&owner, |(site, _)| site.id)
        .map_err(|_| GeometryError3::InvalidTopology("unknown kinetic owner"))?;
    let (base, v0) = sorted[base];
    let reach = width[0].add(&width[1])?.add(&width[2])?;
    let walls = if periodic {
        vec![]
    } else {
        (0..6).map(BoundaryPatch3).collect()
    };
    let mut remaining =
        max_planes
            .checked_sub(walls.len())
            .ok_or(GeometryError3::ResourceLimit(
                "continuous path image inventory",
            ))?;
    let mut neighbours = Vec::with_capacity(sites.len());
    for (other, v) in sorted {
        if !periodic && other.id == owner {
            continue;
        }
        let mut start: Point = std::array::from_fn(|_| D::zero());
        let mut drift: Point = std::array::from_fn(|_| D::zero());
        let mut lower = Image3::ZERO;
        let mut upper = Image3::ZERO;
        for (k, w) in width.iter().enumerate() {
            let wind = exact_image(other.winding.0[k]).sub(&exact_image(base.winding.0[k]))?;
            start[k] = D::from_f64(other.position[k])
                .sub(&D::from_f64(base.position[k]))?
                .add(&wind.mul(w)?)?;
            drift[k] = D::from_f64(v[k]).sub(&D::from_f64(v0[k]))?.mul(&step)?;
            if periodic {
                let end = start[k].add(&drift[k])?;
                let (lo, hi) = if drift[k].sign() < 0 {
                    (&end, &start[k])
                } else {
                    (&start[k], &end)
                };
                lower.0[k] = image_bound(&reach.neg().sub(hi)?, w, true)?;
                upper.0[k] = image_bound(&reach.sub(lo)?, w, false)?;
            }
        }
        let n = count_box(lower, upper, other.id == owner)?;
        remaining = remaining
            .checked_sub(n)
            .ok_or(GeometryError3::ResourceLimit(
                "continuous path image inventory",
            ))?;
        let speed_square = dot(&drift, &drift)?;
        neighbours.push(collect(Group {
            owner,
            peer: other.id,
            periodic,
            width: &width,
            lower,
            upper,
            count: n,
            start,
            drift,
            speed_square,
        })?);
    }
    Ok((neighbours, walls))
}
