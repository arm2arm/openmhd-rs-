//! Voronoi cells of many moving sites in a box.
//!
//! Each cell starts as the box and is cut by the planes halfway to its
//! neighbours, from near to far, until no farther site can reach it. A face is
//! taken from the cell with the lower index only, so both cells share the same
//! area, normal and centre. Coordinates are double precision. Unlike the
//! reference geometry in `moving-mesh`, this one has no exact predicates: a face
//! much smaller than the cell can appear or vanish by rounding.

use crate::{
    search::{Parts, Search, apart},
    vector::{Vec3, add, cross, dot, norm, scale, shift, sub},
};
use mhd_parallel::peers::{Words, try_ranges_shared};
use rayon::prelude::*;
use std::{cmp::Reverse, collections::BinaryHeap, ops::Range};

/// Marks a face at the wall of the box.
pub const WALL: u32 = u32::MAX;

/// The region that the cells fill: a box from the origin.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Domain {
    pub width: Vec3,
    /// Opposite sides are joined. Otherwise the sides are walls.
    pub periodic: bool,
}

impl Domain {
    /// A cube.
    pub const fn cube(width: f64, periodic: bool) -> Self {
        Self {
            width: [width; 3],
            periodic,
        }
    }

    pub fn volume(&self) -> f64 {
        self.width.iter().product()
    }

    /// Moves a point of a periodic box back into it.
    pub fn wrap(&self, mut x: Vec3) -> Vec3 {
        if self.periodic {
            for (value, width) in x.iter_mut().zip(self.width) {
                *value = value.rem_euclid(width);
                if *value >= width {
                    *value = 0.0;
                }
            }
        }
        x
    }

    /// The shortest of the equivalent differences between two points.
    pub fn nearest_image(&self, mut x: Vec3) -> Vec3 {
        if self.periodic {
            for (value, width) in x.iter_mut().zip(self.width) {
                *value -= width * (*value / width).round();
            }
        }
        x
    }

    pub fn contains(&self, x: Vec3) -> bool {
        x.iter()
            .zip(self.width)
            .all(|(value, width)| *value >= 0.0 && *value < width)
    }
}

/// A flat face between two cells or at a wall.
#[derive(Clone, Copy, Debug)]
pub struct Face {
    pub left: u32,
    /// The other cell, or [`WALL`].
    pub right: u32,
    pub area: f64,
    /// Unit normal from left to right.
    pub normal: Vec3,
    /// Centre of the face from the site of the left cell.
    pub from_left: Vec3,
    /// Site of the right cell from the site of the left cell.
    pub offset: Vec3,
}

/// Volume and centre of a cell.
#[derive(Clone, Copy, Debug)]
pub struct Shape {
    pub volume: f64,
    /// Centre of mass from the site.
    pub center: Vec3,
    /// Distance of the farthest vertex from the site.
    pub reach: f64,
}

/// All cells and faces.
pub struct Mesh {
    pub shapes: Vec<Shape>,
    pub faces: Vec<Face>,
    /// For each cell, its faces: indices into `faces`.
    starts: Vec<u32>,
    members: Vec<u32>,
}

/// Reasons for which no mesh exists.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum MeshError {
    /// A site is outside the box or not finite.
    Outside(usize),
    /// Two sites are at the same place.
    Coincident(usize),
    /// Rounding made a cut inconsistent.
    Cut(usize),
}

impl std::fmt::Display for MeshError {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Outside(site) => write!(formatter, "site {site} is outside the box"),
            Self::Coincident(site) => write!(formatter, "site {site} coincides with another"),
            Self::Cut(site) => write!(formatter, "cell {site} could not be cut"),
        }
    }
}

impl std::error::Error for MeshError {}

/// A convex polyhedron around the origin. All loops run anticlockwise seen from outside.
#[derive(Default)]
struct Polyhedron {
    vertices: Vec<Vec3>,
    /// Neighbour, its offset, and the range of the loop in `loops`.
    sides: Vec<(u32, Vec3, u32, u32)>,
    loops: Vec<u16>,
    // Scratch space of `cut`.
    distance: Vec<f64>,
    renamed: Vec<u16>,
    next_vertices: Vec<Vec3>,
    next_sides: Vec<(u32, Vec3, u32, u32)>,
    next_loops: Vec<u16>,
    edges: Vec<(u16, u16, u16)>,
    links: Vec<(u16, u16)>,
}

const GONE: u16 = u16::MAX;

impl Polyhedron {
    fn cuboid(&mut self, low: Vec3, high: Vec3) {
        self.vertices.clear();
        self.sides.clear();
        self.loops.clear();
        for corner in 0..8 {
            self.vertices.push(std::array::from_fn(|k| {
                if (corner >> k) & 1 == 0 {
                    low[k]
                } else {
                    high[k]
                }
            }));
        }
        for ring in [
            [0, 4, 6, 2],
            [1, 3, 7, 5],
            [0, 1, 5, 4],
            [2, 6, 7, 3],
            [0, 2, 3, 1],
            [4, 5, 7, 6],
        ] {
            let first = self.loops.len() as u32;
            self.loops.extend(ring);
            self.sides.push((WALL, [0.0; 3], first, first + 4));
        }
    }

    fn reach(&self) -> f64 {
        self.vertices
            .iter()
            .map(|x| dot(*x, *x))
            .fold(0.0, f64::max)
    }

    /// Keeps the part nearer to the origin than to `offset`. False if that fails.
    ///
    /// Where many cells meet in one point, rounding can put its copies on
    /// different sides of the plane. The plane then moves by a tiny amount.
    fn cut(&mut self, neighbour: u32, offset: Vec3, squared: f64) -> bool {
        self.cut_at(neighbour, offset, 0.5 * squared)
            || (0..16).any(|trial| {
                let size = 1e-14 * f64::from(1 << trial);
                [size, -size]
                    .iter()
                    .any(|shift| self.cut_at(neighbour, offset, 0.5 * squared * (1.0 + shift)))
            })
    }

    /// Cuts where the product with `offset` is `level`. Nothing changes if it fails.
    fn cut_at(&mut self, neighbour: u32, offset: Vec3, level: f64) -> bool {
        self.distance.clear();
        let mut outside = false;
        for x in &self.vertices {
            let distance = dot(*x, offset) - level;
            outside |= distance > 0.0;
            self.distance.push(distance);
        }
        if !outside {
            return true;
        }
        self.renamed.clear();
        self.next_vertices.clear();
        for (x, distance) in self.vertices.iter().zip(&self.distance) {
            if *distance > 0.0 {
                self.renamed.push(GONE);
            } else {
                self.renamed.push(self.next_vertices.len() as u16);
                self.next_vertices.push(*x);
            }
        }
        if self.next_vertices.is_empty() {
            return false;
        }
        self.next_sides.clear();
        self.next_loops.clear();
        self.edges.clear();
        self.links.clear();
        for &(owner, place, first, last) in &self.sides {
            let ring = &self.loops[first as usize..last as usize];
            let begin = self.next_loops.len() as u32;
            let (mut leaving, mut entering) = (GONE, GONE);
            for (slot, &a) in ring.iter().enumerate() {
                let b = ring[if slot + 1 == ring.len() { 0 } else { slot + 1 }];
                let (keep_a, keep_b) = (
                    self.renamed[a as usize] != GONE,
                    self.renamed[b as usize] != GONE,
                );
                if keep_a {
                    self.next_loops.push(self.renamed[a as usize]);
                }
                if keep_a == keep_b {
                    continue;
                }
                let key = if a < b { (a, b) } else { (b, a) };
                let known = self.edges.iter().find(|edge| (edge.0, edge.1) == key);
                let point = if let Some(edge) = known {
                    edge.2
                } else {
                    let (p, q) = (self.vertices[key.0 as usize], self.vertices[key.1 as usize]);
                    let (dp, dq) = (self.distance[key.0 as usize], self.distance[key.1 as usize]);
                    let point = self.next_vertices.len() as u16;
                    self.next_vertices.push(shift(p, dp / (dp - dq), sub(q, p)));
                    self.edges.push((key.0, key.1, point));
                    point
                };
                self.next_loops.push(point);
                let slot = if keep_a { &mut leaving } else { &mut entering };
                if *slot != GONE {
                    return false;
                }
                *slot = point;
            }
            let end = self.next_loops.len() as u32;
            if end > begin {
                self.next_sides.push((owner, place, begin, end));
            }
            if leaving != GONE {
                // The new side runs against this side along their common edge.
                self.links.push((entering, leaving));
            }
        }
        let begin = self.next_loops.len() as u32;
        let first = self.links[0].0;
        let mut now = first;
        for _ in 0..self.links.len() {
            self.next_loops.push(now);
            let Some(link) = self.links.iter().find(|link| link.0 == now) else {
                return false;
            };
            now = link.1;
        }
        if now != first {
            return false;
        }
        self.next_sides
            .push((neighbour, offset, begin, self.next_loops.len() as u32));
        std::mem::swap(&mut self.vertices, &mut self.next_vertices);
        std::mem::swap(&mut self.sides, &mut self.next_sides);
        std::mem::swap(&mut self.loops, &mut self.next_loops);
        true
    }
}

/// Cells that follow each other, and their faces.
#[derive(Default)]
struct Block {
    shapes: Vec<Shape>,
    faces: Vec<Face>,
}

/// Cells of one block.
const BLOCK: usize = 128;

impl Block {
    fn write(&self, words: &mut Vec<f64>) {
        words.extend([self.shapes.len() as f64, self.faces.len() as f64]);
        for shape in &self.shapes {
            words.extend([shape.volume, shape.reach]);
            words.extend(shape.center);
        }
        for face in &self.faces {
            words.extend([f64::from(face.left), f64::from(face.right), face.area]);
            for x in [face.normal, face.from_left, face.offset] {
                words.extend(x);
            }
        }
    }

    fn read(words: &mut Words<'_>) -> Option<Self> {
        let counts = [words.index()?, words.index()?];
        let shapes = (0..counts[0]).map(|_| {
            let [volume, reach] = words.floats()?;
            let center = words.floats()?;
            Some(Shape {
                volume,
                center,
                reach,
            })
        });
        let shapes = shapes.collect::<Option<_>>()?;
        let faces = (0..counts[1]).map(|_| {
            let [left, right, area] = words.floats()?;
            Some(Face {
                left: left as u32,
                right: right as u32,
                area,
                normal: words.floats()?,
                from_left: words.floats()?,
                offset: words.floats()?,
            })
        });
        let faces = faces.collect::<Option<_>>()?;
        Some(Self { shapes, faces })
    }
}

/// Joins parts in their order.
fn join<T: Copy + Send + Sync>(parts: Vec<&[T]>) -> Vec<T> {
    let Some(&first) = parts.iter().find_map(|part| part.first()) else {
        return Vec::new();
    };
    let mut all = vec![first; parts.iter().map(|part| part.len()).sum()];
    let mut rest = &mut all[..];
    let mut places = Vec::with_capacity(parts.len());
    for part in &parts {
        let (place, more) = rest.split_at_mut(part.len());
        places.push(place);
        rest = more;
    }
    let pairs = places.into_par_iter().zip(parts);
    pairs.for_each(|(place, part)| place.copy_from_slice(part));
    all
}

/// Something to look at next: squared distance as bits, whether it is a site, its
/// index, and the periodic image.
type Candidate = Reverse<(u64, bool, u32, u8)>;

fn build_cell(
    site: usize,
    sites: &[Vec3],
    domain: Domain,
    search: &Search,
    body: &mut Polyhedron,
    queue: &mut BinaryHeap<Candidate>,
    out: &mut Block,
) -> Result<(), MeshError> {
    let center = sites[site];
    let width = domain.width;
    if domain.periodic {
        body.cuboid(scale(-0.5, width), scale(0.5, width));
    } else {
        body.cuboid(scale(-1.0, center), sub(width, center));
    }
    // The place from which image 0 to 26 of the sites is seen. Image 13 is the box.
    let seen_from = |image: u8| {
        let steps = [image % 3, image / 3 % 3, image / 9];
        let moved: Vec3 = std::array::from_fn(|k| (f64::from(steps[k]) - 1.0) * width[k]);
        (sub(center, moved), moved)
    };
    const HOME: u8 = 13;
    queue.clear();
    for image in 0..27 {
        if image == HOME || domain.periodic {
            let (low, high) = search.bounds(0);
            let distance = apart(seen_from(image).0, low, high);
            queue.push(Reverse((distance.to_bits(), false, 0, image)));
        }
    }
    // Sites farther than twice the farthest corner cannot cut the cell.
    let mut limit = 4.0 * body.reach();
    while let Some(Reverse((distance, is_site, index, image))) = queue.pop() {
        if f64::from_bits(distance) > limit {
            break;
        }
        let (from, moved) = seen_from(image);
        if is_site {
            let offset = sub(add(sites[index as usize], moved), center);
            let squared = dot(offset, offset);
            if squared == 0.0 {
                return Err(MeshError::Coincident(site));
            }
            if !body.cut(index, offset, squared) {
                return Err(MeshError::Cut(site));
            }
            limit = 4.0 * body.reach();
            continue;
        }
        // A site cuts the cell only if it is nearer to one of its corners than the
        // site of the cell is.
        let (low, high) = search.bounds(index);
        let (low, high) = (sub(low, from), sub(high, from));
        let useful = |x: &Vec3| apart(*x, low, high) < dot(*x, *x) * (1.0 + 1e-12);
        if !body.vertices.iter().any(useful) {
            continue;
        }
        match search.parts(index) {
            Parts::Nodes(nodes) => {
                for node in nodes {
                    let (low, high) = search.bounds(node);
                    let distance = apart(from, low, high);
                    if distance <= limit {
                        queue.push(Reverse((distance.to_bits(), false, node, image)));
                    }
                }
            }
            Parts::Points(indices, points) => {
                for (&other, point) in indices.iter().zip(points) {
                    let offset = sub(*point, from);
                    let distance = dot(offset, offset);
                    if distance <= limit && (other as usize != site || image != HOME) {
                        queue.push(Reverse((distance.to_bits(), true, other, image)));
                    }
                }
            }
        }
    }
    measure(site, body, out);
    Ok(())
}

/// Volume, centre and faces. Each side is divided into triangles from its first vertex.
fn measure(site: usize, body: &Polyhedron, out: &mut Block) {
    let (mut volume, mut moment) = (0.0, [0.0; 3]);
    for &(neighbour, offset, first, last) in &body.sides {
        let ring = &body.loops[first as usize..last as usize];
        let start = body.vertices[ring[0] as usize];
        let (mut normal, mut parts) = ([0.0; 3], [0.0; 3]);
        // The direction of a side is known from the two sites, except at walls.
        let known = if neighbour == WALL {
            None
        } else {
            Some(scale(1.0 / norm(offset), offset))
        };
        let mut total = 0.0;
        for pair in ring[1..].windows(2) {
            let (a, b) = (
                body.vertices[pair[0] as usize],
                body.vertices[pair[1] as usize],
            );
            let twice = cross(sub(a, start), sub(b, start));
            normal = add(normal, twice);
            let size = known.map_or_else(|| norm(twice), |direction| dot(direction, twice));
            total += size;
            parts = shift(parts, size, add(add(start, a), b));
            let six = dot(start, cross(a, b));
            volume += six;
            moment = shift(moment, six, add(add(start, a), b));
        }
        let wanted = neighbour == WALL
            || (site as u32) < neighbour
            || (site as u32 == neighbour && offset > [0.0; 3]);
        if wanted && total > 0.0 {
            out.faces.push(Face {
                left: site as u32,
                right: neighbour,
                area: 0.5 * total,
                normal: known.unwrap_or_else(|| scale(1.0 / norm(normal), normal)),
                from_left: scale(1.0 / (3.0 * total), parts),
                offset,
            });
        }
    }
    out.shapes.push(Shape {
        volume: volume / 6.0,
        center: scale(1.0 / (4.0 * volume), moment),
        reach: body.reach().sqrt(),
    });
}

impl Mesh {
    /// Builds the cells of all sites.
    pub fn new(sites: &[Vec3], domain: Domain) -> Result<Self, MeshError> {
        if let Some(site) = sites.iter().position(|x| !domain.contains(*x)) {
            return Err(MeshError::Outside(site));
        }
        let search = Search::new(sites);
        let blocks = sites.len().div_ceil(BLOCK);
        let build = |range: Range<usize>| -> Result<Vec<Block>, MeshError> {
            range
                .into_par_iter()
                .with_max_len(1)
                .map_init(
                    || (Polyhedron::default(), BinaryHeap::new()),
                    |(body, queue), block| {
                        let mut out = Block::default();
                        let first = block * BLOCK;
                        for site in first..(first + BLOCK).min(sites.len()) {
                            build_cell(site, sites, domain, &search, body, queue, &mut out)?;
                        }
                        Ok(out)
                    },
                )
                .collect()
        };
        let built = try_ranges_shared(blocks, build, Block::write, Block::read)?;
        let shapes = join(built.iter().map(|block| &block.shapes[..]).collect());
        let faces = join(built.iter().map(|block| &block.faces[..]).collect());
        let mut starts = vec![0_u32; sites.len() + 1];
        for face in &faces {
            starts[face.left as usize + 1] += 1;
            if face.right != WALL {
                starts[face.right as usize + 1] += 1;
            }
        }
        for cell in 0..sites.len() {
            starts[cell + 1] += starts[cell];
        }
        let mut place = starts.clone();
        let mut members = vec![0_u32; starts[sites.len()] as usize];
        for (index, face) in faces.iter().enumerate() {
            for cell in [face.left, face.right] {
                if cell != WALL {
                    members[place[cell as usize] as usize] = index as u32;
                    place[cell as usize] += 1;
                }
            }
        }
        Ok(Self {
            shapes,
            faces,
            starts,
            members,
        })
    }

    /// Indices of the faces of a cell.
    pub fn faces_of(&self, cell: usize) -> &[u32] {
        &self.members[self.starts[cell] as usize..self.starts[cell + 1] as usize]
    }

    pub fn len(&self) -> usize {
        self.shapes.len()
    }

    pub fn is_empty(&self) -> bool {
        self.shapes.is_empty()
    }
}
