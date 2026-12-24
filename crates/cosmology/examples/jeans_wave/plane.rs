//! Nonlinear plane wave of gas and cold particles under their own gravity,
//! solved along its direction with Lagrangian labels and Fourier series. It
//! shares no code with the cells, the force grid or the time steps under test.
use std::f64::consts::{PI, TAU};

/// Mean density of each component. Code units, G = 1.
pub const DENSITY: f64 = 1.;

#[derive(Clone, Copy, Debug)]
pub struct Plane {
    pub length: f64,
    pub gamma: f64,
    /// Pressure and magnetic pressure at mean density.
    pub pressure: f64,
    pub magnetic: f64,
    /// Whether the particles have mass. Otherwise the gas collapses alone.
    pub cold: bool,
}

/// Displacements and velocities along the wave of the gas and particle labels
/// q = jL/N. Both displacements are odd in q.
#[derive(Clone, Debug)]
pub struct Labels {
    plane: Plane,
    pub time: f64,
    values: [Vec<f64>; 4],
}

/// Coefficients in the phase κx: density and energy with cosines from index
/// zero, momentum with sines. Without the common stream.
pub struct Profile {
    pub density: Vec<f64>,
    pub momentum: Vec<f64>,
    pub energy: Vec<f64>,
}

/// Sine series of an odd periodic function, up to a third of the points.
fn sines(f: &[f64]) -> Vec<f64> {
    let n = f.len();
    (0..=n / 3)
        .map(|m| {
            let sum: f64 = f
                .iter()
                .enumerate()
                .map(|(j, v)| v * (TAU * ((m * j) % n) as f64 / n as f64).sin())
                .sum();
            2. * sum / n as f64
        })
        .collect()
}

/// Value and derivative of a sine series at phase `t`, in units of the phase.
pub fn evaluate(c: &[f64], t: f64) -> [f64; 2] {
    let (s1, c1) = t.sin_cos();
    let (mut s, mut k) = (0., 1.);
    let mut out = [0.; 2];
    for (m, a) in c.iter().enumerate() {
        out[0] += a * s;
        out[1] += a * m as f64 * k;
        (s, k) = (s * c1 + k * s1, k * c1 - s * s1);
    }
    out
}

/// Displacement of the label that stands at phase `x`, in units of the phase.
fn standing_at(c: &[f64], x: f64) -> f64 {
    let mut t = x;
    for _ in 0..50 {
        let [f, d] = evaluate(c, t);
        let step = (t + f - x) / (1. + d);
        t -= step;
        if step.abs() < 1e-14 {
            break;
        }
    }
    evaluate(c, t)[0]
}

impl Labels {
    /// `gas` and `cold` are the amplitudes of the two density contrasts.
    pub fn new(plane: Plane, n: usize, gas: f64, cold: f64, rate: f64) -> Self {
        let k = TAU / plane.length;
        let wave = |a: f64| -> Vec<f64> {
            (0..n)
                .map(|j| -a / k * (TAU * j as f64 / n as f64).sin())
                .collect()
        };
        Self {
            plane,
            time: 0.,
            values: [wave(gas), wave(cold), wave(rate * gas), wave(rate * cold)],
        }
    }

    pub fn plane(&self) -> Plane {
        self.plane
    }

    fn phases(&self, f: &[f64]) -> Vec<f64> {
        sines(f)
            .into_iter()
            .map(|a| a * TAU / self.plane.length)
            .collect()
    }

    /// Density of the gas at its labels.
    fn gas_density(&self, series: &[f64], j: usize, n: usize) -> f64 {
        DENSITY / (1. + evaluate(series, TAU * j as f64 / n as f64)[1])
    }

    fn accelerations(&self) -> [Vec<f64>; 2] {
        let n = self.values[0].len();
        let k = TAU / self.plane.length;
        let (gas, cold) = (self.phases(&self.values[0]), self.phases(&self.values[1]));
        let total: Vec<f64> = (0..n)
            .map(|j| {
                let r = self.gas_density(&gas, j, n) / DENSITY;
                self.plane.pressure * r.powf(self.plane.gamma) + self.plane.magnetic * r * r
            })
            .collect();
        // The pressure is even. Its slope in the label is an odd series.
        let slope: Vec<f64> = (0..=n / 3)
            .map(|m| {
                let sum: f64 = total
                    .iter()
                    .enumerate()
                    .map(|(j, p)| p * (TAU * ((m * j) % n) as f64 / n as f64).cos())
                    .sum();
                -2. * sum / n as f64 * m as f64 * k
            })
            .collect();
        let gravity = 4. * PI * DENSITY;
        let at = |j: usize| TAU * j as f64 / n as f64;
        let cold_mass = self.plane.cold;
        let push = |own: &[f64], other: &[f64], j: usize| {
            let shift = evaluate(own, at(j))[0];
            let rest = if cold_mass {
                standing_at(other, at(j) + shift)
            } else {
                0.
            };
            gravity * (shift + rest) / k
        };
        [
            (0..n)
                .map(|j| push(&gas, &cold, j) - evaluate(&slope, at(j))[0] / DENSITY)
                .collect(),
            (0..n).map(|j| push(&cold, &gas, j)).collect(),
        ]
    }

    fn moved(&self, rate: &[Vec<f64>; 4], h: f64) -> Self {
        Self {
            plane: self.plane,
            time: self.time + h,
            values: std::array::from_fn(|k| {
                self.values[k]
                    .iter()
                    .zip(&rate[k])
                    .map(|(v, r)| v + h * r)
                    .collect()
            }),
        }
    }

    fn rate(&self) -> [Vec<f64>; 4] {
        let [gas, cold] = self.accelerations();
        [self.values[2].clone(), self.values[3].clone(), gas, cold]
    }

    /// Classical Runge–Kutta steps of at most `step` up to `end`.
    pub fn advance(&mut self, end: f64, step: f64) {
        let count = ((end - self.time) / step).ceil().max(1.) as usize;
        let h = (end - self.time) / count as f64;
        for _ in 0..count {
            let a = self.rate();
            let b = self.moved(&a, 0.5 * h).rate();
            let c = self.moved(&b, 0.5 * h).rate();
            let d = self.moved(&c, h).rate();
            let sum = std::array::from_fn(|k| {
                (0..a[k].len())
                    .map(|j| (a[k][j] + 2. * (b[k][j] + c[k][j]) + d[k][j]) / 6.)
                    .collect()
            });
            *self = self.moved(&sum, h);
        }
        self.time = end;
    }

    /// Series of the displacement and velocity of the particles.
    pub fn particles(&self) -> [Vec<f64>; 2] {
        [1, 3].map(|k| sines(&self.values[k]))
    }

    /// Largest density of the gas and of the particles, and the largest
    /// coefficient in the last quarter of both displacement series.
    pub fn peaks(&self) -> [f64; 3] {
        let n = self.values[0].len();
        let mut out = [0.; 3];
        for s in 0..2 {
            let series = self.phases(&self.values[s]);
            out[s] = (0..n)
                .map(|j| self.gas_density(&series, j, n))
                .fold(0., f64::max);
            let tail = &series[3 * series.len() / 4..];
            out[2] = tail.iter().fold(out[2], |a: f64, c| a.max(c.abs()));
        }
        out
    }

    /// Series of the gas in space. Terms below 1e-10 at the end are dropped.
    pub fn profile(&self) -> Profile {
        let n = self.values[0].len();
        let series = self.phases(&self.values[0]);
        let p = self.plane;
        let rows: Vec<[f64; 3]> = (0..n)
            .map(|j| {
                let r = self.gas_density(&series, j, n) / DENSITY;
                let v = self.values[2][j];
                let energy = p.pressure * r.powf(p.gamma - 1.) / (p.gamma - 1.)
                    + 0.5 * DENSITY * v * v
                    + p.magnetic * r;
                let x = TAU * j as f64 / n as f64 + evaluate(&series, TAU * j as f64 / n as f64)[0];
                [x, DENSITY * v, energy]
            })
            .collect();
        let mean = |f: &dyn Fn(&[f64; 3]) -> f64| rows.iter().map(f).sum::<f64>() / n as f64;
        let mut out = Profile {
            density: vec![DENSITY],
            momentum: vec![0.],
            energy: vec![mean(&|r| r[2])],
        };
        for m in 1..=n / 3 {
            let m = m as f64;
            out.density.push(2. * DENSITY * mean(&|r| (m * r[0]).cos()));
            out.momentum.push(2. * mean(&|r| (m * r[0]).sin() * r[1]));
            out.energy.push(2. * mean(&|r| (m * r[0]).cos() * r[2]));
        }
        while out.density.len() > 2
            && [&out.density, &out.momentum, &out.energy]
                .iter()
                .all(|c| c.last().is_some_and(|x| x.abs() < 1e-10))
        {
            out.density.pop();
            out.momentum.pop();
            out.energy.pop();
        }
        out
    }
}

#[test]
fn small_waves_grow_at_the_linear_rate_and_large_ones_converge() {
    let plane = Plane {
        length: 1. / 3_f64.sqrt(),
        gamma: 5. / 3.,
        pressure: 0.06,
        magnetic: 0.05,
        cold: true,
    };
    // The numbers of PROTOCOL.md for c² = 0.2.
    let (rate, ratio) = (4.241_557_969, 2.316_609_9);
    let run = |a: f64, n: usize, step: f64| {
        let mut w = Labels::new(plane, n, a, ratio * a, rate);
        w.advance(0.3, step);
        w
    };
    let a = 1e-7;
    let small = run(a, 24, 1e-3);
    let grown = small.profile().density[1] / a;
    assert!((grown - (rate * 0.3).exp()).abs() < 1e-5 * grown, "{grown}");
    let (coarse, fine) = (run(0.07, 96, 2e-3), run(0.07, 144, 1e-3));
    let (p, q) = (coarse.profile(), fine.profile());
    for (a, b) in [
        (&p.density, &q.density),
        (&p.momentum, &q.momentum),
        (&p.energy, &q.energy),
    ] {
        for (x, y) in a.iter().zip(b) {
            assert!((x - y).abs() < 1e-8, "{x} {y}");
        }
    }
    let [gas, cold, tail] = fine.peaks();
    assert!(
        gas > 1.2 && cold > 2. && tail < 1e-9,
        "{gas} {cold} {tail:e}"
    );
    // Mass and energy: cold and gas labels keep the sum of momenta at zero.
    assert!(q.momentum[0] == 0. && (q.density[0] - 1.).abs() < 1e-15);
}
