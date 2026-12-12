//! Stratified mass quantiles. The halo is a circular-orbit approximation
//! with random orbital planes, not a cosmological distribution function.
use super::*;
const C: f64 = 11.;
const R200: f64 = 216.;
const OUTER: f64 = 24.;
pub(super) const HALO: f64 = 1.12e12;
pub(super) const DISK: f64 = 5.0e10;
pub(super) const RD: f64 = 3.5;
fn halo(x: f64) -> f64 {
    x.ln_1p() - x / (1. + x)
}
fn disk(x: f64) -> f64 {
    1. - (1. + x) * (-x).exp()
}
fn radius(f: f64, limit: f64, cdf: fn(f64) -> f64) -> f64 {
    let (mut lo, mut hi) = (0., limit);
    let goal = f * cdf(limit);
    for _ in 0..55 {
        let mid = (lo + hi) * 0.5;
        if cdf(mid) < goal {
            lo = mid;
        } else {
            hi = mid;
        }
    }
    (lo + hi) * 0.5
}

struct Seed(u64);
impl Seed {
    fn uniform(&mut self) -> f64 {
        self.0 = self
            .0
            .wrapping_mul(6364136223846793005)
            .wrapping_add(1442695040888963407);
        (self.0 >> 11) as f64 / (1_u64 << 53) as f64
    }
}

fn center(g: usize, ng: usize) -> f64 {
    if ng == 1 {
        0.
    } else if g == 0 {
        -0.5
    } else {
        0.5
    }
}
fn bulk(k: f64) -> Vec3 {
    [-110. * KM * k, 25. * KM * k, 0.]
}
pub(super) fn bodies(ng: usize) -> Vec<Body> {
    let mut list = Vec::new();
    for g in 0..ng {
        let k = center(g, ng);
        for i in 0..N / 2 {
            let frac = (i as f64 + 0.5) / (N / 2) as f64;
            let r = RD * radius(frac, OUTER / RD, disk);
            let (s, c) = (PI * (i as f64 * 0.6180339887498949 + g as f64 * 0.31)).sin_cos();
            for a in [-r, r] {
                list.push(Body {
                    x: [780. * k + a * c, a * s, 0.],
                    v: bulk(k),
                    mass: DISK / N as f64,
                });
            }
        }
    }
    for g in 0..ng {
        let mut seed = Seed(7245193 + g as u64 * 1025);
        let k = center(g, ng);
        for i in 0..N / 4 {
            let frac = (i as f64 + 0.5) / (N / 4) as f64;
            let r = R200 / C * radius(frac, C, halo);
            let z = seed.uniform();
            let a = (1. - z * z).sqrt();
            let (s, c) = (TAU * seed.uniform()).sin_cos();
            let (u, w) = (TAU * seed.uniform()).sin_cos();
            let m = HALO * frac + DISK * (disk(r / RD) / disk(OUTER / RD)).min(1.);
            let speed = (G * m * r * r / (r * r + EPS * EPS).powf(1.5)).sqrt();
            for xsign in [-1., 1.] {
                for zsign in [-1., 1.] {
                    let unit = [xsign * a * c, xsign * a * s, zsign * z];
                    let tangent = [
                        xsign * (-s * w + z * c * u),
                        xsign * (c * w + z * s * u),
                        -zsign * a * u,
                    ];
                    list.push(Body {
                        x: shift([780. * k, 0., 0.], r, unit),
                        v: shift(bulk(k), speed, tangent),
                        mass: HALO / N as f64,
                    });
                }
            }
        }
    }
    list
}

pub(super) fn spin(b: &mut [Body], a: &[Vec3], ng: usize) {
    // Azimuthally smooth the measured force. Otherwise finite-N halo noise
    // becomes a coherent initial radial dependence of the disk velocity.
    for g in 0..ng {
        let k = center(g, ng);
        let radial: Vec<_> = (g * N..(g + 1) * N)
            .map(|i| {
                let p = shift(b[i].x, -1., [780. * k, 0., 0.]);
                -dot(p, a[i])
            })
            .collect();
        for j in (0..N).step_by(2) {
            let i = g * N + j;
            let p = shift(b[i].x, -1., [780. * k, 0., 0.]);
            let r = norm(p);
            let band = &radial[j.saturating_sub(40)..(j + 42).min(N)];
            let v2 = band.iter().sum::<f64>() / band.len() as f64 - CS * CS * r / RD;
            let omega = v2.max(0.).sqrt() / r;
            for l in [i, i + 1] {
                b[l].v = shift(
                    bulk(k),
                    if l == i { omega } else { -omega },
                    [-p[1], p[0], 0.],
                );
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn both_live_profiles_match_their_mass_quantiles() {
        let b = bodies(2);
        assert_eq!(b.len(), 4 * N);
        for i in [0, 5000, 9996] {
            let r = norm(shift(b[i].x, 1., [390., 0., 0.]));
            assert!((disk(r / RD) / disk(OUTER / RD) - (i + 1) as f64 / N as f64).abs() < 1e-12);
            let r = norm(shift(b[2 * N + i].x, 1., [390., 0., 0.]));
            assert!((halo(C * r / R200) / halo(C) - (i + 2) as f64 / N as f64).abs() < 1e-12);
        }
    }
}
