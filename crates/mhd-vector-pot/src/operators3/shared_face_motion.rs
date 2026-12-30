//! Fixed-sample derivative of the shared-face cell-average curl (F5–F9).
use super::{
    SharedFaceCurl3, cross,
    row::{Row, union},
    sub,
};
use moving_mesh::parallel::peers::{self, Words, noted};
use moving_mesh::three_d::{
    CartesianDeparture3, DepartureSide3, GeometryEpoch3, PrescribedPolygonRates3,
    SupportedGeometry3, Tensor3, ValidatedGeometry3, Vec3, fit::FitError3,
    operator_mesh::MetricRadius3,
};
use std::{collections::BTreeMap, num::NonZeroUsize, ops::Range, sync::Arc};

/// Faces whose weights and rates are stored at one time.
const FACE_BATCH: NonZeroUsize = NonZeroUsize::new(4096).unwrap();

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

/// A matrix row as words: its length, then source and weights.
pub(crate) fn write_row(row: &Row<Vec3>, out: &mut Vec<f64>) {
    out.push(row.len() as f64);
    for (&source, &[x, y, z]) in row.iter() {
        out.extend([source as f64, x, y, z]);
    }
}

pub(crate) fn read_row(words: &mut Words<'_>) -> Option<Row<Vec3>> {
    let count = words.index()?;
    let entries = words.take(4 * count)?.as_chunks::<4>().0.iter();
    Some(
        entries
            .map(|e| (e[0] as usize, [e[1], e[2], e[3]]))
            .collect(),
    )
}

fn slot(targets: Option<&[usize]>, i: usize) -> Option<usize> {
    match targets {
        Some(ids) => ids.binary_search(&i).ok(),
        None => Some(i),
    }
}

pub struct MovingSharedFaceCurl3 {
    epoch: GeometryEpoch3,
    trajectory: [u8; 32],
    field: Arc<SharedFaceCurl3>,
    rows: Vec<Row<Vec3>>,
    departure_side: Option<DepartureSide3>,
    targets: Option<Vec<usize>>,
    /// Among peers the rows are those of this range of cells.
    own: Option<Range<usize>>,
    sample_work: Option<[usize; 6]>,
}
impl MovingSharedFaceCurl3 {
    pub fn assemble(
        s: &SupportedGeometry3,
        motion: &PrescribedPolygonRates3,
    ) -> Result<Self, FitError3> {
        Self::assemble_with(s, motion, None, SharedFaceCurl3::from_validated, None)
    }

    /// Differentiate the metric-supported face map through its smooth weight.
    pub fn assemble_metric(
        s: &SupportedGeometry3,
        motion: &PrescribedPolygonRates3,
    ) -> Result<Self, FitError3> {
        Self::assemble_with(
            s,
            motion,
            None,
            SharedFaceCurl3::from_validated_metric,
            None,
        )
    }

    /// Full metric-supported derivative at the specified one-sided limit.
    /// The new line contacts enter via their unnormalized oriented moments.
    pub fn assemble_cartesian_departure(
        support: &SupportedGeometry3,
        motion: &PrescribedPolygonRates3,
        departure: &CartesianDeparture3,
    ) -> Result<Self, FitError3> {
        Self::assemble_for(
            support,
            motion,
            Some(MetricRadius3::FourWidths),
            Some(departure),
            None,
        )
    }

    /// Only the spatial map is independent of the prescribed velocities.
    /// A parent with local rows, a one-sided departure or a different
    /// geometry must take the original assembly path.
    pub(crate) fn redifferentiate(
        &self,
        support: &SupportedGeometry3,
        motion: &PrescribedPolygonRates3,
    ) -> Result<Self, FitError3> {
        if self.epoch != support.geometry().epoch()
            || self.targets.is_some()
            || self.field.targets().is_some()
            || self.departure_side.is_some()
            || support.support_ordinals().is_some()
        {
            return Err(FitError3::MotionMismatch);
        }
        Self::assemble_with(support, motion, None, |_| Ok(Arc::clone(&self.field)), None)
    }

    /// The selected quadratic map is built from this support before entry.
    pub(crate) fn assemble_local(
        support: &SupportedGeometry3,
        motion: &PrescribedPolygonRates3,
        targets: &[usize],
        field: impl Into<Arc<SharedFaceCurl3>>,
    ) -> Result<Self, FitError3> {
        let field = field.into();
        if field.targets() != Some(targets) {
            return Err(FitError3::InvalidSample);
        }
        Self::assemble_with(support, motion, None, |_| Ok(field), Some(targets))
    }

    /// The field fit remains common. Restrict only the geometric derivative
    /// on a transient mixed-clock epoch. A restricted map cannot be applied
    /// as a full operator, even for an empty or accidentally complete cut.
    pub(crate) fn assemble_for(
        support: &SupportedGeometry3,
        motion: &PrescribedPolygonRates3,
        radius: Option<MetricRadius3>,
        departure: Option<&CartesianDeparture3>,
        targets: Option<&[usize]>,
    ) -> Result<Self, FitError3> {
        let build = |g: &ValidatedGeometry3| match radius {
            Some(r) => SharedFaceCurl3::from_validated_metric_radius(g, r),
            None => SharedFaceCurl3::from_validated(g),
        };
        let Some(departure) = departure else {
            return Self::assemble_with(support, motion, None, build, targets);
        };
        let g = support.geometry();
        if radius.is_none()
            || departure.motion().epoch() != g.epoch()
            || departure.motion().trajectory_digest()
                != motion.cells_and_faces().trajectory_digest()
        {
            return Err(FitError3::MotionMismatch);
        }
        let mut map = Self::assemble_with(support, motion, Some(departure.side()), build, targets)?;
        let shared = map.own.is_some();
        let added = map.add_births(g, departure, targets);
        // All peers have to take the same path after an error.
        if shared && !peers::agree(added.is_ok()) {
            return Err(added.err().unwrap_or(FitError3::NonFinite));
        }
        added?;
        Ok(map)
    }

    fn add_births(
        &mut self,
        g: &ValidatedGeometry3,
        departure: &CartesianDeparture3,
        targets: Option<&[usize]>,
    ) -> Result<(), FitError3> {
        let own = self.own.clone();
        let slot = |i: usize| match &own {
            Some(own) => own.contains(&i).then(|| i - own.start),
            None => slot(targets, i),
        };
        for birth in departure
            .faces()
            .values()
            .filter(|f| !f.positive_at_epoch && f.left != f.right)
        {
            let l = birth.left;
            let r = birth.right;
            if slot(l).is_none() && slot(r).is_none() {
                continue;
            }
            let c_left = g.cells()[l].centroid_offset;
            let c_right = std::array::from_fn(|k| {
                birth.generator_displacement[k] + g.cells()[r].centroid_offset[k]
            });
            let mut weights = BTreeMap::<usize, Vec3>::new();
            for (i, center) in [(l, c_left), (r, c_right)] {
                let fit = self.field.fit(i)?;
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
                let Some(local) = slot(i) else {
                    continue;
                };
                let inverse = sign / g.cells()[i].volume;
                let terms = weights.iter().map(|(&owner, weight)| (owner, weight));
                self.rows[local].merge(terms, |sum, weight| {
                    for (v, w) in sum.iter_mut().zip(weight) {
                        *v += inverse * w;
                    }
                });
            }
        }
        if self
            .rows
            .iter()
            .flat_map(|r| r.values().flatten())
            .any(|x| !x.is_finite())
        {
            return Err(FitError3::NonFinite);
        }
        Ok(())
    }

    /// The rows of all cells, or of the own cells among peers.
    fn assemble_with<F: Into<Arc<SharedFaceCurl3>>>(
        s: &SupportedGeometry3,
        motion: &PrescribedPolygonRates3,
        departure_side: Option<DepartureSide3>,
        field_at: impl FnOnce(&ValidatedGeometry3) -> Result<F, FitError3>,
        targets: Option<&[usize]>,
    ) -> Result<Self, FitError3> {
        let near = s.geometry().near().is_some();
        let field = noted("quadratic fits", || field_at(s.geometry()));
        if near && !peers::agree(field.is_ok()) {
            return Err(field.err().unwrap_or(FitError3::InvalidSample));
        }
        let field: Arc<SharedFaceCurl3> = field?.into();
        let assemble = |targets: Option<&[usize]>| {
            Self::assemble_rows(s, motion, departure_side, Arc::clone(&field), targets)
        };
        let peers = peers::current().filter(|p| {
            p.size() > 1 && targets.is_none() && field.targets().is_none() && !field.owner_slopes()
        });
        if let Some(peers) = peers {
            let count = field.mesh().cell_count();
            let own: Vec<_> = peers::range(peers.rank(), peers.size(), count).collect();
            let mine = assemble(Some(&own)).ok();
            if peers::agree(mine.is_some()) {
                let mut op = mine.expect("agreed rows");
                op.targets = None;
                op.own = Some(peers::range(peers.rank(), peers.size(), count));
                return Ok(op);
            }
        }
        if near {
            return Err(FitError3::InvalidSample);
        }
        assemble(targets)
    }

    fn assemble_rows(
        s: &SupportedGeometry3,
        motion: &PrescribedPolygonRates3,
        departure_side: Option<DepartureSide3>,
        field: Arc<SharedFaceCurl3>,
        targets: Option<&[usize]>,
    ) -> Result<Self, FitError3> {
        let g = s.geometry();
        let rates = motion.cells_and_faces();
        if motion.epoch() != g.epoch() || motion.departure_side() != departure_side {
            return Err(FitError3::MotionMismatch);
        }
        if targets.is_some_and(|ids| {
            ids.windows(2).any(|p| p[0] >= p[1])
                || ids.last().is_some_and(|&i| i >= g.cells().len())
        }) {
            return Err(FitError3::InvalidSample);
        }
        let mesh = field.mesh();
        let count = mesh.cell_count();
        let cell = |i: usize| {
            let h = g.cell_ref(i).map_err(|_| FitError3::InvalidSample)?;
            rates.cell(h).map_err(|_| FitError3::MotionMismatch)
        };
        let mut rows = vec![Row::<Vec3>::default(); targets.map_or(count, <[usize]>::len)];
        // Limiter neighbours and remote flux traces can have static fits
        // without contributing a time derivative on this rank.
        let relative = |i: usize| -> Result<Vec<Vec3>, FitError3> {
            let f = field.fit(i)?;
            let velocity = cell(i)?.centroid_velocity;
            f.owners
                .iter()
                .map(|&owner| Ok(sub(cell(owner)?.centroid_velocity, velocity)))
                .collect()
        };
        let local = field.owner_slopes();
        let velocities =
            if local {
                Vec::new()
            } else {
                // Both cells of a face enter its rate.
                let mut needed = vec![targets.is_none(); count];
                if targets.is_some() {
                    for ends in mesh.face_endpoints() {
                        let right = ends.right.ok_or(FitError3::UnsupportedBoundary)?;
                        let pair = [ends.left, right];
                        if pair.iter().any(|&i| slot(targets, i).is_some()) {
                            for i in pair {
                                needed[i] = true;
                            }
                        }
                    }
                }
                // Hand out only the cells with work. Among peers they are a small
                // part of all cells, and the team would split the full range into
                // pieces so uneven that one member gets most of the fits.
                let wanted: Vec<_> = (0..count)
                    .filter(|&i| needed[i] && (!rates.is_restricted() || field.donor(i)))
                    .collect();
                let found =
                    moving_mesh::parallel::map_indexed(wanted.len(), NonZeroUsize::MIN, |k| {
                        match field.local_fit(wanted[k]) {
                            Some(_) => relative(wanted[k]),
                            None => Ok(Vec::new()),
                        }
                    });
                let mut velocities = vec![Vec::new(); count];
                for (&i, found) in wanted.iter().zip(found) {
                    velocities[i] = found?;
                }
                velocities
            };
        // A sample's displacement, velocity, polynomial and weight rates
        // are independent of the evaluation face. Bound their lifetime to
        // a contiguous group of local moments and preserve accumulation order.
        let faces = if local {
            field.moment_count()
        } else {
            mesh.face_count()
        };
        let mut work = [faces, 0, 0, 0, 0, 0];
        let width = if local { 128 } else { faces.max(1) };
        for start in (0..faces).step_by(width) {
            let len = width.min(faces - start);
            let ordinal = |k| {
                if local {
                    field.moment_face(start + k)
                } else {
                    start + k
                }
            };
            let mut ids = Vec::new();
            if local {
                for k in 0..len {
                    let ends = mesh.endpoints_at(ordinal(k));
                    let right = ends.right.ok_or(FitError3::UnsupportedBoundary)?;
                    if ends.left == right {
                        continue;
                    }
                    for i in [ends.left, right] {
                        ids.push(i);
                        work[1] += 1;
                        work[3] += field.fit(i)?.owners.len();
                    }
                }
                ids.sort_unstable();
                ids.dedup();
            }
            let prepared =
                moving_mesh::parallel::map_indexed(ids.len(), std::num::NonZeroUsize::MIN, |k| {
                    let i = ids[k];
                    field.fit(i)?.fit.quadratic_sample_rates(
                        &relative(i)?,
                        cell(i)?.volume_rate / mesh.cell_at(i).volume,
                    )
                })
                .into_iter()
                .collect::<Result<Vec<_>, _>>()?;
            let mut live = 0;
            for &i in &ids {
                live += field.fit(i)?.owners.len();
            }
            work[2] += ids.len();
            work[4] += live;
            work[5] = work[5].max(live);
            moving_mesh::parallel::accumulate_ordered(
                &mut rows,
                len,
                FACE_BATCH,
                |k| {
                    let j = ordinal(k);
                    let ends = mesh.endpoints_at(j);
                    let l = ends.left;
                    let r = ends.right.ok_or(FitError3::UnsupportedBoundary)?;
                    if l == r || (slot(targets, l).is_none() && slot(targets, r).is_none()) {
                        return Ok(None);
                    }
                    let f = &mesh.face_at(j);
                    let h = g.face_ref(j).map_err(|_| FitError3::InvalidSample)?;
                    let rate = motion.face(h).map_err(|_| FitError3::MotionMismatch)?;
                    let weights = field.face_row(j)?;
                    let sides = field.sides(j)?;
                    // The weights and their rates have the same columns.
                    let lists = [field.fit(sides[0].0)?, field.fit(sides[1].0)?];
                    let (_, places) = union(lists.map(|f| &f.owners[..]));
                    let mut wdot = vec![0.; weights.len()];
                    for (((i, b), places), center) in sides
                        .into_iter()
                        .zip(places)
                        .zip([mesh.cell_at(l).centroid, mesh.lifted(r, f.right_image)])
                    {
                        let fit = field.fit(i)?;
                        let db = basis_rate(
                            sub(f.centroid, center),
                            sub(rate.centroid_velocity, cell(i)?.centroid_velocity),
                            &rate.covariance_rate,
                        );
                        let dw = if local {
                            let k = ids
                                .binary_search(&i)
                                .map_err(|_| FitError3::InvalidSample)?;
                            prepared[k].evaluate(b, db)?
                        } else {
                            fit.fit.quadratic_evaluation_weight_rate(
                                &velocities[i],
                                cell(i)?.volume_rate / mesh.cell_at(i).volume,
                                b,
                                db,
                            )?
                        };
                        let base = places[0];
                        for (place, v) in places.into_iter().zip(dw) {
                            if base != place {
                                wdot[place] += 0.5 * v;
                                wdot[base] -= 0.5 * v;
                            }
                        }
                    }
                    Ok::<_, FitError3>(Some((weights, wdot, rate.area_vector_rate)))
                },
                |k, computed| {
                    let ends = mesh.endpoints_at(ordinal(k));
                    [Some(ends.left), ends.right]
                        .map(|end| computed.as_ref().and(end).and_then(|i| slot(targets, i)))
                },
                |k, computed, local, row| {
                    let Some((weights, wdot, area_vector_rate)) = computed else {
                        return Ok(());
                    };
                    let f = &mesh.face_at(ordinal(k));
                    let r = f.right.expect("validated periodic face");
                    let (target, sign) = if slot(targets, f.left) == Some(local) {
                        (f.left, 1.)
                    } else {
                        (r, -1.)
                    };
                    let vol = mesh.cell_at(target).volume;
                    let dilation = cell(target)?.volume_rate / vol;
                    let terms = weights.iter().zip(wdot);
                    row.merge(
                        terms.map(|((&owner, w), dw)| (owner, (w, dw))),
                        |sum, (w, dw)| {
                            for (k, b) in sum.iter_mut().enumerate() {
                                *b += sign / vol
                                    * (area_vector_rate[k] * w
                                        + f.area * f.normal[k] * (dw - dilation * w));
                            }
                        },
                    );
                    Ok::<(), FitError3>(())
                },
            )?;
        }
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
            targets: targets.map(<[usize]>::to_vec),
            own: None,
            sample_work: local.then_some(work),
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
    /// Borrow one checked motion row without materializing the other owners.
    pub(crate) fn motion_row(
        &self,
        g: &SupportedGeometry3,
        m: &PrescribedPolygonRates3,
        i: usize,
    ) -> Result<&Row<Vec3>, FitError3> {
        self.check(g, m)?;
        let index = match &self.own {
            Some(own) => own.contains(&i).then(|| i - own.start),
            None => slot(self.targets.as_deref(), i),
        };
        index
            .and_then(|k| self.rows.get(k))
            .ok_or(FitError3::InvalidSample)
    }
    pub(crate) fn sample_work(&self) -> Option<[usize; 6]> {
        self.sample_work
    }

    pub(crate) fn shared_field(&self) -> &Arc<SharedFaceCurl3> {
        &self.field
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
    pub(crate) fn restricted_rows(&self) -> Option<usize> {
        self.targets.as_ref().map(Vec::len)
    }

    /// One synchronized derivative row. The compact path preserves the
    /// global coefficient order and checks every referenced sample.
    pub(crate) fn apply_owned_row(
        &self,
        g: &SupportedGeometry3,
        m: &PrescribedPolygonRates3,
        input: &[Vec3],
        slots: Option<&[usize]>,
        i: usize,
    ) -> Result<Vec3, FitError3> {
        self.check(g, m)?;
        // A restricted static fit is only valid on the owner-column route
        // with an explicit ordinal-to-sample map. assemble_local has already
        // matched the derivative and physical targets.
        if (self.field.targets().is_some() && (!self.field.owner_columns() || slots.is_none()))
            || slots.map_or(input.len(), <[usize]>::len) != self.field.mesh().cell_count()
        {
            return Err(FitError3::InvalidSample);
        }
        let row = slot(self.targets.as_deref(), i)
            .filter(|&j| j < self.rows.len() && self.own.is_none())
            .ok_or(FitError3::InvalidSample)?;
        self.apply_row(row, input, slots)
    }

    pub(crate) fn apply_for(
        &self,
        g: &SupportedGeometry3,
        m: &PrescribedPolygonRates3,
        input: &[Vec3],
        slots: Option<&[usize]>,
        ids: &[usize],
    ) -> Result<Vec<Vec3>, FitError3> {
        self.check(g, m)?;
        if self.targets.as_deref() != Some(ids)
            || slots.map_or(input.len(), <[usize]>::len) != self.field.mesh().cell_count()
            || input.iter().flatten().any(|x| !x.is_finite())
        {
            return Err(FitError3::InvalidSample);
        }
        moving_mesh::parallel::map(ids.len(), |i| self.apply_row(i, input, slots))
            .into_iter()
            .collect()
    }
    fn check_values(&self, input: &[Vec3]) -> Result<(), FitError3> {
        if self.targets.is_some()
            || input.len() != self.field.mesh().cell_count()
            || input.iter().flatten().any(|x| !x.is_finite())
        {
            Err(FitError3::InvalidSample)
        } else {
            Ok(())
        }
    }
    fn apply_row(
        &self,
        i: usize,
        input: &[Vec3],
        slots: Option<&[usize]>,
    ) -> Result<Vec3, FitError3> {
        let mut value = [0.; 3];
        for (&j, &g) in self.rows[i].iter() {
            let slot = slots.map_or(j, |s| s[j]);
            let sample = *input.get(slot).ok_or(FitError3::InvalidSample)?;
            for (sum, term) in value.iter_mut().zip(cross(g, sample)) {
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
        if let Some(own) = &self.own {
            // Only the peers together have all rows. Their transpose is not
            // needed.
            let peers = peers::current()
                .filter(|p| !transpose && *own == peers::range(p.rank(), p.size(), input.len()));
            let peers = peers.ok_or(FitError3::InvalidSample)?;
            let mine = moving_mesh::parallel::map(own.len(), |k| self.apply_row(k, input, None))
                .into_iter()
                .collect::<Result<Vec<_>, _>>();
            return peers::share_rows(
                &*peers,
                input.len(),
                mine.ok(),
                |v, out| out.extend(v),
                |words| words.floats(),
            )
            .ok_or(FitError3::NonFinite);
        }
        if transpose {
            super::scatter::local(input.len(), input.len(), |i| {
                Ok(self.transpose_row(i, input))
            })
        } else {
            moving_mesh::parallel::map(input.len(), |i| self.apply_row(i, input, None))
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
        self.check(g, m)
            .and_then(|()| self.check_values(input))
            .map_err(|e| e.to_string())?;
        if self.own.is_some() {
            return Err("the peers hold separate rows".into());
        }
        if partition.ranks() != layout.ranks() {
            return Err("different moving curl partition".into());
        }
        let owners = self.field.cell_owners(partition)?;
        layout.rows(&owners, |i| {
            self.apply_row(i, input, None).map_err(|e| e.to_string())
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
        self.check(g, m)
            .and_then(|()| self.check_values(input))
            .map_err(|e| e.to_string())?;
        if self.own.is_some() {
            return Err("the peers hold separate rows".into());
        }
        if partition.ranks() != layout.ranks() {
            return Err("different moving curl partition".into());
        }
        let owners = self.field.cell_owners(partition)?;
        super::scatter::ranked(input.len(), &owners, layout, |i| {
            Ok(self.transpose_row(i, input))
        })
    }
}
