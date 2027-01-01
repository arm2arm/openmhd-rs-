//! Fixed square-cell benchmark harness. State conversions and all face
//! Riemann problems go through the unmodified OpenMHD-RS gas solver.
use mhd_core::{Conservative as U, FluxMethod, IdealGas, Primitive, riemann};
use rayon::prelude::*;
use std::{array::from_fn, f64::consts::TAU, fs, io::Write, time::Instant};

type Q = [f64; 4]; // density, vx, vy, pressure
const ZERO: [f64; 3] = [0.; 3];
fn primitive([density, x, y, pressure]: Q) -> Primitive {
    Primitive {
        density,
        velocity: [x, y, 0.],
        pressure,
        magnetic: ZERO,
    }
}

fn layer(x: f64, y: f64, boost: f64) -> Q {
    let d = 0.25 - (y - 0.5).abs();
    let a = 0.5 * (-d.abs() / 0.025).exp();
    let f = if d < 0. { a } else { 1. - a };
    [1. + f, 0.5 - f + boost, 0.01 * (2. * TAU * x).sin(), 2.5]
}

// Increment to the right face from three cell centres (MC).
fn half(a: f64, b: f64, c: f64) -> f64 {
    let l = b - a;
    let r = c - b;
    if l * r <= 0. {
        0.
    } else {
        l.abs().min(r.abs()).min(0.25 * (c - a).abs()).copysign(l)
    }
}

fn flux(gas: IdealGas, [a, b, c, d]: [Q; 4], n: [f64; 3]) -> U {
    let l = primitive(from_fn(|k| b[k] + half(a[k], b[k], c[k])));
    let r = primitive(from_fn(|k| c[k] - half(b[k], c[k], d[k])));
    let f = riemann(gas, l, r, n, ZERO).unwrap();
    assert_ne!(f.method, FluxMethod::HllFallback);
    f.fluid
}

struct Grid {
    nx: usize,
    ny: usize,
    gas: IdealGas,
    q: Vec<Q>,
    faces: Vec<[U; 2]>,
}

impl Grid {
    fn new(nx: usize, ny: usize) -> Self {
        Self {
            nx,
            ny,
            gas: IdealGas::new(5. / 3.).unwrap(),
            q: vec![[0.; 4]; nx * ny],
            faces: vec![[[0.; 5]; 2]; nx * ny],
        }
    }

    fn recover(&mut self, u: &[U]) -> f64 {
        self.q
            .par_iter_mut()
            .zip(u)
            .with_min_len(512)
            .map(|(q, &state)| {
                let p = self.gas.recover(state, ZERO).unwrap();
                let [x, y, z] = p.velocity;
                assert_eq!(z, 0.);
                *q = [p.density, x, y, p.pressure];
                x.abs().max(y.abs()) + (self.gas.gamma() * p.pressure / p.density).sqrt()
            })
            .reduce(|| 0., f64::max)
    }

    fn solve(&mut self) {
        let (w, h) = (self.nx, self.ny);
        let q = &self.q;
        self.faces
            .par_chunks_mut(w)
            .enumerate()
            .for_each(|(j, row)| {
                let jm = (j + h - 1) % h * w;
                let jp = (j + 1) % h * w;
                let jpp = (j + 2) % h * w;
                let y = j * w;
                for (i, pair) in row.iter_mut().enumerate() {
                    let im = if i == 0 { w - 1 } else { i - 1 };
                    let ip = if i + 1 == w { 0 } else { i + 1 };
                    let ipp = if ip + 1 == w { 0 } else { ip + 1 };
                    let b = q[y + i];
                    pair[0] = flux(
                        self.gas,
                        [q[y + im], b, q[y + ip], q[y + ipp]],
                        [1., 0., 0.],
                    );
                    pair[1] = flux(
                        self.gas,
                        [q[jm + i], b, q[jp + i], q[jpp + i]],
                        [0., 1., 0.],
                    );
                }
            });
    }

    // Opposite signs on the two cells incident on each stored face.
    fn stage(&self, base: &[U], next: &mut [U], s: f64, correct: bool) {
        let w = self.nx;
        next.par_chunks_mut(w).enumerate().for_each(|(j, row)| {
            let south = (j + self.ny - 1) % self.ny * w;
            for (i, new) in row.iter_mut().enumerate() {
                let idx = j * w + i;
                let west = j * w + if i == 0 { w - 1 } else { i - 1 };
                let f = &self.faces;
                for (k, v) in new.iter_mut().enumerate() {
                    let du =
                        s * ((f[west][0][k] - f[idx][0][k]) + (f[south + i][1][k] - f[idx][1][k]));
                    let old = base[idx][k];
                    *v = if correct {
                        old + 0.5 * ((*v - old) + du)
                    } else {
                        old + du
                    };
                }
            }
        });
    }

    fn report(&self, u: &[U], time: f64, steps: usize, elapsed: f64) {
        let w = self.nx;
        let trig: Vec<_> = (0..w)
            .map(|i| (2. * TAU * (i as f64 + 0.5) / w as f64).sin_cos())
            .collect();
        let mut totals = [0.; 5];
        let (mut sine, mut cosine, mut weight) = (0., 0., 0.);
        let (mut rho, mut p, mut peak, mut high) = (f64::INFINITY, f64::INFINITY, 0_f64, 0_f64);
        for (j, row) in u.chunks_exact(w).enumerate() {
            let y = (j as f64 + 0.5) / self.ny as f64;
            let wt = (-2. * TAU * ((y - 0.5).abs() - 0.25).abs()).exp();
            let mut sum = [0.; 5];
            for (i, cell) in row.iter().enumerate() {
                for k in 0..5 {
                    sum[k] += cell[k];
                }
                let [r, _, v, pressure] = self.q[j * w + i];
                rho = rho.min(r);
                high = high.max(r);
                p = p.min(pressure);
                peak = peak.max(0.5 * r * v * v);
                sine += wt * v * trig[i].0;
                cosine += wt * v * trig[i].1;
                weight += wt;
            }
            for k in 0..5 {
                totals[k] += sum[k];
            }
        }
        let [m, x, y, _, e] = totals.map(|v| v / (self.ny * self.ny) as f64);
        let mode = 2. * sine.hypot(cosine) / weight;
        println!("{time:.9},{steps},{m},{x},{y},{e},{rho},{p},{high},{mode},{peak},{elapsed:.4}");
    }

    fn frame(&self, index: usize) {
        let factor = (self.ny / 1080).max(1);
        let w = self.nx;
        assert!(w.is_multiple_of(factor) && self.ny.is_multiple_of(factor));
        let mut data = Vec::with_capacity(w * self.ny * 4 / (factor * factor));
        for rows in self.q.chunks_exact(w * factor) {
            for i in (0..w).step_by(factor) {
                let mut sum = 0.;
                for row in rows.chunks_exact(w) {
                    for q in &row[i..i + factor] {
                        sum += q[0];
                    }
                }
                data.extend_from_slice(&((sum / (factor * factor) as f64) as f32).to_le_bytes());
            }
        }
        fs::File::create_new(format!("rho{index:04}.bin"))
            .unwrap()
            .write_all(&data)
            .unwrap();
    }
}

fn main() {
    let start = Instant::now();
    let args: Vec<_> = std::env::args().skip(1).collect();
    let ny: usize = args[1].parse().unwrap();
    let digits = args[0] == "digits";
    let (nx, end, outputs, initial) = if digits {
        assert_eq!(args.len(), 7, "digits NY MASK RATIO SPEED END INTERVALS");
        assert!(ny.is_multiple_of(9));
        let nx = ny / 9 * 16;
        let mask = fs::read(&args[2]).unwrap();
        assert_eq!(mask.len(), nx * ny * 4);
        let ratio: f64 = args[3].parse().unwrap();
        let speed: f64 = args[4].parse().unwrap();
        let values: Vec<_> = mask
            .as_chunks::<4>()
            .0
            .iter()
            .enumerate()
            .map(|(i, b)| {
                let f = f32::from_le_bytes(*b) as f64;
                assert!((0.0..=1.0).contains(&f));
                let x = ((i % nx) as f64 + 0.5) / nx as f64;
                [
                    1. + (ratio - 1.) * f,
                    speed * (2. * f - 1.),
                    0.08 * speed * (TAU * 12. * x).sin(),
                    2.5,
                ]
            })
            .collect();
        (
            nx,
            args[5].parse().unwrap(),
            args[6].parse().unwrap(),
            values,
        )
    } else {
        assert_eq!(args[0], "layer");
        let boost = args[2].parse().unwrap();
        let values = (0..ny * ny)
            .map(|i| {
                layer(
                    ((i % ny) as f64 + 0.5) / ny as f64,
                    ((i / ny) as f64 + 0.5) / ny as f64,
                    boost,
                )
            })
            .collect();
        (ny, 1.5, 75usize, values)
    };
    let mut grid = Grid::new(nx, ny);
    let mut u: Vec<_> = initial
        .into_iter()
        .map(|q| grid.gas.conservative(primitive(q)).unwrap())
        .collect();
    let mut next = u.clone();
    let mut steps = 0;
    let mut time = 0.;
    let mut speed = grid.recover(&u);
    println!("time,steps,mass,px,py,energy,min_rho,min_p,max_rho,mode,peak_ky,seconds");
    for i in 0..=outputs {
        let target = end * i as f64 / outputs as f64;
        while time < target {
            let dt = (0.4 / (ny as f64 * speed)).min(target - time);
            grid.solve();
            grid.stage(&u, &mut next, dt * ny as f64, false);
            grid.recover(&next);
            grid.solve();
            grid.stage(&u, &mut next, dt * ny as f64, true);
            std::mem::swap(&mut u, &mut next);
            speed = grid.recover(&u);
            steps += 1;
            time += dt;
        }
        grid.report(&u, time, steps, start.elapsed().as_secs_f64());
        if digits {
            grid.frame(i);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn profile_and_seed() {
        for y in [0.25, 0.75] {
            let [r, x, v, p] = layer(0.125, y, 0.);
            assert_eq!([r, x, v, p], [1.5, 0., 0.01, 2.5]);
        }
        let outside = layer(0., 0., 0.);
        let middle = layer(0., 0.5, 0.);
        assert!((outside[0] - 1. - 0.5 * (-10_f64).exp()).abs() < 1e-15);
        assert_eq!(outside[0] + middle[0], 3.);
        assert_eq!(outside[1], -middle[1]);
    }

    #[test]
    fn limited_reconstruction() {
        assert_eq!(half(1., 2., 3.), 0.5);
        assert_eq!(half(0., 4., 5.), 1.);
        assert_eq!(half(5., 1., 0.), -1.);
        assert_eq!(half(1., 2., 1.), 0.);
    }

    #[test]
    fn periodic_exchange_and_uniform_flow() {
        let mut g = Grid::new(32, 18);
        for uniform in [true, false] {
            let u: Vec<_> = (0..g.nx * g.ny)
                .map(|i| {
                    let q = if uniform {
                        [1.2, 0.1, -0.6, 2.5]
                    } else {
                        layer((i % g.nx) as f64 / 32., (i / g.nx) as f64 / 18., 0.)
                    };
                    g.gas.conservative(primitive(q)).unwrap()
                })
                .collect();
            let mut next = u.clone();
            g.recover(&u);
            for correct in [false, true] {
                g.solve();
                g.stage(&u, &mut next, 0.1, correct);
                g.recover(&next);
                if uniform {
                    assert_eq!(u, next);
                }
                for k in 0..5 {
                    let drift: f64 = u.iter().zip(&next).map(|(a, b)| a[k] - b[k]).sum();
                    assert!(drift.abs() < 1e-12);
                }
            }
        }
    }
}
