use super::exact::{D, Point, bounds, det_of, dot, plane_intersection};
use super::{FaceKey3, GeometryError3, Image3};
use std::cmp::Ordering;
use std::collections::{BTreeMap, btree_map::Entry};
use std::sync::Arc;

mod support;
use support::Support;

type Result<T> = std::result::Result<T, GeometryError3>;
pub(crate) const MAX_FACES: usize = 256;
const MAX_FACE_VERTICES: usize = 256;
const MAX_SUPPORT: usize = 64;
#[cfg(not(feature = "large-geometry-budget"))]
pub(super) const MAX_PREDICATES: usize = 500_000_000;
#[cfg(feature = "large-geometry-budget")]
pub(super) const MAX_PREDICATES: usize = 2_500_000_000;

#[derive(Clone, Default)]
pub(crate) struct Budget {
    pub predicates: usize,
    pub contacts: usize,
    pub planes: usize,
}

impl Budget {
    pub(super) fn can_append(&self, extra: &Self) -> bool {
        extra.predicates <= MAX_PREDICATES - self.predicates
    }

    pub(super) fn append(&mut self, extra: Self) {
        self.predicates += extra.predicates;
        self.planes += extra.planes;
        self.contacts += extra.contacts;
    }

    fn tick(&mut self) -> Result<()> {
        self.predicates += 1;
        if self.predicates > MAX_PREDICATES {
            return Err(GeometryError3::ResourceLimit("predicate operations"));
        }
        Ok(())
    }
}

#[derive(Clone)]
pub(crate) struct Plane {
    pub n: [D; 3],
    pub h: D,
    pub key: FaceKey3,
    pub sign: i8,
    pub neighbour: Option<usize>,
    pub wrapped_image: Image3,
}

pub(super) trait Halfspace {
    fn normal(&self) -> &[D; 3];
    fn offset(&self) -> &D;

    fn side(&self, point: &Point, budget: &mut Budget) -> Result<i8> {
        budget.tick()?;
        if let Some(sign) = bounds::side(self.normal(), self.offset(), point) {
            return Ok(sign);
        }
        Ok(dot(self.normal(), &point.numerator)?
            .sub(&self.offset().mul(&point.denominator)?)?
            .sign())
    }
}

impl Plane {
    /// Squared distance from the generator, or zero if it is not representable.
    pub(super) fn rounded_distance_squared(&self) -> f64 {
        let [x, y, z] = self.n.each_ref().map(D::rounded);
        let distance = self.h.rounded() / (x * x + y * y + z * z).sqrt();
        let squared = distance * distance;
        if squared.is_finite() { squared } else { 0. }
    }
}

/// Largest squared distance of a vertex from the generator. It is infinite if
/// one is not representable.
pub(super) fn rounded_radius_squared(faces: &[Polygon]) -> f64 {
    let mut largest = 0_f64;
    for vertex in faces.iter().flat_map(|face| &face.vertices) {
        let scale = vertex.point.denominator.rounded();
        let position = vertex
            .point
            .numerator
            .each_ref()
            .map(|x| x.rounded() / scale);
        let squared: f64 = position.iter().map(|x| x * x).sum();
        if !squared.is_finite() {
            return f64::INFINITY;
        }
        largest = largest.max(squared);
    }
    largest
}

impl Halfspace for Plane {
    fn normal(&self) -> &[D; 3] {
        &self.n
    }
    fn offset(&self) -> &D {
        &self.h
    }
}

#[derive(Clone)]
pub(crate) struct Vertex {
    /// Shared by all copies of the vertex. Exact coordinates are large and
    /// never change after the intersection.
    pub point: Arc<Point>,
    pub(super) defining: [usize; 3],
    support: Support,
}

impl Vertex {
    fn add_support(&mut self, index: usize) -> Result<()> {
        self.support.insert(index);
        if self.support.len() > MAX_SUPPORT {
            return Err(GeometryError3::ResourceLimit("vertex support"));
        }
        Ok(())
    }
}

#[derive(Clone)]
pub(crate) struct Polygon {
    pub plane: usize,
    pub vertices: Vec<Vertex>,
}

pub(super) fn intersection(
    indices: [usize; 3],
    planes: &[impl Halfspace],
    budget: &mut Budget,
) -> Result<Vertex> {
    budget.tick()?;
    let point = plane_intersection(
        indices.map(|i| planes[i].normal()),
        indices.map(|i| planes[i].offset()),
    )?;
    let mut support = Support::default();
    for index in indices {
        support.insert(index);
    }
    Ok(Vertex {
        defining: indices,
        point: Arc::new(point),
        support,
    })
}

fn crossing(
    a: &Vertex,
    b: &Vertex,
    new: usize,
    planes: &[impl Halfspace],
    budget: &mut Budget,
    intersections: &mut BTreeMap<[usize; 2], Vertex>,
) -> Result<Vertex> {
    let common: Vec<_> = a
        .support
        .iter()
        .copied()
        .filter(|i| b.support.binary_search(i).is_ok())
        .collect();
    for i in 0..common.len() {
        for j in i + 1..common.len() {
            let edge = [common[i], common[j]];
            let mut vertex = match intersections.entry(edge) {
                Entry::Occupied(entry) => {
                    budget.tick()?;
                    entry.get().clone()
                }
                Entry::Vacant(entry) => {
                    match intersection([edge[0], edge[1], new], planes, budget) {
                        Ok(vertex) => {
                            entry.insert(vertex.clone());
                            vertex
                        }
                        Err(GeometryError3::SingularIntersection) => continue,
                        Err(error) => return Err(error),
                    }
                }
            };
            // Copies on distinct face loops can carry different certificates.
            // Only the three defining planes are stored in the shared vertex.
            for k in &common {
                vertex.add_support(*k)?;
            }
            return Ok(vertex);
        }
    }
    Err(GeometryError3::InvalidTopology(
        "crossing edge lacks independent supports",
    ))
}

#[cfg(test)]
fn orientation(
    a: &Point,
    b: &Point,
    c: &Point,
    axes: [usize; 2],
    budget: &mut Budget,
) -> Result<i8> {
    budget.tick()?;
    projected_orientation([a, b, c], axes)
}

fn projected_orientation(points: [&Point; 3], axes: [usize; 2]) -> Result<i8> {
    let rows = points.map(|p| [&p.numerator[axes[0]], &p.numerator[axes[1]], &p.denominator]);
    if let Some(sign) = bounds::orientation(rows) {
        return Ok(sign);
    }
    Ok(det_of(rows)?.sign())
}

fn projected_order(point: &Point, other: &Point, axes: [usize; 2]) -> Result<Ordering> {
    Ok(match point.compare_axis(other, axes[0])? {
        Ordering::Equal => point.compare_axis(other, axes[1])?,
        order => order,
    })
}

/// Exact projected monotone hull. Only equal or exactly collinear points are
/// removed. Cyclic projection makes its sign the selected 3D normal component.
/// The sort and both chains hold indices, so each vertex moves once into the
/// result. Comparisons, ticks and output follow `convex_loop_reference`.
pub(crate) fn convex_loop(
    mut vertices: Vec<Vertex>,
    normal: &[D; 3],
    budget: &mut Budget,
) -> Result<Vec<Vertex>> {
    let (dominant, axes) = projection_axes(normal)?;
    let mut sorted: Vec<usize> = Vec::with_capacity(vertices.len());
    for index in 0..vertices.len() {
        let vertex = &vertices[index];
        let mut at = 0;
        while at < sorted.len() {
            budget.tick()?;
            if projected_order(&vertex.point, &vertices[sorted[at]].point, axes)?
                != Ordering::Greater
            {
                break;
            }
            at += 1;
        }
        if at < sorted.len() && vertex.point.same(&vertices[sorted[at]].point)? {
            let support = std::mem::take(&mut vertices[index].support);
            for &index in support.iter() {
                vertices[sorted[at]].add_support(index)?;
            }
        } else {
            sorted.insert(at, index);
        }
    }
    if sorted.len() > MAX_FACE_VERTICES {
        return Err(GeometryError3::ResourceLimit("face vertices"));
    }
    if sorted.len() < 3 {
        return Ok(Vec::new());
    }
    let mut chains: [Vec<usize>; 2] = [
        Vec::with_capacity(sorted.len()),
        Vec::with_capacity(sorted.len()),
    ];
    for (chain, reverse) in chains.iter_mut().zip([false, true]) {
        for k in 0..sorted.len() {
            let index = sorted[if reverse { sorted.len() - 1 - k } else { k }];
            while let [.., a, b] = chain[..] {
                budget.tick()?;
                let corner = [a, b, index].map(|k| &*vertices[k].point);
                if projected_orientation(corner, axes)? > 0 {
                    break;
                }
                chain.pop();
            }
            chain.push(index);
        }
    }
    let [mut hull, mut upper] = chains;
    hull.pop();
    upper.pop();
    hull.extend(upper);
    if hull.len() < 3 {
        return Ok(Vec::new());
    }
    if normal[dominant].sign() < 0 {
        hull.reverse();
    }
    // Start at lexicographically smallest projected coordinate, either winding.
    // The extreme vertex itself needs no exact comparison with its own point.
    let mut first = None;
    for (position, &index) in hull.iter().enumerate() {
        if index == sorted[0] || vertices[index].point.same(&vertices[sorted[0]].point)? {
            first = Some(position);
            break;
        }
    }
    let first = first.ok_or(GeometryError3::InvalidTopology("hull lost extreme vertex"))?;
    hull.rotate_left(first);
    let mut slots: Vec<Option<Vertex>> = vertices.into_iter().map(Some).collect();
    let mut placed = vec![0; slots.len()];
    let mut result: Vec<Vertex> = Vec::with_capacity(hull.len());
    for index in hull {
        let vertex = match slots[index].take() {
            Some(vertex) => vertex,
            None => result[placed[index]].clone(),
        };
        placed[index] = result.len();
        result.push(vertex);
    }
    Ok(result)
}

/// Dominant normal component and the two cyclic projection axes.
fn projection_axes(normal: &[D; 3]) -> Result<(usize, [usize; 2])> {
    let mut dominant = 0;
    for a in 1..3 {
        let magnitude = |d: &D| if d.sign() < 0 { d.neg() } else { d.clone() };
        if magnitude(&normal[a]).cmp(&magnitude(&normal[dominant]))? == Ordering::Greater {
            dominant = a;
        }
    }
    if normal[dominant].sign() == 0 {
        return Err(GeometryError3::InvalidTopology("zero plane normal"));
    }
    Ok((dominant, [(dominant + 1) % 3, (dominant + 2) % 3]))
}

pub(super) fn initial_box(planes: &[impl Halfspace], budget: &mut Budget) -> Result<Vec<Polygon>> {
    let mut corners = Vec::new();
    for z in 0..2 {
        for y in 0..2 {
            for x in 0..2 {
                corners.push(intersection([x, 2 + y, 4 + z], planes, budget)?);
            }
        }
    }
    let mut faces = Vec::new();
    for (p, plane) in planes[..6].iter().enumerate() {
        let points = corners
            .iter()
            .filter(|v| v.support.contains(&p))
            .cloned()
            .collect();
        faces.push(Polygon {
            plane: p,
            vertices: convex_loop(points, plane.normal(), budget)?,
        });
    }
    Ok(faces)
}

/// Keep the part of the cell inside plane `new`, and tell whether it cut.
pub(super) fn clip(
    faces: &mut Vec<Polygon>,
    new: usize,
    planes: &[impl Halfspace],
    budget: &mut Budget,
) -> Result<bool> {
    clip_with(faces, new, planes, budget, false)
}

/// `every_loop` also rebuilds the loops that the plane does not cut (test reference).
fn clip_with(
    faces: &mut Vec<Polygon>,
    new: usize,
    planes: &[impl Halfspace],
    budget: &mut Budget,
    every_loop: bool,
) -> Result<bool> {
    budget.planes += 1;
    let plane = &planes[new];
    // Every copy with the same defining triple represents the intersection
    // of the same three immutable planes. Different triples can share an
    // exact point, but they do not have to share a cache entry.
    let mut signs = BTreeMap::new();
    let mut outside = false;
    let mut contact = false;
    for face in faces.iter_mut() {
        for vertex in &mut face.vertices {
            let sign = match signs.entry(vertex.defining) {
                Entry::Vacant(entry) => *entry.insert(plane.side(&vertex.point, budget)?),
                Entry::Occupied(entry) => {
                    // Retain the logical predicate accounting for cached queries.
                    budget.tick()?;
                    *entry.get()
                }
            };
            match sign {
                1 => outside = true,
                0 => {
                    vertex.add_support(new)?;
                    contact = true;
                }
                _ => {}
            }
        }
    }
    if !outside {
        if contact {
            budget.contacts += 1;
        }
        return Ok(false);
    }
    let mut result = Vec::new();
    let mut cap = Vec::new();
    // Both face loops use the same cutting plane for a shared edge.
    let mut intersections = BTreeMap::new();
    for face in std::mem::take(faces) {
        let sign = |vertex: &Vertex| signs[&vertex.defining];
        if !every_loop && face.vertices.iter().all(|vertex| sign(vertex) <= 0) {
            // The plane misses this loop or touches it, so the loop stays.
            cap.extend(face.vertices.iter().filter(|v| sign(v) == 0).cloned());
            result.push(face);
            continue;
        }
        let mut kept = Vec::new();
        for a in 0..face.vertices.len() {
            let left = &face.vertices[a];
            let right = &face.vertices[(a + 1) % face.vertices.len()];
            budget.tick()?;
            budget.tick()?;
            let (sl, sr) = (sign(left), sign(right));
            if sl <= 0 {
                kept.push(left.clone());
                if sl == 0 {
                    cap.push(left.clone());
                }
            }
            if sl * sr < 0 {
                let vertex = crossing(left, right, new, planes, budget, &mut intersections)?;
                cap.push(vertex.clone());
                kept.push(vertex);
            }
        }
        let vertices = convex_loop(kept, planes[face.plane].normal(), budget)?;
        if !vertices.is_empty() {
            result.push(Polygon {
                plane: face.plane,
                vertices,
            });
        }
    }
    let vertices = convex_loop(cap, plane.normal(), budget)?;
    if vertices.is_empty() {
        return Err(GeometryError3::InvalidTopology(
            "strict cut without positive cap",
        ));
    }
    result.push(Polygon {
        plane: new,
        vertices,
    });
    if result.len() > MAX_FACES {
        return Err(GeometryError3::ResourceLimit("cell faces"));
    }
    if result.iter().map(|p| p.vertices.len()).sum::<usize>() > 4096 {
        return Err(GeometryError3::ResourceLimit("cell polygon incidences"));
    }
    if result.len() < 4 {
        return Err(GeometryError3::InvalidTopology(
            "empty/lower-dimensional cell",
        ));
    }
    *faces = result;
    Ok(true)
}

/// Exact edge-manifold, plane-containment and positive-generator checks. Faces
/// have independent vertex copies; compare rational coordinates, not f64 bits.
/// Exact plane signs of the distinct final vertices, kept from `validate`.
pub(crate) struct VertexSigns {
    /// Per face, the distinct-point index of each vertex copy.
    loop_ids: Vec<Vec<usize>>,
    /// Point-major `side` signs of each distinct point's first copy.
    signs: Vec<i8>,
    /// Sign of that first copy's homogeneous denominator.
    denominators: Vec<i8>,
    planes: usize,
}

impl VertexSigns {
    /// All original constraints that touch the finished polyhedron. A plane
    /// through a vertex or edge is needed even if it never bounds a facet.
    pub(super) fn contacts(&self) -> Vec<bool> {
        let mut active = vec![false; self.planes];
        for signs in self.signs.chunks_exact(self.planes) {
            for (hit, &side) in active.iter_mut().zip(signs) {
                *hit |= side == 0;
            }
        }
        active
    }

    /// `planes[plane].side` of copy `k` on `faces[face]`, from the validated
    /// signs. A homogeneous side value is the point's denominator times the
    /// side value of its rational point, so an exactly equal copy differs
    /// only by the sign of its own denominator. One budget tick per query,
    /// as for the direct predicate.
    pub(crate) fn side(
        &self,
        face: usize,
        k: usize,
        point: &Point,
        plane: usize,
        budget: &mut Budget,
    ) -> Result<i8> {
        budget.tick()?;
        let id = self.loop_ids[face][k];
        let sign = self.signs[id * self.planes + plane];
        Ok(if point.denominator.sign() == self.denominators[id] {
            sign
        } else {
            -sign
        })
    }
}

pub(super) fn validate(
    faces: &[Polygon],
    planes: &[impl Halfspace],
    budget: &mut Budget,
) -> Result<VertexSigns> {
    let mut points: Vec<Arc<Point>> = Vec::new();
    let mut face_ids = Vec::with_capacity(faces.len());
    let mut edges = std::collections::BTreeMap::<(usize, usize), (usize, i32)>::new();
    for face in faces {
        if planes[face.plane].offset().sign() <= 0 {
            return Err(GeometryError3::InvalidTopology(
                "generator not strictly interior",
            ));
        }
        let mut loop_ids = Vec::new();
        for vertex in &face.vertices {
            if planes[face.plane].side(&vertex.point, budget)? != 0 {
                return Err(GeometryError3::InvalidTopology(
                    "vertex off supporting plane",
                ));
            }
            let mut id = None;
            for (i, point) in points.iter().enumerate() {
                if vertex.point.same(point)? {
                    id = Some(i);
                    break;
                }
            }
            let id = id.unwrap_or_else(|| {
                points.push(vertex.point.clone());
                points.len() - 1
            });
            loop_ids.push(id);
        }
        for k in 0..loop_ids.len() {
            let a = loop_ids[k];
            let b = loop_ids[(k + 1) % loop_ids.len()];
            if a == b {
                return Err(GeometryError3::InvalidTopology("zero edge"));
            }
            let row = edges.entry((a.min(b), a.max(b))).or_default();
            row.0 += 1;
            row.1 += if a < b { 1 } else { -1 };
        }
        face_ids.push(loop_ids);
    }
    if edges.values().any(|v| *v != (2, 0)) || points.len() + faces.len() != edges.len() + 2 {
        return Err(GeometryError3::InvalidTopology(
            "edge manifold/Euler closure",
        ));
    }
    // Every final vertex is inside every original constraint, not just its face.
    let mut signs = Vec::with_capacity(points.len() * planes.len());
    for point in &points {
        for plane in planes {
            let sign = plane.side(point, budget)?;
            if sign > 0 {
                return Err(GeometryError3::InvalidTopology("constraint violation"));
            }
            signs.push(sign);
        }
    }
    Ok(VertexSigns {
        loop_ids: face_ids,
        signs,
        denominators: points.iter().map(|p| p.denominator.sign()).collect(),
        planes: planes.len(),
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::cell::Cell;

    struct CountedPlane {
        normal: [D; 3],
        offset: D,
        calls: Cell<usize>,
        normal_reads: Cell<usize>,
    }

    impl CountedPlane {
        fn new(normal: [f64; 3], offset: f64) -> Self {
            Self {
                normal: normal.map(D::from_f64),
                offset: D::from_f64(offset),
                calls: Cell::new(0),
                normal_reads: Cell::new(0),
            }
        }
    }

    impl Halfspace for CountedPlane {
        fn normal(&self) -> &[D; 3] {
            self.normal_reads.set(self.normal_reads.get() + 1);
            &self.normal
        }

        fn offset(&self) -> &D {
            &self.offset
        }

        fn side(&self, point: &Point, budget: &mut Budget) -> Result<i8> {
            self.calls.set(self.calls.get() + 1);
            budget.tick()?;
            Ok(dot(&self.normal, &point.numerator)?
                .sub(&self.offset.mul(&point.denominator)?)?
                .sign())
        }
    }

    #[test]
    fn shared_edge_intersection_keeps_face_supports_and_budget() {
        let planes = [
            CountedPlane::new([1., 0., 0.], 0.5),
            CountedPlane::new([0., 1., 0.], 0.5),
            CountedPlane::new([0., 0., -1.], 0.5),
            CountedPlane::new([0., 0., 1.], 0.5),
            CountedPlane::new([1., 1., 0.], 1.),
            CountedPlane::new([1., 1., 1.], 0.75),
        ];
        let mut budget = Budget::default();
        let a = intersection([0, 1, 2], &planes, &mut budget).unwrap();
        let b = intersection([0, 1, 3], &planes, &mut budget).unwrap();
        let mut with_contact_a = a.clone();
        let mut with_contact_b = b.clone();
        with_contact_a.add_support(4).unwrap();
        with_contact_b.add_support(4).unwrap();
        let mut reuse = BTreeMap::new();
        let with_contact = crossing(
            &with_contact_a,
            &with_contact_b,
            5,
            &planes,
            &mut budget,
            &mut reuse,
        )
        .unwrap();
        let other_side = crossing(&b, &a, 5, &planes, &mut budget, &mut reuse).unwrap();
        assert_eq!(with_contact.support[..], [0, 1, 4, 5]);
        assert_eq!(other_side.support[..], [0, 1, 5]);
        assert!(with_contact.point.same(&other_side.point).unwrap());
        assert_eq!(planes[5].normal_reads.get(), 1);
        assert_eq!(budget.predicates, 4);
    }

    #[test]
    fn shared_vertex_signs_are_reused_for_a_cut_and_a_contact() {
        for (height, expected_faces, contact) in [(0.75, 7, 0), (1.5, 6, 1)] {
            let mut planes: Vec<_> = (0..6)
                .map(|index| {
                    let mut normal = [0.0; 3];
                    normal[index / 2] = if index % 2 == 0 { -1.0 } else { 1.0 };
                    CountedPlane::new(normal, 0.5)
                })
                .collect();
            planes.push(CountedPlane::new([1.0; 3], height));
            let mut budget = Budget::default();
            let mut faces = initial_box(&planes, &mut budget).unwrap();
            clip(&mut faces, 6, &planes, &mut budget).unwrap();
            assert_eq!(planes[6].calls.get(), 8);
            assert_eq!(budget.contacts, contact);
            assert_eq!(faces.len(), expected_faces);
            validate(&faces, &planes, &mut budget).unwrap();
        }
    }

    /// The previous vertex-cloning hull, kept as the reference.
    fn convex_loop_reference(
        vertices: Vec<Vertex>,
        normal: &[D; 3],
        budget: &mut Budget,
    ) -> Result<Vec<Vertex>> {
        let mut dominant = 0;
        for a in 1..3 {
            let magnitude = |d: &D| if d.sign() < 0 { d.neg() } else { d.clone() };
            if magnitude(&normal[a]).cmp(&magnitude(&normal[dominant]))? == Ordering::Greater {
                dominant = a;
            }
        }
        if normal[dominant].sign() == 0 {
            return Err(GeometryError3::InvalidTopology("zero plane normal"));
        }
        let axes = [(dominant + 1) % 3, (dominant + 2) % 3];
        let mut sorted: Vec<Vertex> = Vec::new();
        for vertex in vertices {
            let mut at = 0;
            while at < sorted.len() {
                budget.tick()?;
                let order = vertex
                    .point
                    .compare_axis(&sorted[at].point, axes[0])?
                    .then(vertex.point.compare_axis(&sorted[at].point, axes[1])?);
                if order != Ordering::Greater {
                    break;
                }
                at += 1;
            }
            if at < sorted.len() && vertex.point.same(&sorted[at].point)? {
                for &index in vertex.support.iter() {
                    sorted[at].add_support(index)?;
                }
            } else {
                sorted.insert(at, vertex);
            }
        }
        if sorted.len() > MAX_FACE_VERTICES {
            return Err(GeometryError3::ResourceLimit("face vertices"));
        }
        if sorted.len() < 3 {
            return Ok(Vec::new());
        }
        let mut lower: Vec<Vertex> = Vec::new();
        let mut upper: Vec<Vertex> = Vec::new();
        for (chain, sequence) in [
            (&mut lower, sorted.clone()),
            (&mut upper, sorted.iter().rev().cloned().collect()),
        ] {
            for vertex in sequence {
                while chain.len() >= 2
                    && orientation(
                        &chain[chain.len() - 2].point,
                        &chain[chain.len() - 1].point,
                        &vertex.point,
                        axes,
                        budget,
                    )? <= 0
                {
                    chain.pop();
                }
                chain.push(vertex);
            }
        }
        lower.pop();
        upper.pop();
        lower.extend(upper);
        if lower.len() < 3 {
            return Ok(Vec::new());
        }
        if normal[dominant].sign() < 0 {
            lower.reverse();
        }
        // Start at lexicographically smallest projected coordinate, either winding.
        let mut first = None;
        for (index, vertex) in lower.iter().enumerate() {
            if vertex.point.same(&sorted[0].point)? {
                first = Some(index);
                break;
            }
        }
        let first = first.ok_or(GeometryError3::InvalidTopology("hull lost extreme vertex"))?;
        lower.rotate_left(first);
        Ok(lower)
    }

    fn lcg(state: &mut u64) -> u64 {
        *state = state
            .wrapping_mul(6364136223846793005)
            .wrapping_add(1442695040888963407);
        *state >> 33
    }

    #[test]
    fn index_hull_matches_the_vertex_cloning_reference() {
        let normals = [
            [0., 0., 1.],
            [0., 0., -1.],
            [1., 2., 3.],
            [-3., 1., -2.],
            [2., -5., 1.],
            [0., 1., 0.],
            [-1., -1., 1.],
        ];
        let mut state = 7_u64;
        let mut nonempty = 0;
        let mut empty = 0;
        for case in 0..1400 {
            let normal_f = normals[case % normals.len()];
            let normal = normal_f.map(D::from_f64);
            let (dominant, axes) = projection_axes(&normal).unwrap();
            let count = 1 + (lcg(&mut state) % 12) as usize;
            let mut vertices = Vec::new();
            for k in 0..count {
                // A small grid gives repeated and exactly collinear points.
                let u = (lcg(&mut state) % 5) as f64 - 2.;
                let v = (lcg(&mut state) % 5) as f64 - 2.;
                // Some cases leave the plane, so equal projections can
                // belong to different points.
                let lift = if case % 5 == 4 && k % 3 == 0 {
                    (lcg(&mut state) % 3) as f64
                } else {
                    0.
                };
                let nd = normal_f[dominant];
                let mut numerator = [0.; 3];
                numerator[axes[0]] = u * nd;
                numerator[axes[1]] = v * nd;
                numerator[dominant] = 1. + lift - normal_f[axes[0]] * u - normal_f[axes[1]] * v;
                // Different homogeneous representatives of the same point.
                let scale = nd.signum() * (1. + (lcg(&mut state) % 3) as f64);
                let mut support = Support::default();
                support.insert(k);
                support.insert(100 + (lcg(&mut state) % 4) as usize);
                vertices.push(Vertex {
                    point: Arc::new(Point {
                        numerator: numerator.map(|x| D::from_f64(x * scale)),
                        denominator: D::from_f64(nd * scale),
                    }),
                    defining: [k, k + 1, k + 2],
                    support,
                });
            }
            let mut budget = Budget::default();
            let mut reference_budget = Budget::default();
            let result = convex_loop(vertices.clone(), &normal, &mut budget);
            let reference = convex_loop_reference(vertices, &normal, &mut reference_budget);
            assert_eq!(budget.predicates, reference_budget.predicates);
            match (result, reference) {
                (Ok(result), Ok(reference)) => {
                    assert_eq!(result.len(), reference.len());
                    if result.is_empty() {
                        empty += 1;
                    } else {
                        nonempty += 1;
                    }
                    for (a, b) in result.iter().zip(&reference) {
                        assert_eq!(a.defining, b.defining);
                        assert_eq!(a.support[..], b.support[..]);
                        // The same representative, not only the same point.
                        for (x, y) in a.point.numerator.iter().zip(&b.point.numerator) {
                            assert_eq!(x.cmp(y).unwrap(), Ordering::Equal);
                        }
                        let (x, y) = (&a.point.denominator, &b.point.denominator);
                        assert_eq!(x.cmp(y).unwrap(), Ordering::Equal);
                    }
                }
                (Err(a), Err(b)) => assert_eq!(a, b),
                (result, reference) => panic!(
                    "{result:?} {reference:?}",
                    result = result.map(|v| v.len()),
                    reference = reference.map(|v| v.len())
                ),
            }
        }
        assert!(nonempty > 700 && empty > 50, "{nonempty} {empty}");
        let zero = [D::zero(), D::zero(), D::zero()];
        let mut budget = Budget::default();
        assert_eq!(
            convex_loop(Vec::new(), &zero, &mut budget).err(),
            convex_loop_reference(Vec::new(), &zero, &mut budget).err()
        );
    }

    fn same_faces(result: &[Polygon], reference: &[Polygon]) {
        assert_eq!(result.len(), reference.len());
        for (face, other) in result.iter().zip(reference) {
            assert_eq!(face.plane, other.plane);
            assert_eq!(face.vertices.len(), other.vertices.len());
            for (a, b) in face.vertices.iter().zip(&other.vertices) {
                assert_eq!(a.defining, b.defining);
                assert_eq!(a.support[..], b.support[..]);
                for (x, y) in a.point.numerator.iter().zip(&b.point.numerator) {
                    assert_eq!(x.cmp(y).unwrap(), Ordering::Equal);
                }
                let (x, y) = (&a.point.denominator, &b.point.denominator);
                assert_eq!(x.cmp(y).unwrap(), Ordering::Equal);
            }
        }
    }

    fn sequence(
        planes: &[CountedPlane],
        every_loop: bool,
        budget: &mut Budget,
    ) -> Result<Vec<Polygon>> {
        let mut faces = initial_box(planes, budget)?;
        for new in 6..planes.len() {
            clip_with(&mut faces, new, planes, budget, every_loop)?;
        }
        validate(&faces, planes, budget)?;
        Ok(faces)
    }

    #[test]
    fn loops_that_a_plane_does_not_cut_need_no_rebuild() {
        let mut state = 11_u64;
        let mut cells = 0;
        let mut contacts = 0;
        for case in 0..300 {
            let mut planes: Vec<_> = (0..6)
                .map(|index| {
                    let mut normal = [0.0; 3];
                    normal[index / 2] = if index % 2 == 0 { -1.0 } else { 1.0 };
                    CountedPlane::new(normal, 1.0)
                })
                .collect();
            // Small integer normals and quarter offsets give exact contacts,
            // repeated vertices and collinear face points.
            for _ in 0..4 + case % 12 {
                let normal = [0, 1, 2].map(|_| (lcg(&mut state) % 5) as f64 - 2.);
                if normal == [0.; 3] {
                    continue;
                }
                let offset = 0.25 * (1 + lcg(&mut state) % 4) as f64;
                planes.push(CountedPlane::new(normal, offset));
            }
            let run = |every_loop: bool| {
                let mut budget = Budget::default();
                (sequence(&planes, every_loop, &mut budget), budget)
            };
            let (result, budget) = run(false);
            let (reference, reference_budget) = run(true);
            assert!(budget.predicates <= reference_budget.predicates);
            assert_eq!(budget.contacts, reference_budget.contacts);
            assert_eq!(budget.planes, reference_budget.planes);
            contacts += budget.contacts;
            match (result, reference) {
                (Ok(result), Ok(reference)) => {
                    cells += 1;
                    same_faces(&result, &reference);
                }
                (Err(a), Err(b)) => assert_eq!(a, b),
                (a, b) => panic!("{:?} {:?}", a.map(|f| f.len()), b.map(|f| f.len())),
            }
        }
        assert!(cells > 250 && contacts > 50, "{cells} {contacts}");
    }

    #[test]
    fn validated_vertex_signs_match_direct_sides_of_scaled_copies() {
        let mut state = 23_u64;
        let mut zeros = 0;
        let mut queries = 0;
        for case in 0..120 {
            let mut planes: Vec<_> = (0..6)
                .map(|index| {
                    let mut normal = [0.0; 3];
                    normal[index / 2] = if index % 2 == 0 { -1.0 } else { 1.0 };
                    CountedPlane::new(normal, 1.0)
                })
                .collect();
            for _ in 0..4 + case % 10 {
                let normal = [0, 1, 2].map(|_| (lcg(&mut state) % 5) as f64 - 2.);
                if normal != [0.; 3] {
                    let offset = 0.25 * (1 + lcg(&mut state) % 4) as f64;
                    planes.push(CountedPlane::new(normal, offset));
                }
            }
            let mut budget = Budget::default();
            let Ok(faces) = sequence(&planes, false, &mut budget) else {
                continue;
            };
            let validated = validate(&faces, &planes, &mut budget).unwrap();
            for (f, face) in faces.iter().enumerate() {
                for (k, vertex) in face.vertices.iter().enumerate() {
                    // Positive and negative representatives of the same point.
                    for factor in [1., 3., -2.] {
                        let factor = D::from_f64(factor);
                        let point = Point {
                            numerator: vertex
                                .point
                                .numerator
                                .each_ref()
                                .map(|x| x.mul(&factor).unwrap()),
                            denominator: vertex.point.denominator.mul(&factor).unwrap(),
                        };
                        for (index, plane) in planes.iter().enumerate() {
                            let mut kept = Budget::default();
                            let mut direct = Budget::default();
                            let sign = validated.side(f, k, &point, index, &mut kept).unwrap();
                            assert_eq!(sign, plane.side(&point, &mut direct).unwrap());
                            assert_eq!(kept.predicates, direct.predicates);
                            zeros += usize::from(sign == 0);
                            queries += 1;
                        }
                    }
                }
            }
        }
        assert!(zeros > 1000 && queries > 3 * zeros, "{zeros} {queries}");
    }
}
