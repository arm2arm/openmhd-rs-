//! Fixed-sample derivative of the shared-face cell-average curl (F5–F9).
use super::{SharedFaceCurl3, cross, sub};
use moving_mesh::three_d::{
    CartesianDeparture3, DepartureSide3, GeometryEpoch3, PrescribedPolygonRates3,
    SupportedGeometry3, Tensor3, ValidatedGeometry3, Vec3, fit::FitError3,
};
use std::collections::BTreeMap;

pub(super) fn basis_rate(d: Vec3, v: Vec3, c: &Tensor3) -> [f64; 10] {
    let [x, y, z] = d;
    let [u, v, w] = v;
    [
        0.,
        u,
        v,
        w,
        x * u + 0.5 * c[0][0],
        y * v + 0.5 * c[1][1],
        z * w + 0.5 * c[2][2],
        u * y + x * v + c[0][1],
        u * z + x * w + c[0][2],
        v * z + y * w + c[1][2],
    ]
}

fn centered_moment_rates(raw: &[Vec3; 10], c: Vec3) -> [Vec3; 10] {
    let first = |a: usize| std::array::from_fn(|k| raw[a + 1][k] - c[a] * raw[0][k]);
    let second = |a: usize, b: usize, j: usize, factor: f64| {
        std::array::from_fn(|k| {
            factor
                * (raw[j][k] - c[a] * raw[b + 1][k] - c[b] * raw[a + 1][k]
                    + c[a] * c[b] * raw[0][k])
        })
    };
    [
        raw[0],
        first(0),
        first(1),
        first(2),
        second(0, 0, 4, 0.5),
        second(1, 1, 7, 0.5),
        second(2, 2, 9, 0.5),
        second(0, 1, 5, 1.),
        second(0, 2, 6, 1.),
        second(1, 2, 8, 1.),
    ]
}

pub struct MovingSharedFaceCurl3 {
    epoch: GeometryEpoch3,
    trajectory: [u8; 32],
    field: SharedFaceCurl3,
    rows: Vec<BTreeMap<usize, Vec3>>,
    departure_side: Option<DepartureSide3>,
}
impl MovingSharedFaceCurl3 {
    pub fn assemble(
        s: &SupportedGeometry3,
        motion: &PrescribedPolygonRates3,
    ) -> Result<Self, FitError3> {
        Self::assemble_with(s, motion, None, SharedFaceCurl3::from_validated)
    }

    /// Differentiate the metric-supported face map through its smooth weight.
    pub fn assemble_metric(
        s: &SupportedGeometry3,
        motion: &PrescribedPolygonRates3,
    ) -> Result<Self, FitError3> {
        Self::assemble_with(s, motion, None, SharedFaceCurl3::from_validated_metric)
    }

    /// Full metric-supported derivative at the specified Cartesian side.
    /// The new line contacts enter via their unnormalized oriented moments.
    pub fn assemble_cartesian_departure(
        support: &SupportedGeometry3,
        motion: &PrescribedPolygonRates3,
        departure: &CartesianDeparture3,
    ) -> Result<Self, FitError3> {
        let g = support.geometry();
        if departure.motion().epoch() != g.epoch()
            || departure.motion().trajectory_digest()
                != motion.cells_and_faces().trajectory_digest()
        {
            return Err(FitError3::MotionMismatch);
        }
        let mut map = Self::assemble_with(
            support,
            motion,
            Some(departure.side()),
            SharedFaceCurl3::from_validated_metric,
        )?;
        for birth in departure
            .faces()
            .values()
            .filter(|f| !f.positive_at_epoch && f.left != f.right)
        {
            let l = birth.left;
            let r = birth.right;
            let c_left = g.cells()[l].centroid_offset;
            let c_right = std::array::from_fn(|k| {
                birth.generator_displacement[k] + g.cells()[r].centroid_offset[k]
            });
            let mut weights = BTreeMap::<usize, Vec3>::new();
            for (i, center) in [(l, c_left), (r, c_right)] {
                let fit = &map.field.fits[i];
                let base = fit.owners[0];
                let basis = centered_moment_rates(&birth.rates, center);
                let coefficients = fit.fit.coefficients();
                let constant = weights.entry(base).or_default();
                for (value, raw) in constant.iter_mut().zip(basis[0]) {
                    *value += 0.5 * raw;
                }
                for (j, &owner) in fit
                    .owners
                    .iter()
                    .enumerate()
                    .filter(|(_, owner)| **owner != base)
                {
                    let delta: Vec3 = std::array::from_fn(|k| {
                        0.5 * basis
                            .iter()
                            .zip(coefficients)
                            .map(|(moment, row)| moment[k] * row[j])
                            .sum::<f64>()
                    });
                    for (o, sign) in [(owner, 1.), (base, -1.)] {
                        for (v, d) in weights.entry(o).or_default().iter_mut().zip(delta) {
                            *v += sign * d;
                        }
                    }
                }
            }
            for (i, sign) in [(l, 1.), (r, -1.)] {
                let inverse = sign / g.cells()[i].volume;
                for (&owner, weight) in &weights {
                    for (v, w) in map.rows[i].entry(owner).or_default().iter_mut().zip(weight) {
                        *v += inverse * w;
                    }
                }
            }
        }
        if map
            .rows
            .iter()
            .flat_map(|r| r.values().flatten())
            .any(|x| !x.is_finite())
        {
            return Err(FitError3::NonFinite);
        }
        Ok(map)
    }

    fn assemble_with(
        s: &SupportedGeometry3,
        motion: &PrescribedPolygonRates3,
        departure_side: Option<DepartureSide3>,
        field_at: impl FnOnce(&ValidatedGeometry3) -> Result<SharedFaceCurl3, FitError3>,
    ) -> Result<Self, FitError3> {
        let g = s.geometry();
        let rates = motion.cells_and_faces();
        if motion.epoch() != g.epoch() || motion.departure_side() != departure_side {
            return Err(FitError3::MotionMismatch);
        }
        let field = field_at(g)?;
        let mesh = field.mesh();
        let cells = (0..mesh.cells().len())
            .map(|i| {
                let h = g.cell_ref(i).map_err(|_| FitError3::InvalidSample)?;
                rates
                    .cell(h)
                    .copied()
                    .map_err(|_| FitError3::MotionMismatch)
            })
            .collect::<Result<Vec<_>, _>>()?;
        let mut rows = vec![BTreeMap::<usize, Vec3>::new(); cells.len()];
        let relative: Vec<Vec<Vec3>> = field
            .fits
            .iter()
            .enumerate()
            .map(|(i, f)| {
                f.owners
                    .iter()
                    .map(|&owner| sub(cells[owner].centroid_velocity, cells[i].centroid_velocity))
                    .collect()
            })
            .collect();
        let batch =
            std::num::NonZeroUsize::new(moving_mesh::parallel::team_size().saturating_mul(4))
                .unwrap();
        moving_mesh::parallel::visit_ordered(
            mesh.faces().len(),
            batch,
            std::num::NonZeroUsize::MIN,
            |j| {
                let f = &mesh.faces()[j];
                let l = f.left;
                let r = f.right.ok_or(FitError3::UnsupportedBoundary)?;
                if l == r {
                    return Ok(None);
                }
                let h = g.face_ref(j).map_err(|_| FitError3::InvalidSample)?;
                let rate = motion.face(h).map_err(|_| FitError3::MotionMismatch)?;
                let weights = field.face_weights(j)?;
                let mut wdot = BTreeMap::<usize, f64>::new();
                for ((i, b), center) in field
                    .sides(j)
                    .into_iter()
                    .zip([mesh.cells()[l].centroid, mesh.lifted(r, f.right_image)])
                {
                    let fit = &field.fits[i];
                    let db = basis_rate(
                        sub(f.centroid, center),
                        sub(rate.centroid_velocity, cells[i].centroid_velocity),
                        &rate.covariance_rate,
                    );
                    let dw = fit.fit.quadratic_evaluation_weight_rate(
                        &relative[i],
                        cells[i].volume_rate / mesh.cells()[i].volume,
                        b,
                        db,
                    )?;
                    let base = fit.owners[0];
                    for (&owner, v) in fit.owners.iter().zip(dw) {
                        if base != owner {
                            *wdot.entry(owner).or_default() += 0.5 * v;
                            *wdot.entry(base).or_default() -= 0.5 * v;
                        }
                    }
                }
                Ok::<_, FitError3>(Some((weights, wdot, rate.area_vector_rate)))
            },
            |j, computed| {
                let Some((weights, wdot, area_vector_rate)) = computed? else {
                    return Ok(());
                };
                let f = &mesh.faces()[j];
                let l = f.left;
                let r = f.right.expect("validated periodic face");
                for (&owner, w) in &weights {
                    let dw = wdot.get(&owner).copied().unwrap_or(0.);
                    for (target, sign) in [(l, 1.), (r, -1.)] {
                        let vol = mesh.cells()[target].volume;
                        let dilation = cells[target].volume_rate / vol;
                        let row = rows[target].entry(owner).or_default();
                        for (k, b) in row.iter_mut().enumerate() {
                            *b += sign / vol
                                * (area_vector_rate[k] * w
                                    + f.area * f.normal[k] * (dw - dilation * w));
                        }
                    }
                }
                Ok::<(), FitError3>(())
            },
        )?;
        if rows
            .iter()
            .flat_map(|r| r.values().flatten())
            .any(|v| !v.is_finite())
        {
            return Err(FitError3::NonFinite);
        }
        Ok(Self {
            epoch: g.epoch(),
            trajectory: rates.trajectory_digest(),
            field,
            rows,
            departure_side,
        })
    }
    fn check(&self, g: &SupportedGeometry3, m: &PrescribedPolygonRates3) -> Result<(), FitError3> {
        if self.epoch != g.geometry().epoch()
            || m.epoch() != self.epoch
            || self.trajectory != m.cells_and_faces().trajectory_digest()
            || m.departure_side() != self.departure_side
        {
            return Err(FitError3::MotionMismatch);
        }
        Ok(())
    }
    pub fn field(&self) -> &SharedFaceCurl3 {
        &self.field
    }
    pub fn apply(
        &self,
        g: &SupportedGeometry3,
        m: &PrescribedPolygonRates3,
        a: &[Vec3],
    ) -> Result<Vec<Vec3>, FitError3> {
        self.check(g, m)?;
        self.map(a, false)
    }
    pub fn transpose(
        &self,
        g: &SupportedGeometry3,
        m: &PrescribedPolygonRates3,
        b: &[Vec3],
    ) -> Result<Vec<Vec3>, FitError3> {
        self.check(g, m)?;
        self.map(b, true)
    }
    fn check_values(&self, input: &[Vec3]) -> Result<(), FitError3> {
        if input.len() != self.rows.len() || input.iter().flatten().any(|x| !x.is_finite()) {
            Err(FitError3::InvalidSample)
        } else {
            Ok(())
        }
    }
    fn apply_row(&self, i: usize, input: &[Vec3]) -> Result<Vec3, FitError3> {
        let mut value = [0.; 3];
        for (&j, &g) in &self.rows[i] {
            for (sum, term) in value.iter_mut().zip(cross(g, input[j])) {
                *sum += term;
            }
        }
        if value.iter().all(|v| v.is_finite()) {
            Ok(value)
        } else {
            Err(FitError3::NonFinite)
        }
    }
    fn transpose_row(&self, i: usize, input: &[Vec3]) -> super::scatter::Contributions {
        self.rows[i]
            .iter()
            .map(|(&j, &g)| (j, cross(input[i], g)))
            .collect()
    }
    fn map(&self, input: &[Vec3], transpose: bool) -> Result<Vec<Vec3>, FitError3> {
        self.check_values(input)?;
        if transpose {
            super::scatter::local(input.len(), input.len(), |i| {
                Ok(self.transpose_row(i, input))
            })
        } else {
            moving_mesh::parallel::map(input.len(), |i| self.apply_row(i, input))
                .into_iter()
                .collect()
        }
    }
    pub fn apply_on<L: moving_mesh::parallel::layout::Layout>(
        &self,
        g: &SupportedGeometry3,
        m: &PrescribedPolygonRates3,
        input: &[Vec3],
        partition: &moving_mesh::parallel::partition::Partition,
        layout: &L,
    ) -> Result<Vec<Vec3>, String> {
        let owners = self.operator_owners(g, m, input, partition, layout)?;
        layout.rows(&owners, |i| {
            self.apply_row(i, input).map_err(|e| e.to_string())
        })
    }
    /// Gather moving-curl values only for the output writer.
    pub fn apply_to_root<L: moving_mesh::parallel::layout::Layout>(
        &self,
        g: &SupportedGeometry3,
        m: &PrescribedPolygonRates3,
        input: &[Vec3],
        partition: &moving_mesh::parallel::partition::Partition,
        layout: &L,
    ) -> Result<Option<Vec<Vec3>>, String> {
        let owners = self.operator_owners(g, m, input, partition, layout)?;
        layout.rows_to_root("moving-curl-output", &owners, |i| {
            self.apply_row(i, input).map_err(|e| e.to_string())
        })
    }
    pub fn transpose_on<L: moving_mesh::parallel::layout::Layout>(
        &self,
        g: &SupportedGeometry3,
        m: &PrescribedPolygonRates3,
        input: &[Vec3],
        partition: &moving_mesh::parallel::partition::Partition,
        layout: &L,
    ) -> Result<Vec<Vec3>, String> {
        let owners = self.operator_owners(g, m, input, partition, layout)?;
        super::scatter::ranked(input.len(), &owners, layout, |i| {
            Ok(self.transpose_row(i, input))
        })
    }
    /// Gather and accumulate the moving-curl adjoint only on the output rank.
    pub fn transpose_to_root<L: moving_mesh::parallel::layout::Layout>(
        &self,
        g: &SupportedGeometry3,
        m: &PrescribedPolygonRates3,
        input: &[Vec3],
        partition: &moving_mesh::parallel::partition::Partition,
        layout: &L,
    ) -> Result<Option<Vec<Vec3>>, String> {
        let owners = self.operator_owners(g, m, input, partition, layout)?;
        super::scatter::ranked_to_root(input.len(), &owners, layout, |i| {
            Ok(self.transpose_row(i, input))
        })
    }
    fn operator_owners<L: moving_mesh::parallel::layout::Layout>(
        &self,
        g: &SupportedGeometry3,
        m: &PrescribedPolygonRates3,
        input: &[Vec3],
        partition: &moving_mesh::parallel::partition::Partition,
        layout: &L,
    ) -> Result<Vec<usize>, String> {
        self.check(g, m)
            .and_then(|()| self.check_values(input))
            .map_err(|e| e.to_string())?;
        if partition.ranks() != layout.ranks() {
            return Err("different moving curl partition".into());
        }
        self.field.cell_owners(partition)
    }
}
