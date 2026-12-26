//! Gravity of a layer of matter that repeats sideways and has empty space above and
//! below it.
//!
//! The force is that of the density smoothed with a Gaussian, exp(-k² ε²) in
//! Fourier space with the softening length ε. It is split at a longer length r_s. A
//! grid gives the smooth part, exp(-k² r_s²), and near pairs the rest.
//!
//! On the grid each horizontal mode is folded with the Green function of the open
//! vertical direction, cut off beyond the farthest distance in the layer. Its
//! Fourier transform is known (Vico et al. 2016; Eq. 14 of Rendon Restrepo &
//! Gressel 2026). In a box with [`Shear`](crate::voronoi::Shear) the rows of the grid
//! are shifted along y until they repeat in x, by a phase in Fourier space.

use crate::{
    vector::{Vec3, dot, shift, sub},
    voronoi::Domain,
};
use mhd_parallel::peers::{Peers, current, exchange_sized, noted, range, share_joined};
use rayon::prelude::*;
use rustfft::{Fft, FftPlanner, num_complex::Complex};
use std::{
    f64::consts::{PI, TAU},
    ops::Range,
    sync::Arc,
};

type C = Complex<f64>;

/// Accuracy of the gravity of a layer.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Layer {
    /// Nodes of the grid along each axis.
    pub grid: [usize; 3],
    /// ε in the unit of length.
    pub softening: f64,
    /// r_s over the widest spacing of the grid. About 1.2 hides the grid.
    pub split: f64,
    /// Pairs farther apart than this times r_s only feel the grid.
    pub cutoff: f64,
}

/// What [`Layer::pull`] finds for each particle.
#[derive(Clone, Debug, PartialEq)]
pub struct Pull {
    pub acceleration: Vec<Vec3>,
    /// Potential, including that of the smoothed particle itself. An arbitrary
    /// constant is part of it.
    pub potential: Vec<f64>,
}

/// Nodes below and above the box, for the clouds of particles near its walls.
const GHOST: usize = 1;
/// Acceleration and potential.
const PARTS: usize = 4;

/// Weights of three nodes around a place, in units of the spacing, with node k at
/// k + ½. The first is the lowest node.
fn cloud(place: f64) -> (isize, [f64; 3]) {
    let middle = place.floor();
    let d = place - middle - 0.5;
    let sides = [
        0.5 * (0.5 - d).powi(2),
        0.75 - d * d,
        0.5 * (0.5 + d).powi(2),
    ];
    (middle as isize - 1, sides)
}

/// Transform of the cloud over its integral.
fn window(k: f64, spacing: f64) -> f64 {
    let x = 0.5 * k * spacing;
    if x.abs() < 1e-8 {
        1.0
    } else {
        (x.sin() / x).powi(3)
    }
}

/// Wave number of entry `n` out of `count`, the smallest in size of its aliases.
fn wave(n: usize, count: usize, width: f64) -> f64 {
    let n = n as f64;
    let count = count as f64;
    TAU / width * if n > 0.5 * count { n - count } else { n }
}

/// The next number without prime factors above 5.
fn round(mut count: usize) -> usize {
    loop {
        let mut rest = count;
        for p in [2, 3, 5] {
            while rest.is_multiple_of(p) {
                rest /= p;
            }
        }
        if rest == 1 {
            return count;
        }
        count += 1;
    }
}

/// Transform of ½|z| for k = 0 or of -exp(-k|z|) / 2k, cut off at |z| = `far`.
fn green(k: f64, kz: f64, far: f64) -> f64 {
    let (sin, cos) = (kz * far).sin_cos();
    if k == 0.0 {
        if kz == 0.0 {
            0.5 * far * far
        } else {
            (kz * far * sin + cos - 1.0) / (kz * kz)
        }
    } else {
        -(1.0 + (-k * far).exp() * (kz / k * sin - cos)) / (k * k + kz * kz)
    }
}

struct Plans {
    forward: Arc<dyn Fft<f64>>,
    back: Arc<dyn Fft<f64>>,
}

impl Plans {
    fn new(planner: &mut FftPlanner<f64>, count: usize) -> Self {
        Self {
            forward: planner.plan_fft_forward(count),
            back: planner.plan_fft_inverse(count),
        }
    }
}

impl Layer {
    /// Gravity of `matter`, rows of a place and a mass, at the places themselves.
    /// The box must repeat in x and y and be closed in z.
    ///
    /// Processes in a scope of [`mhd_parallel::peers`] pass the same matter and share the work.
    pub fn pull(&self, domain: &Domain, matter: &[[f64; 4]], gravity: f64) -> Result<Pull, String> {
        let reach = self.reach(domain);
        if domain.periodic != [true, true, false] {
            return Err("a layer repeats in x and y only".into());
        }
        if self.grid.iter().any(|&n| n < 4) || !(self.softening > 0.0 && self.split > 0.0) {
            return Err("wrong accuracy of the gravity".into());
        }
        if 2.0 * reach > domain.width[0].min(domain.width[1]) {
            return Err("the grid is too coarse for the box".into());
        }
        let inside = |row: &[f64; 4]| domain.contains([row[0], row[1], row[2]]) && row[3] >= 0.0;
        if let Some(i) = matter.par_iter().position_first(|row| !inside(row)) {
            return Err(format!("particle {i} is outside the box"));
        }
        let peers = current().filter(|peers| peers.size() > 1);
        let peers = peers.as_deref();
        let bins = noted("layer bins", || Bins::new(domain, matter, reach));
        let own = bins.share(peers);
        let smooth = noted("layer grid", || self.smooth(domain, matter, &own, peers))?;
        let near = noted("layer pairs", || self.near(domain, matter, &bins, &own));
        let rows = smooth.into_par_iter().zip(near);
        let rows =
            rows.map(|(a, b)| -> [f64; PARTS] { std::array::from_fn(|k| gravity * (a[k] + b[k])) });
        let mut rows: Vec<[f64; PARTS]> = rows.collect();
        if let Some(peers) = peers {
            let all = noted("layer rows", || share_joined(peers, rows.into_flattened()))?;
            rows = all.as_chunks().0.to_vec();
        }
        if rows.len() != matter.len() {
            return Err("lost contact to a process".into());
        }
        let (acceleration, potential) = (rows.into_par_iter())
            .map(|[x, y, z, potential]| ([x, y, z], potential))
            .unzip();
        Ok(Pull {
            acceleration,
            potential,
        })
    }

    fn spacing(&self, domain: &Domain) -> Vec3 {
        std::array::from_fn(|k| domain.width[k] / self.grid[k] as f64)
    }

    /// r_s.
    fn length(&self, domain: &Domain) -> f64 {
        self.split * self.spacing(domain).into_iter().fold(0.0, f64::max)
    }

    fn reach(&self, domain: &Domain) -> f64 {
        self.cutoff * self.length(domain)
    }

    /// For each particle, the place on the grid as seen from row `row` of nodes,
    /// which can lie in the next box.
    fn seen(&self, domain: &Domain, row: &[f64; 4], node: isize) -> (usize, f64) {
        let count = self.grid[0] as isize;
        let steps = node.div_euclid(count);
        // The node at home is `steps` boxes away from here, and so is the particle.
        let y = row[1] - steps as f64 * domain.image([1.0, 0.0, 0.0])[1];
        (node.rem_euclid(count) as usize, y)
    }

    /// The part of the grid for the particles of a range, for G = 1. The processes
    /// divide the planes of the grid, and the waves along y.
    fn smooth(
        &self,
        domain: &Domain,
        matter: &[[f64; 4]],
        own: &Range<usize>,
        peers: Option<&dyn Peers>,
    ) -> Result<Vec<[f64; PARTS]>, String> {
        let [nx, ny, _] = self.grid;
        let nz = self.grid[2] + 2 * GHOST;
        let h = self.spacing(domain);
        let half = ny / 2 + 1;
        let (rank, size) = peers.map_or((0, 1), |peers| (peers.rank(), peers.size()));
        let planes_of = |r: usize| range(r, size, nx);
        let waves_of = |r: usize| range(r, size, half);
        let (my_planes, my_waves) = (planes_of(rank), waves_of(rank));
        // The process with a plane or a wave.
        let owners = |of: &dyn Fn(usize) -> Range<usize>| -> Vec<usize> {
            (0..size).flat_map(|r| of(r).map(move |_| r)).collect()
        };
        let (plane_owner, wave_owner) = (owners(&planes_of), owners(&waves_of));
        // Particles by the plane of nodes next to them, each in the order of `matter`.
        let mut planes = vec![Vec::new(); nx];
        for (i, row) in matter.iter().enumerate() {
            planes[((row[0] / h[0]) as usize).min(nx - 1)].push(i as u32);
        }
        let mut planner = FftPlanner::new();
        let (along_x, along_y) = (Plans::new(&mut planner, nx), Plans::new(&mut planner, ny));
        // Beyond this the Green function is zero. The smoothing spreads the matter.
        let length = self.length(domain);
        let far = domain.width[2] + 2.0 * h[2] + 12.0 * length;
        let long = round(((far + domain.width[2] + 12.0 * length) / h[2]).ceil() as usize + 4);
        let along_z = Plans::new(&mut planner, long);
        let slide = domain.image([1.0, 0.0, 0.0])[1] / domain.width[0];
        // By how much the row of nodes at x is shifted along y.
        let phase = |i: usize, n: usize| {
            let angle = wave(n, ny, domain.width[1]) * slide * (i as f64 + 0.5) * h[0];
            C::from_polar(1.0, angle)
        };
        let volume = h[0] * h[1] * h[2];

        // Density in each plane, transformed along y: rows of z for each wave.
        let spectra: Vec<Vec<C>> = my_planes
            .clone()
            .into_par_iter()
            .map(|plane| {
                let mut density = vec![0.0; ny * nz];
                for d in -1..=1 {
                    let source = plane as isize - d;
                    let bucket = source.rem_euclid(nx as isize) as usize;
                    for &i in &planes[bucket] {
                        let row = &matter[i as usize];
                        // Seen from the box of the particle, this plane is here.
                        let node = bucket as isize + d;
                        let (_, y) = self.seen(domain, row, node);
                        let (_, wx) = cloud(row[0] / h[0]);
                        let (y0, wy) = cloud(y / h[1]);
                        let (z0, wz) = cloud(row[2] / h[2]);
                        let mass = row[3] / volume * wx[(d + 1) as usize];
                        for (j, wy) in wy.iter().enumerate() {
                            let j = (y0 + j as isize).rem_euclid(ny as isize) as usize;
                            for (k, wz) in wz.iter().enumerate() {
                                let k = (z0 + k as isize + GHOST as isize) as usize;
                                density[j * nz + k] += mass * wy * wz;
                            }
                        }
                    }
                }
                let mut out = vec![C::default(); half * nz];
                let mut line = vec![C::default(); ny];
                for k in (0..nz).step_by(2) {
                    let second = (k + 1 < nz).then_some(k + 1);
                    for (j, c) in line.iter_mut().enumerate() {
                        c.re = density[j * nz + k];
                        c.im = second.map_or(0.0, |k| density[j * nz + k]);
                    }
                    along_y.forward.process(&mut line);
                    for n in 0..half {
                        let (a, b) = (line[n], line[(ny - n) % ny].conj());
                        let turn = phase(plane, n);
                        out[n * nz + k] = 0.5 * (a + b) * turn;
                        if let Some(k) = second {
                            out[n * nz + k] = (a - b) * C::new(0.0, -0.5) * turn;
                        }
                    }
                }
                out
            })
            .collect();

        // To each process its waves, plane after plane.
        let out = (0..size).into_par_iter().map(|r| {
            let waves = waves_of(r);
            let rows = spectra
                .iter()
                .map(|plane| &plane[waves.start * nz..waves.end * nz]);
            rows.flatten().flat_map(|c| [c.re, c.im]).collect()
        });
        let spectra = traded(peers, out.collect())?;
        let spectrum = |plane: usize, n: usize| {
            let r = plane_owner[plane];
            let row = (plane - planes_of(r).start) * my_waves.len() + n - my_waves.start;
            &spectra[r].as_chunks::<2>().0[row * nz..(row + 1) * nz]
        };

        // For each wave along y: x-transform, fold in z, and back in x. The fields
        // are in rows of z for each x.
        let blocks: Vec<Vec<C>> = my_waves
            .clone()
            .into_par_iter()
            .map(|n| {
                let ky = wave(n, ny, domain.width[1]);
                let mut lines = vec![C::default(); nz * nx];
                for i in 0..nx {
                    for (k, &[re, im]) in spectrum(i, n).iter().enumerate() {
                        lines[k * nx + i] = C::new(re, im);
                    }
                }
                along_x.forward.process(&mut lines);
                let mut fields = vec![C::default(); PARTS * nz * nx];
                let mut column = vec![C::default(); long];
                let mut slope = vec![C::default(); long];
                for m in 0..nx {
                    let edge = TAU / h[0];
                    let kx = wave(m, nx, domain.width[0]) - ky * slide;
                    let kx = kx - edge * (kx / edge).round();
                    let k2 = kx * kx + ky * ky;
                    let flat = window(kx, h[0]) * window(ky, h[1]);
                    column.fill(C::default());
                    for k in 0..nz {
                        column[k] = lines[k * nx + m];
                    }
                    along_z.forward.process(&mut column);
                    for (l, value) in column.iter_mut().enumerate() {
                        let kz = wave(l, long, long as f64 * h[2]);
                        let clouds = (flat * window(kz, h[2])).powi(2);
                        let damp = (-(k2 + kz * kz) * length * length).exp() / clouds;
                        let factor = 4.0 * PI * damp * green(k2.sqrt(), kz, far);
                        *value *= factor / (long * nx * ny) as f64;
                        slope[l] = *value * C::new(0.0, -kz);
                    }
                    along_z.back.process(&mut column);
                    along_z.back.process(&mut slope);
                    for k in 0..nz {
                        let potential = column[k];
                        fields[k * nx + m] = potential * C::new(0.0, -kx);
                        fields[(nz + k) * nx + m] = potential * C::new(0.0, -ky);
                        fields[(2 * nz + k) * nx + m] = slope[k];
                        fields[(3 * nz + k) * nx + m] = potential;
                    }
                }
                along_x.back.process(&mut fields);
                fields
            })
            .collect();

        // To each process its planes, wave after wave.
        let out = (0..size).into_par_iter().map(|r| {
            let mut out = Vec::with_capacity(2 * PARTS * nz * planes_of(r).len() * blocks.len());
            for block in &blocks {
                for plane in planes_of(r) {
                    let row = block[plane..].iter().step_by(nx);
                    out.extend(row.flat_map(|c| [c.re, c.im]));
                }
            }
            out
        });
        let blocks = traded(peers, out.collect())?;
        let field = |plane: usize, n: usize| {
            let r = wave_owner[n];
            let row = (n - waves_of(r).start) * my_planes.len() + plane - my_planes.start;
            &blocks[r].as_chunks::<2>().0[row * PARTS * nz..(row + 1) * PARTS * nz]
        };

        // The fields at the nodes of each plane, and from them at its particles.
        let grids: Vec<Vec<[f64; PARTS]>> = my_planes
            .clone()
            .into_par_iter()
            .map(|plane| {
                let mut out = vec![[0.0; PARTS]; ny * nz];
                let mut line = vec![C::default(); ny];
                let turns: Vec<C> = (0..half).map(|n| phase(plane, n).conj()).collect();
                let rows: Vec<&[[f64; 2]]> = (0..half).map(|n| field(plane, n)).collect();
                for k in 0..nz {
                    for pair in 0..2 {
                        for (n, row) in rows.iter().enumerate() {
                            let part = |c: usize| {
                                let [re, im] = row[c * nz + k];
                                C::new(re, im) * turns[n]
                            };
                            let (a, b) = (part(2 * pair), part(2 * pair + 1));
                            let i = C::new(0.0, 1.0);
                            line[n] = a + i * b;
                            if n > 0 && n < ny - n {
                                line[ny - n] = a.conj() + i * b.conj();
                            }
                        }
                        along_y.back.process(&mut line);
                        for (j, c) in line.iter().enumerate() {
                            out[j * nz + k][2 * pair] = c.re;
                            out[j * nz + k][2 * pair + 1] = c.im;
                        }
                    }
                }
                out
            })
            .collect();
        // To each process the planes around its particles.
        let here: Vec<bool> = (matter[own.clone()].par_iter())
            .fold(
                || vec![false; nx],
                |mut here, row| {
                    let (x0, _) = cloud(row[0] / h[0]);
                    (x0..x0 + 3).for_each(|i| here[i.rem_euclid(nx as isize) as usize] = true);
                    here
                },
            )
            .reduce(
                || vec![false; nx],
                |a, b| a.iter().zip(b).map(|(a, b)| *a || b).collect(),
            );
        let here = here
            .into_iter()
            .map(|here| f64::from(u8::from(here)))
            .collect();
        let needed: Vec<f64> = match peers {
            None => here,
            Some(peers) => share_joined(peers, here)?,
        };
        let out = (0..size).into_par_iter().map(|r| {
            let grids = my_planes.clone().zip(&grids);
            let grids = grids.filter(|(plane, _)| needed[r * nx + plane] == 1.0);
            grids
                .flat_map(|(_, grid)| grid.as_flattened())
                .copied()
                .collect()
        });
        let found = traded(peers, out.collect())?;
        let mut grids: Vec<&[[f64; PARTS]]> = vec![&[]; nx];
        for (r, message) in found.iter().enumerate() {
            let wanted = planes_of(r).filter(|plane| needed[rank * nx + plane] == 1.0);
            for (plane, grid) in wanted.zip(message.as_chunks().0.chunks(ny * nz)) {
                grids[plane] = grid;
            }
        }
        let rows = matter[own.clone()]
            .par_iter()
            .map(|row| {
                let (x0, wx) = cloud(row[0] / h[0]);
                let (z0, wz) = cloud(row[2] / h[2]);
                let mut sum = [0.0; PARTS];
                for (i, wx) in wx.iter().enumerate() {
                    let (plane, y) = self.seen(domain, row, x0 + i as isize);
                    let (y0, wy) = cloud(y / h[1]);
                    for (j, wy) in wy.iter().enumerate() {
                        let j = (y0 + j as isize).rem_euclid(ny as isize) as usize;
                        for (k, wz) in wz.iter().enumerate() {
                            let k = (z0 + k as isize + GHOST as isize) as usize;
                            let node = &grids[plane][j * nz + k];
                            for (sum, value) in sum.iter_mut().zip(node) {
                                *sum += wx * wy * wz * value;
                            }
                        }
                    }
                }
                sum
            })
            .collect();
        Ok(rows)
    }

    /// The part of near pairs for the particles of a range, for G = 1.
    fn near(
        &self,
        domain: &Domain,
        matter: &[[f64; 4]],
        all: &Bins,
        own: &Range<usize>,
    ) -> Vec<[f64; PARTS]> {
        let reach = self.reach(domain);
        let table = Table::new(self.softening, self.length(domain), reach);
        let Bins {
            count: bins,
            sorted,
            starts,
            ..
        } = all;
        let bin = |x: f64, k: usize| all.bin(x, k);
        let limit = reach * reach;
        let rows = own.clone().into_par_iter().with_min_len(16).map(|i| {
            let row = &matter[i];
            let mut sum = [0.0, 0.0, 0.0, row[3] * table.own];
            for steps_x in [-1.0, 0.0, 1.0] {
                for steps_y in [-1.0, 0.0, 1.0] {
                    // From here the matter of the image is seen as at home from there.
                    let place = sub(
                        [row[0], row[1], row[2]],
                        domain.image([steps_x, steps_y, 0.0]),
                    );
                    let apart = |k: usize| {
                        (place[k] + reach < 0.0 || place[k] - reach > domain.width[k]).then_some(())
                    };
                    if apart(0).or(apart(1)).is_some() {
                        continue;
                    }
                    let span = |k: usize| {
                        bin((place[k] - reach).max(0.0), k)..=bin((place[k] + reach).max(0.0), k)
                    };
                    for a in span(0) {
                        for b in span(1) {
                            let first = (a * bins[1] + b) * bins[2];
                            let (low, high) = span(2).into_inner();
                            for other in &sorted[starts[first + low]..starts[first + high + 1]] {
                                let offset = sub([other[0], other[1], other[2]], place);
                                let square = dot(offset, offset);
                                if square < limit && square > 0.0 {
                                    let [force, potential] = table.at(square);
                                    let pull = shift([0.0; 3], other[3] * force, offset);
                                    for (sum, part) in sum.iter_mut().zip(pull) {
                                        *sum += part;
                                    }
                                    sum[3] += other[3] * potential;
                                }
                            }
                        }
                    }
                }
            }
            sum
        });
        rows.collect()
    }
}

/// All particles in bins of about half the reach.
struct Bins {
    count: [usize; 3],
    size: Vec3,
    /// In the order of the bins.
    sorted: Vec<[f64; 4]>,
    /// First particle of each bin, and the number of all.
    starts: Vec<usize>,
    /// The bin of each particle.
    of: Vec<u32>,
}

impl Bins {
    fn new(domain: &Domain, matter: &[[f64; 4]], reach: f64) -> Self {
        let count = (domain.width).map(|w| ((2.0 * w / reach) as usize).clamp(1, 512));
        let mut bins = Self {
            count,
            size: std::array::from_fn(|k| domain.width[k] / count[k] as f64),
            sorted: Vec::new(),
            starts: Vec::new(),
            of: Vec::new(),
        };
        bins.of = (matter.par_iter())
            .map(|row| {
                let [a, b, c] = std::array::from_fn(|k| bins.bin(row[k], k));
                ((a * count[1] + b) * count[2] + c) as u32
            })
            .collect();
        let order = bins.of.par_iter().enumerate();
        let mut order: Vec<(u32, u32)> = order.map(|(i, &bin)| (bin, i as u32)).collect();
        order.par_sort_unstable();
        bins.sorted = order.par_iter().map(|&(_, i)| matter[i as usize]).collect();
        bins.starts = (0..=(count[0] * count[1] * count[2]) as u32)
            .into_par_iter()
            .map(|b| order.partition_point(|&(own, _)| own < b))
            .collect();
        bins
    }

    fn bin(&self, x: f64, k: usize) -> usize {
        ((x / self.size[k]) as usize).min(self.count[k] - 1)
    }

    /// The particles of this process: runs with about the same number of pairs. A
    /// particle in a full bin has many of them.
    fn share(&self, peers: Option<&dyn Peers>) -> Range<usize> {
        let Some(peers) = peers else {
            return 0..self.of.len();
        };
        const RUN: usize = 64;
        // Pairs cost more than what each particle needs anyway.
        let work = |&bin: &u32| 16 + self.starts[bin as usize + 1] - self.starts[bin as usize];
        let runs = self.of.par_chunks(RUN);
        let runs: Vec<usize> = runs.map(|run| run.iter().map(work).sum()).collect();
        let total: usize = runs.iter().sum::<usize>().max(1);
        let mut sum = 0;
        let ends: Vec<usize> = (runs.iter())
            .map(|run| {
                sum += run;
                sum
            })
            .collect();
        let cut = |r: usize| {
            let run = ends.partition_point(|&end| end * peers.size() <= total * r);
            (run * RUN).min(self.of.len())
        };
        cut(peers.rank())..cut(peers.rank() + 1)
    }
}

/// Exchanges messages, of which the own one stays here.
fn traded(peers: Option<&dyn Peers>, mut out: Vec<Vec<f64>>) -> Result<Vec<Vec<f64>>, String> {
    let Some(peers) = peers else {
        return Ok(out);
    };
    let own = std::mem::take(&mut out[peers.rank()]);
    let mut found = exchange_sized(peers, out)?;
    found[peers.rank()] = own;
    Ok(found)
}

/// The attraction over the distance, and the potential, of a unit mass smoothed over
/// ε minus the same smoothed over r_s, against the square of the distance.
struct Table {
    rows: Vec<[f64; 2]>,
    scale: f64,
    /// Potential at the distance zero.
    own: f64,
}

const ROWS: usize = 8192;

impl Table {
    fn new(softening: f64, length: f64, reach: f64) -> Self {
        let step = reach * reach / ROWS as f64;
        let one = |square: f64, width: f64| {
            let r = square.sqrt();
            let t = 0.5 * r / width;
            if t < 1e-3 {
                let k = 1.0 / (width * PI.sqrt());
                let force = k / (6.0 * width * width) * (1.0 - 0.6 * t * t);
                return [force, -k * (1.0 - t * t / 3.0)];
            }
            let edge = 2.0 / PI.sqrt() * t * (-t * t).exp();
            [(libm::erf(t) - edge) / (square * r), -libm::erf(t) / r]
        };
        let both = |square: f64| {
            let (a, b) = (one(square, softening), one(square, length));
            [a[0] - b[0], a[1] - b[1]]
        };
        Self {
            rows: (0..ROWS + 2).map(|i| both(i as f64 * step)).collect(),
            scale: 1.0 / step,
            own: both(0.0)[1],
        }
    }

    fn at(&self, square: f64) -> [f64; 2] {
        let place = square * self.scale;
        let i = place as usize;
        let (a, b, part) = (self.rows[i], self.rows[i + 1], place - i as f64);
        std::array::from_fn(|k| a[k] + part * (b[k] - a[k]))
    }
}
