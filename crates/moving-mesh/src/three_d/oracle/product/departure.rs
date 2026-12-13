//! Analytic face rates at a Cartesian epoch, with exact comparisons of active bounds.
mod polygon;
use super::{Product, Result, key, separation};
use crate::three_d::{
    FaceKey3, GeometryError3, Image3, MotionRates3, SupportedGeometry3, Vec3,
    exact::{self, D},
    fit::CUBIC_TERMS3,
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
/// The twenty-term form appends the raw monomials in \`CUBIC_TERMS3\` order.
/// Both sides are reported per increasing physical time.
#[derive(Clone, Debug)]
pub struct OrientedFaceMomentRate3<const N: usize = 10> {
    pub left: usize,
    pub right: usize,
    pub wrapped_image: Image3,
    pub generator_displacement: Vec3,
    pub positive_at_epoch: bool,
    pub rates: [Vec3; N],
}

pub struct CartesianDeparture3<const N: usize = 10> {
    side: DepartureSide3,
    motion: MotionRates3,
    faces: BTreeMap<FaceKey3, OrientedFaceMomentRate3<N>>,
}

/// One-sided Cartesian face moments through total degree three.
pub type CubicCartesianDeparture3 = CartesianDeparture3<20>;

type Point = [D; 3];
type ScalarMoments<const N: usize> = [f64; N];
type VectorMoments<const N: usize> = [Vec3; N];

const GAUSS: [f64; 2] = [0.211_324_865_405_187_13, 0.788_675_134_594_812_9];
const CUBIC_EDGE_RULE: [(f64, f64); 3] = [
    (0.112_701_665_379_258_31, 5. / 18.),
    (0.5, 4. / 9.),
    (0.887_298_334_620_741_7, 5. / 18.),
];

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

fn basis<const N: usize>(point: Vec3) -> ScalarMoments<N> {
    let [x, y, z] = point;
    let mut out = [0.; N];
    out[..10].copy_from_slice(&[1., x, y, z, x * x, x * y, x * z, y * y, y * z, z * z]);
    for (term, [i, j, k]) in out[10..].iter_mut().zip(CUBIC_TERMS3) {
        *term = point[i] * point[j] * point[k];
    }
    out
}

fn basis_rate<const N: usize>(point: Vec3, rate: Vec3) -> ScalarMoments<N> {
    let [x, y, z] = point;
    let [a, b, c] = rate;
    let mut out = [0.; N];
    out[..10].copy_from_slice(&[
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
    ]);
    for (term, [i, j, k]) in out[10..].iter_mut().zip(CUBIC_TERMS3) {
        *term = rate[i] * point[j] * point[k]
            + point[i] * rate[j] * point[k]
            + point[i] * point[j] * rate[k];
    }
    out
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

fn integrate_line<const N: usize>(
    start: Vec3,
    end: Vec3,
    length: f64,
    weight: [f64; 2],
) -> ScalarMoments<N> {
    let [a, b] = GAUSS.map(|s| {
        let p = array::from_fn(|k| interpolate(start[k], end[k], s));
        basis::<10>(p).map(|x| x * interpolate(weight[0], weight[1], s))
    });
    let mut out = [0.; N];
    for (value, (a, b)) in out[..10].iter_mut().zip(a.into_iter().zip(b)) {
        *value = 0.5 * length * (a + b);
    }
    // A degree-three moment times the affine contact width is degree four.
    if N > 10 {
        for (s, w) in CUBIC_EDGE_RULE {
            let p: Vec3 = array::from_fn(|k| interpolate(start[k], end[k], s));
            let scaled_weight = length * w * interpolate(weight[0], weight[1], s);
            for (value, [i, j, k]) in out[10..].iter_mut().zip(CUBIC_TERMS3) {
                *value += scaled_weight * (p[i] * p[j] * p[k]);
            }
        }
    }
    out
}

fn envelope<const N: usize>(
    ends: &[Point; 2],
    length: f64,
    first: &Line,
    second: &Line,
    lower: bool,
) -> Result<ScalarMoments<N>> {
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
    let a = integrate_line::<N>(
        start,
        split,
        length * t,
        [choose(left).endpoints()?[0], shared],
    );
    let b = integrate_line::<N>(
        split,
        end,
        length * remaining,
        [shared, choose(right).endpoints()?[1]],
    );
    Ok(array::from_fn(|k| a[k] + b[k]))
}

fn positive<const N: usize>(
    offset: [i8; 3],
    planes: &BTreeMap<[i8; 3], Plane>,
    low: &Point,
    high: &Point,
) -> Result<VectorMoments<N>> {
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
    let mut value = [Sum::default(); N];
    let mut rate = [Sum::default(); N];
    for a in GAUSS {
        for b in GAUSS {
            let mut point = pos;
            point[tangents[0]] = interpolate(lo[tangents[0]], hi[tangents[0]], a);
            point[tangents[1]] = interpolate(lo[tangents[1]], hi[tangents[1]], b);
            let mut frame_rate = [0.; 3];
            frame_rate[axis] = crate::three_d::moments::dot(velocity, sub(d, point)) / d[axis];
            for (acc, x) in value.iter_mut().zip(basis::<N>(point)) {
                acc.add(0.25 * area * x);
            }
            for (acc, x) in rate.iter_mut().zip(basis_rate::<N>(point, frame_rate)) {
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
            for (acc, x) in
                rate.iter_mut()
                    .zip(envelope::<N>(&ends, length[free], &axial, &diag, true)?)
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

fn born<const N: usize>(
    offset: [i8; 3],
    planes: &BTreeMap<[i8; 3], Plane>,
    low: &Point,
    high: &Point,
) -> Result<VectorMoments<N>> {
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
    let integrated = envelope::<N>(&ends, length, &width, &zero, false)?;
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
        Self::build_degree(support, velocities, side)
    }
}

impl CartesianDeparture3<20> {
    /// Integrate cubic oriented moments on the same one-sided Cartesian inventory.
    pub fn build_cubic(
        support: &SupportedGeometry3,
        velocities: &BTreeMap<CellId, Vec3>,
        side: DepartureSide3,
    ) -> Result<Self> {
        Self::build_degree(support, velocities, side)
    }
}

impl<const N: usize> CartesianDeparture3<N> {
    fn build_degree(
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
                        positive::<N>(offset, &planes, &low, &high)?
                    } else {
                        born::<N>(offset, &planes, &low, &high)?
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

    /// Translate the physical motions while keeping the oriented moments
    /// in the moving generator chart.
    pub fn with_periodic_translation(
        mut self,
        support: &SupportedGeometry3,
        translation: Vec3,
    ) -> Result<Self> {
        self.motion = self
            .motion
            .with_periodic_translation(support.geometry(), translation)?;
        Ok(self)
    }

    pub fn faces(&self) -> &BTreeMap<FaceKey3, OrientedFaceMomentRate3<N>> {
        &self.faces
    }
}

impl OrientedFaceMomentRate3<20> {
    /// Translate the oriented rate to a fixed offset in the left chart.
    /// The output uses the cubic fit's physical monomial order, including
    /// the factors of one half on the three pure quadratic terms.
    pub fn translated_basis_rates(&self, center: Vec3) -> [Vec3; 20] {
        let raw = &self.rates;
        let second = [[4, 5, 6], [5, 7, 8], [6, 8, 9]];
        let first = |a: usize| sub(raw[a + 1], scale(raw[0], center[a]));
        let quadratic = |a: usize, b: usize, weight| {
            let shifted = sub(
                sub(raw[second[a][b]], scale(raw[b + 1], center[a])),
                scale(raw[a + 1], center[b]),
            );
            scale(add(shifted, scale(raw[0], center[a] * center[b])), weight)
        };
        let mut out = [[0.; 3]; 20];
        out[..10].copy_from_slice(&[
            raw[0],
            first(0),
            first(1),
            first(2),
            quadratic(0, 0, 0.5),
            quadratic(1, 1, 0.5),
            quadratic(2, 2, 0.5),
            quadratic(0, 1, 1.),
            quadratic(0, 2, 1.),
            quadratic(1, 2, 1.),
        ]);
        for (index, [i, j, k]) in CUBIC_TERMS3.into_iter().enumerate() {
            let [x, y, z] = [center[i], center[j], center[k]];
            out[10 + index] = array::from_fn(|a| {
                raw[10 + index][a]
                    - x * raw[second[j][k]][a]
                    - y * raw[second[i][k]][a]
                    - z * raw[second[i][j]][a]
                    + x * y * raw[k + 1][a]
                    + x * z * raw[j + 1][a]
                    + y * z * raw[i + 1][a]
                    - x * y * z * raw[0][a]
            });
        }
        out
    }
}
