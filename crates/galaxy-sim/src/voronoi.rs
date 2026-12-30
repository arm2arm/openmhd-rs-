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
use mhd_parallel::peers::{Peers, current, range, share};
use rayon::prelude::*;
use std::{
    cmp::Reverse,
    collections::BinaryHeap,
    ops::Range,
    sync::atomic::{AtomicU32, Ordering::Relaxed},
};

pub(crate) mod divided;
#[cfg(test)]
pub(crate) mod planar;

/// Marks a face at the wall of the box.
pub const WALL: u32 = u32::MAX;

/// The region that the cells fill: a box from the origin.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Domain {
    pub width: Vec3,
    /// Opposite sides are joined along these axes. The other sides are walls.
    pub periodic: [bool; 3],
    pub shear: Shear,
}

/// Images of the box beyond its sides in x slide along y, as in a disk where the
/// orbits farther out are slower (Hawley, Gammie & Balbus 1995). The point at
/// x + W is the one at x, seen `moved` farther along y and with a velocity that
/// is lower by `rate` times W. Both axes must be periodic.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Shear {
    /// The mean velocity along y is -`rate` x.
    pub rate: f64,
    /// Now, between -½ and ½ of the width along y.
    pub moved: f64,
}

impl Domain {
    /// A cube.
    pub const fn cube(width: f64, periodic: bool) -> Self {
        Self {
            width: [width; 3],
            periodic: [periodic; 3],
            shear: Shear {
                rate: 0.0,
                moved: 0.0,
            },
        }
    }

    /// The box with other widths.
    pub const fn with_width(mut self, width: Vec3) -> Self {
        self.width = width;
        self
    }

    /// The box after a time `dt`.
    pub fn later(mut self, dt: f64) -> Self {
        if self.shear.rate != 0.0 {
            let moved = self.shear.moved - self.shear.rate * self.width[0] * dt;
            self.shear.moved = moved - self.width[1] * (moved / self.width[1]).round();
        }
        self
    }

    /// Where the image of the box lies that is this many widths away.
    pub fn image(&self, steps: Vec3) -> Vec3 {
        let mut place: Vec3 = std::array::from_fn(|k| steps[k] * self.width[k]);
        if self.shear.rate != 0.0 {
            place[1] += steps[0] * self.shear.moved;
        }
        place
    }

    /// Velocity along y of the image that is this many widths away in x.
    pub fn boost(&self, steps: f64) -> f64 {
        if self.shear.rate == 0.0 {
            0.0
        } else {
            -self.shear.rate * self.width[0] * steps
        }
    }

    pub fn volume(&self) -> f64 {
        self.width.iter().product()
    }

    /// Moves a point of a periodic box back into it.
    pub fn wrap(&self, x: Vec3) -> Vec3 {
        self.wrap_counted(x).0
    }

    /// As [`Domain::wrap`], and in which image along x the point was.
    pub fn wrap_counted(&self, mut x: Vec3) -> (Vec3, f64) {
        let mut steps = 0.0;
        if self.shear.rate != 0.0 {
            steps = (x[0] / self.width[0]).floor();
            x[1] -= steps * self.shear.moved;
        }
        for k in (0..3).filter(|&k| self.periodic[k]) {
            x[k] = x[k].rem_euclid(self.width[k]);
            if x[k] >= self.width[k] {
                x[k] = 0.0;
            }
        }
        (x, steps)
    }

    /// The shortest of the equivalent differences between two points.
    pub fn nearest_image(&self, mut x: Vec3) -> Vec3 {
        if self.shear.rate != 0.0 {
            x[1] -= self.shear.moved * (x[0] / self.width[0]).round();
        }
        for k in (0..3).filter(|&k| self.periodic[k]) {
            x[k] -= self.width[k] * (x[k] / self.width[k]).round();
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
#[derive(Clone, Copy, Debug, PartialEq)]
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
    /// What the right cell, seen from the left one, moves faster along y than its
    /// own velocity says. Not zero only at the sides of a box with [`Shear`].
    pub boost: f64,
}

/// Volume and centre of a cell.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Shape {
    pub volume: f64,
    /// Centre of mass from the site.
    pub center: Vec3,
    /// Distance of the farthest vertex from the site.
    pub reach: f64,
}

/// All cells and faces.
#[cfg_attr(test, derive(Clone))]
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
    /// The processes that share the mesh lost contact.
    Lost,
}

impl std::fmt::Display for MeshError {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Outside(site) => write!(formatter, "site {site} is outside the box"),
            Self::Coincident(site) => write!(formatter, "site {site} coincides with another"),
            Self::Cut(site) => write!(formatter, "cell {site} could not be cut"),
            Self::Lost => write!(formatter, "the processes lost contact"),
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

/// Numbers for each cell of a message: its shape and the number of its faces.
const CELL: usize = 6;
/// Numbers for each face: the cell on the right with the image of its site,
/// the area and the centre. The rest follows from the sites. At a wall the
/// normal replaces the centre, which comes later.
const FACE: usize = 5;

impl Block {
    /// The cells, their faces, and the centres of the faces at walls.
    fn write(&self, sites: &[Vec3], domain: Domain) -> Vec<f64> {
        let mut words = Vec::with_capacity(CELL * self.shapes.len() + FACE * self.faces.len());
        for shape in &self.shapes {
            words.extend([shape.volume, shape.reach]);
            words.extend(shape.center);
            words.push(0.0);
        }
        let first = self.faces.first().map_or(0, |face| face.left as usize);
        let first = first - first % BLOCK;
        for face in &self.faces {
            words[CELL * (face.left as usize - first) + CELL - 1] += 1.0;
            let (mut code, mut place) = (f64::from(face.right), face.normal);
            if face.right != WALL {
                let straight = sub(sites[face.right as usize], sites[face.left as usize]);
                let mut far = sub(face.offset, straight);
                if domain.shear.rate != 0.0 {
                    far[1] -= domain.shear.moved * (far[0] / domain.width[0]).round();
                }
                let image = (0..3).rev().fold(0.0, |image, k| {
                    3.0 * image + (far[k] / domain.width[k]).round() + 1.0
                });
                code += IMAGES * image;
                place = face.from_left;
            }
            words.extend([code, face.area]);
            words.extend(place);
        }
        for face in self.faces.iter().filter(|face| face.right == WALL) {
            words.extend(face.from_left);
        }
        words
    }
}

/// More than any index of a cell.
const IMAGES: f64 = 4_294_967_296.0;

/// Puts a message of [`Block::write`] in its place. False if it does not fit.
fn read(
    mut words: &[f64],
    first: usize,
    (shapes, mut faces): (&mut [Shape], &mut [Face]),
    sites: &[Vec3],
    domain: Domain,
) -> bool {
    let sizes = [CELL * shapes.len(), FACE * faces.len()];
    if words.len() < sizes[0] + sizes[1] {
        return false;
    }
    let (cells, rest) = words.split_at(sizes[0]);
    let (sides, walls) = rest.split_at(sizes[1]);
    words = sides;
    let mut walls = walls.as_chunks::<3>().0.iter();
    for (k, (shape, cell)) in shapes
        .iter_mut()
        .zip(cells.as_chunks::<CELL>().0)
        .enumerate()
    {
        let left = first + k;
        *shape = Shape {
            volume: cell[0],
            reach: cell[1],
            center: [cell[2], cell[3], cell[4]],
        };
        let Some((own, more)) = faces.split_at_mut_checked(cell[5] as usize) else {
            return false;
        };
        let (sides, rest) = words.split_at(FACE * own.len());
        (faces, words) = (more, rest);
        for (face, side) in own.iter_mut().zip(sides.as_chunks::<FACE>().0) {
            let place = [side[2], side[3], side[4]];
            let (image, right) = ((side[0] / IMAGES) as u32, (side[0] % IMAGES) as u32);
            *face = Face {
                left: left as u32,
                right,
                area: side[1],
                normal: place,
                from_left: place,
                offset: [0.0; 3],
                boost: 0.0,
            };
            if right == WALL {
                let Some(center) = walls.next() else {
                    return false;
                };
                face.from_left = *center;
            } else {
                let steps = [image % 3, image / 3 % 3, image / 9].map(|k| f64::from(k) - 1.0);
                let moved = domain.image(steps);
                face.boost = domain.boost(steps[0]);
                // As in `build_cell`.
                face.offset = sub(add(sites[right as usize], moved), sites[left]);
                face.normal = scale(1.0 / norm(face.offset), face.offset);
            }
        }
    }
    faces.is_empty() && words.is_empty() && walls.next().is_none()
}

/// The cells and faces of all processes, each of which has built its blocks,
/// or nothing if it failed. Nothing if any process has nothing. `cuts` holds the
/// first block of each process.
fn gather(
    peers: &dyn Peers,
    cuts: &[usize],
    own: Option<Vec<Block>>,
    sites: &[Vec3],
    domain: Domain,
) -> Option<(Vec<Shape>, Vec<Face>)> {
    // The number of faces and of words of each block, then their words.
    let message = own.map_or_else(Vec::new, |own| {
        let words: Vec<Vec<f64>> = own.par_iter().map(|b| b.write(sites, domain)).collect();
        let sizes = own.iter().zip(&words);
        let sizes: Vec<f64> = sizes
            .flat_map(|(block, words)| [block.faces.len() as f64, words.len() as f64])
            .collect();
        let parts = [&sizes[..]]
            .into_iter()
            .chain(words.iter().map(|words| &words[..]));
        // The mark tells no blocks from a failure.
        join([&[0.0][..]].into_iter().chain(parts).collect())
    });
    let messages = share(peers, message).ok()?;
    let blocks = sites.len().div_ceil(BLOCK);
    let mut parts = Vec::with_capacity(blocks);
    for (cut, message) in cuts.windows(2).zip(&messages) {
        let count = cut[1] - cut[0];
        let (sizes, mut words) = message.get(1..)?.split_at_checked(2 * count)?;
        for size in sizes.as_chunks::<2>().0 {
            let (own, more) = words.split_at_checked(size[1] as usize)?;
            parts.push((size[0] as usize, own));
            words = more;
        }
    }
    let nothing = Shape {
        volume: 0.0,
        center: [0.0; 3],
        reach: 0.0,
    };
    let mut shapes = vec![nothing; sites.len()];
    let nothing = Face {
        left: 0,
        right: WALL,
        area: 0.0,
        normal: [0.0; 3],
        from_left: [0.0; 3],
        offset: [0.0; 3],
        boost: 0.0,
    };
    let mut faces = vec![nothing; parts.iter().map(|part| part.0).sum()];
    let mut rest = &mut faces[..];
    let mut places = Vec::with_capacity(blocks);
    for ((count, words), shapes) in parts.into_iter().zip(shapes.chunks_mut(BLOCK)) {
        let (own, more) = rest.split_at_mut(count);
        places.push((words, (shapes, own)));
        rest = more;
    }
    places
        .into_par_iter()
        .enumerate()
        .all(|(block, (words, places))| read(words, block * BLOCK, places, sites, domain))
        .then_some((shapes, faces))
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

/// The box itself among its 27 images.
const HOME: u8 = 13;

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
    let side = |k: usize| match domain.periodic[k] {
        // The own images do this too, but not at a slant.
        true if k == 0 && domain.shear.rate != 0.0 => [-width[k], width[k]],
        true => [-0.5 * width[k], 0.5 * width[k]],
        false => [-center[k], width[k] - center[k]],
    };
    let sides: [[f64; 2]; 3] = std::array::from_fn(side);
    body.cuboid(sides.map(|side| side[0]), sides.map(|side| side[1]));
    // The place from which image 0 to 26 of the sites is seen. Image 13 is the box.
    let seen_from = |image: u8| {
        let steps = [image % 3, image / 3 % 3, image / 9].map(|k| f64::from(k) - 1.0);
        let moved = domain.image(steps);
        (sub(center, moved), moved)
    };
    let exists = |image: u8| {
        let home = [image % 3 == 1, image / 3 % 3 == 1, image / 9 == 1];
        (0..3).all(|k| home[k] || domain.periodic[k])
    };
    queue.clear();
    for image in 0..27 {
        if exists(image) {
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
    let first = out.faces.len();
    measure(site, body, out);
    if domain.shear.rate != 0.0 {
        for face in out.faces[first..].iter_mut().filter(|f| f.right != WALL) {
            let straight = sites[face.right as usize][0] - center[0];
            face.boost = domain.boost(((face.offset[0] - straight) / width[0]).round());
        }
    }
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
                boost: 0.0,
            });
        }
    }
    out.shapes.push(Shape {
        volume: volume / 6.0,
        center: scale(1.0 / (4.0 * volume), moment),
        reach: body.reach().sqrt(),
    });
}

/// For each cell, where its faces begin, and the faces in rising order.
fn members(count: usize, faces: &[Face]) -> (Vec<u32>, Vec<u32>) {
    let sides = |face: &Face| [face.left, face.right];
    let counts: Vec<AtomicU32> = (0..count).map(|_| AtomicU32::new(0)).collect();
    let faces = faces.par_iter().enumerate().with_min_len(1024);
    faces.clone().for_each(|(_, face)| {
        for cell in sides(face).into_iter().filter(|&cell| cell != WALL) {
            counts[cell as usize].fetch_add(1, Relaxed);
        }
    });
    let mut starts = Vec::with_capacity(count + 1);
    starts.push(0);
    let mut last = 0;
    for count in &counts {
        last += count.swap(last, Relaxed);
        starts.push(last);
    }
    // Each entry takes the next free place of its cell.
    let places: Vec<AtomicU32> = (0..last).map(|_| AtomicU32::new(0)).collect();
    faces.for_each(|(index, face)| {
        for cell in sides(face).into_iter().filter(|&cell| cell != WALL) {
            let place = counts[cell as usize].fetch_add(1, Relaxed);
            places[place as usize].store(index as u32, Relaxed);
        }
    });
    let mut members: Vec<u32> = places.into_iter().map(AtomicU32::into_inner).collect();
    let mut rest = &mut members[..];
    let mut rows = Vec::with_capacity(count.div_ceil(BLOCK));
    for first in (0..count).step_by(BLOCK) {
        let last = (first + BLOCK).min(count);
        let (row, more) = rest.split_at_mut((starts[last] - starts[first]) as usize);
        rows.push((first..last, row));
        rest = more;
    }
    rows.into_par_iter().for_each(|(cells, mut row)| {
        for cell in cells {
            let (own, more) = row.split_at_mut((starts[cell + 1] - starts[cell]) as usize);
            own.sort_unstable();
            row = more;
        }
    });
    (starts, members)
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
            let built: Vec<Result<Block, MeshError>> = range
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
                .collect();
            // The first error does not depend on the threads.
            built.into_iter().collect()
        };
        let shared = current()
            .filter(|peers| peers.size() > 1)
            .and_then(|peers| {
                let (rank, size) = (peers.rank(), peers.size());
                let own = build(range(rank, size, blocks)).ok();
                let cuts: Vec<_> = (0..size).map(|r| range(r, size, blocks).start).collect();
                gather(
                    &*peers,
                    &[&cuts[..], &[blocks]].concat(),
                    own,
                    sites,
                    domain,
                )
            });
        let (shapes, faces) = if let Some(shared) = shared {
            shared
        } else {
            // Alone, or to find the first error.
            let built = build(0..blocks)?;
            (
                join(built.iter().map(|block| &block.shapes[..]).collect()),
                join(built.iter().map(|block| &block.faces[..]).collect()),
            )
        };
        Ok(Self::from_faces(shapes, faces))
    }

    /// The whole mesh of these sites. Each process gives its own cells, those from
    /// `bounds[rank]`, and the faces that these cells have to later cells or walls,
    /// with global indices. All bounds but the last are multiples of [`BLOCK`].
    pub(crate) fn united(
        peers: &dyn Peers,
        bounds: &[usize],
        (shapes, faces): (&[Shape], &[Face]),
        sites: &[Vec3],
        domain: Domain,
    ) -> Option<Self> {
        let first = bounds[peers.rank()];
        let blocks = shapes.par_chunks(BLOCK).enumerate().map(|(k, shapes)| {
            let start = first + k * BLOCK;
            let place = |cell| faces.partition_point(|face| (face.left as usize) < cell);
            Block {
                shapes: shapes.to_vec(),
                faces: faces[place(start)..place(start + BLOCK)].to_vec(),
            }
        });
        let cuts: Vec<_> = bounds.iter().map(|cell| cell.div_ceil(BLOCK)).collect();
        let (shapes, faces) = gather(peers, &cuts, Some(blocks.collect()), sites, domain)?;
        Some(Self::from_faces(shapes, faces))
    }

    /// A mesh, or the part of one that some of its faces belong to.
    pub(crate) fn from_faces(shapes: Vec<Shape>, faces: Vec<Face>) -> Self {
        let (starts, members) = members(shapes.len(), &faces);
        Self {
            shapes,
            faces,
            starts,
            members,
        }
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
