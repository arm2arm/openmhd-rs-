//! One-sided quadratic flux moments on a supported periodic polyhedron.
//! A corner opening into a polygon contributes only at second order.
//! A line opening into a strip contributes its width times the edge measure.
//! For every surviving polygon we also integrate the normal motion of its
//! supporting plane and the outward speed of each moving edge.
use super::*;
use crate::three_d::{
    Boundary3, Generator3, SharedFace3, VertexPlane3,
    moments::{dot, norm},
};
use std::collections::BTreeSet;

type Bound = VertexPlane3;
type End = exact::Point;
type Moments = [f64; 10];

struct Chart {
    sites: Vec<Generator3>,
    speeds: Vec<Point>,
    widths: Point,
}

impl Chart {
    fn plane(&self, left: usize, p: Bound) -> Result<Plane> {
        let peer = p.neighbour as usize;
        let d = separation(self.sites[left], self.sites[peer], p.image, &self.widths)?;
        let v = |k: usize| self.speeds[peer][k].sub(&self.speeds[left][k]);
        Ok(Plane {
            peer,
            image: p.image,
            d,
            dv: [v(0)?, v(1)?, v(2)?],
        })
    }
}

// Use the original exact supports. Rounding two nearby vertices before
// comparing their edge velocities can lose a short active segment.
fn vertex(planes: &BTreeMap<Bound, Plane>, active: &[Bound]) -> Result<End> {
    for (i, a) in active.iter().enumerate() {
        for b in &active[i + 1..] {
            for c in &active[..i] {
                let rows = [a, b, c].map(|p| &planes[p].d);
                let rhs = |d: &Point| Ok::<_, GeometryError3>(exact::dot(d, d)?.half());
                let h = [rhs(rows[0])?, rhs(rows[1])?, rhs(rows[2])?];
                match exact::plane_intersection(rows, h.each_ref()) {
                    Err(GeometryError3::SingularIntersection) => continue,
                    result => return result,
                }
            }
        }
    }
    Err(GeometryError3::SingularIntersection)
}

// Homogeneous location on [0,1]. Intersect the interval where each line is
// the minimum with the positive-width half interval for a new contact.
struct Fraction(D, D);

impl Fraction {
    fn less(&self, other: &Self) -> Result<bool> {
        Ok(self.0.mul(&other.1)?.cmp(&other.0.mul(&self.1)?)?.is_lt())
    }

    fn sample(&self, x: &[Vec3; 2], l: &Line) -> Result<(Vec3, f64)> {
        let a = self.1.sub(&self.0)?;
        let left = a.ratio(&self.1)?;
        let right = self.0.ratio(&self.1)?;
        let p = add(scale(x[0], left), scale(x[1], right));
        let v =
            l.lo.mul(&a)?
                .add(&l.hi.mul(&self.0)?)?
                .ratio(&l.den.mul(&self.1)?)?;
        Ok((p, v))
    }
}

fn clip(range: &mut [Fraction; 2], positive: &Line) -> Result<bool> {
    let a = positive.lo.sign();
    let b = positive.hi.sign();
    if a >= 0 && b >= 0 {
        return Ok(true);
    }
    if a <= 0 && b <= 0 {
        return Ok(false);
    }
    if a < 0 {
        let start = Fraction(positive.lo.neg(), positive.hi.sub(&positive.lo)?);
        if range[0].less(&start)? {
            range[0] = start;
        }
    } else {
        let end = Fraction(positive.lo.clone(), positive.lo.sub(&positive.hi)?);
        if end.less(&range[1])? {
            range[1] = end;
        }
    }
    range[0].less(&range[1])
}

fn integrate_minimum(
    ends: &[End; 2],
    transverse: &Point,
    lines: &[Line],
    born: bool,
) -> Result<Moments> {
    let one = D::one();
    let length = norm(ends[1].scaled_displacement(&ends[0], &one)?) * norm(rounded(transverse)?);
    if !length.is_finite() || length <= 0. {
        return Err(GeometryError3::Unrepresentable("contact edge measure"));
    }
    let points = [ends[0].scaled_f64(&one)?, ends[1].scaled_f64(&one)?];
    let mut total = [Sum::default(); 10];
    'segments: for (i, candidate) in lines.iter().enumerate() {
        let mut range = [Fraction(D::zero(), D::one()), Fraction(D::one(), D::one())];
        if born && !clip(&mut range, candidate)? {
            continue;
        }
        for (j, other) in lines.iter().enumerate() {
            if i == j {
                continue;
            }
            let gap = other.difference(candidate)?;
            if (j < i && gap.lo.sign() == 0 && gap.hi.sign() == 0) || !clip(&mut range, &gap)? {
                continue 'segments;
            }
        }
        let [a, b] = range;
        let span =
            b.0.mul(&a.1)?
                .sub(&a.0.mul(&b.1)?)?
                .ratio(&a.1.mul(&b.1)?)?;
        let (x, v) = a.sample(&points, candidate)?;
        let (y, w) = b.sample(&points, candidate)?;
        for (entry, value) in
            total
                .iter_mut()
                .zip(integrate_line::<10>(x, y, length * span, [v, w]))
        {
            entry.add(value);
        }
    }
    Ok(total.map(Sum::get))
}

// Write the edge velocity as the normal speed on the face plus s*T,
// T the unnormalized projection of one other active bisector normal.
// Each remaining inequality bounds s by an affine function along the edge.
fn edge_rate(face: &Plane, others: &[&Plane], ends: &[End; 2], born: bool) -> Result<Moments> {
    let base = others.first().ok_or(GeometryError3::SingularIntersection)?;
    let metric = exact::dot(&face.d, &face.d)?;
    let along = exact::dot(&face.d, &base.d)?;
    let t = |k: usize| base.d[k].mul(&metric)?.sub(&face.d[k].mul(&along)?);
    let tangent = [t(0)?, t(1)?, t(2)?];
    let mut upper = Vec::new();
    let mut lower = Vec::new();
    for p in others {
        let den = metric.mul(&exact::dot(&p.d, &tangent)?)?;
        let projection = exact::dot(&face.d, &p.d)?;
        let rhs = |x: &End| {
            let rate = |q: &Plane| {
                exact::dot(&q.dv, &q.d)?
                    .mul(&x.denominator)?
                    .sub(&exact::dot(&q.dv, &x.numerator)?)
            };
            rate(p)?.mul(&metric)?.sub(&rate(face)?.mul(&projection)?)
        };
        let row = Line::new(
            rhs(&ends[0])?.mul(&ends[1].denominator)?,
            rhs(&ends[1])?.mul(&ends[0].denominator)?,
            den.mul(&ends[0].denominator)?.mul(&ends[1].denominator)?,
        )?;
        if den.sign() > 0 {
            upper.push(row);
        } else {
            lower.push(row);
        }
    }
    if upper.is_empty() || born == lower.is_empty() {
        return Err(GeometryError3::InvalidTopology(
            "unbounded or inconsistent edge",
        ));
    }
    if !born {
        return integrate_minimum(ends, &tangent, &upper, false);
    }
    // max(0, min(upper) - max(lower)). The line velocity can change
    // order inside the edge. Endpoint signs alone do not pick the strip.
    let mut widths = Vec::new();
    for u in &upper {
        for l in &lower {
            widths.push(u.difference(l)?);
        }
    }
    integrate_minimum(ends, &tangent, &widths, true)
}

// The normal speed alpha(x)=dv.(d-x)/|d| is affine. Use the existing
// area, centroid and central second moment for the interior integral.
fn positive_rate(f: &SharedFace3, face: &Plane, edge: [Sum; 10]) -> Result<VectorMoments<10>> {
    let d = rounded(&face.d)?;
    let v = rounded(&face.dv)?;
    let inverse = 1. / norm(d);
    let n = f.normal;
    let dn = scale(sub(v, scale(n, dot(n, v))), inverse);
    let c = f.centroid_offset;
    let motion = scale(n, dot(v, sub(d, c)) * inverse);
    let mut value = basis::<10>(c);
    let mut rate = basis_rate::<10>(c, motion);
    let cov = f.covariance()?;
    let dc = cov.map(|row| -dot(row, v) * inverse);
    for (m, (i, j)) in [(0, 0), (0, 1), (0, 2), (1, 1), (1, 2), (2, 2)]
        .into_iter()
        .enumerate()
    {
        value[m + 4] += cov[i][j];
        rate[m + 4] += dc[i] * n[j] + dc[j] * n[i];
    }
    Ok(array::from_fn(|m| {
        add(
            scale(n, edge[m].get() + f.area * rate[m]),
            scale(dn, f.area * value[m]),
        )
    }))
}

struct Assembly {
    chart: Chart,
    sign: f64,
    seen: BTreeSet<FaceKey3>,
    faces: BTreeMap<FaceKey3, OrientedFaceMomentRate3>,
}

impl Assembly {
    // At an edge containing more than three sites, each nonadjacent pair
    // can open into a face. Visit from both owners because either one
    // can be the smaller ID in the lifted face key.
    fn contacts(
        &mut self,
        left: usize,
        side: Bound,
        active: &[Bound],
        ends: &[End; 2],
    ) -> Result<()> {
        let origin = Bound {
            neighbour: left as u32,
            image: Image3::ZERO,
        };
        for owner in [origin, side] {
            let i = owner.neighbour as usize;
            let labels = active
                .iter()
                .copied()
                .chain([origin])
                .filter(|p| *p != owner)
                .map(|p| {
                    Ok(Bound {
                        neighbour: p.neighbour,
                        image: p.image.trajectory(Image3::ZERO, owner.image)?,
                    })
                })
                .collect::<Result<Vec<_>>>()?;
            for &label in &labels {
                let j = label.neighbour as usize;
                let (id, orientation) = key(self.chart.sites[i], self.chart.sites[j], label.image)?;
                if orientation < 0 || !self.seen.insert(id) {
                    continue;
                }
                let face = self.chart.plane(i, label)?;
                let others = labels
                    .iter()
                    .filter(|&&p| p != label)
                    .map(|&p| self.chart.plane(i, p))
                    .collect::<Result<Vec<_>>>()?;
                let shift = if owner == origin {
                    array::from_fn(|_| D::zero())
                } else {
                    self.chart.plane(left, side)?.d.each_ref().map(D::neg)
                };
                let xy = [ends[0].translated(&shift)?, ends[1].translated(&shift)?];
                let width = edge_rate(&face, &others.iter().collect::<Vec<_>>(), &xy, true)?;
                if width[0] == 0. {
                    continue;
                }
                let d = rounded(&face.d)?;
                let normal = scale(d, self.sign / norm(d));
                self.faces.insert(
                    id,
                    OrientedFaceMomentRate3 {
                        left: i,
                        right: j,
                        wrapped_image: label.image,
                        generator_displacement: d,
                        positive_at_epoch: false,
                        rates: width.map(|w| scale(normal, w)),
                    },
                );
            }
        }
        Ok(())
    }

    fn polygon(&mut self, f: &SharedFace3, supports: &[Vec<Bound>]) -> Result<()> {
        let left = f.left as usize;
        let side = Bound {
            neighbour: f.right.ok_or(GeometryError3::InvalidDomain)?,
            image: f.right_wrapped_image,
        };
        let mut planes = BTreeMap::new();
        for p in supports.iter().flatten().copied() {
            if let std::collections::btree_map::Entry::Vacant(slot) = planes.entry(p) {
                slot.insert(self.chart.plane(left, p)?);
            }
        }
        let face = planes
            .get(&side)
            .ok_or(GeometryError3::SingularIntersection)?;
        let vertices = supports
            .iter()
            .map(|a| vertex(&planes, a))
            .collect::<Result<Vec<_>>>()?;
        let mut edge = [Sum::default(); 10];
        for i in 0..vertices.len() {
            let j = (i + 1) % vertices.len();
            let active = supports[i]
                .iter()
                .copied()
                .filter(|p| supports[j].contains(p))
                .collect::<Vec<_>>();
            let ends = [vertices[i].clone(), vertices[j].clone()];
            let others = active
                .iter()
                .filter(|&&p| p != side)
                .map(|p| &planes[p])
                .collect::<Vec<_>>();
            for (s, m) in edge.iter_mut().zip(edge_rate(face, &others, &ends, false)?) {
                s.add(m);
            }
            if active.len() > 2 {
                self.contacts(left, side, &active, &ends)?;
            }
        }
        self.faces.insert(
            f.key,
            OrientedFaceMomentRate3 {
                left,
                right: face.peer,
                wrapped_image: face.image,
                generator_displacement: rounded(&face.d)?,
                positive_at_epoch: true,
                rates: positive_rate(f, face, edge)?.map(|x| scale(x, self.sign)),
            },
        );
        Ok(())
    }
}

impl CartesianDeparture3 {
    /// General periodic counterpart of the quadratic Cartesian construction.
    /// Use the same oriented raw moments, side convention and rate consumers.
    pub fn build_polygonal(
        s: &SupportedGeometry3,
        velocities: &BTreeMap<CellId, Vec3>,
        side: DepartureSide3,
    ) -> Result<Self> {
        let g = s.geometry();
        if g.domain().boundary != Boundary3::Periodic {
            return Err(GeometryError3::InvalidDomain);
        }
        let motion = prescribed_motion_rates3(g, velocities, [0.; 3])
            .map_err(|_| GeometryError3::InvalidTopology("polygonal departure velocities"))?;
        let sign = if side == DepartureSide3::Future {
            1.
        } else {
            -1.
        };
        let sites: Vec<_> = g.cells().iter().map(|c| c.generator).collect();
        let speeds = sites
            .iter()
            .map(|p| velocities[&p.id].map(|x| D::from_f64(sign * x)))
            .collect();
        let mut assembly = Assembly {
            chart: Chart {
                sites,
                speeds,
                widths: g.domain().width.map(D::from_f64),
            },
            sign,
            seen: g.faces().iter().map(|f| f.key).collect(),
            faces: BTreeMap::new(),
        };
        for (i, f) in g.faces().iter().enumerate() {
            assembly.polygon(f, s.vertex_supports(g.face_ref(i)?)?)?;
        }
        let faces = assembly.faces;
        let mut closure = vec![[Sum::default(); 3]; g.cells().len()];
        let mut magnitude = vec![0.; g.cells().len()];
        for f in faces.values() {
            if !f.rates.iter().flatten().all(|v| v.is_finite()) {
                return Err(GeometryError3::Unrepresentable(
                    "polygonal oriented moment rate",
                ));
            }
            for (i, sgn) in [(f.left, 1.), (f.right, -1.)] {
                for (sum, v) in closure[i].iter_mut().zip(f.rates[0]) {
                    sum.add(sgn * v);
                    magnitude[i] += v.abs();
                }
            }
        }
        if closure
            .iter()
            .zip(magnitude)
            .any(|(s, m)| !m.is_finite() || s.iter().any(|v| v.get().abs() > 1e-12 * m))
        {
            return Err(GeometryError3::InvalidTopology(
                "polygonal departure area-vector closure",
            ));
        }
        Ok(Self {
            side,
            motion,
            faces,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::three_d::{Domain3, HalfSpaceOracle3, PrescribedPolygonRates3, ValidatedGeometry3};
    use galaxy_types::EntityId;

    fn fixture() -> (Domain3, Vec<Generator3>, BTreeMap<CellId, Vec3>) {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let sites = (0..27)
            .map(|i| Generator3 {
                id: CellId::new(EntityId::new(1, ((17 * i) % 27) as u64)),
                position: [i % 3, i / 3 % 3, i / 9].map(|j| [0.125, 0.4375, 0.8125][j]),
                winding: Image3::ZERO,
            })
            .collect::<Vec<_>>();
        let mut seed = 0x5168_d812u32;
        let v = sites
            .iter()
            .map(|p| {
                (
                    p.id,
                    array::from_fn(|_| {
                        seed = seed.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
                        (f64::from(seed >> 16) - 32768.) / 524_288.
                    }),
                )
            })
            .collect();
        (domain, sites, v)
    }

    #[test]
    fn polygonal_rates_reproduce_cartesian_moments_on_both_sides() {
        let (domain, sites, v) = fixture();
        let cartesian = HalfSpaceOracle3::try_supported_product(domain, &sites)
            .unwrap()
            .unwrap();
        let explicit = HalfSpaceOracle3::build_supported_periodic(domain, &sites).unwrap();
        for side in [DepartureSide3::Future, DepartureSide3::Past] {
            let a = CartesianDeparture3::build(&cartesian, &v, side).unwrap();
            let b = CartesianDeparture3::build_polygonal(&explicit, &v, side).unwrap();
            assert!(a.faces.len() > cartesian.geometry().faces().len());
            assert!(a.faces.keys().eq(b.faces.keys()));
            for (key, f) in &a.faces {
                let other = &b.faces[key];
                assert_eq!(f.positive_at_epoch, other.positive_at_epoch);
                for (x, y) in f.rates.iter().flatten().zip(other.rates.iter().flatten()) {
                    assert!((x - y).abs() < 2e-13, "{key:?} {x} {y}");
                }
            }
        }
    }

    fn moments(g: &ValidatedGeometry3) -> BTreeMap<FaceKey3, VectorMoments<10>> {
        g.faces()
            .iter()
            .map(|f| {
                let mut m = basis::<10>(f.centroid_offset);
                for (entry, (i, j)) in
                    m[4..]
                        .iter_mut()
                        .zip([(0, 0), (0, 1), (0, 2), (1, 1), (1, 2), (2, 2)])
                {
                    *entry += f.covariance().unwrap()[i][j];
                }
                (f.key, m.map(|x| scale(f.normal, x * f.area)))
            })
            .collect()
    }

    #[test]
    fn polygonal_rates_match_one_sided_rebuilds_after_partial_deformation() {
        let (domain, mut sites, v) = fixture();
        sites[13].position[0] -= 1. / 64.;
        let s = HalfSpaceOracle3::build_supported_periodic(domain, &sites).unwrap();
        assert!(matches!(
            PrescribedPolygonRates3::build(&s, &v),
            Err(GeometryError3::InvalidTopology(
                "non-simple moving periodic vertex"
            ))
        ));
        let base = moments(s.geometry());
        let sample = |dt: f64| {
            let moved = sites
                .iter()
                .map(|p| Generator3 {
                    position: add(p.position, scale(v[&p.id], dt)),
                    ..*p
                })
                .collect::<Vec<_>>();
            moments(&HalfSpaceOracle3::build(domain, &moved).unwrap())
        };
        for (side, sign) in [(DepartureSide3::Future, 1.), (DepartureSide3::Past, -1.)] {
            let a = CartesianDeparture3::build_polygonal(&s, &v, side).unwrap();
            assert!(a.faces.len() > base.len());
            let h = sign * 2_f64.powi(-19);
            let one = sample(h);
            let two = sample(2. * h);
            let keys: BTreeSet<_> = one.keys().chain(two.keys()).chain(a.faces.keys()).collect();
            for key in keys {
                let zero = [[0.; 3]; 10];
                let analytic = a.faces.get(key).map_or(&zero, |f| &f.rates);
                let m0 = base.get(key).unwrap_or(&zero);
                let m1 = one.get(key).unwrap_or(&zero);
                let m2 = two.get(key).unwrap_or(&zero);
                for m in 0..10 {
                    for k in 0..3 {
                        let approx =
                            (4. * (m1[m][k] - m0[m][k]) - (m2[m][k] - m0[m][k])) / (2. * h);
                        assert!(
                            (approx - analytic[m][k]).abs() < 2e-8,
                            "{key:?} {m} {k} {approx} != {}",
                            analytic[m][k]
                        );
                    }
                }
            }
        }
    }
}
