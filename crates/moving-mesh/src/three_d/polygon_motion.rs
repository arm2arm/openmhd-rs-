//! Smooth periodic polygon derivatives with exact Voronoi vertex identities.
use super::cubic_moments::{FanMotion, third_moments, triangle_edges_and_area};
use super::moments::{Sum, add, cross, dot, norm, scale, sub};
use super::{
    CartesianDeparture3, CubicCartesianDeparture3, DepartureSide3, FaceRef3, GeometryEpoch3,
    GeometryError3, MotionRates3, SharedFace3, SupportedGeometry3, Tensor3, Vec3, VertexPlane3,
    fit::CUBIC_TERMS3, prescribed_motion_rates3,
};
use galaxy_types::CellId;
use std::collections::BTreeMap;

#[derive(Clone, Copy, Debug, Default)]
pub struct PolygonMotion3 {
    pub area_vector_rate: Vec3,
    pub centroid_velocity: Vec3,
    pub covariance_rate: Tensor3,
    /// Smallest determinant from the rounded normalized rows.
    pub minimum_normalized_vertex_determinant: Option<f64>,
    /// Count of rounded bases solved through exact bisector differentiation.
    pub exact_vertex_velocity_count: usize,
}
pub struct PrescribedPolygonRates3 {
    rates: MotionRates3,
    faces: Vec<PolygonMotion3>,
    ordinals: Option<std::sync::Arc<[usize]>>,
    departure_side: Option<DepartureSide3>,
}
impl PrescribedPolygonRates3 {
    pub fn cells_and_faces(&self) -> &MotionRates3 {
        &self.rates
    }
    pub fn epoch(&self) -> GeometryEpoch3 {
        self.rates.epoch()
    }
    pub fn departure_side(&self) -> Option<DepartureSide3> {
        self.departure_side
    }
    pub fn face(&self, handle: FaceRef3) -> Result<&PolygonMotion3, GeometryError3> {
        self.rates.face(handle)?;
        let j = handle.index() as usize;
        let slot = match &self.ordinals {
            Some(indices) => indices
                .binary_search(&j)
                .map_err(|_| GeometryError3::InvalidLocalIndex)?,
            None => j,
        };
        Ok(&self.faces[slot])
    }

    /// Number of polygons whose shape derivatives were evaluated here.
    pub fn stored_polygon_rates(&self) -> usize {
        self.faces.len()
    }
    pub fn build(
        s: &SupportedGeometry3,
        w: &BTreeMap<CellId, Vec3>,
    ) -> Result<Self, GeometryError3> {
        if s.support_ordinals().is_some() {
            return Err(GeometryError3::InvalidLocalIndex);
        }
        // Peers that divided the polygons differentiate their own ones.
        Self::build_stored(s, w, s.own_faces.clone())
    }

    /// Differentiate the exact polygon moments only on the owned cells'
    /// incident faces. Cell centroid rates and scalar normal velocities
    /// are still required by nonlocal stencil samples.
    pub fn build_incident(
        s: &SupportedGeometry3,
        w: &BTreeMap<CellId, Vec3>,
    ) -> Result<Self, GeometryError3> {
        if s.support_ordinals().is_none() {
            return Err(GeometryError3::InvalidLocalIndex);
        }
        Self::build_stored(s, w, s.support_ordinals.clone())
    }

    /// Mixed-tick motion on an incident geometry. Retain normal speeds
    /// on locally produced flux faces too, even if both endpoints are remote.
    /// Call exchange_cells on the communicator thread before using the curl.
    pub fn build_owned(
        s: &SupportedGeometry3,
        w: &BTreeMap<CellId, Vec3>,
        cells: &[usize],
        producers: &[usize],
    ) -> Result<Self, GeometryError3> {
        let rates = MotionRates3::for_owned(s, w, cells, producers)?;
        let ordinals = s.support_ordinals.clone();
        let (rates, faces) =
            Self::smooth_face_rates(s, w, ordinals.as_deref(), Some(rates), |_, face, _| {
                Ok(face)
            })?;
        Ok(Self {
            rates,
            faces,
            ordinals,
            departure_side: None,
        })
    }

    /// Import the subscribed cell derivatives once. Counts exclude self copies.
    pub fn exchange_cells(
        &mut self,
        plan: mhd_parallel::halo::PeerPlan<'_>,
        layout: &impl mhd_parallel::layout::Layout,
    ) -> Result<[usize; 2], String> {
        self.rates.exchange_cells(plan, layout)
    }

    /// On a complete parent, differentiate only the polygons incident to
    /// the specified cells. The strictly increasing cell indices belong to
    /// this geometry. An idle rank still gets the scalar motion catalogue.
    pub fn build_for_cells(
        s: &SupportedGeometry3,
        w: &BTreeMap<CellId, Vec3>,
        cells: &[usize],
    ) -> Result<Self, GeometryError3> {
        let geometry = s.geometry();
        if s.support_ordinals().is_some()
            || cells.windows(2).any(|p| p[0] >= p[1])
            || cells.last().is_some_and(|&i| i >= geometry.cells().len())
        {
            return Err(GeometryError3::InvalidLocalIndex);
        }
        let mut faces: Vec<_> = cells
            .iter()
            .flat_map(|&i| &geometry.cells()[i].incidences)
            .map(|link| link.face as usize)
            .collect();
        // Both ends can be owned, including a periodic self-image.
        faces.sort_unstable();
        faces.dedup();
        Self::build_stored(s, w, Some(faces.into()))
    }

    fn build_stored(
        s: &SupportedGeometry3,
        w: &BTreeMap<CellId, Vec3>,
        ordinals: Option<std::sync::Arc<[usize]>>,
    ) -> Result<Self, GeometryError3> {
        let (rates, faces) =
            Self::smooth_face_rates(s, w, ordinals.as_deref(), None, |_, face, _| Ok(face))?;
        Ok(Self {
            rates,
            faces,
            ordinals,
            departure_side: None,
        })
    }

    /// Add a common translation after computing the shape and covariance
    /// derivatives from the original deformation velocities. The motion
    /// receipt binds both parts without rounding their sum at each owner.
    pub fn with_periodic_translation(
        mut self,
        support: &SupportedGeometry3,
        translation: Vec3,
    ) -> Result<Self, GeometryError3> {
        self.rates = self
            .rates
            .with_periodic_translation(support.geometry(), translation)?;
        if translation != [0.; 3] {
            for face in &mut self.faces {
                face.centroid_velocity = add(face.centroid_velocity, translation);
                if !face.centroid_velocity.into_iter().all(f64::is_finite) {
                    return Err(GeometryError3::Unrepresentable(
                        "translated face centroid velocity",
                    ));
                }
            }
        }
        Ok(self)
    }

    /// Compute each face's smooth vertex motion once. The extension adds
    /// moments only for callers that require them.
    fn smooth_face_rates<T: Send>(
        s: &SupportedGeometry3,
        w: &BTreeMap<CellId, Vec3>,
        ordinals: Option<&[usize]>,
        owned: Option<MotionRates3>,
        extend: impl Fn(
            &SharedFace3,
            PolygonMotion3,
            Option<FanMotion<'_>>,
        ) -> Result<T, GeometryError3>
        + Sync,
    ) -> Result<(MotionRates3, Vec<T>), GeometryError3> {
        let g = s.geometry();
        let rates = match owned {
            Some(rates) => rates,
            None => prescribed_motion_rates3(g, w, [0.; 3])
                .map_err(|_| GeometryError3::InvalidTopology("prescribed polygon velocities"))?,
        };
        let velocity: Vec<_> = g.cells().iter().map(|c| w[&c.generator.id]).collect();
        let rigid = velocity.iter().all(|v| *v == velocity[0]);
        let separable = s.cartesian_product
            && !rigid
            && (0..3).all(|k| {
                let mut speeds = BTreeMap::new();
                g.cells().iter().zip(&velocity).all(|(c, v)| {
                    let plane = (c.generator.position[k] + 0.0).to_bits();
                    *speeds.entry(plane).or_insert(v[k]) == v[k]
                })
            });
        let faces = crate::parallel::map_indexed(
            ordinals.map_or(s.stored_supports(), <[usize]>::len),
            std::num::NonZeroUsize::MIN,
            |slot| {
                let i = ordinals.map_or(slot, |ids| ids[slot]);
                let f = g.local_face(i)?;
                f.checked_polygon()?;
                let left = f.left as usize;
                if rigid {
                    return extend(
                        f,
                        PolygonMotion3 {
                            centroid_velocity: velocity[0],
                            ..PolygonMotion3::default()
                        },
                        None,
                    );
                }
                let plane_data = |p: VertexPlane3| {
                    let other = p.neighbour as usize;
                    let d = std::array::from_fn(|k| {
                        (g.cells()[other].generator.position[k]
                            - g.cells()[left].generator.position[k])
                            + p.image.0[k] as f64 * g.domain().width[k]
                    });
                    (d, sub(velocity[other], velocity[left]))
                };
                let mut velocities = Vec::with_capacity(f.polygon.len());
                let mut det_min = 1.0_f64;
                let mut exact_vertex_velocity_count = 0;
                // An incident mesh stores contacts in selection order.
                // A complete parent indexes contacts by global face.
                let support = &s.support[if s.support_ordinals().is_some() {
                    slot
                } else {
                    i
                }];
                for (vertex, active) in f.polygon.iter().zip(&support.planes) {
                    // With one axial speed per plane, all eight Cartesian
                    // images remain a product along the linear trajectory.
                    // The three axial bisectors span the other four exactly.
                    let triple = if separable {
                        let mut axes = [None; 3];
                        for &p in active {
                            let peer = g.cells()[p.neighbour as usize].generator.position;
                            let origin = g.cells()[left].generator.position;
                            let mut nonzero =
                                (0..3).filter(|&k| peer[k] != origin[k] || p.image.0[k] != 0);
                            if let Some(k) = nonzero.next()
                                && nonzero.next().is_none()
                            {
                                axes[k] = Some(p);
                            }
                        }
                        let [Some(x), Some(y), Some(z)] = axes else {
                            return Err(GeometryError3::SingularIntersection);
                        };
                        [x, y, z]
                    } else {
                        super::persistent_vertex::basis(g, &velocity, left, active)?
                    };
                    let equations = triple.map(plane_data);
                    // In the translating left chart, d.x=|d|²/2 and d.x'=d'.(d-x).
                    let rows = equations.map(|(d, _)| scale(d, 1. / norm(d)));
                    let rhs = equations.map(|(d, dv)| dot(dv, sub(d, *vertex)) / norm(d));
                    let reciprocal = [
                        cross(rows[1], rows[2]),
                        cross(rows[2], rows[0]),
                        cross(rows[0], rows[1]),
                    ];
                    let determinant = dot(rows[0], reciprocal[0]);
                    if !determinant.is_finite() {
                        return Err(GeometryError3::SingularIntersection);
                    }
                    det_min = det_min.min(determinant.abs());
                    let v = if determinant.abs() <= 1e-10 {
                        exact_vertex_velocity_count += 1;
                        super::persistent_vertex::exact_velocity(
                            g, &velocity, left, active, triple,
                        )?
                    } else {
                        let v = std::array::from_fn(|k| {
                            rhs.iter()
                                .zip(reciprocal)
                                .map(|(b, r)| b * r[k])
                                .sum::<f64>()
                                / determinant
                        });
                        if rows.into_iter().zip(rhs).any(|(r, b)| {
                            (dot(r, v) - b).abs() > 1e-12 * norm(v).max(b.abs()).max(1.)
                        }) {
                            return Err(GeometryError3::Unrepresentable("moving vertex residual"));
                        }
                        v
                    };
                    velocities.push(v);
                }
                let x: Vec<_> = match f.local_fan() {
                    Some(fan) => fan.offsets.iter().map(|p| sub(*p, fan.centroid)).collect(),
                    None => f
                        .polygon
                        .iter()
                        .map(|p| sub(*p, f.centroid_offset))
                        .collect(),
                };
                let mut area_vector = [Sum::default(); 3];
                let mut area_rate = Sum::default();
                let mut first = [Sum::default(); 3];
                let mut second = [[Sum::default(); 3]; 3];
                for k in 1..x.len() - 1 {
                    let p = [x[0], x[k], x[k + 1]];
                    let v = [velocities[0], velocities[k], velocities[k + 1]];
                    // A fan retained by exact clipping can contain a triangle
                    // whose rounded centered vertices have zero signed area.
                    let (u, l, q) = triangle_edges_and_area(f, k, p);
                    let ds = scale(
                        add(cross(sub(v[1], v[0]), l), cross(u, sub(v[2], v[0]))),
                        0.5,
                    );
                    let dq = dot(ds, f.normal);
                    if !(q.is_finite() && q > 0.) {
                        return Err(GeometryError3::Unrepresentable("moving face fan area"));
                    }
                    area_rate.add(dq);
                    let z = add(add(p[0], p[1]), p[2]);
                    let dz = add(add(v[0], v[1]), v[2]);
                    for (j, area) in area_vector.iter_mut().enumerate() {
                        area.add(ds[j]);
                        first[j].add((dq * z[j] + q * dz[j]) / 3.);
                        for (k, acc) in second[j].iter_mut().enumerate() {
                            let moment = z[j] * z[k] + p.iter().map(|x| x[j] * x[k]).sum::<f64>();
                            let deriv = dz[j] * z[k]
                                + z[j] * dz[k]
                                + p.iter()
                                    .zip(v)
                                    .map(|(x, b)| b[j] * x[k] + x[j] * b[k])
                                    .sum::<f64>();
                            acc.add((dq * moment + q * deriv) / 12.);
                        }
                    }
                }
                let area_vector_rate = area_vector.map(Sum::get);
                let relative_centroid_velocity = first.map(|x| x.get() / f.area);
                let centroid_velocity = add(velocity[left], relative_centroid_velocity);
                let covariance = f.covariance()?;
                let covariance_rate: Tensor3 = std::array::from_fn(|i| {
                    std::array::from_fn(|j| {
                        (second[i][j].get() - area_rate.get() * covariance[i][j]) / f.area
                    })
                });
                if !area_vector_rate
                    .iter()
                    .chain(&centroid_velocity)
                    .chain(covariance_rate.iter().flatten())
                    .all(|v| v.is_finite())
                {
                    return Err(GeometryError3::Unrepresentable("moving face moments"));
                }
                extend(
                    f,
                    PolygonMotion3 {
                        area_vector_rate,
                        centroid_velocity,
                        covariance_rate,
                        minimum_normalized_vertex_determinant: Some(det_min),
                        exact_vertex_velocity_count,
                    },
                    Some(FanMotion {
                        velocities: &velocities,
                        centroid_velocity: relative_centroid_velocity,
                        area_rate: area_rate.get(),
                    }),
                )
            },
        )
        .into_iter()
        .collect::<Result<Vec<_>, GeometryError3>>()?;
        Ok((rates, faces))
    }

    /// Convert the positive polygons' raw moment derivatives to the
    /// normalized quantities used in the ordinary moving-curl construction.
    pub fn from_cartesian_departure<const N: usize>(
        support: &SupportedGeometry3,
        w: &BTreeMap<CellId, Vec3>,
        departure: &CartesianDeparture3<N>,
    ) -> Result<Self, GeometryError3> {
        if support.support_ordinals().is_some() {
            return Err(GeometryError3::InvalidLocalIndex);
        }
        let g = support.geometry();
        let rates = prescribed_motion_rates3(g, w, [0.; 3])
            .map_err(|_| GeometryError3::InvalidTopology("Cartesian polygon velocities"))?;
        if departure.motion().epoch() != g.epoch()
            || rates.trajectory_digest() != departure.motion().trajectory_digest()
        {
            return Err(GeometryError3::EpochMismatch);
        }
        let faces = g
            .faces()
            .iter()
            .map(|f| {
                let d = departure
                    .faces()
                    .get(&f.key)
                    .filter(|m| {
                        m.positive_at_epoch
                            && m.left == f.left as usize
                            && Some(m.right as u32) == f.right
                            && m.wrapped_image == f.right_wrapped_image
                    })
                    .ok_or(GeometryError3::InvalidTopology(
                        "missing Cartesian polygon moment rate",
                    ))?;
                let normal_rate = |i| dot(f.normal, d.rates[i]);
                let dilation = normal_rate(0) / f.area;
                let frame_rate: Vec3 = std::array::from_fn(|k| {
                    normal_rate(k + 1) / f.area - dilation * f.centroid_offset[k]
                });
                let index = [[4, 5, 6], [5, 7, 8], [6, 8, 9]];
                let covariance = f.covariance()?;
                let covariance_rate: Tensor3 = std::array::from_fn(|j| {
                    std::array::from_fn(|k| {
                        let [x, y] = [f.centroid_offset[j], f.centroid_offset[k]];
                        normal_rate(index[j][k]) / f.area
                            - dilation * (covariance[j][k] + x * y)
                            - frame_rate[j] * y
                            - x * frame_rate[k]
                    })
                });
                let velocity = add(frame_rate, w[&g.cells()[d.left].generator.id]);
                if !velocity
                    .iter()
                    .chain(covariance_rate.iter().flatten())
                    .all(|v| v.is_finite())
                {
                    return Err(GeometryError3::Unrepresentable(
                        "Cartesian polygon moment rate",
                    ));
                }
                Ok(PolygonMotion3 {
                    area_vector_rate: d.rates[0],
                    centroid_velocity: velocity,
                    covariance_rate,
                    minimum_normalized_vertex_determinant: None,
                    exact_vertex_velocity_count: 0,
                })
            })
            .collect::<Result<Vec<_>, _>>()?;
        Ok(Self {
            rates,
            faces,
            ordinals: None,
            departure_side: Some(departure.side()),
        })
    }
}

/// Surface-average third central moments and their physical time derivatives.
#[derive(Clone, Copy, Debug)]
pub struct CubicPolygonMotion3 {
    pub third: [f64; 10],
    pub third_rate: [f64; 10],
}

/// Smooth-branch polygon motion with the additional cubic surface moments.
pub struct PrescribedCubicPolygonRates3 {
    polygon: PrescribedPolygonRates3,
    cubic: Vec<CubicPolygonMotion3>,
}
impl PrescribedCubicPolygonRates3 {
    pub fn build(
        geometry: &SupportedGeometry3,
        velocities: &BTreeMap<CellId, Vec3>,
    ) -> Result<Self, GeometryError3> {
        if geometry.support_ordinals().is_some() || geometry.own_faces().is_some() {
            return Err(GeometryError3::InvalidLocalIndex);
        }
        let (rates, values) = PrescribedPolygonRates3::smooth_face_rates(
            geometry,
            velocities,
            None,
            None,
            |face, motion, fan| {
                let (third, third_rate) = third_moments(face, fan)?;
                Ok((motion, CubicPolygonMotion3 { third, third_rate }))
            },
        )?;
        let (faces, cubic) = values.into_iter().unzip();
        Ok(Self {
            polygon: PrescribedPolygonRates3 {
                rates,
                faces,
                ordinals: None,
                departure_side: None,
            },
            cubic,
        })
    }

    /// Obtain central moment rates on the positive faces of the selected
    /// Cartesian side. The departure separately retains the born line faces.
    pub fn from_cartesian_departure(
        support: &SupportedGeometry3,
        velocities: &BTreeMap<CellId, Vec3>,
        departure: &CubicCartesianDeparture3,
    ) -> Result<Self, GeometryError3> {
        let polygon =
            PrescribedPolygonRates3::from_cartesian_departure(support, velocities, departure)?;
        let faces = support.geometry().faces();
        let cubic = crate::parallel::map(faces.len(), |j| {
            let face = &faces[j];
            let rate = departure
                .faces()
                .get(&face.key)
                .ok_or(GeometryError3::InvalidTopology(
                    "missing cubic Cartesian moment rate",
                ))?;
            let third = face.central_third_moments()?;
            let translated = rate.translated_basis_rates(face.centroid_offset);
            let density = |i: usize| dot(translated[i], face.normal) / face.area;
            let dilation = density(0);
            let [cx, cy, cz] = [density(1), density(2), density(3)];
            let dc = [cx, cy, cz];
            let c = face.covariance()?;
            let third_rate = std::array::from_fn(|m| {
                let [i, j, k] = CUBIC_TERMS3[m];
                density(10 + m)
                    - dilation * third[m]
                    - dc[i] * c[j][k]
                    - dc[j] * c[i][k]
                    - dc[k] * c[i][j]
            });
            if third_rate.iter().any(|v| !v.is_finite()) {
                return Err(GeometryError3::Unrepresentable(
                    "cubic Cartesian moment rate",
                ));
            }
            Ok(CubicPolygonMotion3 { third, third_rate })
        })
        .into_iter()
        .collect::<Result<Vec<_>, _>>()?;
        Ok(Self { polygon, cubic })
    }

    pub fn polygon(&self) -> &PrescribedPolygonRates3 {
        &self.polygon
    }

    /// Retain the common polygon kinematics after assembling the cubic trace.
    pub fn into_polygon(self) -> PrescribedPolygonRates3 {
        self.polygon
    }

    pub fn face(&self, face: FaceRef3) -> Result<&CubicPolygonMotion3, GeometryError3> {
        self.polygon.face(face)?;
        Ok(&self.cubic[face.index() as usize])
    }
}

#[cfg(all(test, feature = "large-geometry-budget"))]
mod tests {
    use super::*;
    use crate::three_d::{
        Boundary3, Domain3, Generator3, HalfSpaceOracle3, Image3, ValidatedGeometry3,
        kinetic::{frozen_periodic_cloud3, frozen_translated_periodic_cloud3},
    };
    use galaxy_types::EntityId;
    use std::time::Instant;

    fn registered_shear_endpoint() -> (Domain3, Vec<Generator3>, BTreeMap<CellId, Vec3>) {
        registered_shear_at(f64::from_bits(0x3ee1_1ace_e560_242a))
    }

    fn registered_shear_at(elapsed: f64) -> (Domain3, Vec<Generator3>, BTreeMap<CellId, Vec3>) {
        let (domain, sites, velocities) = registered_shear();
        let base = HalfSpaceOracle3::try_supported_product(domain, &sites)
            .unwrap()
            .unwrap();
        let moved = frozen_periodic_cloud3(base.geometry(), &velocities, elapsed).unwrap();
        (domain, moved, velocities)
    }

    fn registered_shear() -> (Domain3, Vec<Generator3>, BTreeMap<CellId, Vec3>) {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        // Rounded velocities from the published regular 512-owner shear catalog.
        let speed = [
            0x3f93_97e8_8558_8783,
            0x3fa7_a6bc_a5c2_0a9f,
            0x3fa7_a6bc_a5c2_0a9f,
            0x3f93_97e8_8558_8783,
            0xbf93_97e8_8558_8783,
            0xbfa7_a6bc_a5c2_0a9f,
            0xbfa7_a6bc_a5c2_0a9f,
            0xbf93_97e8_8558_8783,
        ]
        .map(f64::from_bits);
        let mut velocities = BTreeMap::new();
        let sites: Vec<_> = (0..512)
            .map(|i| {
                let [x, y, z] = [i / 64, i / 8 % 8, i % 8];
                let id = CellId::new(EntityId::new(73, i as u64));
                velocities.insert(id, [speed[y], speed[z], speed[x]]);
                Generator3 {
                    id,
                    position: [x, y, z].map(|j| (j as f64 + 0.5) / 8.),
                    winding: Image3::ZERO,
                }
            })
            .collect();
        (domain, sites, velocities)
    }

    #[test]
    fn split_shear_rates_survive_the_first_small_boost_node() {
        check_split_shear_node([2., -1., 0.5]);
    }

    #[test]
    fn split_shear_rates_survive_the_first_large_boost_node() {
        check_split_shear_node([10., 7., -3.]);
    }

    fn check_split_shear_node(translation: Vec3) {
        let (domain, sites, deformation) = registered_shear();
        let initial = HalfSpaceOracle3::try_supported_product(domain, &sites)
            .unwrap()
            .unwrap();
        let elapsed = f64::from_bits(0x3ee1_1ace_e560_242a);
        let represented = frozen_translated_periodic_cloud3(
            initial.geometry(),
            &deformation,
            translation,
            elapsed,
        )
        .unwrap();
        let support =
            HalfSpaceOracle3::build_supported_indexed_periodic(domain, &represented).unwrap();
        let geometry = support.geometry();
        let deformation_rates = PrescribedPolygonRates3::build(&support, &deformation).unwrap();
        let physical = PrescribedPolygonRates3::build(&support, &deformation)
            .unwrap()
            .with_periodic_translation(&support, translation)
            .unwrap();
        assert_ne!(
            physical.cells_and_faces().trajectory_digest(),
            deformation_rates.cells_and_faces().trajectory_digest(),
        );
        for (i, face) in geometry.faces().iter().enumerate() {
            let handle = geometry.face_ref(i).unwrap();
            let a = deformation_rates.face(handle).unwrap();
            let b = physical.face(handle).unwrap();
            assert_eq!(a.area_vector_rate, b.area_vector_rate);
            assert_eq!(a.covariance_rate, b.covariance_rate);
            assert_eq!(add(a.centroid_velocity, translation), b.centroid_velocity);
            let a = deformation_rates.cells_and_faces().face(handle).unwrap();
            let b = physical.cells_and_faces().face(handle).unwrap();
            assert_eq!(a.normal_speed_gradient, b.normal_speed_gradient);
            assert_eq!(a.central_moment_flux, b.central_moment_flux);
            assert_eq!(
                a.normal_speed + dot(translation, face.normal),
                b.normal_speed
            );
            assert_eq!(face.area * b.normal_speed, b.volume_flux);
        }
        for i in 0..geometry.cells().len() {
            let handle = geometry.cell_ref(i).unwrap();
            let a = deformation_rates.cells_and_faces().cell(handle).unwrap();
            let b = physical.cells_and_faces().cell(handle).unwrap();
            assert_eq!(a.volume_rate, b.volume_rate);
            assert_eq!(add(a.centroid_velocity, translation), b.centroid_velocity);
            let sum: f64 = geometry.cells()[i]
                .incidences
                .iter()
                .map(|incidence| {
                    let face = geometry.face_ref(incidence.face as usize).unwrap();
                    f64::from(incidence.sign)
                        * physical.cells_and_faces().face(face).unwrap().volume_flux
                })
                .sum();
            assert!((sum - b.volume_rate).abs() <= 1e-12);
        }
        assert!(area_rate_closure(geometry, &physical) <= 1e-12);
    }

    fn area_rate_closure(geometry: &ValidatedGeometry3, motion: &PrescribedPolygonRates3) -> f64 {
        let mut maximum = 0.0_f64;
        for cell in geometry.cells() {
            let mut closure = [Sum::default(); 3];
            let mut scale = Sum::default();
            for incidence in &cell.incidences {
                let face = geometry.face_ref(incidence.face as usize).unwrap();
                let rate = motion.face(face).unwrap().area_vector_rate;
                scale.add(norm(rate));
                for (s, r) in closure.iter_mut().zip(rate) {
                    s.add(f64::from(incidence.sign) * r);
                }
            }
            maximum = maximum.max(norm(closure.map(Sum::get)) / scale.get().max(f64::MIN_POSITIVE));
        }
        maximum
    }

    #[test]
    fn regular_shear_knot_104_keeps_the_exact_vertex_tangent_and_area_closure() {
        crate::parallel::with_threads(2, || {
            // These are the retained last accepted knot and its immediate
            // successor from the registered level-eight wave window.
            for (elapsed, expected_fallback) in [
                (0x3f4b_8724_f926_ba34, false),
                (0x3f4b_cb90_34bc_3ac4, true),
            ] {
                let (domain, moved, velocities) = registered_shear_at(f64::from_bits(elapsed));
                let support =
                    HalfSpaceOracle3::build_supported_indexed_periodic(domain, &moved).unwrap();
                let g = support.geometry();
                let motion = PrescribedPolygonRates3::build(&support, &velocities).unwrap();
                let count: usize = (0..g.faces().len())
                    .map(|i| {
                        motion
                            .face(g.face_ref(i).unwrap())
                            .unwrap()
                            .exact_vertex_velocity_count
                    })
                    .sum();
                let residual = area_rate_closure(g, &motion);
                println!(
                    "REGISTERED_SHEAR_TANGENTS {elapsed:016x} {} {count} {residual:.17e}",
                    g.faces().len()
                );
                assert_eq!(count > 0, expected_fallback);
                assert!(residual <= 1e-10, "oriented area-rate closure {residual}");
            }
        })
        .unwrap();
    }

    #[test]
    fn registered_shear_retains_positive_tiny_fan_weights() {
        crate::parallel::with_threads(2, || {
            let (domain, moved, velocities) = registered_shear_endpoint();
            let support = HalfSpaceOracle3::build_supported_periodic(domain, &moved).unwrap();
            let geometry = support.geometry();
            let storage = geometry.surface_storage();
            println!("DENSE_FACES {storage:?}");
            assert_eq!(storage[0], storage[3]);
            assert!(storage[4] > 0 && storage[8] >= 80 * storage[4]);
            let mut collapsed = 0;
            let mut area_residual = 0.0_f64;
            for face in geometry.faces() {
                if let Some(fan) = face.local_fan() {
                    let x: Vec<_> = fan.offsets.iter().map(|p| sub(*p, fan.centroid)).collect();
                    let mut area = Sum::default();
                    for (edge, &weight) in x[1..].windows(2).zip(fan.triangle_areas.iter()) {
                        assert!(weight.is_finite() && weight > 0.);
                        area.add(weight);
                        let rounded =
                            dot(cross(sub(edge[0], x[0]), sub(edge[1], x[0])), face.normal);
                        if rounded <= 0. {
                            collapsed += 1;
                        }
                    }
                    area_residual = area_residual.max((area.get() - face.area).abs() / face.area);
                }
            }
            assert!(
                collapsed > 0,
                "fixture must reproduce the rounded triangle failure"
            );
            assert!(area_residual <= 128. * f64::EPSILON);
            let motion = PrescribedPolygonRates3::build(&support, &velocities).unwrap();
            let max_closure = area_rate_closure(geometry, &motion);
            println!(
                "REGISTERED_SHEAR_LOCAL_FAN {} {collapsed} {area_residual:.17e} {max_closure:.17e}",
                geometry.faces().len()
            );
            assert!(
                max_closure <= 1e-10,
                "differentiated cell surface closure {max_closure}"
            );
        })
        .unwrap();
    }

    #[test]
    fn registered_shear_retained_tetrahedra_reproduce_owner_volumes() {
        crate::parallel::with_threads(2, || {
            let (domain, moved, _) = registered_shear_endpoint();
            let supported =
                HalfSpaceOracle3::build_supported_indexed_periodic(domain, &moved).unwrap();
            let geometry = supported.geometry();
            let mut negative_rounded = 0;
            let mut max_residual = 0.0_f64;
            for (i, cell) in geometry.cells().iter().enumerate() {
                let mut volume = Sum::default();
                for face in geometry
                    .oriented_faces(geometry.cell_ref(i).unwrap())
                    .unwrap()
                {
                    let mut vertices = face.vertices();
                    let a = vertices.next().unwrap();
                    let mut b = vertices.next().unwrap();
                    for (k, c) in vertices.enumerate() {
                        let rounded = dot(a, cross(b, c)) / 6.;
                        let checked = face.retained_tetrahedron_volume(k);
                        if let Some(value) = checked {
                            assert!(value.is_finite() && value > 0.);
                            negative_rounded += usize::from(rounded < 0.);
                        }
                        let actual = checked.unwrap_or(rounded);
                        assert!(actual.is_finite() && actual >= 0.);
                        volume.add(actual);
                        b = c;
                    }
                }
                max_residual = max_residual.max((volume.get() - cell.volume).abs() / cell.volume);
            }
            assert!(
                negative_rounded > 0,
                "registered endpoint must exercise the rejected determinant"
            );
            println!(
                "REGISTERED_SHEAR_TETRAHEDRA {} {negative_rounded} {max_residual:.17e}",
                geometry.cells().len()
            );
            assert!(
                max_residual <= 2e-12,
                "registered C02 reference volume tolerance"
            );
        })
        .unwrap();
    }

    #[test]
    fn indexed_registered_shear_preserves_geometry_and_polygon_rates() {
        crate::parallel::with_threads(4, || {
            let (domain, moved, velocities) = registered_shear_endpoint();
            let start = Instant::now();
            let reference = HalfSpaceOracle3::build_supported_periodic(domain, &moved).unwrap();
            let all_pairs_seconds = start.elapsed().as_secs_f64();
            let start = Instant::now();
            let indexed = HalfSpaceOracle3::build_supported_indexed_periodic(domain, &moved).unwrap();
            let indexed_seconds = start.elapsed().as_secs_f64();
            let (old, new) = (reference.geometry(), indexed.geometry());
            assert_eq!(old.cells().len(), 512);
            assert_eq!(old.faces().len(), 3_087);
            assert!(reference.same_periodic_vertex_supports(&indexed).unwrap());
            let old_rates = PrescribedPolygonRates3::build(&reference, &velocities).unwrap();
            let new_rates = PrescribedPolygonRates3::build(&indexed, &velocities).unwrap();
            assert_eq!(
                old_rates.cells_and_faces().trajectory_digest(),
                new_rates.cells_and_faces().trajectory_digest()
            );
            let mut measure_maximum = 0.0_f64;
            let mut metric_maximum = 0.0_f64;
            let mut rate_maximum = 0.0_f64;
            let compare = |a: f64, b: f64, scale: f64, maximum: &mut f64| {
                assert!(a.is_finite() && b.is_finite() && scale > 0.);
                *maximum = (*maximum).max((a - b).abs() / scale);
            };
            for (i, (a, b)) in old.cells().iter().zip(new.cells()).enumerate() {
                assert_eq!(a.generator, b.generator);
                assert_eq!(a.incidences.len(), b.incidences.len());
                for (left, right) in a.incidences.iter().zip(&b.incidences) {
                    assert_eq!((left.face, left.sign, left.neighbour, left.chart_translation),
                               (right.face, right.sign, right.neighbour, right.chart_translation));
                }
                compare(a.volume, b.volume, a.volume, &mut measure_maximum);
                for (x, y) in a.centroid_offset.into_iter().chain(a.central_second_moment().unwrap().into_iter().flatten())
                    .zip(b.centroid_offset.into_iter().chain(b.central_second_moment().unwrap().into_iter().flatten())) {
                    compare(x, y, 1., &mut metric_maximum);
                }
                let x = old_rates.cells_and_faces().cell(old.cell_ref(i).unwrap()).unwrap();
                let y = new_rates.cells_and_faces().cell(new.cell_ref(i).unwrap()).unwrap();
                compare(x.volume_rate, y.volume_rate, 1., &mut rate_maximum);
                for (u,v) in x.centroid_velocity.into_iter().zip(y.centroid_velocity) {
                    compare(u,v,1.,&mut rate_maximum);
                }
            }
            for (i, (a, b)) in old.faces().iter().zip(new.faces()).enumerate() {
                assert_eq!((a.key, a.left, a.right, a.right_wrapped_image),
                           (b.key, b.left, b.right, b.right_wrapped_image));
                assert_eq!(a.polygon.len(), b.polygon.len());
                compare(a.area,b.area,a.area,&mut measure_maximum);
                for (x, y) in a.normal.into_iter().chain(a.centroid_offset).chain(a.covariance().unwrap().into_iter().flatten())
                    .zip(b.normal.into_iter().chain(b.centroid_offset).chain(b.covariance().unwrap().into_iter().flatten())) {
                    compare(x, y, 1., &mut metric_maximum);
                }
                let (old_face,new_face) = (old.face_ref(i).unwrap(),new.face_ref(i).unwrap());
                let (a_support,b_support) = (reference.vertex_supports(old_face).unwrap(),indexed.vertex_supports(new_face).unwrap());
                let rotation = b_support.iter().position(|planes| planes==&a_support[0]).unwrap();
                for (j, planes) in a_support.iter().enumerate() {
                    let k = (rotation + j) % b_support.len();
                    assert_eq!(planes,&b_support[k]);
                    for (&x,y) in a.polygon[j].iter().zip(b.polygon[k]) {
                        compare(x,y,1.,&mut metric_maximum);
                    }
                }
                let (x,y) = (old_rates.face(old_face).unwrap(),new_rates.face(new_face).unwrap());
                for (u,v) in x.area_vector_rate.into_iter().chain(x.centroid_velocity).chain(x.covariance_rate.into_iter().flatten())
                    .zip(y.area_vector_rate.into_iter().chain(y.centroid_velocity).chain(y.covariance_rate.into_iter().flatten())) {
                    compare(u,v,1.,&mut rate_maximum);
                }
                let x = old_rates.cells_and_faces().face(old_face).unwrap();
                let y = new_rates.cells_and_faces().face(new_face).unwrap();
                compare(x.normal_speed, y.normal_speed, 1., &mut rate_maximum);
                compare(x.volume_flux, y.volume_flux, 1., &mut rate_maximum);
                for (u,v) in x.normal_speed_gradient.into_iter().chain(x.central_moment_flux)
                    .zip(y.normal_speed_gradient.into_iter().chain(y.central_moment_flux)) {
                    compare(u,v,1.,&mut rate_maximum);
                }
            }
            println!("REGISTERED_SHEAR_INDEXED {} {} {all_pairs_seconds:.9} {indexed_seconds:.9} {measure_maximum:.17e} {metric_maximum:.17e} {rate_maximum:.17e}",
                old.cells().len(), old.faces().len());
            assert!(measure_maximum <= 1e-10 && metric_maximum <= 1e-10 && rate_maximum <= 1e-10);
        }).unwrap();
    }
}
