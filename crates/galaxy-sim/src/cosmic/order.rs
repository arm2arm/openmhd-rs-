//! Sorts the matter of a box along a Peano–Hilbert curve, so that neighbours in
//! space are neighbours in memory and belong to few processes.

use super::{CosmicError, Dark, Universe};
use crate::{
    gas::{Conserved, Gas, bounds},
    vector::Vec3,
    voronoi::Domain,
};
use mhd_parallel::{
    partition::{KEY_BITS, hilbert_key},
    peers::{Peers, current, exchange_sized, range},
};
use rayon::prelude::*;

/// Levels of the cubes that travel as a whole.
const LEVELS: u32 = 6;

/// Place of a point along the curve.
pub(crate) fn hilbert(x: Vec3, domain: &Domain) -> u64 {
    let side = (1_u64 << KEY_BITS) as f64;
    let place = |k: usize| {
        let part = (x[k] / domain.width[k] * side).max(0.0) as u64;
        part.min((1 << KEY_BITS) - 1)
    };
    hilbert_key(std::array::from_fn(place))
}

/// The old places in the order of the keys.
fn order_of(keys: &[u64]) -> Vec<usize> {
    let mut order: Vec<usize> = (0..keys.len()).collect();
    order.par_sort_unstable_by_key(|&i| (keys[i], i));
    order
}

/// Sorts rows by their keys, and equal keys by their old order. `first` is the index
/// of the first own row among all. Returns the rows from `bounds[rank]` to
/// `bounds[rank + 1]` of the new order. The result does not depend on the processes.
fn sorted<const N: usize>(
    peers: Option<&dyn Peers>,
    keys: &[u64],
    rows: Vec<[f64; N]>,
    first: usize,
    bounds: &[usize],
) -> Result<Vec<[f64; N]>, String> {
    let order = order_of(keys);
    let Some(peers) = peers else {
        return Ok(order.into_par_iter().map(|i| rows[i]).collect());
    };
    let (rank, size) = (peers.rank(), peers.size());
    // Every cube goes to one process, which finds the order of its rows.
    let cube = |key: u64| (key >> (3 * (KEY_BITS - LEVELS))) as usize;
    let mut counts = vec![0_i64; 1 << (3 * LEVELS)];
    keys.iter().for_each(|&key| counts[cube(key)] += 1);
    peers.sum(&mut counts)?;
    let all: usize = counts.iter().sum::<i64>() as usize;
    // By the middle of the rows of the cube.
    let mut before = 0;
    let mut owner = Vec::with_capacity(counts.len());
    let mut start = None;
    for &count in &counts {
        let count = count as usize;
        let to = ((2 * before + count) * size / (2 * all).max(1)).min(size - 1);
        if to == rank && start.is_none() {
            start = Some(before);
        }
        owner.push(to);
        before += count;
    }
    let mut out = vec![Vec::new(); size];
    for i in order {
        let row = &mut out[owner[cube(keys[i])]];
        // Both halves of the key are exact.
        let halves = [keys[i] >> 32, keys[i] & 0xffff_ffff];
        row.extend(halves.map(|half| half as f64));
        row.push((first + i) as f64);
        row.extend(rows[i]);
    }
    let found = exchange(peers, out)?;
    let mut found: Vec<&[f64]> = found
        .iter()
        .flat_map(|row| row.chunks_exact(N + 3))
        .collect();
    found.par_sort_unstable_by_key(|row| (row[0] as u64, row[1] as u64, row[2] as usize));
    // Then each row goes to the process with its place.
    let start = start.unwrap_or(0);
    let mut out = vec![Vec::new(); size];
    let mut to = 0;
    for (k, row) in found.iter().enumerate() {
        while start + k >= bounds[to + 1] {
            to += 1;
        }
        out[to].extend(&row[3..]);
    }
    let found = exchange(peers, out)?;
    let rows: Vec<[f64; N]> = found
        .iter()
        .flat_map(|row| row.as_chunks::<N>().0)
        .copied()
        .collect();
    if peers_agree(peers, rows.len() == bounds[rank + 1] - bounds[rank])? {
        Ok(rows)
    } else {
        Err("rows were lost in sorting".into())
    }
}

fn peers_agree(peers: &dyn Peers, good: bool) -> Result<bool, String> {
    let mut bad = [f64::from(u8::from(!good))];
    peers.most(&mut bad)?;
    Ok(bad == [0.0])
}

/// As [`exchange_sized`], with the own message in its place.
fn exchange(peers: &dyn Peers, mut out: Vec<Vec<f64>>) -> Result<Vec<Vec<f64>>, String> {
    let own = std::mem::take(&mut out[peers.rank()]);
    let mut found = exchange_sized(peers, out)?;
    found[peers.rank()] = own;
    Ok(found)
}

impl Universe {
    /// Sorts the cells and the dark matter by their place along a curve. Sums then
    /// run in another order, which changes the last digits of later steps, so call
    /// this at times that do not depend on the number of processes.
    pub fn sort(&mut self) -> Result<(), CosmicError> {
        self.sort_rows(None)
    }

    /// Sort as in [Self::sort] and carry one external ID per owned dark row.
    /// All peers must call the same variant. IDs never enter the ordering key.
    pub fn sort_with_dark_ids(&mut self, ids: &mut [u32]) -> Result<(), CosmicError> {
        self.sort_rows(Some(ids))
    }

    fn sort_rows(&mut self, ids: Option<&mut [u32]>) -> Result<(), CosmicError> {
        if self.sources.is_some() {
            return Err(CosmicError::Setup(
                "star formation requires stable cell order",
            ));
        }
        let peers = current().filter(|_| self.divided.is_some());
        let peers = peers.as_deref();
        // A bad label count must fail before any carried field is reordered.
        if let Some(labels) = ids.as_deref() {
            let valid = labels.len() == self.dark.len();
            if !peers
                .map_or(Ok(valid), |p| peers_agree(p, valid))
                .map_err(CosmicError::Gravity)?
            {
                return Err(CosmicError::Setup("wrong number of dark IDs"));
            }
        }
        let (rank, size) = peers.map_or((0, 1), |p| (p.rank(), p.size()));
        let gas = &self.gas;
        let (own, domain) = (gas.own(), gas.domain);
        let count = gas.count();
        let loads = self.loads.len() == self.pull.len();
        let load = |k: usize| if loads { self.loads[k].1 } else { 0.0 };
        let keys: Vec<_> = (gas.sites[own.clone()].par_iter())
            .map(|&x| hilbert(x, &domain))
            .collect();
        let ends = bounds(count, size);
        let magnetic = match (&self.carried, &self.field_ids) {
            (Some(field), Some(ids)) => {
                let heat = field.heat.as_ref().expect("divided field has heat");
                let rows = own
                    .clone()
                    .map(|i| {
                        let [x, y, z] = field.potential[i];
                        [f64::from(ids[i - own.start]), x, y, z, heat.energy[i]]
                    })
                    .collect();
                Some(sorted(peers, &keys, rows, ends[rank], &ends).map_err(CosmicError::Gravity)?)
            }
            _ => None,
        };
        let serial = (self.carried.is_some() && self.field_ids.is_none()).then(|| order_of(&keys));
        let rows = own.clone().into_par_iter().map(|cell| {
            let (k, q) = (cell - own.start, &gas.cells[cell]);
            let ([x, y, z], [u, v, w], [a, b, c]) = (gas.sites[cell], q.momentum, self.pull[k]);
            let [s, t, o, e] = q.tracers;
            let volume = gas.mesh.shapes[cell].volume;
            let load = load(k);
            [
                x, y, z, q.mass, u, v, w, q.energy, s, t, o, e, volume, a, b, c, load,
            ]
        });
        let cells = sorted(peers, &keys, rows.collect(), ends[rank], &ends);
        let cells = cells.map_err(CosmicError::Gravity)?;
        let particles = self.particles();
        let ends: Vec<_> = (0..=size)
            .map(|r| {
                if r == size {
                    particles
                } else {
                    range(r, size, particles).start
                }
            })
            .collect();
        let keys: Vec<_> = self
            .dark
            .par_iter()
            .map(|p| hilbert(p.position, &domain))
            .collect();
        // Repeat the same permutation on the labels alone. In particular
        // equal keys use the old global row, even across a rank boundary.
        // Every u32 is exactly representable in the exchange's f64 words.
        let labels = if let Some(ids) = ids {
            let rows = ids.iter().map(|&id| [f64::from(id)]).collect();
            let sorted_ids =
                sorted(peers, &keys, rows, ends[rank], &ends).map_err(CosmicError::Gravity)?;
            Some((ids, sorted_ids))
        } else {
            None
        };
        let rows = self.dark.par_iter().enumerate().map(|(k, p)| {
            let k = own.len() + k;
            let ([x, y, z], [u, v, w], [a, b, c]) = (p.position, p.velocity, self.pull[k]);
            [p.mass, x, y, z, u, v, w, a, b, c, load(k)]
        });
        let dark = sorted(peers, &keys, rows.collect(), ends[rank], &ends);
        let dark = dark.map_err(CosmicError::Gravity)?;

        let sites = cells.iter().map(|r| [r[0], r[1], r[2]]).collect();
        let contents = cells.iter().map(|r| Conserved {
            mass: r[3],
            momentum: [r[4], r[5], r[6]],
            energy: r[7],
            tracers: [r[8], r[9], r[10], r[11]],
        });
        let contents = contents.collect();
        let mut next = if self.divided.is_some() {
            let volumes: Vec<_> = cells.iter().map(|r| r[12]).collect();
            Gas::divided(
                domain,
                gas.gamma,
                gas.motion,
                count,
                (sites, contents),
                &volumes,
            )?
        } else {
            Gas::restore(domain, gas.gamma, gas.motion, sites, contents)?
        };
        (next.floor, next.added) = (gas.floor, gas.added);
        (next.faint, next.cool) = (gas.faint, gas.cool);
        // Publish the field only after every sort and the new mesh succeeded.
        if let (Some(field), Some(rows)) = (&mut self.carried, magnetic) {
            let first = next.own().start;
            let data = next.rows(|i| {
                let [_, x, y, z, e] = rows[i - first];
                [x, y, z, e]
            });
            field.potential = data.iter().map(|r| [r[0], r[1], r[2]]).collect();
            field.heat.as_mut().unwrap().energy = data.iter().map(|r| r[3]).collect();
            self.field_ids = Some(rows.iter().map(|r| r[0] as u32).collect());
        } else if let (Some(field), Some(order)) = (&mut self.carried, serial) {
            field.sort(&order);
        }
        self.gas = next;
        let pulls = cells.iter().map(|r| [r[13], r[14], r[15]]);
        self.pull = pulls
            .chain(dark.iter().map(|r| [r[7], r[8], r[9]]))
            .collect();
        if loads {
            // Which rank found a row matters only if every process holds all of them.
            let works = cells
                .iter()
                .map(|r| r[16])
                .chain(dark.iter().map(|r| r[10]));
            self.loads = if self.divided.is_some() {
                works.map(|work| (rank, work)).collect()
            } else {
                Vec::new()
            };
        }
        if let Some((ids, sorted_ids)) = labels {
            for (id, [value]) in ids.iter_mut().zip(sorted_ids) {
                *id = value as u32;
            }
        }
        self.dark = dark
            .iter()
            .map(|r| Dark {
                mass: r[0],
                position: [r[1], r[2], r[3]],
                velocity: [r[4], r[5], r[6]],
            })
            .collect();
        Ok(())
    }
}
