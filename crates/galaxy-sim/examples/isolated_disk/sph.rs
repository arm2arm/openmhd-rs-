//! Fixed-h density summation SPH in 2D with reflecting image particles.
use super::*;
use std::f64::consts::PI;

#[derive(Default, Clone, Copy)]
struct Rate {
    a: Vec3,
    du: f64,
}
#[derive(Clone, Copy)]
struct Image {
    id: usize,
    p: Parcel,
    real: bool,
}

fn kernel(r: f64, h: f64) -> (f64, f64) {
    let q = r / h;
    let a = 10. / (7. * PI * h * h);
    if q < 1. {
        (
            a * (1. - 1.5 * q * q + 0.75 * q.powi(3)),
            a / h * (-3. * q + 2.25 * q * q),
        )
    } else if q < 2. {
        (
            0.25 * a * (2. - q).powi(3),
            -0.75 * a / h * (2. - q).powi(2),
        )
    } else {
        (0., 0.)
    }
}

struct Pair {
    i: usize,
    j: Image,
    grad: Vec3,
    mu: f64,
}
fn pairs(group: &[Parcel], h: f64) -> (Vec<f64>, Vec<Pair>) {
    let n = (HALF / h).ceil() as usize + 3;
    let index = |x: Vec3| {
        (x[0] / (2. * h)).floor() as isize
            + 1
            + n as isize * ((x[1] / (2. * h)).floor() as isize + 1)
    };
    let mut bins = vec![Vec::<Image>::new(); n * n];
    for (id, &p) in group.iter().enumerate() {
        let mut images = vec![Image { id, p, real: true }];
        for k in 0..2 {
            if p.x[k].min(2. * HALF - p.x[k]) < 2. * h {
                for l in 0..images.len() {
                    let mut b = images[l];
                    b.p.x[k] = if p.x[k] < HALF {
                        -p.x[k]
                    } else {
                        4. * HALF - p.x[k]
                    };
                    b.p.v[k] *= -1.;
                    b.real = false;
                    images.push(b);
                }
            }
        }
        for b in images {
            bins[index(b.p.x) as usize].push(b);
        }
    }
    let mut sigma: Vec<_> = group.iter().map(|p| p.m * kernel(0., h).0).collect();
    let mut pairs = Vec::with_capacity(16 * group.len());
    for (i, p) in group.iter().enumerate() {
        for y in -1..=1 {
            for x in -1..=1 {
                for &j in &bins[(index(p.x) + x + y * n as isize) as usize] {
                    if j.real && j.id <= i {
                        continue;
                    }
                    let d = sub(p.x, j.p.x);
                    let r2 = dot(d, d);
                    if r2 >= 4. * h * h {
                        continue;
                    }
                    let r = r2.sqrt();
                    let (w, dw) = kernel(r, h);
                    sigma[i] += j.p.m * w;
                    if j.real {
                        sigma[j.id] += p.m * w;
                    }
                    let mu = h * dot(sub(p.v, j.p.v), d).min(0.) / (r2 + 0.01 * h * h);
                    pairs.push(Pair {
                        i,
                        j,
                        grad: scale(dw / r.max(1e-30), d),
                        mu,
                    });
                }
            }
        }
    }
    (sigma, pairs)
}

fn internal(group: &[Parcel], h: f64) -> (Vec<f64>, Vec<Rate>) {
    let (rho, pairs) = pairs(group, h);
    let mut rates = vec![Rate::default(); group.len()];
    let sound: Vec<_> = group
        .iter()
        .map(|p| (GAMMA * (GAMMA - 1.) * p.u).sqrt())
        .collect();
    for Pair { i, j, grad, mu } in pairs {
        let k = j.id;
        let a = group[i];
        let b = j.p;
        let viscosity = (-0.25 * (sound[i] + sound[k]) * mu + mu * mu) / (rho[i] + rho[k]);
        let pi = (GAMMA - 1.) * a.u / rho[i] + 0.5 * viscosity;
        let pj = (GAMMA - 1.) * b.u / rho[k] + 0.5 * viscosity;
        let work = dot(sub(a.v, b.v), grad);
        rates[i].a = shift(rates[i].a, -b.m * (pi + pj), grad);
        rates[i].du += b.m * pi * work;
        if j.real {
            rates[k].a = shift(rates[k].a, a.m * (pi + pj), grad);
            rates[k].du += a.m * pj * work;
        }
    }
    (rho, rates)
}

pub(super) fn densities(group: &[Parcel], h: f64) -> Vec<f64> {
    pairs(group, h).0
}

pub(super) fn neighbors(group: &[Parcel], h: f64) -> Vec<[usize; 2]> {
    pairs(group, h)
        .1
        .into_iter()
        .filter(|pair| pair.j.real)
        .map(|pair| [pair.i, pair.j.id])
        .collect()
}

/// Open each particle on its own block. Interactions sample all predicted
/// particles at the same physical midpoint and accumulate into both registers.
pub(super) fn window(group: &mut [Parcel], h: f64, plan: &clocks::Plan) -> Vec<f64> {
    let dt = plan.dt;
    let mut slopes = vec![Rate::default(); group.len()];
    let mut pending = vec![Rate::default(); group.len()];
    let mut sample = group.to_vec();
    for tick in 0..plan.ticks {
        for (i, &stride) in plan.stride.iter().enumerate() {
            let age = tick % stride;
            let p = group[i];
            sample[i] = if age == 0 {
                p
            } else {
                move_by(p, p.v, slopes[i], age as f64 * dt)
            };
        }
        let rates = increments(&sample, h);
        for (i, &stride) in plan.stride.iter().enumerate() {
            let age = tick % stride;
            if age == 0 {
                slopes[i] = rates[i];
            }
            let p = group[i];
            sample[i] = move_by(p, p.v, slopes[i], (age as f64 + 0.5) * dt);
        }
        let mid = increments(&sample, h);
        for (i, &stride) in plan.stride.iter().enumerate() {
            let p = group[i];
            let mut accel = mid[i].a;
            // Fold the impulse back into the opening particle's frame if
            // its predictor reflected from a wall. Reflect the endpoint once.
            let age = (tick % stride) as f64 + 0.5;
            for (k, a) in accel.iter_mut().enumerate().take(2) {
                if !(0.0..2. * HALF).contains(&(p.x[k] + age * dt * p.v[k])) {
                    *a = -*a;
                }
            }
            pending[i].a = shift(pending[i].a, 1., accel);
            pending[i].du += mid[i].du;
            if (tick + 1) % stride == 0 {
                let block = dt * stride as f64;
                let mut rate = std::mem::take(&mut pending[i]);
                rate.a = scale(1. / stride as f64, rate.a);
                rate.du /= stride as f64;
                let velocity = shift(p.v, 0.5 * block, slopes[i].a);
                group[i] = move_by(p, velocity, rate, block);
            }
        }
    }
    assert!(pending.iter().all(|r| r.a == [0.; 3] && r.du == 0.));
    densities(group, h)
}

fn increments(group: &[Parcel], h: f64) -> Vec<Rate> {
    let mut rates = internal(group, h).1;
    for (p, r) in group.iter().zip(&mut rates) {
        r.a = shift(r.a, 1., gravity(p.x));
    }
    rates
}
fn move_by(p: Parcel, v: Vec3, rate: Rate, dt: f64) -> Parcel {
    let mut b = Parcel {
        x: shift(p.x, dt, v),
        v: shift(p.v, dt, rate.a),
        u: p.u + dt * rate.du,
        ..p
    };
    for k in 0..2 {
        if b.x[k] < 0. || b.x[k] >= 2. * HALF {
            b.x[k] = if b.x[k] < 0. {
                -b.x[k]
            } else {
                4. * HALF - b.x[k]
            };
            b.v[k] *= -1.;
        }
    }
    assert!(b.u.is_finite() && b.u > 0. && DOMAIN.contains(b.x));
    b
}
pub(super) fn advance(group: &mut [Parcel], h: f64, dt: f64) -> Vec<f64> {
    let first = increments(group, h);
    let half: Vec<_> = group
        .iter()
        .zip(first)
        .map(|(&p, r)| move_by(p, p.v, r, 0.5 * dt))
        .collect();
    let mid = increments(&half, h);
    for ((p, q), r) in group.iter_mut().zip(half).zip(mid) {
        *p = move_by(*p, q.v, r, dt);
    }
    densities(group, h)
}

#[test]
fn pressure_pair_work_and_boost() {
    let mut g = [
        Parcel {
            x: [17., 18., 0.5],
            m: 2.,
            u: 1.,
            v: [0.5, 0., 0.],
        },
        Parcel {
            x: [18., 18., 0.5],
            m: 3.,
            u: 2.,
            v: [-0.5, 0., 0.],
        },
    ];
    let (_, r) = internal(&g, 1.);
    assert!(r[0].a[0] < 0. && r[1].a[0] > 0.);
    let mut f = [0.; 3];
    let mut work = 0.;
    for (&p, s) in g.iter().zip(&r) {
        f = shift(f, p.m, s.a);
        work += p.m * (dot(p.v, s.a) + s.du);
    }
    assert!(norm(f) < 1e-12 && work.abs() < 1e-12);
    for p in &mut g {
        p.v[0] += 10.;
    }
    assert_eq!(internal(&g, 1.).1[0].a, r[0].a);
    let initial_m = g[0].m;
    advance(&mut g, 1., 0.01);
    assert_eq!(g[0].m, initial_m);
}
