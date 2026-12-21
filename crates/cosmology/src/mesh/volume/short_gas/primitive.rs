//! Two radial primitives for the edge integrals. Interpolate s K(s)
//! locally, including all spline joins, and integrate the polynomial.
use super::{Error, ShortPotential};

const N: usize = 16;
pub(super) const SAMPLES: usize = 16 * N;

struct Panel {
    lo: f64,
    hi: f64,
    start: [f64; 3],
    coefficients: [[f64; 3]; N],
}

impl Panel {
    fn new(k: &ShortPotential, lo: f64, hi: f64, start: [f64; 3]) -> Self {
        // Newton interpolation at Chebyshev extrema on the unit interval.
        let mut x = [0.; N];
        let mut c = [0.; N];
        for i in 0..N {
            x[i] = 0.5 * (1. - (std::f64::consts::PI * i as f64 / (N - 1) as f64).cos());
            let s = lo + x[i] * (hi - lo);
            c[i] = s * k.value(s);
        }
        for j in 1..N {
            for i in (j..N).rev() {
                c[i] = (c[i] - c[i - 1]) / (x[i] - x[i - j]);
            }
        }
        for i in (0..N - 1).rev() {
            for j in i..N - 1 {
                c[j] -= x[i] * c[j + 1];
            }
        }
        let coefficients =
            std::array::from_fn(|i| std::array::from_fn(|j| c[i] / (i + j + 1) as f64));
        Self {
            lo,
            hi,
            start,
            coefficients,
        }
    }

    // ∫₀ʳ (s, s², s³) K(s) ds. Evaluate all three on the same panel.
    fn moments(&self, r: f64) -> [f64; 3] {
        let w = r - self.lo;
        let t = w / (self.hi - self.lo);
        let mut v = [0.; 3];
        for a in self.coefficients.iter().rev() {
            for j in 0..3 {
                v[j] = v[j] * t + a[j];
            }
        }
        let a = self.lo;
        let [first, second, third] = self.start;
        [
            first + w * v[0],
            second + w * (a * v[0] + w * v[1]),
            third + w * (a * a * v[0] + w * (2. * a * v[1] + w * v[2])),
        ]
    }
}

pub(super) struct Primitive {
    panels: Vec<Panel>,
    full: [f64; 3],
    cutoff: f64,
}

#[derive(Clone, Copy)]
pub(super) struct Value {
    pub j: f64,
    pub p: f64,
    m: f64,
}

impl Primitive {
    pub fn new(k: &ShortPotential, diameter: f64) -> Result<Self, Error> {
        // If a broad spline sets the cutoff, also resolve the Gaussian
        // through 8 diameters. Beyond that point its erfc tail is < 2e−29.
        let mut cuts = [0.; 16];
        cuts[..8].copy_from_slice(&k.knots);
        for (i, u) in cuts[8..].iter_mut().enumerate() {
            *u = ((i + 1) as f64 * diameter).min(k.cutoff);
        }
        cuts.sort_unstable_by(f64::total_cmp);
        let mut panels = Vec::new();
        panels
            .try_reserve_exact(cuts.len())
            .map_err(|_| Error::Allocation)?;
        let mut lo = 0.;
        let mut full = [0.; 3];
        for hi in cuts {
            if hi > lo {
                let p = Panel::new(k, lo, hi, full);
                full = p.moments(hi);
                panels.push(p);
                lo = hi;
            }
        }
        if !full.iter().all(|v| v.is_finite()) {
            return Err(Error::Nonrepresentable("gas radial primitive"));
        }
        Ok(Self {
            panels,
            full,
            cutoff: k.cutoff,
        })
    }

    pub fn at(&self, r: f64) -> Value {
        let [a, m, b] = if r >= self.cutoff {
            self.full
        } else {
            let i = self.panels.partition_point(|p| p.hi < r);
            self.panels[i].moments(r)
        };
        // J′ = M/r² with J(∞)=0; P′ = r J with P(0)=0.
        let tail = a - self.full[0];
        let j = if r == 0. { tail } else { tail - m / r };
        Value {
            j,
            p: 0.5 * b + r * (0.5 * r * tail - m),
            m,
        }
    }

    // A projected triangle on a plane at distance d. Return its radial
    // average R and (J(r)−2R, 2R−J(d))/(r²−d²), the coefficients of
    // its translation derivative. Use the continuous normal-ray limits.
    pub fn triangle(&self, r: f64, v: Value, d: f64) -> [f64; 3] {
        if d >= self.cutoff {
            let u = 1. / (r + d);
            let f = -self.full[1] * u;
            return [f, -f * u / r, -f * u / d];
        }
        if r == 0. {
            return [0.5 * v.j, 0., 0.];
        }
        let q = (r - d) * (r + d);
        if q <= 1e-8 * r * r {
            let slope = 0.25 * v.m / (r * r * r);
            return [0.5 * (v.j - slope * q), slope, slope];
        }
        let h = self.at(d);
        let avg = (v.p - h.p) / q;
        [avg, (v.j - 2. * avg) / q, (2. * avg - h.j) / q]
    }
}

#[test]
fn primitives_match_direct_integrals_across_softening_scales() {
    use crate::ParticleMesh;
    for eps in [0.001, 0.01, 0.31] {
        let pm = ParticleMesh::gaussian_split(32, 2., eps).unwrap();
        let k = pm.split.as_ref().unwrap().short_potential();
        let p = Primitive::new(&k, 3. * pm.cell_width).unwrap();
        let integral = |r: f64, j: i32| {
            let n = 8192;
            let h = r / n as f64;
            (0..=n)
                .map(|i| {
                    let s = h * i as f64;
                    let weight = if i == 0 || i == n {
                        1.
                    } else if i % 2 == 0 {
                        2.
                    } else {
                        4.
                    };
                    weight * s.powi(j) * k.value(s)
                })
                .sum::<f64>()
                * h
                / 3.
        };
        let full = integral(k.cutoff, 1);
        for r in [0., 0.002, 0.012, 0.054, 0.161, 0.497, 0.91, 2.] {
            let v = p.at(r);
            let d = r.min(k.cutoff);
            let m = integral(d, 2);
            let tail = integral(d, 1) - full;
            let j = if r == 0. { tail } else { tail - m / r };
            let b = 0.5 * integral(d, 3) + r * (0.5 * r * tail - m);
            assert!(
                (v.j - j).abs() < 2e-9 && (v.p - b).abs() < 2e-9,
                "{eps} {r} {} {j} {} {b}",
                v.j,
                v.p
            );
        }
    }
}
