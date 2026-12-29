use super::clip::{self, Budget, Plane};
use super::exact::{D, Point, dot as exact_dot};
use super::moments::{self, FaceIntegral, Sum};
use super::*;
use galaxy_types::CellId;
use rayon::prelude::*;
use std::cmp::Ordering;
use std::collections::BTreeMap;
use std::sync::{
    Arc,
    atomic::{AtomicU64, Ordering as AtomicOrdering},
};

type Result<T> = std::result::Result<T, GeometryError3>;
static NEXT_EPOCH: AtomicU64 = AtomicU64::new(1);

/// Independent all-pairs, serial reference; no search tree or external backend.
/// Hard bounds are rejections, never a change of the geometry problem.
pub struct HalfSpaceOracle3;

#[derive(Clone, Copy)]
struct SupportCut<'a> {
    owners: &'a [usize],
    rank: usize,
}
impl SupportCut<'_> {
    fn incident(self, left: usize, right: usize) -> bool {
        self.owners[left] == self.rank || self.owners[right] == self.rank
    }
}

#[derive(Clone)]
struct RawFace {
    owner: usize,
    plane: Plane,
    points: Vec<Arc<Point>>,
    integral: FaceIntegral,
    support: FaceVertexSupports3,
}

fn vector_sub(a: &[D; 3], b: &[D; 3]) -> Result<[D; 3]> {
    Ok([a[0].sub(&b[0])?, a[1].sub(&b[1])?, a[2].sub(&b[2])?])
}

pub(super) fn separation(
    left: Generator3,
    right: Generator3,
    image: Image3,
    width: &[D; 3],
) -> Result<[D; 3]> {
    let mut d = vector_sub(
        &left.position.map(D::from_f64),
        &right.position.map(D::from_f64),
    )?;
    for a in 0..3 {
        // This backend only constructs wrapped shifts -1,0,1, exactly encoded.
        if !(-1..=1).contains(&image.0[a]) {
            return Err(GeometryError3::ImageOverflow);
        }
        d[a] = width[a].mul(&D::from_f64(image.0[a] as f64))?.sub(&d[a])?;
    }
    Ok(d)
}

/// Recover the right chart shift for a face whose right cell is remote.
/// Use the exact same wrapped separation and rounding as the clip assembly.
pub(super) fn right_shift(
    left: Generator3,
    right: Generator3,
    image: Image3,
    width: Vec3,
) -> Result<Vec3> {
    assembly::chart_translation(separation(left, right, image, &width.map(D::from_f64))?)
}

pub(super) fn key(left: Generator3, right: Generator3, wrapped: Image3) -> Result<(FaceKey3, i8)> {
    lifted_face_key(
        left.id,
        right.id,
        wrapped.trajectory(left.winding, right.winding)?,
    )
}

fn lifted_face_key(left: CellId, right: CellId, image: Image3) -> Result<(FaceKey3, i8)> {
    let positive = image.0.iter().find(|v| **v != 0).is_some_and(|v| *v > 0);
    if left == right && image == Image3::ZERO {
        return Err(GeometryError3::InvalidTopology("zero self-image"));
    }
    let forward = left < right || (left == right && positive);
    Ok(if forward {
        (
            FaceKey3::Interior {
                lo: left,
                hi: right,
                hi_image: image,
            },
            1,
        )
    } else {
        (
            FaceKey3::Interior {
                lo: right,
                hi: left,
                hi_image: image.checked_neg()?,
            },
            -1,
        )
    })
}

fn bisector(
    left: Generator3,
    right: Generator3,
    neighbour: usize,
    image: Image3,
    width: &[D; 3],
) -> Result<Plane> {
    let n = separation(left, right, image, width)?;
    let h = exact_dot(&n, &n)?.half();
    plane_from_bisector(left, right, neighbour, image, n, h)
}

fn plane_from_bisector(
    left: Generator3,
    right: Generator3,
    neighbour: usize,
    image: Image3,
    n: [D; 3],
    h: D,
) -> Result<Plane> {
    if h.sign() == 0 {
        return Err(GeometryError3::CoincidentGenerators {
            first: left.id,
            second: right.id,
        });
    }
    let (key, sign) = key(left, right, image)?;
    Ok(Plane {
        n,
        h,
        key,
        sign,
        neighbour: Some(neighbour),
        wrapped_image: image,
    })
}

fn box_planes(
    owner: usize,
    generators: &[Generator3],
    domain: Domain3,
    width: &[D; 3],
) -> Result<Vec<Plane>> {
    box_planes_for(owner, generators[owner], domain, width)
}

fn box_planes_for(
    owner: usize,
    generator: Generator3,
    domain: Domain3,
    width: &[D; 3],
) -> Result<Vec<Plane>> {
    let position = generator.position.map(D::from_f64);
    let anchor = domain.anchor.map(D::from_f64);
    let mut planes = Vec::new();
    // Six starting planes in axis/side order; periodic ones are real self planes.
    for axis in 0..3 {
        for side in 0..2 {
            if domain.boundary == Boundary3::Periodic {
                let mut image = [0; 3];
                image[axis] = if side == 0 { -1 } else { 1 };
                let mut plane = bisector(generator, generator, owner, Image3(image), width)?;
                plane.n = [D::zero(), D::zero(), D::zero()];
                plane.n[axis] = D::from_f64(if side == 0 { -1.0 } else { 1.0 });
                plane.h = width[axis].half();
                planes.push(plane);
            } else {
                let mut n = [D::zero(), D::zero(), D::zero()];
                n[axis] = D::from_f64(if side == 0 { -1.0 } else { 1.0 });
                let h = if side == 0 {
                    position[axis].sub(&anchor[axis])?
                } else {
                    anchor[axis].add(&width[axis])?.sub(&position[axis])?
                };
                planes.push(Plane {
                    n,
                    h,
                    key: FaceKey3::Boundary {
                        cell: generator.id,
                        patch: BoundaryPatch3((2 * axis + side) as u8),
                    },
                    sign: 1,
                    neighbour: None,
                    wrapped_image: Image3::ZERO,
                });
            }
        }
    }
    Ok(planes)
}

fn constraints(
    owner: usize,
    generators: &[Generator3],
    domain: Domain3,
    width: &[D; 3],
) -> Result<Vec<Plane>> {
    let generator = generators[owner];
    let mut planes = box_planes(owner, generators, domain, width)?;
    for (neighbour, other) in generators.iter().copied().enumerate() {
        if domain.boundary == Boundary3::Bounded {
            if owner != neighbour {
                planes.push(bisector(generator, other, neighbour, Image3::ZERO, width)?);
            }
        } else {
            for x in -1_i64..=1 {
                for y in -1_i64..=1 {
                    for z in -1_i64..=1 {
                        let image = Image3([x, y, z]);
                        let nonzero = image.0.iter().filter(|v| **v != 0).count();
                        if owner == neighbour && nonzero <= 1 {
                            continue;
                        } // already six initial self planes
                        planes.push(bisector(generator, other, neighbour, image, width)?);
                    }
                }
            }
        }
    }
    Ok(planes)
}

// Axis-aligned bisectors can bound the cell even for a partially aligned cloud.
// A strictly distant bisector cannot touch this bounding box.
fn exclude_distant_planes(planes: Vec<Plane>) -> Result<Vec<Plane>> {
    let mut bounds: [D; 6] = std::array::from_fn(|index| planes[index].h.clone());
    let mut tightened = false;
    for p in &planes[6..] {
        let mut nonzero =
            p.n.iter()
                .enumerate()
                .filter(|(_, value)| value.sign() != 0);
        let Some((axis, component)) = nonzero.next() else {
            continue;
        };
        if nonzero.next().is_some() {
            continue;
        }
        // A generator bisector has normal d and offset |d|²/2.
        let positive = component.sign() > 0;
        let index = 2 * axis + usize::from(positive);
        let distance = if positive {
            component.half()
        } else {
            component.neg().half()
        };
        if distance.cmp(&bounds[index])? == Ordering::Less {
            bounds[index] = distance;
            tightened = true;
        }
    }
    if !tightened {
        return Ok(planes);
    }
    let mut radius_squared = D::zero();
    for pair in bounds.as_chunks::<2>().0 {
        let max = if pair[0].cmp(&pair[1])? == Ordering::Greater {
            &pair[0]
        } else {
            &pair[1]
        };
        radius_squared = radius_squared.add(&max.mul(max)?)?;
    }
    // Inside this box, |x|² <= R². A bisector at distance |d|/2 strictly
    // beyond R cannot cut or touch the final cell. Equality is retained.
    let twice_radius_squared = radius_squared.add(&radius_squared)?;
    let mut kept = Vec::with_capacity(planes.len());
    for (index, p) in planes.into_iter().enumerate() {
        if index < 6 || p.h.cmp(&twice_radius_squared)? != Ordering::Greater {
            kept.push(p);
        }
    }
    Ok(kept)
}

fn inputs(domain: Domain3, input: &[Generator3]) -> Result<Vec<Generator3>> {
    checked_inputs(domain, input, HalfSpaceOracle3::MAX_GENERATORS)
}

fn checked_inputs(domain: Domain3, input: &[Generator3], limit: usize) -> Result<Vec<Generator3>> {
    if !domain.anchor.iter().all(|v| v.is_finite())
        || !domain.width.iter().all(|v| v.is_finite() && *v > 0.0)
    {
        return Err(GeometryError3::InvalidDomain);
    }
    for a in 0..3 {
        if !(domain.anchor[a] + domain.width[a]).is_finite()
            || domain.anchor[a] + domain.width[a] <= domain.anchor[a]
        {
            return Err(GeometryError3::InvalidDomain);
        }
    }
    if input.is_empty() {
        return Err(GeometryError3::EmptyCatalog);
    }
    if input.len() > limit {
        return Err(GeometryError3::TooManyGenerators {
            count: input.len(),
            limit,
        });
    }
    let mut sorted = input.to_vec();
    sorted.sort_by_key(|g| g.id);
    let check = |i: usize| -> Result<()> {
        let generator = &sorted[i];
        if i != 0 && sorted[i - 1].id == generator.id {
            return Err(GeometryError3::DuplicateId { id: generator.id });
        }
        if !generator.position.iter().all(|v| v.is_finite()) {
            return Err(GeometryError3::NonFiniteGenerator { id: generator.id });
        }
        if domain.boundary == Boundary3::Bounded && generator.winding != Image3::ZERO {
            return Err(GeometryError3::BoundedWinding { id: generator.id });
        }
        for a in 0..3 {
            let position = D::from_f64(generator.position[a]);
            let low = D::from_f64(domain.anchor[a]);
            let high = low.add(&D::from_f64(domain.width[a]))?;
            let lower = position.cmp(&low)?;
            let upper = position.cmp(&high)?;
            if lower == Ordering::Less
                || upper != Ordering::Less
                || (domain.boundary == Boundary3::Bounded && lower == Ordering::Equal)
            {
                return Err(GeometryError3::GeneratorOutside { id: generator.id });
            }
        }
        Ok(())
    };
    let point = |g: &Generator3| g.position.map(|x| if x == 0.0 { 0 } else { x.to_bits() });
    let grain = std::num::NonZeroUsize::new(256).expect("positive");
    let checks = crate::parallel::map_indexed(sorted.len(), grain, |i| check(i).is_ok());
    if checks.into_iter().all(|fine| fine) {
        let mut points: Vec<_> = sorted.iter().map(point).collect();
        points.sort_unstable();
        if points.windows(2).all(|pair| pair[0] != pair[1]) {
            return Ok(sorted);
        }
    }
    // Report the first error in the order of the identifiers.
    let mut occupied = BTreeMap::new();
    for (i, generator) in sorted.iter().enumerate() {
        check(i)?;
        if let Some(first) = occupied.insert(point(generator), generator.id) {
            return Err(GeometryError3::CoincidentGenerators {
                first,
                second: generator.id,
            });
        }
    }
    Ok(sorted)
}

fn paired(left: &RawFace, right: &RawFace, displacement: &[D; 3], length: f64) -> Result<()> {
    let fail = || GeometryError3::FaceMismatch {
        key: left.plane.key,
    };
    // Independent owner clips must trace the same directed edges in reverse
    // after lifting to the left chart. Convex hulls may start at different vertices.
    let n = left.points.len();
    if n < 3 || n != right.points.len() {
        return Err(fail());
    }
    let first = right.points[0].translated(displacement)?;
    let mut pivot = None;
    for (index, vertex) in left.points.iter().enumerate() {
        if vertex.same(&first)? {
            pivot = Some(index);
            break;
        }
    }
    let pivot = pivot.ok_or_else(fail)?;
    for (j, vertex) in right.points.iter().enumerate().skip(1) {
        if !left.points[(pivot + n - j) % n].same(&vertex.translated(displacement)?)? {
            return Err(fail());
        }
    }
    let l = &left.integral;
    let r = &right.integral;
    let d = Point {
        numerator: displacement.clone(),
        denominator: D::one(),
    }
    .scaled_f64(&D::one())?;
    if (l.area / r.area - 1.0).abs() > 1e-10
        || moments::norm(moments::add(l.normal, r.normal)) > 1e-10
        || moments::norm(moments::sub(l.centroid, moments::add(r.centroid, d))) / length > 1e-10
    {
        return Err(fail());
    }
    for a in 0..3 {
        for b in 0..3 {
            if (l.covariance[a][b] - r.covariance[a][b]).abs() / (length * length) > 1e-10 {
                return Err(fail());
            }
        }
    }
    Ok(())
}

/// Largest scaled distance of a corner of one side from the generator.
fn side_radius(face: &SharedFace3, translation: Vec3, length: f64) -> f64 {
    let corner =
        |p: &Vec3| moments::norm(moments::scale(moments::add(*p, translation), 1. / length));
    face.polygon.iter().map(corner).fold(0., f64::max)
}

/// The bounding radius of a cell whose sides all have their polygons.
fn fan_radius(cell: &CellGeometry3, faces: &[SharedFace3], length: f64) -> f64 {
    let sides = cell.incidences.iter();
    let radius = sides.map(|s| side_radius(&faces[s.face as usize], s.chart_translation, length));
    radius.fold(0., f64::max) * length
}

fn shared_cell_closure(
    cell: &mut CellGeometry3,
    faces: &[SharedFace3],
    length: f64,
    owner_radii: bool,
) -> Result<[f64; 3]> {
    let mut surface = Sum::default();
    let mut normal = [Sum::default(); 3];
    let mut affine = [[Sum::default(); 3]; 3];
    let mut centred = [Sum::default(); 3];
    let mut divergence_volume = Sum::default();
    let centroid = moments::scale(cell.centroid_offset, 1.0 / length);
    let volume = cell.volume / (length * length * length);
    let mut radius = 0.0_f64;
    let mut complete = true;
    let mut minimum_distance = f64::INFINITY;
    for incidence in &cell.incidences {
        let face = &faces[incidence.face as usize];
        let area = face.area / (length * length);
        let n = moments::scale(face.normal, f64::from(incidence.sign));
        let f = moments::scale(
            moments::add(face.centroid_offset, incidence.chart_translation),
            1.0 / length,
        );
        let y = moments::sub(f, centroid);
        let distance = moments::dot(f, n);
        if !distance.is_finite() || distance <= 0.0 || moments::dot(y, n) < -1e-12 {
            return Err(GeometryError3::InvalidTopology(
                "shared chart/centroid containment",
            ));
        }
        minimum_distance = minimum_distance.min(distance);
        if face.polygon.len() < 3 {
            if !owner_radii || !face.polygon.is_empty() || face.local_fan().is_some() {
                return Err(GeometryError3::InvalidTopology("missing shared polygon"));
            }
            complete = false;
        }
        radius = radius.max(side_radius(face, incidence.chart_translation, length));
        surface.add(area);
        divergence_volume.add(area * distance / 3.0);
        for a in 0..3 {
            normal[a].add(area * n[a]);
            centred[a].add(area * moments::dot(y, n) * y[a]);
            for (b, &normal_component) in n.iter().enumerate() {
                affine[a][b].add(area * y[a] * normal_component);
            }
        }
    }
    let normal_residual = moments::norm(normal.map(Sum::get)) / surface.get();
    let centroid_residual = moments::norm(centred.map(Sum::get)) / volume;
    let mut affine_residual = 0.0_f64;
    for (a, row) in affine.iter().enumerate() {
        for (b, value) in row.iter().enumerate() {
            affine_residual =
                affine_residual.max((value.get() / volume - if a == b { 1.0 } else { 0.0 }).abs());
        }
    }
    for (quantity, residual) in [
        ("shared normal closure", normal_residual),
        ("shared affine closure", affine_residual),
        ("shared centroid closure", centroid_residual),
        (
            "shared divergence volume",
            (divergence_volume.get() / volume - 1.0).abs(),
        ),
    ] {
        if !residual.is_finite() || residual > 1e-10 {
            return Err(GeometryError3::NumericalValidation { quantity, residual });
        }
    }
    cell.surface_area = surface.get() * length * length;
    let measured = radius * length;
    if owner_radii {
        // The owner performed the full fan closure before publication.
        // On this rank a subset can only lower the maximum. Recompute
        // and check the exact maximum wherever all vertices are resident.
        let certified = cell.bounding_radius;
        if !certified.is_finite()
            || certified <= 0.0
            || measured > certified
            || (complete && measured.to_bits() != certified.to_bits())
        {
            return Err(GeometryError3::InvalidTopology(
                "invalid published cell radius",
            ));
        }
    } else {
        cell.bounding_radius = measured;
    }
    cell.minimum_generator_face_distance = minimum_distance * length;
    Ok([normal_residual, affine_residual, centroid_residual])
}

/// Validate the exported shared metrics with the original incidence order
/// inside each cell and the original owner order for the final verdict.
fn validate_shared(
    cells: &mut [CellGeometry3],
    faces: &[SharedFace3],
    length: f64,
    quality: &mut GeometryQuality3,
) -> Result<()> {
    validate_shared_metrics(cells, faces, length, quality, false)
}

fn validate_shared_metrics(
    cells: &mut [CellGeometry3],
    faces: &[SharedFace3],
    length: f64,
    quality: &mut GeometryQuality3,
    owner_radii: bool,
) -> Result<()> {
    let check = |cell: &mut CellGeometry3| shared_cell_closure(cell, faces, length, owner_radii);
    let mut merge = |entry: Result<[f64; 3]>| {
        let [normal, affine, centroid] = entry?;
        quality.maximum_normal_closure = quality.maximum_normal_closure.max(normal);
        quality.maximum_affine_closure = quality.maximum_affine_closure.max(affine);
        quality.maximum_centroid_closure = quality.maximum_centroid_closure.max(centroid);
        Ok(())
    };
    if crate::parallel::team_size() == 1 {
        return cells.iter_mut().map(check).try_for_each(merge);
    }
    // Working storage is bounded independently of the total mesh size. Cells
    // write only to their own geometry, and the shared faces remain immutable.
    for batch in cells.chunks_mut(1024) {
        let residuals: Vec<_> = batch.par_iter_mut().with_min_len(16).map(check).collect();
        residuals.into_iter().try_for_each(&mut merge)?;
    }
    Ok(())
}

const MAX_RAW_VERTICES: usize = 65536;

#[derive(Clone, Default)]
struct OwnerAssembly {
    budget: Budget,
    cells: Vec<CellGeometry3>,
    raw: BTreeMap<FaceKey3, Vec<RawFace>>,
    retained_vertices: usize,
    quality: GeometryQuality3,
}
impl OwnerAssembly {
    fn can_merge(&self, part: &Self) -> bool {
        self.budget.can_append(&part.budget)
            && part.retained_vertices <= MAX_RAW_VERTICES - self.retained_vertices
            && part
                .raw
                .iter()
                .all(|(k, v)| self.raw.get(k).map_or(0, Vec::len) + v.len() <= 2)
    }
    fn merge(&mut self, part: Self) {
        self.budget.append(part.budget);
        self.retained_vertices += part.retained_vertices;
        self.cells.extend(part.cells);
        for (key, faces) in part.raw {
            self.raw.entry(key).or_default().extend(faces);
        }
        self.quality.maximum_normal_closure = self
            .quality
            .maximum_normal_closure
            .max(part.quality.maximum_normal_closure);
        self.quality.maximum_affine_closure = self
            .quality
            .maximum_affine_closure
            .max(part.quality.maximum_affine_closure);
        self.quality.maximum_centroid_closure = self
            .quality
            .maximum_centroid_closure
            .max(part.quality.maximum_centroid_closure);
    }
}
struct OwnerClipping<'a> {
    generators: &'a [Generator3],
    domain: Domain3,
    width: &'a [D; 3],
    length: f64,
    motion_bounds: bool,
    bins: Option<&'a indexed::PeriodicBins>,
    supported: bool,
}
impl OwnerClipping<'_> {
    fn planes(&self, owner: usize) -> Result<Vec<Plane>> {
        if let Some(bins) = self.bins {
            return bins.planes(owner, self.generators, self.domain, self.width);
        }
        let planes = constraints(owner, self.generators, self.domain, self.width)?;
        if self.motion_bounds {
            exclude_distant_planes(planes)
        } else {
            Ok(planes)
        }
    }
    /// Cut with the nearest planes first and stop at the first one beyond all
    /// vertices. The order and the stop use rounded distances. They decide only
    /// the work: `clip::validate` checks every vertex against every plane. The
    /// budget counts the planes left out as settled.
    fn clip(&self, planes: &[Plane], budget: &mut Budget) -> Result<Vec<clip::Polygon>> {
        let mut polygons = clip::initial_box(planes, budget)?;
        let distance = |k: usize| (planes[k].rounded_distance_squared(), k);
        let mut order: Vec<_> = (6..planes.len()).map(distance).collect();
        order.sort_unstable_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
        let mut radius = clip::rounded_radius_squared(&polygons);
        for (settled, &(distance, new)) in order.iter().enumerate() {
            if distance > radius * (1. + 1e-9) {
                budget.planes += order.len() - settled;
                break;
            }
            if clip::clip(&mut polygons, new, planes, budget)? {
                radius = clip::rounded_radius_squared(&polygons);
            }
        }
        Ok(polygons)
    }
    fn append_owner(&self, owner: usize, assembled: &mut OwnerAssembly) -> Result<()> {
        let planes = self.planes(owner)?;
        let polygons = self.clip(&planes, &mut assembled.budget)?;
        self.check_cover(&polygons)?;
        self.finish_owner(owner, &planes, polygons, assembled)
    }
    fn check_cover(&self, polygons: &[clip::Polygon]) -> Result<()> {
        if let Some(bins) = self.bins {
            for vertex in polygons.iter().flat_map(|p| &p.vertices) {
                bins.check_radius(&vertex.point)?;
            }
        }
        Ok(())
    }
    fn finish_owner(
        &self,
        owner: usize,
        planes: &[Plane],
        polygons: Vec<clip::Polygon>,
        assembled: &mut OwnerAssembly,
    ) -> Result<()> {
        self.finish_owner_for(
            owner,
            self.generators[owner],
            planes,
            polygons,
            assembled,
            None,
        )
    }

    fn finish_owner_for(
        &self,
        owner: usize,
        generator: Generator3,
        planes: &[Plane],
        mut polygons: Vec<clip::Polygon>,
        assembled: &mut OwnerAssembly,
        cut: Option<SupportCut<'_>>,
    ) -> Result<()> {
        polygons.sort_by_key(|p| (planes[p.plane].key, planes[p.plane].sign));
        let validated = clip::validate(&polygons, planes, &mut assembled.budget)?;
        let integrals = moments::integrate(&polygons, planes, self.length)?;
        assembled.quality.maximum_normal_closure = assembled
            .quality
            .maximum_normal_closure
            .max(integrals.normal_closure);
        assembled.quality.maximum_affine_closure = assembled
            .quality
            .maximum_affine_closure
            .max(integrals.affine_closure);
        assembled.quality.maximum_centroid_closure = assembled
            .quality
            .maximum_centroid_closure
            .max(integrals.centroid_closure);
        assembled.cells.push(CellGeometry3 {
            generator,
            volume: integrals.volume,
            centroid_offset: integrals.centroid,
            central_second_moment: Some(Box::new(integrals.moment)),
            surface_area: integrals.surface,
            bounding_radius: integrals.radius,
            minimum_generator_face_distance: integrals.minimum_distance,
            incidences: Vec::new(),
        });
        for (face, (polygon, integral)) in polygons.into_iter().zip(integrals.faces).enumerate() {
            if polygon.plane != integral.plane {
                return Err(GeometryError3::InvalidTopology("face integration order"));
            }
            assembled.retained_vertices += polygon.vertices.len();
            if assembled.retained_vertices > MAX_RAW_VERTICES {
                return Err(GeometryError3::ResourceLimit("retained raw vertices"));
            }
            let plane = planes[polygon.plane].clone();
            let entry = assembled.raw.entry(plane.key).or_default();
            let mut support = Vec::new();
            if self.supported
                && plane.sign == 1
                && cut.is_some_and(|c| plane.neighbour.is_some_and(|r| !c.incident(owner, r)))
            {
                // Each omitted support query consumes exactly one tick in
                // VertexSigns::side. Keep the original predicate budget on
                // every rank, including ranks that own no cells.
                let extra = Budget {
                    predicates: polygon
                        .vertices
                        .len()
                        .checked_mul(planes.len())
                        .ok_or(GeometryError3::ResourceLimit("predicate operations"))?,
                    ..Budget::default()
                };
                if !assembled.budget.can_append(&extra) {
                    return Err(GeometryError3::ResourceLimit("predicate operations"));
                }
                assembled.budget.append(extra);
            } else if self.supported && plane.sign == 1 {
                for (k, v) in polygon.vertices.iter().enumerate() {
                    let mut active = Vec::new();
                    for (index, p) in planes.iter().enumerate() {
                        if validated.side(face, k, &v.point, index, &mut assembled.budget)? == 0 {
                            let neighbour =
                                p.neighbour.ok_or(GeometryError3::InvalidDomain)? as u32;
                            active.push(VertexPlane3 {
                                neighbour,
                                image: p.wrapped_image,
                            });
                        }
                    }
                    active.sort_unstable();
                    support.push(active);
                }
            }
            entry.push(RawFace {
                owner,
                plane,
                points: polygon.vertices.into_iter().map(|v| v.point).collect(),
                integral,
                support,
            });
            if entry.len() > 2 {
                return Err(GeometryError3::InvalidTopology("duplicate canonical face"));
            }
        }

        Ok(())
    }
}

impl HalfSpaceOracle3 {
    pub const MAX_GENERATORS: usize = 512;
    pub const BACKEND: &'static str = "independent-all-pairs-dyadic-halfspace-v1";

    /// Pure static rebuild. No input/state mutation; failed builds publish no
    /// geometry. Epochs are process-local capability labels, not restart IDs.
    pub fn build(domain: Domain3, input: &[Generator3]) -> Result<ValidatedGeometry3> {
        Self::build_inner(domain, input, None, false)
    }

    /// Rebuild a motion epoch. Axis-aligned bisectors can certify a tighter
    /// bounding box before clipping. Only strictly disjoint planes are omitted.
    pub fn build_motion_epoch(domain: Domain3, input: &[Generator3]) -> Result<ValidatedGeometry3> {
        Self::build_inner(domain, input, None, true)
    }

    pub fn build_supported_periodic(
        domain: Domain3,
        input: &[Generator3],
    ) -> Result<SupportedGeometry3> {
        if domain.boundary != Boundary3::Periodic {
            return Err(GeometryError3::InvalidDomain);
        }
        let mut support = Vec::new();
        let geometry = Self::build_inner(domain, input, Some(&mut support), false)?;
        Ok(SupportedGeometry3 {
            geometry,
            support,
            support_ordinals: None,
            own_faces: None,
            cartesian_product: false,
        })
    }

    fn build_inner(
        domain: Domain3,
        input: &[Generator3],
        catalog: Option<&mut Vec<FaceSupport3>>,
        use_motion_bounds: bool,
    ) -> Result<ValidatedGeometry3> {
        let generators = inputs(domain, input)?;
        let width = domain.width.map(D::from_f64);
        let length = domain.width.into_iter().fold(0.0_f64, f64::max);
        let work = OwnerClipping {
            generators: &generators,
            domain,
            width: &width,
            length,
            motion_bounds: use_motion_bounds,
            bins: None,
            supported: catalog.is_some(),
        };
        let mut assembled = OwnerAssembly::default();
        let team = crate::parallel::team_size();
        if team == 1 {
            for owner in 0..generators.len() {
                work.append_owner(owner, &mut assembled)?;
            }
        } else {
            // Limit simultaneously resident exact-polyhedron temporaries to one
            // task per worker; all publication and cap decisions follow ID order.
            crate::parallel::visit_ordered(
                generators.len(),
                std::num::NonZeroUsize::new(team).unwrap(),
                std::num::NonZeroUsize::MIN,
                |owner| {
                    let mut piece = OwnerAssembly::default();
                    work.append_owner(owner, &mut piece).map(|()| piece)
                },
                |owner, piece| {
                    if let Ok(part) = piece
                        && assembled.can_merge(&part)
                    {
                        assembled.merge(part);
                        return Ok(());
                    }
                    // Re-evaluate with the exact serial prefix on errors or
                    // overlapping limits. This preserves which error occurs first.
                    work.append_owner(owner, &mut assembled)
                },
            )?;
        }
        Self::finish_geometry(assembled, &generators, domain, width, length, catalog)
    }
    fn finish_geometry(
        assembled: OwnerAssembly,
        generators: &[Generator3],
        domain: Domain3,
        width: [D; 3],
        length: f64,
        mut catalog: Option<&mut Vec<FaceSupport3>>,
    ) -> Result<ValidatedGeometry3> {
        let OwnerAssembly {
            mut cells,
            raw,
            budget,
            mut quality,
            ..
        } = assembled;
        let mut faces = Vec::new();
        for (key, rows) in raw {
            assembly::ClosedFace::from_owners(key, rows, generators, &width, length)?.publish(
                &mut cells,
                &mut faces,
                catalog.as_deref_mut(),
            )?;
        }
        quality.certified_contact_planes = budget.contacts;
        quality.clipping_planes = budget.planes;
        quality.predicate_operations = budget.predicates;
        publish_geometry(domain, cells, faces, length, quality)
    }
}

fn publish_geometry(
    domain: Domain3,
    cells: Vec<CellGeometry3>,
    faces: Vec<SharedFace3>,
    length: f64,
    quality: GeometryQuality3,
) -> Result<ValidatedGeometry3> {
    publish_metrics(domain, cells, faces, length, quality, false)
}

fn publish_metrics(
    domain: Domain3,
    mut cells: Vec<CellGeometry3>,
    faces: Vec<SharedFace3>,
    length: f64,
    mut quality: GeometryQuality3,
    owner_radii: bool,
) -> Result<ValidatedGeometry3> {
    validate_shared_metrics(&mut cells, &faces, length, &mut quality, owner_radii)?;
    publish_checked_cells(domain, cells, faces, quality)
}

/// Complete domain-wide checks after the shared cell closures have passed.
/// The distributed route verifies each fan in finish_local before its
/// producer seals the cell measures. All ranks retain the same volume order.
fn publish_checked_cells(
    domain: Domain3,
    cells: Vec<CellGeometry3>,
    faces: Vec<SharedFace3>,
    mut quality: GeometryQuality3,
) -> Result<ValidatedGeometry3> {
    let mut total = Sum::default();
    for cell in &cells {
        total.add(cell.volume);
    }
    let expected = domain.width[0] * domain.width[1] * domain.width[2];
    quality.relative_volume_closure = (total.get() / expected - 1.0).abs();
    if !expected.is_finite()
        || expected <= 0.0
        || !quality.relative_volume_closure.is_finite()
        || quality.relative_volume_closure > 1e-10
    {
        return Err(GeometryError3::NumericalValidation {
            quantity: "domain volume closure",
            residual: quality.relative_volume_closure,
        });
    }
    if domain.boundary == Boundary3::Bounded {
        let mut patch_area = [Sum::default(); 6];
        for face in &faces {
            if let FaceKey3::Boundary { patch, .. } = face.key {
                patch_area[patch.0 as usize].add(face.area);
            }
        }
        for (p, area) in patch_area.into_iter().enumerate() {
            let axis = p / 2;
            let expected = domain.width[(axis + 1) % 3] * domain.width[(axis + 2) % 3];
            let residual = (area.get() / expected - 1.0).abs();
            if !residual.is_finite() || residual > 1e-10 {
                return Err(GeometryError3::NumericalValidation {
                    quantity: "boundary patch closure",
                    residual,
                });
            }
        }
    }
    let epoch = NEXT_EPOCH
        .try_update(AtomicOrdering::SeqCst, AtomicOrdering::SeqCst, |v| {
            v.checked_add(1)
        })
        .map_err(|_| GeometryError3::EpochExhausted)?;
    Ok(ValidatedGeometry3 {
        epoch: GeometryEpoch3(epoch),
        domain,
        cells,
        faces,
        routing: None,
        near: None,
        quality,
    })
}

mod assembly;
mod certified;
pub use certified::{ClipCensus3, LloydCensus3, LloydSchedule3, LocalSupportedGeometry3};
mod distributed;
pub(super) mod indexed;
pub use indexed::{IndexedPeriodicFaces3, LeftOwner3, PeriodicSitePatch3};
mod product;
pub use product::{
    CartesianDeparture3, CubicCartesianDeparture3, DepartureSide3, OrientedFaceMomentRate3,
};
