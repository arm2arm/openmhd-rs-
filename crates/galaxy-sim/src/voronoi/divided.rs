//! The cells of one process, built from its own sites and the ones near them.
//!
//! A cell depends on the sites within twice the distance of its farthest corner.
//! Each process asks the others for the sites in boxes around its own cells, and
//! builds a cell again with a larger box if the first one was too small. Sites keep
//! their global order, so that every cell has the bits of a mesh built as a whole.

use super::{BLOCK, Block, Domain, Face, MeshError, Polyhedron, Shape, WALL, build_cell};
use crate::{
    search::{Parts, Search},
    vector::{Vec3, add, sub},
};
use mhd_parallel::peers::{Peers, exchange_sized, share, timed};
use rayon::prelude::*;
use std::{
    collections::BinaryHeap,
    ops::Range,
    sync::atomic::{AtomicBool, Ordering::Relaxed},
};

/// Lowest and highest corner.
type Bounds = [Vec3; 2];

const NOTHING: Bounds = [[f64::INFINITY; 3], [f64::NEG_INFINITY; 3]];

/// Boxes with which all processes tell the others where their sites are. Each has at least
/// 8 and at most 64 of them.
const PLACES: usize = 4096;

/// Space beyond the reach of a cell, for rounding.
const SPARE: f64 = 1.0 + 1e-6;

fn union(a: Bounds, b: Bounds) -> Bounds {
    [
        std::array::from_fn(|k| a[0][k].min(b[0][k])),
        std::array::from_fn(|k| a[1][k].max(b[1][k])),
    ]
}

fn overlap(a: &Bounds, b: &Bounds) -> bool {
    (0..3).all(|k| a[0][k] <= b[1][k] && b[0][k] <= a[1][k])
}

fn around(x: Vec3, reach: f64) -> Bounds {
    [x.map(|x| x - reach), x.map(|x| x + reach)]
}

/// The images of the box in which others look for a region.
fn images(domain: &Domain) -> Vec<Vec3> {
    let steps = (0..27).map(|i| [i % 3, i / 3 % 3, i / 9].map(|k| f64::from(k) - 1.0));
    let exists = |steps: &Vec3| (0..3).all(|k| domain.periodic[k] || steps[k] == 0.0);
    steps.filter(exists).map(|s| domain.image(s)).collect()
}

/// Sites of other processes inside `regions`, by their global index.
fn import(
    peers: &dyn Peers,
    first: usize,
    sites: &[Vec3],
    search: &Search,
    regions: &[Bounds],
    domain: &Domain,
) -> Result<Vec<(u32, Vec3)>, String> {
    let (rank, size) = (peers.rank(), peers.size());
    let count = (PLACES / size).clamp(8, 64);
    let run = sites.len().div_ceil(count).max(1);
    let mut places = vec![NOTHING; count];
    for (place, sites) in places.iter_mut().zip(sites.chunks(run)) {
        *place = sites.iter().fold(NOTHING, |all, x| union(all, [*x, *x]));
    }
    let message = places.iter().flatten().flatten().copied().collect();
    let places = share(peers, message)?;
    let whole = regions.iter().fold(NOTHING, |all, r| union(all, *r));
    let images = images(domain);
    let ask = |r: usize| {
        let mut wanted = Vec::new();
        if r == rank {
            return wanted;
        }
        let places: Vec<Bounds> = places[r]
            .as_chunks::<6>()
            .0
            .iter()
            .map(|w| [[w[0], w[1], w[2]], [w[3], w[4], w[5]]])
            .collect();
        for &image in &images {
            // The region as seen from inside the box.
            let seen = |region: &Bounds| region.map(|x| sub(x, image));
            let whole = seen(&whole);
            let near: Vec<_> = places.iter().filter(|p| overlap(p, &whole)).collect();
            if near.is_empty() {
                continue;
            }
            for region in regions.iter().map(seen) {
                if near.iter().any(|place| overlap(place, &region)) {
                    wanted.extend(region.into_iter().flatten());
                }
            }
        }
        wanted
    };
    let out = (0..size).into_par_iter().map(ask).collect();
    let asked = exchange_sized(peers, out)?;
    let answer = |words: &Vec<f64>| {
        let mut found = Vec::new();
        if !words.is_empty() {
            let mut taken = Vec::new();
            taken.resize_with(sites.len(), || AtomicBool::new(false));
            words.as_chunks::<6>().0.par_iter().for_each(|w| {
                let region = [[w[0], w[1], w[2]], [w[3], w[4], w[5]]];
                inside(search, &region, |site| taken[site].store(true, Relaxed));
            });
            let sites = sites.iter().zip(taken).enumerate();
            for (k, (x, _)) in sites.filter(|(_, (_, taken))| taken.load(Relaxed)) {
                found.push((first + k) as f64);
                found.extend(x);
            }
        }
        found
    };
    let answers = exchange_sized(peers, asked.par_iter().map(answer).collect())?;
    // The processes follow each other in the global order.
    let rows = answers.iter().flat_map(|words| words.as_chunks::<4>().0);
    Ok(rows.map(|w| (w[0] as u32, [w[1], w[2], w[3]])).collect())
}

/// Calls `take` for each site of the tree in a region.
fn inside(search: &Search, region: &Bounds, mut take: impl FnMut(usize)) {
    let mut open = vec![0];
    while let Some(node) = open.pop() {
        let (low, high) = search.bounds(node);
        if !overlap(&[low, high], region) {
            continue;
        }
        match search.parts(node) {
            Parts::Nodes(nodes) => open.extend(nodes),
            Parts::Points(names, points) => {
                for (&name, &x) in names.iter().zip(points) {
                    if overlap(&[x, x], region) {
                        take(name as usize);
                    }
                }
            }
        }
    }
}

/// The same result on all processes: an error of the first one that has any.
fn agree(peers: &dyn Peers, own: Option<MeshError>) -> Result<(), MeshError> {
    let words = match own {
        None => Vec::new(),
        Some(MeshError::Outside(site)) => vec![0.0, site as f64],
        Some(MeshError::Coincident(site)) => vec![1.0, site as f64],
        Some(MeshError::Cut(site)) => vec![2.0, site as f64],
        Some(MeshError::Lost) => vec![3.0, 0.0],
    };
    let mut flag = [f64::from(u8::from(!words.is_empty()))];
    peers.most(&mut flag).map_err(|_| MeshError::Lost)?;
    if flag == [0.0] {
        return Ok(());
    }
    let all = share(peers, words).map_err(|_| MeshError::Lost)?;
    let first = all.iter().find(|words| !words.is_empty());
    let first = first.ok_or(MeshError::Lost)?;
    let site = first[1] as usize;
    Err(match first[0] as u8 {
        0 => MeshError::Outside(site),
        1 => MeshError::Coincident(site),
        2 => MeshError::Cut(site),
        _ => MeshError::Lost,
    })
}

/// Shapes of the own cells, and all faces of these cells in the order of the whole
/// mesh, with global indices. `bounds` holds the first cell of each process and the
/// end, `sites` the own ones, and `reach` a guess for the distance of the farthest
/// corner of each own cell. All processes call this together.
pub(crate) fn build(
    peers: &dyn Peers,
    bounds: &[usize],
    sites: &[Vec3],
    reach: &[f64],
    domain: Domain,
) -> Result<(Vec<Shape>, Vec<Face>), MeshError> {
    let (rank, first) = (peers.rank(), bounds[peers.rank()]);
    let outside = sites.iter().position(|x| !domain.contains(*x));
    agree(peers, outside.map(|site| MeshError::Outside(first + site)))?;
    let home = timed(Some(peers), "mesh search", || Search::new(sites));
    let cells = |block: usize| block * BLOCK..((block + 1) * BLOCK).min(sites.len());
    // The cells of a block may lie at opposite sides of a periodic box. The box around
    // them stays small if it holds the images beside the first of them.
    let beside = |i: usize| {
        let start = sites[i / BLOCK * BLOCK];
        add(start, domain.nearest_image(sub(sites[i], start)))
    };
    let mut done: Vec<Option<Block>> = Vec::new();
    done.resize_with(sites.len().div_ceil(BLOCK), || None);
    let mut reach = reach.to_vec();
    // The guess doubles at least, so this ends when a region covers the box.
    for last in [false; 60].into_iter().chain([true]) {
        let open: Vec<usize> = (0..done.len()).filter(|&b| done[b].is_none()).collect();
        let regions: Vec<Bounds> = open
            .par_iter()
            .map(|&block| {
                let near = |i| around(beside(i), 2.0 * SPARE * reach[i]);
                cells(block).map(near).fold(NOTHING, union)
            })
            .collect();
        let work = || import(peers, first, sites, &home, &regions, &domain);
        let others = timed(Some(peers), "mesh import", work).map_err(|_| MeshError::Lost)?;
        let before = others.partition_point(|(name, _)| (*name as usize) < first);
        let own = sites.iter().enumerate();
        let own = own.map(|(k, x)| ((first + k) as u32, *x));
        let (lower, higher) = others.split_at(before);
        let all = lower.iter().copied().chain(own);
        let (names, points): (Vec<u32>, Vec<Vec3>) = all.chain(higher.iter().copied()).unzip();
        let search = timed(Some(peers), "mesh search", || Search::new(&points));
        let work = || -> Vec<_> {
            open.par_iter()
                .zip(&regions)
                .with_max_len(1)
                .map_init(
                    || (Polyhedron::default(), BinaryHeap::new()),
                    |(body, queue), (&block, region)| {
                        let mut out = Block::default();
                        for site in cells(block) {
                            let place = before + site;
                            build_cell(place, &points, domain, &search, body, queue, &mut out)?;
                        }
                        let range = cells(block);
                        let needed = |(i, shape): (usize, &Shape)| {
                            let [low, high] = around(beside(i), 2.0 * shape.reach * (1.0 + 1e-9));
                            (0..3).all(|k| region[0][k] <= low[k] && high[k] <= region[1][k])
                        };
                        let complete = range.zip(&out.shapes).all(needed);
                        for face in &mut out.faces {
                            face.left = names[face.left as usize];
                            if face.right != WALL {
                                face.right = names[face.right as usize];
                            }
                        }
                        Ok((complete, out))
                    },
                )
                .collect()
        };
        let built = timed(Some(peers), "mesh cells", work);
        let (mut error, mut missing) = (None, 0.0);
        for (&block, built) in open.iter().zip(built) {
            match built {
                Ok((true, out)) => done[block] = Some(out),
                Ok((false, out)) => {
                    // A cell that lacks neighbours is too large, but never too small.
                    for (i, shape) in cells(block).zip(&out.shapes) {
                        let old = reach[i];
                        reach[i] = shape.reach.clamp(old, 2.0 * old);
                    }
                    missing = 1.0;
                }
                Err(MeshError::Coincident(place)) => {
                    let site = names[place] as usize;
                    error = error.or(Some(MeshError::Coincident(site)));
                }
                // The cut may work when all neighbours are there.
                Err(_) if !last => {
                    cells(block).for_each(|i| reach[i] *= 2.0);
                    missing = 1.0;
                }
                Err(MeshError::Cut(place)) => {
                    let site = names[place] as usize;
                    error = error.or(Some(MeshError::Cut(site)));
                }
                Err(other) => error = error.or(Some(other)),
            }
        }
        timed(Some(peers), "mesh wait", || agree(peers, error))?;
        let mut missing = [missing];
        peers.most(&mut missing).map_err(|_| MeshError::Lost)?;
        if missing == [0.0] {
            break;
        }
        if last {
            return Err(MeshError::Lost);
        }
    }
    let done: Vec<Block> = done.into_iter().flatten().collect();
    let shapes = super::join(done.iter().map(|block| &block.shapes[..]).collect());
    let own = super::join(done.iter().map(|block| &block.faces[..]).collect());
    let work = || exchange_faces(peers, bounds, &own);
    let faces = timed(Some(peers), "mesh faces", work).map_err(|_| MeshError::Lost)?;
    debug_assert_eq!(shapes.len(), sites.len());
    debug_assert!(faces.iter().all(|f| bounds[rank] > f.left as usize));
    Ok((shapes, [faces, own].concat()))
}

const FACE: usize = 13;

/// The faces that others took from their cells and that touch own cells. All of
/// these cells have lower indices than the own ones.
fn exchange_faces(peers: &dyn Peers, bounds: &[usize], own: &[Face]) -> Result<Vec<Face>, String> {
    let rank = peers.rank();
    let mine: Range<usize> = bounds[rank]..bounds[rank + 1];
    let mut out = vec![Vec::new(); peers.size()];
    for face in own {
        let right = face.right as usize;
        if face.right == WALL || mine.contains(&right) {
            continue;
        }
        let owner = bounds.partition_point(|&first| first <= right) - 1;
        let row = &mut out[owner];
        row.extend([f64::from(face.left), f64::from(face.right), face.area]);
        row.extend(face.normal);
        row.extend(face.from_left);
        row.extend(face.offset);
        row.push(face.boost);
    }
    let found = exchange_sized(peers, out)?;
    let rows = found.iter().flat_map(|words| words.as_chunks::<FACE>().0);
    let three = |w: &[f64; FACE], k: usize| [w[k], w[k + 1], w[k + 2]];
    let read = |w: &[f64; FACE]| Face {
        left: w[0] as u32,
        right: w[1] as u32,
        area: w[2],
        normal: three(w, 3),
        from_left: three(w, 6),
        offset: three(w, 9),
        boost: w[12],
    };
    Ok(rows.map(read).collect())
}

/// A guess for the distance of the farthest corner of a cell with this volume.
pub(crate) fn guess(volume: f64) -> f64 {
    1.6 * (0.75 / std::f64::consts::PI * volume).cbrt()
}
