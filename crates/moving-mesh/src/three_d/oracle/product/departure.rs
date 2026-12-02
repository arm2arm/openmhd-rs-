//! Analytic face rates at a Cartesian epoch, with exact comparisons of active bounds.
use super::{Product, Result, key, separation};
use crate::three_d::{
    FaceKey3, GeometryError3, Image3, MotionRates3, SupportedGeometry3, Vec3,
    exact::{self, D},
    moments::{Sum, add, scale, sub},
    prescribed_motion_rates3,
};
use galaxy_types::CellId;
use std::{array, collections::BTreeMap};

/// Which adjacent open time interval supplies the derivative.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum DepartureSide3 {
    Future,
    Past,
}

/// Derivatives of the oriented surface integrals of
/// [1, x, y, z, xx, xy, xz, yy, yz, zz] in the moving left generator chart.
/// Both sides are reported per increasing physical time.
#[derive(Clone, Debug)]
pub struct OrientedFaceMomentRate3 {
    pub left: usize,
    pub right: usize,
    pub wrapped_image: Image3,
    pub generator_displacement: Vec3,
    pub positive_at_epoch: bool,
    pub rates: [Vec3; 10],
}

pub struct CartesianDeparture3 {
    side: DepartureSide3,
    motion: MotionRates3,
    faces: BTreeMap<FaceKey3, OrientedFaceMomentRate3>,
}

type Point = [D; 3];
type ScalarMoments = [f64; 10];
type VectorMoments = [Vec3; 10];

const GAUSS: [f64; 2] = [0.211_324_865_405_187_13, 0.788_675_134_594_812_9];

struct Plane {
    peer: usize,
    image: Image3,
    d: Point,
    dv: Point,
}

impl Plane {
    fn rhs_rate(&self, x: &Point) -> Result<D> {
        let arm = |i: usize| self.d[i].sub(&x[i]);
        exact::dot(&self.dv, &[arm(0)?, arm(1)?, arm(2)?])
    }

    fn center(&self) -> Point {
        self.d.each_ref().map(D::half)
    }
}

struct Line {
    lo: D,
    hi: D,
    den: D,
}

impl Line {
    fn new(lo: D, hi: D, den: D) -> Result<Self> {
        match den.sign() {
            1 => Ok(Self { lo, hi, den }),
            -1 => Ok(Self {
                lo: lo.neg(),
                hi: hi.neg(),
                den: den.neg(),
            }),
            _ => Err(GeometryError3::SingularIntersection),
        }
    }

    fn difference(&self, other: &Self) -> Result<Self> {
        let diff = |a: &D, b: &D| a.mul(&other.den)?.sub(&b.mul(&self.den)?);
        Self::new(
            diff(&self.lo, &other.lo)?,
            diff(&self.hi, &other.hi)?,
            self.den.mul(&other.den)?,
        )
    }

    fn endpoints(&self) -> Result<[f64; 2]> {
        Ok([self.lo.ratio(&self.den)?, self.hi.ratio(&self.den)?])
    }
}

fn rounded(x: &Point) -> Result<Vec3> {
    Ok([
        x[0].rounded_binary64()?,
        x[1].rounded_binary64()?,
        x[2].rounded_binary64()?,
    ])
}

fn basis([x, y, z]: Vec3) -> ScalarMoments {
    [1., x, y, z, x * x, x * y, x * z, y * y, y * z, z * z]
}

fn basis_rate([x, y, z]: Vec3, [a, b, c]: Vec3) -> ScalarMoments {
    [
        0.,
        a,
        b,
        c,
        2. * x * a,
        a * y + x * b,
        a * z + x * c,
        2. * y * b,
        b * z + y * c,
        2. * z * c,
    ]
}

fn shift(axis: usize, n: i8) -> [i8; 3] {
    array::from_fn(|k| if k == axis { n } else { 0 })
}

fn edge(center: Point, low: &Point, high: &Point, free: usize) -> [Point; 2] {
    [low, high].map(|bound| {
        array::from_fn(|k| {
            let x = if k == free { &bound[k] } else { &center[k] };
            x.clone()
        })
    })
}

fn line(plane: &Plane, face: &Plane, ends: &[Point; 2], transverse: &Point) -> Result<Line> {
    let metric = exact::dot(&face.d, &face.d)?;
    let projection = exact::dot(&plane.d, &face.d)?;
    let rhs = |x: &Point| {
        plane
            .rhs_rate(x)?
            .mul(&metric)?
            .sub(&projection.mul(&face.rhs_rate(x)?)?)
    };
    Line::new(
        rhs(&ends[0])?,
        rhs(&ends[1])?,
        metric.mul(&exact::dot(&plane.d, transverse)?)?,
    )
}

fn interpolate(a: f64, b: f64, s: f64) -> f64 {
    (1. - s) * a + s * b
}

fn integrate_line(start: Vec3, end: Vec3, length: f64, weight: [f64; 2]) -> ScalarMoments {
    let [a, b] = GAUSS.map(|s| {
        let p = array::from_fn(|k| interpolate(start[k], end[k], s));
        basis(p).map(|x| x * interpolate(weight[0], weight[1], s))
    });
    array::from_fn(|k| 0.5 * length * (a[k] + b[k]))
}

fn envelope(
    ends: &[Point; 2],
    length: f64,
    first: &Line,
    second: &Line,
    lower: bool,
) -> Result<ScalarMoments> {
    let difference = first.difference(second)?;
    let left = difference.lo.sign();
    let right = difference.hi.sign();
    let choose = |sign| if (sign <= 0) == lower { first } else { second };
    let start = rounded(&ends[0])?;
    let end = rounded(&ends[1])?;
    if left * right >= 0 {
        let line = choose(if left == 0 { right } else { left });
        return Ok(integrate_line(start, end, length, line.endpoints()?));
    }
    let left_gap = if left > 0 {
        difference.lo
    } else {
        difference.lo.neg()
    };
    let right_gap = if right > 0 {
        difference.hi
    } else {
        difference.hi.neg()
    };
    let span = left_gap.add(&right_gap)?;
    // Both segment lengths are evaluated directly, including a very short segment.
    let t = left_gap.ratio(&span)?;
    let remaining = right_gap.ratio(&span)?;
    let split = array::from_fn(|k| remaining * start[k] + t * end[k]);
    let shared = first
        .lo
        .mul(&right_gap)?
        .add(&first.hi.mul(&left_gap)?)?
        .ratio(&first.den.mul(&span)?)?;
    let a = integrate_line(
        start,
        split,
        length * t,
        [choose(left).endpoints()?[0], shared],
    );
    let b = integrate_line(
        split,
        end,
        length * remaining,
        [shared, choose(right).endpoints()?[1]],
    );
    Ok(array::from_fn(|k| a[k] + b[k]))
}

fn positive(
    offset: [i8; 3],
    planes: &BTreeMap<[i8; 3], Plane>,
    low: &Point,
    high: &Point,
) -> Result<VectorMoments> {
    let face = &planes[&offset];
    let axis = offset
        .iter()
        .position(|&n| n != 0)
        .expect("positive face axis");
    let tangents = [(axis + 1) % 3, (axis + 2) % 3];
    let mut normal = [0.; 3];
    normal[axis] = f64::from(offset[axis]);
    let velocity = rounded(&face.dv)?;
    let d = rounded(&face.d)?;
    let mut normal_rate = velocity.map(|x| x / d[axis].abs());
    normal_rate[axis] = 0.;
    let lo = rounded(low)?;
    let hi = rounded(high)?;
    let pos = rounded(&face.center())?;
    let length = sub(hi, lo);
    let area = length[tangents[0]] * length[tangents[1]];
    let mut value = [Sum::default(); 10];
    let mut rate = [Sum::default(); 10];
    for a in GAUSS {
        for b in GAUSS {
            let mut point = pos;
            point[tangents[0]] = interpolate(lo[tangents[0]], hi[tangents[0]], a);
            point[tangents[1]] = interpolate(lo[tangents[1]], hi[tangents[1]], b);
            let mut frame_rate = [0.; 3];
            frame_rate[axis] = crate::three_d::moments::dot(velocity, sub(d, point)) / d[axis];
            for (acc, x) in value.iter_mut().zip(basis(point)) {
                acc.add(0.25 * area * x);
            }
            for (acc, x) in rate.iter_mut().zip(basis_rate(point, frame_rate)) {
                acc.add(0.25 * area * x);
            }
        }
    }
    for (fixed, free) in [(tangents[0], tangents[1]), (tangents[1], tangents[0])] {
        for side in [-1, 1] {
            let other = shift(fixed, side);
            let diagonal = array::from_fn(|k| offset[k] + other[k]);
            let mut point = face.center();
            point[fixed] = if side < 0 {
                low[fixed].clone()
            } else {
                high[fixed].clone()
            };
            let ends = edge(point, low, high, free);
            let transverse = other.map(|x| D::from_f64(f64::from(x)));
            let axial = line(&planes[&other], face, &ends, &transverse)?;
            let diag = line(&planes[&diagonal], face, &ends, &transverse)?;
            for (acc, x) in rate
                .iter_mut()
                .zip(envelope(&ends, length[free], &axial, &diag, true)?)
            {
                acc.add(x);
            }
        }
    }
    Ok(array::from_fn(|m| {
        add(
            scale(normal, rate[m].get()),
            scale(normal_rate, value[m].get()),
        )
    }))
}

fn born(
    offset: [i8; 3],
    planes: &BTreeMap<[i8; 3], Plane>,
    low: &Point,
    high: &Point,
) -> Result<VectorMoments> {
    let free = offset
        .iter()
        .position(|&n| n == 0)
        .expect("line contact axis");
    let [a, b] = [(free + 1) % 3, (free + 2) % 3];
    let face = &planes[&offset];
    let mut transverse = array::from_fn(|_| D::zero());
    transverse[a] = face.d[b].clone();
    transverse[b] = face.d[a].neg();
    let plane_a = &planes[&shift(a, offset[a])];
    let plane_b = &planes[&shift(b, offset[b])];
    let (lower, upper) = match exact::dot(&plane_a.d, &transverse)?.sign() {
        -1 => (plane_a, plane_b),
        1 => (plane_b, plane_a),
        _ => return Err(GeometryError3::SingularIntersection),
    };
    let ends = edge(face.center(), low, high, free);
    let width = line(upper, face, &ends, &transverse)?.difference(&line(
        lower,
        face,
        &ends,
        &transverse,
    )?)?;
    let zero = Line::new(D::zero(), D::zero(), D::one())?;
    let length = high[free].sub(&low[free])?.rounded_binary64()?;
    let integrated = envelope(&ends, length, &width, &zero, false)?;
    let d = rounded(&face.d)?;
    Ok(integrated.map(|w| scale(d, w)))
}

impl CartesianDeparture3 {
    /// Certify the supporting Cartesian chart, then integrate the appropriate
    /// one-sided positive rectangles and zero-area line contacts on it.
    pub fn build(
        support: &SupportedGeometry3,
        velocities: &BTreeMap<CellId, Vec3>,
        side: DepartureSide3,
    ) -> Result<Self> {
        let g = support.geometry();
        if !support.cartesian_product {
            return Err(GeometryError3::InvalidTopology(
                "Cartesian departure requires product geometry",
            ));
        }
        let motion = prescribed_motion_rates3(g, velocities, [0.; 3])
            .map_err(|_| GeometryError3::InvalidTopology("Cartesian departure velocities"))?;
        let sites: Vec<_> = g.cells().iter().map(|c| c.generator).collect();
        let grid = Product::identify(g.domain(), &sites)?.ok_or(
            GeometryError3::InvalidTopology("Cartesian departure product changed"),
        )?;
        let widths = g.domain().width.map(D::from_f64);
        let sign = if side == DepartureSide3::Future {
            1.
        } else {
            -1.
        };
        let speeds: Vec<_> = sites
            .iter()
            .map(|s| velocities[&s.id].map(|x| D::from_f64(sign * x)))
            .collect();
        let mut faces = BTreeMap::new();
        let batch = std::num::NonZeroUsize::new(crate::parallel::team_size()).unwrap();
        crate::parallel::visit_ordered(
            sites.len(),
            batch,
            std::num::NonZeroUsize::MIN,
            |i| -> Result<_> {
                let mut planes = BTreeMap::new();
                for x in -1..=1 {
                    for y in -1..=1 {
                        for z in -1..=1 {
                            let offset = [x, y, z];
                            let rank = offset.iter().filter(|&&n| n != 0).count();
                            if !(1..=2).contains(&rank) {
                                continue;
                            }
                            let (peer, image) = grid.neighbour(i, offset);
                            let d = separation(sites[i], sites[peer], image, &widths)?;
                            let v = |k: usize| speeds[peer][k].sub(&speeds[i][k]);
                            planes.insert(
                                offset,
                                Plane {
                                    peer,
                                    image,
                                    d,
                                    dv: [v(0)?, v(1)?, v(2)?],
                                },
                            );
                        }
                    }
                }
                let low = array::from_fn(|k| planes[&shift(k, -1)].d[k].half());
                let high = array::from_fn(|k| planes[&shift(k, 1)].d[k].half());
                let mut contacts = Vec::new();
                for (&offset, plane) in &planes {
                    let (key, orientation) = key(sites[i], sites[plane.peer], plane.image)?;
                    if orientation < 0 {
                        continue;
                    }
                    let positive_at_epoch = offset.iter().filter(|&&n| n != 0).count() == 1;
                    let raw = if positive_at_epoch {
                        positive(offset, &planes, &low, &high)?
                    } else {
                        born(offset, &planes, &low, &high)?
                    };
                    if raw.iter().flatten().any(|x| !x.is_finite()) {
                        return Err(GeometryError3::Unrepresentable(
                            "Cartesian oriented moment rate",
                        ));
                    }
                    if positive_at_epoch || raw[0] != [0.; 3] {
                        contacts.push((
                            key,
                            OrientedFaceMomentRate3 {
                                left: i,
                                right: plane.peer,
                                wrapped_image: plane.image,
                                positive_at_epoch,
                                generator_displacement: rounded(&plane.d)?,
                                rates: raw.map(|v| scale(v, sign)),
                            },
                        ));
                    }
                }
                Ok(contacts)
            },
            |_, rows| {
                for (id, rate) in rows? {
                    if faces.insert(id, rate).is_some() {
                        return Err(GeometryError3::InvalidTopology(
                            "repeated Cartesian departure face",
                        ));
                    }
                }
                Ok(())
            },
        )?;
        if faces
            .iter()
            .filter(|(_, r)| r.positive_at_epoch)
            .map(|(k, _)| k)
            .ne(g.faces().iter().map(|f| &f.key))
        {
            return Err(GeometryError3::InvalidTopology(
                "different positive Cartesian faces",
            ));
        }
        let mut closure = vec![[Sum::default(); 3]; sites.len()];
        let mut magnitude = vec![0.; sites.len()];
        for rate in faces.values() {
            for (i, sign) in [(rate.left, 1.), (rate.right, -1.)] {
                for (sum, v) in closure[i].iter_mut().zip(rate.rates[0]) {
                    sum.add(sign * v);
                    magnitude[i] += v.abs();
                }
            }
        }
        if closure
            .iter()
            .zip(magnitude)
            .any(|(s, scale)| !scale.is_finite() || s.iter().any(|v| v.get().abs() > 1e-12 * scale))
        {
            return Err(GeometryError3::InvalidTopology(
                "Cartesian departure area-vector closure",
            ));
        }
        Ok(Self {
            side,
            motion,
            faces,
        })
    }

    pub fn side(&self) -> DepartureSide3 {
        self.side
    }

    pub fn motion(&self) -> &MotionRates3 {
        &self.motion
    }

    pub fn faces(&self) -> &BTreeMap<FaceKey3, OrientedFaceMomentRate3> {
        &self.faces
    }
}
