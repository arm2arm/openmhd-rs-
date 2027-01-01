//! Stencils and shared fluxes for gas held in pieces. The gas mesh has every
//! face of each owned cell, but only part of the fan around a ghost. Ask its
//! owner for the missing adjacency and then import just the centre and A of
//! the outer ring. No rank assembles a complete mesh, gas or field catalogue.
use super::{Fit, Fits, Vec3, norm, sub, turn};
use crate::{gas::Gas, voronoi::WALL};
use mhd_parallel::peers::{Part, current, exchange_sized, ordered};
use rayon::prelude::*;
use std::num::NonZeroUsize;

fn owner(bounds: &[usize], name: usize) -> usize {
    bounds.partition_point(|&b| b <= name) - 1
}

/// First-ring connectivity in global row numbers. The outer table is sparse
/// and is discarded as soon as the owned fits have been evaluated.
pub(super) struct Stencil {
    near: Vec<Vec<u32>>,
    outer: Part,
    samples: Vec<[f64; 6]>,
}

impl Stencil {
    pub(super) fn new(gas: &Gas, potential: &[Vec3]) -> Result<Self, &'static str> {
        let local = gas.part().ok_or("missing gas partition")?;
        let peers = current().ok_or("missing field peers")?;
        let mut near = vec![Vec::new(); gas.len()];
        let mut requests = vec![Vec::new(); peers.size()];
        let own = gas.own();
        for face in &gas.mesh.faces {
            if face.right == WALL {
                continue;
            }
            let (i, j) = (face.left as usize, face.right as usize);
            for (here, there) in [(i, j), (j, i)] {
                if own.contains(&here) {
                    near[here].push(gas.name(there) as u32);
                } else {
                    let name = gas.name(here);
                    requests[owner(local.bounds(), name)].push(name as f64);
                }
            }
        }
        for names in &mut requests {
            names.sort_unstable_by(f64::total_cmp);
            names.dedup();
        }
        let wanted = exchange_sized(&*peers, requests).map_err(|_| "missing stencil requests")?;
        let mut replies = vec![Vec::new(); peers.size()];
        for (out, names) in replies.iter_mut().zip(wanted) {
            for name in names {
                let i = local.place(name as usize).expect("requested owned cell");
                out.extend([name, near[i].len() as f64]);
                out.extend(near[i].iter().copied().map(f64::from));
            }
        }
        let replies = exchange_sized(&*peers, replies).map_err(|_| "missing stencil replies")?;
        for row in &replies {
            let mut cursor = row.iter().copied();
            while let Some(name) = cursor.next() {
                let i = local.place(name as usize).expect("requested ghost");
                let count = cursor.next().expect("adjacency length") as usize;
                near[i].extend(cursor.by_ref().take(count).map(|name| name as u32));
            }
        }
        let copies = near.iter().flatten().copied().collect();
        let outer =
            Part::new(&*peers, local.bounds(), copies).map_err(|_| "invalid second ring")?;
        if peers.profiler().is_some() {
            println!(
                "MPI_FIELD {} {} {} {} {}",
                peers.rank(),
                gas.count(),
                own.len(),
                gas.len(),
                outer.len()
            );
        }
        let start = outer.own().start;
        let samples = outer.rows(NonZeroUsize::MIN, |place| {
            let i = own.start + (place - start);
            let [x, y, z] = gas.center(i);
            let [a, b, c] = potential[i];
            [x, y, z, a, b, c]
        });
        Ok(Self {
            near,
            outer,
            samples,
        })
    }

    pub(super) fn points(&self, gas: &Gas, cell: usize, h: f64) -> Vec<(Vec3, Vec3)> {
        let local = gas.part().expect("divided stencil");
        let mut indices = Vec::with_capacity(256);
        indices.push(gas.name(cell) as u32);
        for &name in &self.near[cell] {
            indices.push(name);
            let place = local.place(name as usize).expect("first ring");
            indices.extend_from_slice(&self.near[place]);
        }
        // Same order and cutoff as resolution::rings, even across a periodic seam.
        indices.sort_unstable();
        indices.dedup();
        let origin = gas.center(cell);
        indices
            .into_iter()
            .filter_map(|name| {
                let place = self.outer.place(name as usize).expect("outer ring");
                let [x, y, z, a, b, c] = self.samples[place];
                let offset = gas.domain.nearest_image(sub([x, y, z], origin));
                (norm(offset) <= 4.0 * h).then_some((offset, [a, b, c]))
            })
            .collect()
    }
}

// One presence/linear flag, A, nine derivatives, eighteen curvatures, and
// the componentwise lower and upper bounds. The mean is common to the team.
const WORDS: usize = 37;

fn encode(fit: Option<&Fit>) -> [f64; WORDS] {
    let mut row = [0.0; WORDS];
    if let Some(f) = fit {
        row[0] = if f.linear { 2.0 } else { 1.0 };
        row[1..4].copy_from_slice(&f.value);
        row[4..13].copy_from_slice(f.slopes.as_flattened());
        row[13..31].copy_from_slice(f.bends.as_flattened());
        row[31..34].copy_from_slice(&f.low);
        row[34..].copy_from_slice(&f.high);
    }
    row
}

fn decode(row: [f64; WORDS], mean: Vec3) -> Option<Box<Fit>> {
    (row[0] != 0.0).then(|| {
        Box::new(Fit {
            value: row[1..4].try_into().unwrap(),
            slopes: row[4..13].as_chunks::<3>().0.try_into().unwrap(),
            bends: row[13..31].as_chunks::<6>().0.try_into().unwrap(),
            low: row[31..34].try_into().unwrap(),
            high: row[34..].try_into().unwrap(),
            linear: row[0] == 2.0,
            mean,
        })
    })
}

pub(super) fn fits(gas: &Gas, a: &[Vec3], mean: Vec3) -> Result<Fits, &'static str> {
    let stencil = Stencil::new(gas, a)?;
    let own = gas.own();
    let local: Result<Fits, _> = own
        .clone()
        .into_par_iter()
        .map(|i| Fit::on(gas, (a, mean), i, Some(&stencil)))
        .collect();
    drop(stencil);
    if gas.most(f64::from(local.is_err())) != 0.0 {
        return Err("a divided cell has no gradient");
    }
    let local = local?;
    let rows = gas.rows(|i| encode(local[i - own.start].as_deref()));
    Ok(rows.into_par_iter().map(|row| decode(row, mean)).collect())
}

/// Velocity gradients also require complete face lists.
pub(super) fn turns(gas: &Gas, fits: &Fits) -> Vec<[Vec3; 3]> {
    let compute = |i: usize| fits[i].as_ref().map_or([[0.0; 3]; 3], |_| turn(gas, i));
    if gas.part().is_none() {
        return (0..gas.len()).into_par_iter().map(compute).collect();
    }
    let flat = gas.rows::<9>(|i| *compute(i).as_flattened().first_chunk().unwrap());
    flat.into_iter()
        .map(|row| *row.as_chunks::<3>().0.first_chunk().unwrap())
        .collect()
}

/// Preserve the reference addition order for cumulative work and heat.
/// Only the running scalars, never the cell catalogue, cross the team.
pub(super) fn totals<const N: usize>(
    gas: &Gas,
    start: [f64; N],
    fold: impl FnOnce([f64; N]) -> [f64; N],
) -> [f64; N] {
    if gas.part().is_none() {
        return fold(start);
    }
    let peers = current().expect("missing gas peers");
    ordered(&*peers, start, fold).expect("lost field reduction")
}

/// Evaluate a shared face once on the rank with its left cell. The mesh
/// delivers its copy to the other owner in exactly the same order. Check
/// both end points and the periodic image before accepting the transfer.
pub(super) fn faces<const N: usize>(
    gas: &Gas,
    evaluate: impl Fn(usize) -> [f64; N] + Send + Sync,
) -> Vec<[f64; N]> {
    let faces = &gas.mesh.faces;
    let Some(part) = gas.part() else {
        let values: Vec<_> = (0..faces.len()).into_par_iter().map(evaluate).collect();
        #[cfg(test)]
        tests::record(gas, &values);
        return values;
    };
    let peers = current().expect("missing gas peers");
    let own = gas.own();
    let mut values: Vec<_> = faces
        .par_iter()
        .enumerate()
        .map(|(k, f)| {
            if own.contains(&(f.left as usize)) {
                evaluate(k)
            } else {
                [0.; N]
            }
        })
        .collect();
    let mut out = vec![Vec::new(); peers.size()];
    let mut take = vec![Vec::new(); peers.size()];
    for (k, face) in faces.iter().enumerate() {
        if face.right == WALL {
            continue;
        }
        let (i, j) = (face.left as usize, face.right as usize);
        if !own.contains(&i) {
            take[owner(part.bounds(), gas.name(i))].push(k);
        } else if !own.contains(&j) {
            let row = &mut out[owner(part.bounds(), gas.name(j))];
            row.extend([gas.name(i) as f64, gas.name(j) as f64]);
            row.extend(face.offset);
            row.extend(values[k]);
        }
    }
    let counts: Vec<_> = take.iter().map(|row| row.len() * (N + 5)).collect();
    let received = peers.exchange(out, &counts).expect("lost face transfers");
    for (row, wanted) in received.iter().zip(take) {
        assert_eq!(row.len(), wanted.len() * (N + 5));
        for (item, k) in row.chunks_exact(N + 5).zip(wanted) {
            let face = &faces[k];
            assert_eq!(item[0], gas.name(face.left as usize) as f64);
            assert_eq!(item[1], gas.name(face.right as usize) as f64);
            assert_eq!(item[2..5], face.offset);
            values[k].copy_from_slice(&item[5..]);
        }
    }
    #[cfg(test)]
    tests::record(gas, &values);
    values
}

#[cfg(test)]
mod tests;
