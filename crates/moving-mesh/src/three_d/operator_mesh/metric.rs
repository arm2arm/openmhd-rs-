//! Periodic centroid support with a zero-extended metric objective weight.
use super::{BTreeMap, Boundary3, FitError3, Image3, MeshFit3, OperatorMesh3};
use crate::three_d::{
    GeometryError3,
    exact::{self, D},
    fit::{FitOrder3, PointFit3, SampleKey3, StencilSample3},
    kinetic::inventory::image_bound,
};
use std::cmp::Ordering;

const ROW_LIMIT: usize = 4096;
type Result<T> = std::result::Result<T, FitError3>;

/// Radius of a compact metric stencil in units of the owner's cube-root volume.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum MetricRadius3 {
    FourWidths,
    TwoAndAHalfWidths,
    TwoAndAQuarterWidths,
}

impl MetricRadius3 {
    fn factor(self) -> f64 {
        match self {
            Self::FourWidths => 4.,
            Self::TwoAndAHalfWidths => 2.5,
            Self::TwoAndAQuarterWidths => 2.25,
        }
    }

    fn exact_cubed_factor(self) -> D {
        match self {
            Self::FourWidths => D::dyadic(64, 0),
            Self::TwoAndAHalfWidths => D::dyadic(125, 3),
            Self::TwoAndAQuarterWidths => D::dyadic(729, 6),
        }
    }
}

/// Index the represented centroid words. Its support depends only on
/// periodic displacement and the owner volume, independently of face links.
pub struct MetricSupport3<'a> {
    mesh: &'a OperatorMesh3,
    index: MetricIndex3,
}

/// The support without its mesh, for an owner of both.
pub struct MetricIndex3 {
    radius: MetricRadius3,
    points: Vec<[D; 3]>,
    addresses: Vec<[i64; 3]>,
    bins: BTreeMap<[i64; 3], Vec<usize>>,
    size: i64,
    widths: [D; 3],
    steps: [D; 3],
}

fn fit_error(error: GeometryError3) -> FitError3 {
    match error {
        GeometryError3::ImageOverflow => FitError3::ImageOverflow,
        GeometryError3::ResourceLimit(_) => FitError3::SampleLimit,
        _ => FitError3::NonFinite,
    }
}

fn multiple(length: &D, index: i64) -> Result<D> {
    let m = D::dyadic(index.unsigned_abs(), 0);
    length
        .mul(&if index < 0 { m.neg() } else { m })
        .map_err(fit_error)
}

fn floor_ratio(value: &D, step: &D) -> Result<i64> {
    if let Ok(approx) = value.ratio(step) {
        let candidate = approx.floor() as i64;
        if candidate != i64::MAX
            && value.cmp(&multiple(step, candidate)?).map_err(fit_error)? != Ordering::Less
            && value
                .cmp(&multiple(step, candidate + 1)?)
                .map_err(fit_error)?
                == Ordering::Less
        {
            return Ok(candidate);
        }
    }
    image_bound(value, step, false).map_err(fit_error)
}

/// Whether a point is certainly outside a radius of at most `upper`, by an
/// error bound on the rounded displacement. `false` decides nothing.
fn surely_outside(from: [f64; 3], to: [f64; 3], shift: [f64; 3], upper: f64) -> bool {
    // Three roundings give |d - found| <= 3u (|to - from| + |shift|) to first
    // order. Twice that bound also covers the rounding of the bound itself.
    let square: f64 = (0..3)
        .map(|k| {
            let apart = to[k] - from[k];
            let slack = 3. * f64::EPSILON * (apart.abs() + shift[k].abs());
            ((apart + shift[k]).abs() - slack).max(0.).powi(2)
        })
        .sum();
    let limit = upper * upper;
    limit > 1e-290 && square > limit * (1. + 16. * f64::EPSILON)
}

fn cube(v: &D) -> Result<D> {
    v.mul(v).and_then(|sq| sq.mul(v)).map_err(fit_error)
}

impl<'a> MetricSupport3<'a> {
    pub const POLICY: &'static str = "periodic-metric-quadratic-support-v1";

    pub fn new(mesh: &'a OperatorMesh3) -> Result<Self> {
        Self::with_radius(mesh, MetricRadius3::FourWidths)
    }

    pub fn with_radius(mesh: &'a OperatorMesh3, radius: MetricRadius3) -> Result<Self> {
        let index = MetricIndex3::new(mesh, radius)?;
        Ok(Self { mesh, index })
    }

    pub fn fit(&self, owner: usize) -> Result<MeshFit3> {
        self.index.fit(self.mesh, owner)
    }

    /// Same exact periodic image support with all degree-three fit terms.
    pub fn fit_cubic(&self, owner: usize) -> Result<MeshFit3> {
        self.index.fit_order(self.mesh, owner, FitOrder3::Cubic)
    }
}

impl MetricIndex3 {
    pub fn new(mesh: &OperatorMesh3, radius: MetricRadius3) -> Result<Self> {
        if mesh.domain.boundary != Boundary3::Periodic {
            return Err(FitError3::UnsupportedBoundary);
        }
        let mut size = 1_i64;
        while (2 * size).pow(3) as usize <= mesh.cells.len() {
            size *= 2;
        }
        let widths = mesh.domain.width.map(D::from_f64);
        let fraction = D::dyadic(1, size.trailing_zeros() as u8);
        let steps = [
            widths[0].mul(&fraction).map_err(fit_error)?,
            widths[1].mul(&fraction).map_err(fit_error)?,
            widths[2].mul(&fraction).map_err(fit_error)?,
        ];
        let anchor = mesh.domain.anchor.map(D::from_f64);
        let mut points = Vec::with_capacity(mesh.cells.len());
        let mut addresses = Vec::with_capacity(mesh.cells.len());
        let mut bins = BTreeMap::<_, Vec<_>>::new();
        for (i, cell) in mesh.cells.iter().enumerate() {
            let point = cell.centroid.map(D::from_f64);
            let local = |k: usize| point[k].sub(&anchor[k]).map_err(fit_error);
            let point = [local(0)?, local(1)?, local(2)?];
            let address = [
                floor_ratio(&point[0], &steps[0])?,
                floor_ratio(&point[1], &steps[1])?,
                floor_ratio(&point[2], &steps[2])?,
            ];
            bins.entry(address.map(|a| a.rem_euclid(size)))
                .or_default()
                .push(i);
            points.push(point);
            addresses.push(address);
        }
        Ok(Self {
            radius,
            points,
            addresses,
            bins,
            size,
            widths,
            steps,
        })
    }

    /// The quadratic fit of a cell of the mesh this index was made from.
    pub fn fit(&self, mesh: &OperatorMesh3, owner: usize) -> Result<MeshFit3> {
        self.fit_order(mesh, owner, FitOrder3::Quadratic)
    }

    fn fit_order(&self, mesh: &OperatorMesh3, owner: usize, order: FitOrder3) -> Result<MeshFit3> {
        let center = mesh.cells.get(owner).ok_or(FitError3::MissingNeighbour)?;
        let volume = center.volume;
        if !volume.is_normal() || volume < 0. {
            return Err(FitError3::InvalidVolume);
        }
        let exact_volume = D::from_f64(volume);
        let radius_cubed = exact_volume
            .mul(&self.radius.exact_cubed_factor())
            .map_err(fit_error)?;
        let radius_sixth = radius_cubed.mul(&radius_cubed).map_err(fit_error)?;
        let radius_factor = self.radius.factor();
        let radius = radius_factor * volume.cbrt();
        let mut upper = radius;
        while cube(&D::from_f64(upper))?
            .cmp(&radius_cubed)
            .map_err(fit_error)?
            == Ordering::Less
        {
            upper = f64::from_bits(upper.to_bits() + 1);
        }
        let reach = upper;
        let upper = D::from_f64(upper);
        let mut ranges = [0..=0, 0..=0, 0..=0];
        for (k, range) in ranges.iter_mut().enumerate() {
            // This many axial self images would already exceed the row cap.
            let axis = multiple(&self.widths[k], (ROW_LIMIT / 2 + 1) as i64)?;
            if cube(&axis)?.cmp(&radius_cubed).map_err(fit_error)? != Ordering::Greater {
                return Err(FitError3::SampleLimit);
            }
            let low = self.points[owner][k].sub(&upper).map_err(fit_error)?;
            let high = self.points[owner][k].add(&upper).map_err(fit_error)?;
            *range = floor_ratio(&low, &self.steps[k])?..=floor_ratio(&high, &self.steps[k])?;
        }

        let mut rows = BTreeMap::new();
        let mut gaps = BTreeMap::new();
        for x in ranges[0].clone() {
            for y in ranges[1].clone() {
                for z in ranges[2].clone() {
                    let position = [x, y, z];
                    let Some(bucket) = self.bins.get(&position.map(|a| a.rem_euclid(self.size)))
                    else {
                        continue;
                    };
                    for &peer in bucket {
                        let c = mesh.cell_at(peer);
                        let image_axis = |k: usize| {
                            position[k]
                                .div_euclid(self.size)
                                .checked_sub(self.addresses[peer][k].div_euclid(self.size))
                                .ok_or(FitError3::ImageOverflow)
                        };
                        let wrapped = Image3([image_axis(0)?, image_axis(1)?, image_axis(2)?]);
                        let shift = |k: usize| wrapped.0[k] as f64 * mesh.domain.width[k];
                        let shift = [shift(0), shift(1), shift(2)];
                        if surely_outside(center.centroid, c.centroid, shift, reach) {
                            continue;
                        }
                        let component = |k: usize| {
                            let d = self.points[peer][k]
                                .sub(&self.points[owner][k])
                                .map_err(fit_error)?;
                            d.add(&multiple(&self.widths[k], wrapped.0[k])?)
                                .map_err(fit_error)
                        };
                        let exact = [component(0)?, component(1)?, component(2)?];
                        let distance_squared = exact::dot(&exact, &exact).map_err(fit_error)?;
                        let remaining = radius_sixth
                            .sub(&cube(&distance_squared)?)
                            .map_err(fit_error)?;
                        if remaining.sign() <= 0 {
                            continue;
                        }
                        if rows.len() == ROW_LIMIT {
                            return Err(FitError3::SampleLimit);
                        }
                        let image = wrapped
                            .trajectory(center.winding, c.winding)
                            .map_err(fit_error)?;
                        let key = SampleKey3 { owner: c.id, image };
                        let displacement = [
                            exact[0].rounded_binary64().map_err(fit_error)?,
                            exact[1].rounded_binary64().map_err(fit_error)?,
                            exact[2].rounded_binary64().map_err(fit_error)?,
                        ];
                        // 1-q = (1-q³)/(1+q+q²), with the small numerator
                        // formed exactly even at the last interior word.
                        let q: f64 = displacement.iter().map(|d| (d / radius).powi(2)).sum();
                        let gap =
                            remaining.ratio(&radius_sixth).map_err(fit_error)? / (1. + q + q * q);
                        let sample = StencilSample3 {
                            key,
                            displacement,
                            face_area: None,
                        };
                        if rows.insert(key, (peer, sample)).is_some() {
                            return Err(FitError3::DuplicateSample);
                        }
                        gaps.insert(key, gap);
                    }
                }
            }
        }
        let samples = rows.values().map(|(_, sample)| *sample).collect();
        let fit = PointFit3::metric_polynomial(order, volume, samples, &gaps, radius_factor)?;
        Ok(MeshFit3 {
            fit,
            owners: rows.values().map(|(i, _)| *i).collect(),
            rings: 0,
            rejected_supports: Vec::new(),
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::three_d::{Domain3, Generator3, HalfSpaceOracle3};
    use std::collections::BTreeSet;

    fn single_owner_box() -> OperatorMesh3 {
        let owner = SampleKey3::from_words(19, 1, Image3::ZERO).owner;
        let g = HalfSpaceOracle3::build(
            Domain3 {
                anchor: [0.; 3],
                width: [0.5, 1., 2.],
                boundary: Boundary3::Periodic,
            },
            &[Generator3 {
                id: owner,
                position: [0.375, 0.875, 1.75],
                winding: Image3::ZERO,
            }],
        )
        .unwrap();
        OperatorMesh3::from_validated(&g).unwrap()
    }

    fn check_cubic_fit_on_periodic_cube(radius: MetricRadius3) -> MeshFit3 {
        let g = HalfSpaceOracle3::build(
            Domain3 {
                anchor: [0.; 3],
                width: [1.; 3],
                boundary: Boundary3::Periodic,
            },
            &[Generator3 {
                id: SampleKey3::from_words(19, 1, Image3::ZERO).owner,
                position: [0.5; 3],
                winding: Image3::ZERO,
            }],
        )
        .unwrap();
        let mesh = OperatorMesh3::from_validated(&g).unwrap();
        let f = MetricSupport3::with_radius(&mesh, radius)
            .unwrap()
            .fit_cubic(0)
            .unwrap();
        let data: Vec<_> = f
            .fit
            .samples()
            .iter()
            .map(|&s| {
                let [x, y, z] = s.displacement;
                1. + 2. * x
                    + 3. * y
                    + 4. * z
                    + 2.5 * x * x
                    + 3. * y * y
                    + 3.5 * z * z
                    + 8. * x * y
                    + 9. * x * z
                    + 10. * y * z
                    + 11. * x.powi(3)
                    + 12. * x * x * y
                    + 13. * x * x * z
                    + 14. * x * y * y
                    + 15. * x * y * z
                    + 16. * x * z * z
                    + 17. * y.powi(3)
                    + 18. * y * y * z
                    + 19. * y * z * z
                    + 20. * z.powi(3)
            })
            .collect();
        assert_eq!(f.fit.quality.rank, 20);
        for (i, c) in f.fit.apply_cubic(&data).unwrap().into_iter().enumerate() {
            assert!((c - (i + 1) as f64).abs() < 2e-12, "term {i}");
        }
        let jet = f.fit.apply(&data).unwrap();
        assert!(jet.weighted_rms_residual < 2e-12);
        assert!((jet.gradient[0] - 2.).abs() < 2e-12);
        assert!(
            f.fit
                .quadratic_gradient_rate(&vec![[0.; 3]; data.len()], 0.)
                .is_err()
        );
        f
    }

    #[test]
    fn compact_periodic_cubic_fit_reproduces_twenty_lifted_coefficients() {
        check_cubic_fit_on_periodic_cube(MetricRadius3::TwoAndAHalfWidths);
    }

    #[test]
    fn two_and_a_quarter_widths_preserve_cubic_reproduction_and_image_order() {
        let f = check_cubic_fit_on_periodic_cube(MetricRadius3::TwoAndAQuarterWidths);
        let expected = (-2i64..=2).flat_map(|x| {
            (-2i64..=2).flat_map(move |y| {
                (-2i64..=2).filter_map(move |z| {
                    (16 * (x * x + y * y + z * z) < 81).then_some(Image3([x, y, z]))
                })
            })
        });
        assert!(f.fit.samples().iter().map(|s| s.key.image).eq(expected));
    }

    #[test]
    fn rounded_distances_reject_only_points_outside() {
        let origin = [0.1, 0.7, 0.3];
        let mut rejected = [0; 2];
        for i in 0..4000_u32 {
            let angle = f64::from(i);
            let direction = [angle.sin(), angle.cos(), (0.7 * angle).sin()];
            let length = direction.iter().map(|x| x * x).sum::<f64>().sqrt();
            // Distances within a few units in the last place of the radius.
            let radius = 0.05 * (1. + f64::from(i % 41) * 1e-17 * 20. - 4e-15);
            let shift = [f64::from(i % 3) - 1., 0., 1.];
            let to = std::array::from_fn(|k| origin[k] - shift[k] + radius * direction[k] / length);
            let exact: Vec<_> = (0..3)
                .map(|k| {
                    let d = D::from_f64(to[k]).sub(&D::from_f64(origin[k])).unwrap();
                    d.add(&D::from_f64(shift[k])).unwrap()
                })
                .collect();
            let exact: [D; 3] = exact.try_into().unwrap();
            let square = exact::dot(&exact, &exact).unwrap();
            let limit = D::from_f64(0.05).mul(&D::from_f64(0.05)).unwrap();
            let outside = square.cmp(&limit).unwrap() != Ordering::Less;
            let found = surely_outside(origin, to, shift, 0.05);
            assert!(outside || !found, "{i}");
            rejected[usize::from(outside)] += usize::from(found);
            let far = to.map(|x| x + 0.2);
            assert!(surely_outside(origin, far, shift, 0.05));
        }
        assert_eq!(rejected[0], 0);
        assert!(!surely_outside([0.; 3], [1e-200; 3], [0.; 3], 1e-201));
        assert!(!surely_outside([0.; 3], [f64::NAN; 3], [0.; 3], 0.1));
    }

    #[test]
    fn metric_support_matches_literal_periodic_images_including_exact_cutoff() {
        // V=1 exactly, R=4, and more than one period fits inside R
        // on all three axes. The geometry is a single physical cell.
        let m = single_owner_box();
        assert_eq!(m.cells()[0].volume, 1.);
        let support = MetricSupport3::new(&m).unwrap();
        let fit = support.fit(0).unwrap();
        let mut expected = BTreeSet::new();
        for i in -8..=8 {
            for j in -4..=4 {
                for k in -2..=2 {
                    if i * i + 4 * j * j + 16 * k * k < 64 {
                        expected.insert(Image3([i, j, k]));
                    }
                }
            }
        }
        assert!(expected.contains(&Image3([7, 0, 0])));
        assert!(!expected.contains(&Image3([8, 0, 0])));
        let observed: BTreeSet<_> = fit.fit.samples().iter().map(|s| s.key.image).collect();
        assert_eq!(observed, expected);
        assert_eq!(observed.len(), fit.fit.samples().len());
        assert!(fit.owners.iter().all(|&i| i == 0));
        let field = fit.fit.apply(&vec![2.5; observed.len()]).unwrap();
        assert_eq!(field.value, 2.5);
        assert_eq!(field.gradient, [0.; 3]);
        println!("METRIC_ROWS {}", observed.len());
    }

    #[test]
    fn compact_metric_support_matches_literal_periodic_images_at_exact_cutoff() {
        let m = single_owner_box();
        assert_eq!(m.cells()[0].volume, 1.);
        let support = MetricSupport3::with_radius(&m, MetricRadius3::TwoAndAHalfWidths).unwrap();
        let fit = support.fit(0).unwrap();
        let mut expected = BTreeSet::new();
        for i in -5..=5 {
            for j in -2..=2 {
                for k in -1..=1 {
                    if i * i + 4 * j * j + 16 * k * k < 25 {
                        expected.insert(Image3([i, j, k]));
                    }
                }
            }
        }
        assert!(expected.contains(&Image3([2, 1, 1])));
        assert!(!expected.contains(&Image3([3, 0, 1])));
        assert!(!expected.contains(&Image3([5, 0, 0])));
        let observed: BTreeSet<_> = fit.fit.samples().iter().map(|s| s.key.image).collect();
        assert_eq!(observed, expected);
        assert_eq!(observed.len(), fit.fit.samples().len());
        assert!(fit.owners.iter().all(|&owner| owner == 0));
        let field = fit.fit.apply(&vec![2.5; observed.len()]).unwrap();
        assert_eq!(field.value, 2.5);
        assert_eq!(field.gradient, [0.; 3]);
    }

    #[test]
    fn metric_weight_tangent_matches_an_independent_rebuild_at_a_row_cutoff() {
        check_metric_weight_tangent(4., 0.);
    }

    #[test]
    fn compact_metric_weight_tangent_matches_rebuild_with_changing_volume() {
        check_metric_weight_tangent(2.5, 0.125);
    }

    fn check_metric_weight_tangent(radius_factor: f64, dilation_rate: f64) {
        let build = |t: f64| {
            let width = 1. + dilation_rate * t;
            let mut rows = Vec::new();
            let mut gaps = BTreeMap::new();
            let mut values = Vec::new();
            let mut rates = Vec::new();
            for index in 0..28 {
                let key = SampleKey3::from_words(7, index, Image3::ZERO);
                let base = [index % 3, (index / 3) % 3, (index / 9) % 3].map(|i| i as f64 - 1.);
                let speed = if index == 27 {
                    1.
                } else if index == 0 {
                    0.25
                } else {
                    0.
                };
                let displacement = if index == 27 {
                    [radius_factor + t, 0., 0.]
                } else {
                    [base[0] + speed * t, base[1], base[2]]
                };
                let q = displacement.iter().map(|x| x * x).sum::<f64>()
                    / (radius_factor * width).powi(2);
                if q < 1. {
                    gaps.insert(key, 1. - q);
                    rows.push(StencilSample3 {
                        key,
                        displacement,
                        face_area: None,
                    });
                    rates.push([speed, 0., 0.]);
                    values.push(((index * index + 5 * index) % 19) as f64 - 9.);
                }
            }
            (
                PointFit3::metric_polynomial(
                    FitOrder3::Quadratic,
                    width.powi(3),
                    rows,
                    &gaps,
                    radius_factor,
                )
                .unwrap(),
                values,
                rates,
            )
        };
        let (base, values, speeds) = build(0.);
        let weights = base
            .quadratic_gradient_rate(&speeds, 3. * dilation_rate)
            .unwrap();
        let tangent: [f64; 3] = std::array::from_fn(|k| {
            weights
                .iter()
                .zip(&values)
                .map(|(w, y)| w[k] * (y - values[0]))
                .sum()
        });
        assert!(tangent.iter().any(|x| x.abs() > 1e-3));
        let errors = [1. / 256., 1. / 512., 1. / 1024.].map(|h| {
            let (left, yl, _) = build(-h);
            let (right, yr, _) = build(h);
            assert_eq!(left.samples().len(), 28);
            assert_eq!(base.samples().len(), 27);
            assert_eq!(right.samples().len(), 27);
            let left = left.apply(&yl).unwrap().gradient;
            let right = right.apply(&yr).unwrap().gradient;
            let error = (0..3)
                .map(|k| ((right[k] - left[k]) / (2. * h) - tangent[k]).abs())
                .fold(0., f64::max);
            println!("METRIC_WEIGHT_RATE {h:.17e} {error:.17e}");
            error
        });
        assert!(errors.windows(2).all(|p| p[0] > 3. * p[1]), "{errors:?}");
        assert!(errors[2] <= 1e-7, "{errors:?}");
    }
}
