use super::clip::{Plane, Polygon};
use super::exact::{D, Point, det};
use super::{GeometryError3, Tensor3, Vec3};

pub(crate) fn add(a: Vec3, b: Vec3) -> Vec3 {
    std::array::from_fn(|k| a[k] + b[k])
}
pub(crate) fn sub(a: Vec3, b: Vec3) -> Vec3 {
    std::array::from_fn(|k| a[k] - b[k])
}
pub(crate) fn scale(a: Vec3, b: f64) -> Vec3 {
    a.map(|v| v * b)
}
pub(crate) fn dot(a: Vec3, b: Vec3) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
pub(crate) fn cross(a: Vec3, b: Vec3) -> Vec3 {
    [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]
}
pub(crate) fn norm(a: Vec3) -> f64 {
    #[cfg(feature = "portable-norm")]
    let hypot = libm::hypot;
    #[cfg(not(feature = "portable-norm"))]
    let hypot = f64::hypot;
    hypot(hypot(a[0], a[1]), a[2])
}

/// Neumaier accumulation in deterministic plane/triangle/component order.
#[derive(Clone, Copy, Default)]
pub(crate) struct Sum {
    value: f64,
    correction: f64,
}
impl Sum {
    /// Preserve the live Neumaier accumulator at an ordered MPI handoff.
    pub(super) fn parts(&self) -> [f64; 2] {
        [self.value, self.correction]
    }
    pub(super) fn from_parts([value, correction]: [f64; 2]) -> Self {
        Self { value, correction }
    }
    pub fn add(&mut self, x: f64) {
        let next = self.value + x;
        self.correction += if self.value.abs() >= x.abs() {
            (self.value - next) + x
        } else {
            (x - next) + self.value
        };
        self.value = next;
    }
    pub fn get(self) -> f64 {
        self.value + self.correction
    }
}

/// The original fan in a chart anchored at its first exact vertex.
/// Offsets and positive triangle weights were rounded independently.
#[derive(Clone, Debug)]
pub(crate) struct LocalFaceFan {
    pub offsets: Box<[Vec3]>,
    pub centroid: Vec3,
    pub triangle_areas: Box<[f64]>,
}

#[derive(Clone)]
pub(crate) struct FaceIntegral {
    pub plane: usize,
    pub polygon: Vec<Vec3>,
    pub normal: Vec3,
    pub area: f64,
    pub centroid: Vec3,
    pub covariance: Tensor3,
    pub local_fan: Option<LocalFaceFan>,
    pub distance: f64,
}

pub(crate) struct Integrals {
    pub faces: Vec<FaceIntegral>,
    pub volume: f64,
    pub centroid: Vec3,
    pub moment: Tensor3,
    pub surface: f64,
    pub radius: f64,
    pub minimum_distance: f64,
    pub normal_closure: f64,
    pub affine_closure: f64,
    pub centroid_closure: f64,
}

fn reject(quantity: &'static str, residual: f64) -> GeometryError3 {
    GeometryError3::NumericalValidation { quantity, residual }
}

/// Integrate from the exact homogeneous vertices on n.x = h. The projected
/// determinant gives twice the signed triangle area along the dominant axis.
/// Multiplying it by h/n_axis gives the signed origin-tetrahedron determinant.
fn exact_weights(
    points: [&Point; 3],
    axis: usize,
    plane_normal_axis: &D,
    plane_height: &D,
    normal_axis: f64,
    length: &D,
) -> Result<(f64, f64), GeometryError3> {
    let first = (axis + 1) % 3;
    let second = (axis + 2) % 3;
    let projection = det(&points.map(|p| {
        [
            p.numerator[first].clone(),
            p.numerator[second].clone(),
            p.denominator.clone(),
        ]
    }))?;
    if plane_height.sign() <= 0
        || projection.sign() == 0
        || projection.sign() != plane_normal_axis.sign()
    {
        return Err(GeometryError3::InvalidTopology(
            "exact triangle orientation",
        ));
    }
    let mut denominator = length.mul(length)?;
    for point in points {
        denominator = denominator.mul(&point.denominator)?;
    }
    let area = projection.half().ratio(&denominator)? / normal_axis;
    let volume_denominator = denominator
        .mul(length)?
        .mul(plane_normal_axis)?
        .mul(&D::from_f64(6.0))?;
    let volume = projection.mul(plane_height)?.ratio(&volume_denominator)?;
    if !area.is_normal() || area <= 0.0 || !volume.is_normal() || volume <= 0.0 {
        return Err(GeometryError3::Unrepresentable("triangle weights"));
    }
    Ok((area, volume))
}

struct SurfaceMoments {
    centroid: Vec3,
    covariance: Tensor3,
}

/// Surface-average moments of the fan (0,k,k+1), in the supplied vertex chart.
fn surface_moments(vertices: &[Vec3], weights: &[f64], area: f64) -> SurfaceMoments {
    let mut first = [Sum::default(); 3];
    for (edge, &weight) in vertices[1..].windows(2).zip(weights) {
        let sum = add(add(vertices[0], edge[0]), edge[1]);
        for (acc, component) in first.iter_mut().zip(sum) {
            acc.add(weight * component / 3.0);
        }
    }
    let centroid = first.map(|v| v.get() / area);
    let centered: Box<[_]> = vertices.iter().map(|p| sub(*p, centroid)).collect();
    let mut second = [[Sum::default(); 3]; 3];
    for (edge, &weight) in centered[1..].windows(2).zip(weights) {
        let triangle = [centered[0], edge[0], edge[1]];
        let sum = add(add(triangle[0], triangle[1]), triangle[2]);
        for a in 0..3 {
            for b in 0..3 {
                let diagonal: f64 = triangle.iter().map(|p| p[a] * p[b]).sum();
                second[a][b].add(weight * (diagonal + sum[a] * sum[b]) / 12.0);
            }
        }
    }
    SurfaceMoments {
        centroid,
        covariance: second.map(|row| row.map(|v| v.get() / area)),
    }
}

/// Exact displacements preserve a small polygon in a large generator chart.
/// Normalize the positive weights before multiplying by a small second moment.
fn local_surface_moments<'a>(
    mut points: impl Iterator<Item = &'a Point>,
    origin: Vec3,
    length: &D,
    weights: Vec<f64>,
    area: f64,
) -> Result<(SurfaceMoments, LocalFaceFan), GeometryError3> {
    let anchor = points
        .next()
        .ok_or(GeometryError3::InvalidTopology("empty face"))?;
    let mut offsets = vec![[0.; 3]];
    for point in points {
        offsets.push(point.scaled_displacement(anchor, length)?);
    }
    if weights.is_empty() || weights.len() + 2 != offsets.len() {
        return Err(GeometryError3::InvalidTopology("face fan size"));
    }
    let fractions: Vec<_> = weights.iter().map(|w| w / area).collect();
    let mut moments = surface_moments(&offsets, &fractions, 1.0);
    let fan = LocalFaceFan {
        offsets: offsets.into_boxed_slice(),
        centroid: moments.centroid,
        triangle_areas: weights.into_boxed_slice(),
    };
    moments.centroid = add(origin, moments.centroid);
    Ok((moments, fan))
}

/// Use the same dominant component, exact ratios and final scaling in
/// the clip integrals and in the periodic face receiver.
pub(super) fn normal_and_axis(n: &[D; 3]) -> Result<(Vec3, usize), GeometryError3> {
    let mut dominant = 0;
    for a in 1..3 {
        let magnitude = |x: &D| if x.sign() < 0 { x.neg() } else { x.clone() };
        if magnitude(&n[a]).cmp(&magnitude(&n[dominant]))? == std::cmp::Ordering::Greater {
            dominant = a;
        }
    }
    let nscale = if n[dominant].sign() < 0 {
        n[dominant].neg()
    } else {
        n[dominant].clone()
    };
    let raw = [
        n[0].ratio(&nscale)?,
        n[1].ratio(&nscale)?,
        n[2].ratio(&nscale)?,
    ];
    Ok((scale(raw, 1.0 / norm(raw)), dominant))
}

pub(crate) fn integrate(
    polygons: &[Polygon],
    planes: &[Plane],
    length: f64,
) -> Result<Integrals, GeometryError3> {
    let unit = D::from_f64(length);
    let mut faces = Vec::new();
    let mut volume = Sum::default();
    let mut first = [Sum::default(); 3];
    let mut tetrahedra = Vec::new();
    let mut radius = 0.0_f64;
    for polygon in polygons {
        let plane = &planes[polygon.plane];
        let (normal, dominant) = normal_and_axis(&plane.n)?;
        let vertices = polygon
            .vertices
            .iter()
            .map(|v| v.point.scaled_f64(&unit))
            .collect::<Result<Vec<_>, _>>()?;
        let mut area = Sum::default();
        let mut weights = Vec::with_capacity(vertices.len().saturating_sub(2));
        let mut local_chart = false;
        for k in 1..vertices.len() - 1 {
            let [a, b, c] = [vertices[0], vertices[k], vertices[k + 1]];
            let weight = dot(cross(sub(b, a), sub(c, a)), normal) * 0.5;
            let v = dot(a, cross(b, c)) / 6.0;
            // Use the inexpensive estimates when their arithmetic floors are
            // below the relative precision required by reciprocal-face checks.
            // Cancellation in rounded vertices cannot certify a small triangle.
            let radius = norm(a).max(norm(b)).max(norm(c));
            let area_bound = 256.0 * f64::EPSILON * radius * radius;
            let volume_bound = 512.0 * f64::EPSILON * radius * radius * radius;
            let (weight, v) = if weight.is_finite()
                && v.is_finite()
                && weight * 1e-10 > area_bound
                && v * 1e-10 > volume_bound
            {
                (weight, v)
            } else {
                local_chart = true;
                exact_weights(
                    [0, k, k + 1].map(|i| &*polygon.vertices[i].point),
                    dominant,
                    &plane.n[dominant],
                    &plane.h,
                    normal[dominant],
                    &unit,
                )?
            };
            let sum = add(add(a, b), c);
            area.add(weight);
            volume.add(v);
            for (acc, component) in first.iter_mut().zip(sum) {
                acc.add(v * component / 4.0);
            }
            weights.push(weight);
            tetrahedra.push(([a, b, c], v));
        }
        let area = area.get();
        let (
            SurfaceMoments {
                centroid,
                covariance,
            },
            local_fan,
        ) = if local_chart {
            let (moments, fan) = local_surface_moments(
                polygon.vertices.iter().map(|v| &*v.point),
                vertices[0],
                &unit,
                weights,
                area,
            )?;
            (moments, Some(fan))
        } else {
            (surface_moments(&vertices, &weights, area), None)
        };
        let distance = dot(centroid, normal);
        if !distance.is_finite() || distance <= 0.0 {
            return Err(reject("positive face distance", distance));
        }
        for p in &vertices {
            let residual = (dot(*p, normal) - distance).abs();
            if !residual.is_finite() || residual > 1e-10 {
                return Err(reject("floating face planarity", residual));
            }
            radius = radius.max(norm(*p));
        }
        faces.push(FaceIntegral {
            plane: polygon.plane,
            polygon: vertices,
            normal,
            area,
            centroid,
            covariance,
            local_fan,
            distance,
        });
    }
    let volume = volume.get();
    if !volume.is_finite() || volume <= 0.0 {
        return Err(reject("positive volume", volume));
    }
    let centroid = first.map(|v| v.get() / volume);
    let mut moment = [[Sum::default(); 3]; 3];
    for (triangle, weight) in tetrahedra {
        let points = [
            scale(centroid, -1.0),
            sub(triangle[0], centroid),
            sub(triangle[1], centroid),
            sub(triangle[2], centroid),
        ];
        let sum = points.iter().copied().fold([0.0; 3], add);
        for a in 0..3 {
            for b in 0..3 {
                let diagonal: f64 = points.iter().map(|p| p[a] * p[b]).sum();
                moment[a][b].add(weight * (diagonal + sum[a] * sum[b]) / 20.0);
            }
        }
    }
    let moment = moment.map(|row| row.map(Sum::get));
    let diagonal_scale = (0..3).map(|a| moment[a][a]).fold(0.0_f64, f64::max);
    if !diagonal_scale.is_finite() || diagonal_scale <= 0.0 {
        return Err(reject("central moment positivity", diagonal_scale));
    }
    let j = moment.map(|row| row.map(|v| v / diagonal_scale));
    let terms = [
        j[0][0] * j[1][1] * j[2][2],
        j[0][1] * j[1][2] * j[2][0],
        j[0][2] * j[1][0] * j[2][1],
        -j[0][2] * j[1][1] * j[2][0],
        -j[0][1] * j[1][0] * j[2][2],
        -j[0][0] * j[1][2] * j[2][1],
    ];
    let determinant: f64 = terms.iter().sum();
    let roundoff_scale: f64 = terms.iter().map(|v| v.abs()).sum();
    if (0..3).any(|a| j[a][a] <= 0.0)
        || j[0][0] * j[1][1] - j[0][1] * j[1][0] <= 0.0
        || !determinant.is_finite()
        || determinant <= 64.0 * f64::EPSILON * roundoff_scale
    {
        return Err(reject("central moment conditioning", determinant));
    }
    let mut normal_sum = [Sum::default(); 3];
    let mut affine = [[Sum::default(); 3]; 3];
    let mut centred = [Sum::default(); 3];
    let mut surface = Sum::default();
    let mut divergence_volume = Sum::default();
    let mut minimum_distance = f64::INFINITY;
    for face in &faces {
        surface.add(face.area);
        minimum_distance = minimum_distance.min(face.distance);
        divergence_volume.add(face.area * face.distance / 3.0);
        let y = sub(face.centroid, centroid);
        if dot(y, face.normal) < -1e-12 {
            return Err(reject("centroid containment", dot(y, face.normal)));
        }
        for a in 0..3 {
            normal_sum[a].add(face.area * face.normal[a]);
            centred[a].add(face.area * dot(y, face.normal) * y[a]);
            for b in 0..3 {
                affine[a][b].add(face.area * y[a] * face.normal[b]);
            }
        }
    }
    let surface = surface.get();
    let normal_closure = norm(normal_sum.map(Sum::get)) / surface;
    let mut affine_closure = 0.0_f64;
    for (a, row) in affine.iter().enumerate() {
        for (b, value) in row.iter().enumerate() {
            affine_closure =
                affine_closure.max((value.get() / volume - if a == b { 1.0 } else { 0.0 }).abs());
        }
    }
    let centroid_closure = norm(centred.map(Sum::get)) / volume;
    for (quantity, residual) in [
        ("normal closure", normal_closure),
        ("affine closure", affine_closure),
        ("centroid closure", centroid_closure),
        (
            "divergence volume",
            (divergence_volume.get() / volume - 1.0).abs(),
        ),
    ] {
        if !residual.is_finite() || residual > 1e-10 {
            return Err(reject(quantity, residual));
        }
    }
    let length2 = length * length;
    let length3 = length2 * length;
    let length5 = length3 * length2;
    if ![length2, length3, length5]
        .iter()
        .all(|v| v.is_finite() && *v > 0.0)
    {
        return Err(GeometryError3::Unrepresentable("physical moment scales"));
    }
    for face in &mut faces {
        face.area *= length2;
        face.centroid = scale(face.centroid, length);
        for p in face.polygon.iter_mut().chain(
            face.local_fan
                .iter_mut()
                .flat_map(|fan| fan.offsets.iter_mut()),
        ) {
            *p = scale(*p, length);
            if !p.iter().all(|v| v.is_finite()) {
                return Err(GeometryError3::Unrepresentable("physical face vertices"));
            }
        }
        if let Some(fan) = &mut face.local_fan {
            fan.centroid = scale(fan.centroid, length);
            for area in &mut *fan.triangle_areas {
                *area *= length2;
                if !area.is_finite() || *area <= 0.0 {
                    return Err(GeometryError3::Unrepresentable("physical local fan area"));
                }
            }
        }
        face.covariance = face.covariance.map(|row| row.map(|v| v * length2));
        face.distance *= length;
        if !face.area.is_finite()
            || face.area <= 0.0
            || !face.centroid.iter().all(|v| v.is_finite())
            || !face.covariance.iter().flatten().all(|v| v.is_finite())
        {
            return Err(GeometryError3::Unrepresentable("physical face integrals"));
        }
    }
    let result = Integrals {
        faces,
        volume: volume * length3,
        centroid: scale(centroid, length),
        moment: moment.map(|row| row.map(|v| v * length5)),
        surface: surface * length2,
        radius: radius * length,
        minimum_distance: minimum_distance * length,
        normal_closure,
        affine_closure,
        centroid_closure,
    };
    if !result.volume.is_finite()
        || result.volume <= 0.0
        || !result.surface.is_finite()
        || result.surface <= 0.0
        || !result.moment.iter().flatten().all(|v| v.is_finite())
        || (0..3).any(|a| result.moment[a][a] <= 0.0)
        || !result.centroid.iter().all(|v| v.is_finite())
        || !result.radius.is_finite()
        || result.radius <= 0.0
        || !result.minimum_distance.is_finite()
        || result.minimum_distance <= 0.0
    {
        return Err(GeometryError3::Unrepresentable("physical cell integrals"));
    }
    Ok(result)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn translated_polygon(offsets: &[Vec3], side: f64) -> Vec<Point> {
        let base = [0.5, 0.25, 0.75];
        offsets
            .iter()
            .enumerate()
            .map(|(i, offset)| {
                let denominator = D::from_f64((2 * i + 3) as f64);
                let numerator = std::array::from_fn(|k| {
                    D::from_f64(base[k])
                        .add(&D::from_f64(side * offset[k]))
                        .unwrap()
                        .mul(&denominator)
                        .unwrap()
                });
                Point {
                    numerator,
                    denominator,
                }
            })
            .collect()
    }

    #[test]
    fn scaled_norm_avoids_square_overflow_and_underflow() {
        for scale in [2_f64.powi(-900), 1., 2_f64.powi(900)] {
            let vector = [3., -4., 12.].map(|x| x * scale);
            assert_eq!(norm(vector), 13. * scale);
        }
        assert_eq!(norm([-0., 0., -0.]).to_bits(), 0);
        let tiny = f64::from_bits(1);
        assert_eq!(norm([0., -tiny, 0.]), tiny);
        assert_eq!(norm([f64::MAX, tiny, 0.]), f64::MAX);
    }

    fn near(actual: f64, expected: f64, scale: f64) {
        assert!(
            (actual - expected).abs() <= 48.0 * f64::EPSILON * scale,
            "measured {actual:e}, expected {expected:e}, scale {scale:e}"
        );
    }

    #[test]
    fn homogeneous_displacements_keep_different_denominators_and_chart_scale() {
        let side = 2.0_f64.powi(-74);
        let p = translated_polygon(&[[3., 0., 1.], [0., 3., 1.]], side);
        let length = D::from_f64(8.);
        assert_eq!(
            p[0].scaled_f64(&length).unwrap(),
            p[1].scaled_f64(&length).unwrap()
        );
        assert_eq!(
            p[1].scaled_displacement(&p[0], &length).unwrap(),
            [-3. * side / 8., 3. * side / 8., 0.]
        );
        assert_eq!(
            p[0].scaled_displacement(&p[1], &length).unwrap(),
            [3. * side / 8., -3. * side / 8., 0.]
        );
    }

    #[test]
    fn tiny_tilted_triangle_has_the_exact_tangent_covariance() {
        let side = 2.0_f64.powi(-74);
        let p = translated_polygon(&[[0.; 3], [1., 0., 1.], [0., 1., 0.]], side);
        let length = D::one();
        let origin = p[0].scaled_f64(&length).unwrap();
        assert!(
            p.iter()
                .all(|point| point.scaled_f64(&length).unwrap() == origin)
        );
        let area = 2.0_f64.sqrt() * side * side / 2.;
        let (m, fan) = local_surface_moments(p.iter(), origin, &length, vec![area], area).unwrap();
        let expected = [[2., -1., 2.], [-1., 2., -1.], [2., -1., 2.]];
        for (row, target) in m.covariance.iter().zip(expected) {
            for (&value, wanted) in row.iter().zip(target) {
                near(value, wanted * side * side / 36., side * side);
            }
            near(row[0] - row[2], 0., side * side);
        }
        near(norm(fan.offsets[1]), 2.0_f64.sqrt() * side, side);
        assert_eq!(m.centroid, origin);
    }

    #[test]
    fn unequal_fan_weights_preserve_small_trapezoid_moments() {
        let side = 2.0_f64.powi(-68);
        let p = translated_polygon(&[[0.; 3], [3., 0., 0.], [2., 1., 0.], [0., 1., 0.]], side);
        let length = D::one();
        let a = 0.5 * side * side;
        let (m, fan) = local_surface_moments(
            p.iter(),
            p[0].scaled_f64(&length).unwrap(),
            &length,
            vec![3. * a, 2. * a],
            5. * a,
        )
        .unwrap();
        near(fan.centroid[0], 19. * side / 15., side);
        near(fan.centroid[1], 7. * side / 15., side);
        let expected = [[506., -37., 0.], [-37., 74., 0.], [0.; 3]];
        for (row, target) in m.covariance.iter().zip(expected) {
            for (&value, wanted) in row.iter().zip(target) {
                near(value, wanted * side * side / 900., side * side);
            }
        }
    }

    #[test]
    fn surface_average_remains_representable_when_area_times_variance_underflows() {
        let side = 2.0_f64.powi(-300);
        let p = translated_polygon(&[[0.; 3], [1., 0., 0.], [0., 1., 0.]], side);
        let length = D::one();
        let area = side * side / 2.;
        assert_eq!(area * side * side, 0.);
        let (m, _) = local_surface_moments(
            p.iter(),
            p[0].scaled_f64(&length).unwrap(),
            &length,
            vec![area],
            area,
        )
        .unwrap();
        near(m.covariance[0][0], side * side / 18., side * side);
        near(m.covariance[0][1], -side * side / 36., side * side);
    }

    #[test]
    fn thin_triangle_uses_homogeneous_vertices_before_rounding() {
        // In z=1 these points enclose area 2^-61. The first two become
        // indistinguishable if their x coordinates are rounded first.
        let denominator = D::from_f64(2.0_f64.powi(60));
        let a = Point {
            numerator: [D::one(), D::zero(), D::one()],
            denominator: D::one(),
        };
        let b = Point {
            numerator: [
                denominator.add(&D::one()).unwrap(),
                D::zero(),
                denominator.clone(),
            ],
            denominator,
        };
        let c = Point {
            numerator: [D::one(), D::one(), D::one()],
            denominator: D::one(),
        };
        let length = D::from_f64(2.0);
        assert_eq!(
            a.scaled_f64(&length).unwrap(),
            b.scaled_f64(&length).unwrap()
        );
        let weights = exact_weights([&a, &b, &c], 2, &D::one(), &D::one(), 1.0, &length);
        let expected_area = 2.0_f64.powi(-63);
        assert_eq!(weights.unwrap(), (expected_area, expected_area / 6.0));
        assert_eq!(
            exact_weights([&a, &c, &b], 2, &D::one(), &D::one(), 1.0, &length),
            Err(GeometryError3::InvalidTopology(
                "exact triangle orientation"
            ))
        );
    }
}
