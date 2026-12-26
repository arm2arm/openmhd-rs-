//! Pair law of the serial short force, for several sources at once.
//!
//! The force factor is `open(r) - inner(r^2)`. `open` is that of the cubic spline, or
//! 1/r^3 outside of it. `inner` belongs to the Gaussian mass of the grid force and is
//! smooth in r^2 everywhere, so one polynomial serves all pairs up to the cutoff. The
//! potential is split in the same way. There are no branches and no tables, and a pair
//! has the same bits in every place of a row.
use crate::{
    Vec3,
    split::{ShortRangeKernel, tree::Opening},
};
use std::f64::consts::{FRAC_2_SQRT_PI, PI};

/// Sources that are evaluated together. With 16 the compiler keeps the loop of
/// [`Law::sum`] scalar for AVX2, which takes three times as long.
pub(super) const LANES: usize = 8;
pub(super) type Row = [f64; LANES];

/// Coefficients of a polynomial of r^2 up to the cutoff.
const TERMS: usize = 28;
type Series = [f64; TERMS];

pub(super) struct Law {
    pub kernel: ShortRangeKernel,
    pub opening: Opening,
    pub gravity: f64,
    /// Polynomials in 2 r^2 / cutoff^2 - 1.
    force: Series,
    potential: Series,
    stretch: f64,
    inv_spline: f64,
}

/// The first `TERMS` of an alternating series serve for t <= 1, where the closed forms
/// lose digits.
fn series(square: f64, first: f64) -> f64 {
    let (mut sum, mut term) = (0., 1.);
    for n in 0..TERMS {
        sum += term / (2. * n as f64 + first);
        term *= -square / (n as f64 + 1.);
    }
    FRAC_2_SQRT_PI * sum
}

/// (erf(t) - 2 t exp(-t^2) / sqrt(pi)) / t^3 for t^2.
fn enclosed(square: f64) -> f64 {
    if square <= 1. {
        return 2. * series(square, 3.);
    }
    let t = square.sqrt();
    (libm::erf(t) - FRAC_2_SQRT_PI * t * (-square).exp()) / (t * square)
}

/// erf(t) / t for t^2.
fn smooth(square: f64) -> f64 {
    if square <= 1. {
        return series(square, 1.);
    }
    let t = square.sqrt();
    libm::erf(t) / t
}

/// Interpolate a function on 0..end at the Chebyshev points, then collect powers.
fn fit(end: f64, factor: f64, value: impl Fn(f64) -> f64) -> Series {
    let n = TERMS as f64;
    // cos(j angle_k), with the whole turns taken off in integers.
    let cosine = |j: usize, k: usize| {
        let steps = j * (2 * k + 1) % (4 * TERMS);
        libm::cos(0.5 * PI * steps as f64 / n)
    };
    let values: Series = std::array::from_fn(|k| factor * value(0.5 * end * (1. + cosine(1, k))));
    let mut out = [0.; TERMS];
    // Powers of the two latest Chebyshev polynomials.
    let (mut before, mut now) = ([0.; TERMS], [0.; TERMS]);
    now[0] = 1.;
    for j in 0..TERMS {
        let sum: f64 = (0..TERMS).map(|k| values[k] * cosine(j, k)).sum();
        let c = sum * if j == 0 { 1. } else { 2. } / n;
        for (x, p) in out.iter_mut().zip(now) {
            *x += c * p;
        }
        let factor = if j == 0 { 1. } else { 2. };
        let next =
            std::array::from_fn(|i| factor * if i == 0 { 0. } else { now[i - 1] } - before[i]);
        (before, now) = (now, next);
    }
    out
}

/// Even and odd powers apart, which halves the wait for the previous result.
#[inline(always)]
fn sum(c: &Series, s: f64) -> f64 {
    let s2 = s * s;
    let mut even = c[TERMS - 2];
    let mut odd = c[TERMS - 1];
    let mut k = TERMS - 2;
    while k > 0 {
        k -= 2;
        even = even * s2 + c[k];
        odd = odd * s2 + c[k + 1];
    }
    even + odd * s
}

/// All near sources of one leaf, as seen from its centre.
#[derive(Default)]
pub(super) struct Sources {
    /// Places in full rows. Empty places at the end have no mass.
    pub place: [Vec<Row>; 3],
    /// Mass times the constant of gravity.
    pub mass: Vec<Row>,
    /// What a pair with this source counts.
    pub count: Vec<Row>,
}

impl Sources {
    pub fn resize(&mut self, count: usize) {
        let rows = count.div_ceil(LANES);
        for lines in self
            .place
            .iter_mut()
            .chain([&mut self.mass, &mut self.count])
        {
            lines.clear();
            lines.resize(rows, [0.; LANES]);
        }
    }

    /// Keep the rows of the first `count` places. The others must be empty.
    pub fn truncate(&mut self, count: usize) {
        let rows = count.div_ceil(LANES);
        for lines in self
            .place
            .iter_mut()
            .chain([&mut self.mass, &mut self.count])
        {
            lines.truncate(rows);
        }
    }

    pub fn set(&mut self, k: usize, place: Vec3, mass: f64, count: f64) {
        let (row, lane) = (k / LANES, k % LANES);
        for (line, x) in self.place.iter_mut().zip(place) {
            line[row][lane] = x;
        }
        self.mass[row][lane] = mass;
        self.count[row][lane] = count;
    }

    pub fn mass(&mut self, k: usize) -> &mut f64 {
        &mut self.mass[k / LANES][k % LANES]
    }
}

/// What a particle gets from all its near sources.
pub(super) struct Sum {
    pub pull: Vec3,
    pub potential: f64,
    pub pairs: f64,
}

fn total(row: Row) -> f64 {
    let mut four = [0.; 4];
    for part in row.as_chunks::<4>().0 {
        for (sum, x) in four.iter_mut().zip(part) {
            *sum += x;
        }
    }
    (four[0] + four[1]) + (four[2] + four[3])
}

impl Law {
    pub fn new(kernel: ShortRangeKernel, opening: Opening, gravity: f64) -> Self {
        let c = kernel.inv_diameter;
        let end = (kernel.cutoff * c).powi(2);
        Self {
            kernel,
            opening,
            gravity,
            force: fit(end, c * c * c, enclosed),
            potential: fit(end, c, smooth),
            stretch: 2. / (kernel.cutoff * kernel.cutoff),
            inv_spline: kernel.spline_radius.recip(),
        }
    }

    /// Pull of all sources inside the cutoff on a particle at `x`. With `IMAGES` the
    /// nearest image of each source counts. The order of the sums over the rows and
    /// their places does not depend on the machine.
    #[inline(never)]
    pub fn sum<const IMAGES: bool, const POTENTIAL: bool>(
        &self,
        x: Vec3,
        sources: &Sources,
        length: f64,
        shift: f64,
    ) -> Sum {
        let mut sums = [[0.; LANES]; 5];
        let half = 0.5 * length;
        let near = |d: f64| {
            if !IMAGES {
                return d;
            }
            let up = if d > half { length } else { 0. };
            let down = if d < -half { length } else { 0. };
            d - up + down
        };
        let end = self.kernel.cutoff * self.kernel.cutoff;
        let [xs, ys, zs] = &sources.place;
        let rows = xs
            .iter()
            .zip(ys)
            .zip(zs)
            .zip(sources.mass.iter().zip(&sources.count));
        for (((xs, ys), zs), (masses, counts)) in rows {
            let mut out = [[0.; LANES]; 5];
            let [ox, oy, oz, op, oc] = &mut out;
            // One flat loop without branches, which compilers turn into vector operations.
            for i in 0..LANES {
                let dx = near(xs[i] - x[0]);
                let dy = near(ys[i] - x[1]);
                let dz = near(zs[i] - x[2]);
                let square = dx * dx + dy * dy + dz * dz;
                let inside = (square < end) & (masses[i] != 0.);
                let square = if inside { square } else { end };
                // A second choice by `inside` would keep the loop scalar.
                let one = if inside { 1. } else { 0. };
                let mass = one * masses[i];
                let force = mass * self.radial(square);
                ox[i] = force * dx;
                oy[i] = force * dy;
                oz[i] = force * dz;
                if POTENTIAL {
                    op[i] = mass * self.potential(square, shift);
                }
                oc[i] = one * counts[i];
            }
            for (sum, out) in sums.iter_mut().zip(&out) {
                for i in 0..LANES {
                    sum[i] += out[i];
                }
            }
        }
        let [x, y, z, potential, pairs] = sums.map(total);
        Sum {
            pull: [x, y, z],
            potential,
            pairs,
        }
    }

    /// `ShortRangeKernel::radial_factor` for a squared distance up to the cutoff.
    #[inline(always)]
    pub fn radial(&self, square: f64) -> f64 {
        let inner = sum(&self.force, square * self.stretch - 1.);
        let (radius, h) = (self.kernel.spline_radius, self.inv_spline);
        let cube = h * h * h;
        let r = square.sqrt();
        let far = 1. / (r * square);
        let x = r * h;
        let x2 = x * x;
        let near = (32. / 3. + x2 * (32. * x - 192. / 5.)) * cube;
        let middle = (64. / 3. - 48. * x + x2 * (192. / 5. - 32. / 3. * x)) * cube - far / 15.;
        let soft = if x < 0.5 { near } else { middle };
        (if r < radius { soft } else { far }) - inner
    }

    /// `ShortRangeKernel::potential` for a squared distance up to the cutoff.
    #[inline(always)]
    pub fn potential(&self, square: f64, shift: f64) -> f64 {
        let inner = sum(&self.potential, square * self.stretch - 1.);
        let (radius, h) = (self.kernel.spline_radius, self.inv_spline);
        let r = square.sqrt();
        let far = 1. / r;
        let x = r * h;
        let x2 = x * x;
        let near = -14. / 5. + x2 * (16. / 3. + x2 * (-48. / 5. + 32. / 5. * x));
        let middle = -16. / 5. + x2 * (32. / 3. + x * (-16. + x * (48. / 5. - 32. / 15. * x)));
        let soft = if x < 0.5 {
            near * h
        } else {
            middle * h + far / 15.
        };
        (if r < radius { soft } else { -far }) + inner + shift
    }
}

/// Nearest image of a difference of two wrapped coordinates.
#[inline]
pub(super) fn nearest(a: Vec3, b: Vec3, length: f64) -> Vec3 {
    std::array::from_fn(|k| {
        let d = b[k] - a[k];
        d - if d > 0.5 * length {
            length
        } else if d < -0.5 * length {
            -length
        } else {
            0.
        }
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{Multipole, ParticleMesh, split::tree::minimum_image};

    #[test]
    fn rows_match_the_error_function_everywhere() {
        for (softening, widths) in [(1e-4, 8.), (0.01, 8.), (1e-4, 6.), (0.003, 4.5)] {
            let mesh = ParticleMesh::gaussian_split_tsc(32, 1., softening)
                .unwrap()
                .with_short_cutoff(widths)
                .unwrap()
                .with_octree(0.5, Multipole::Quadrupole)
                .unwrap();
            let kernel = mesh.short_kernel().unwrap();
            let law = Law::new(kernel, mesh.opening.unwrap(), 1.);
            let shift = kernel.shift();
            let radius = kernel.spline_radius;
            // The potential of a point without the grid part has this size.
            let mut worst = [0.0_f64; 2];
            for i in 0..100_000 {
                let near = |k: usize| (i as f64 + 0.25 * k as f64) / 100_000.;
                // As many places in the spline as outside of it.
                for end in [radius, kernel.cutoff] {
                    let r = end * near(1);
                    let (r, square) = ((r * r).sqrt(), r * r);
                    let error = (law.radial(square) - kernel.radial_factor(r)).abs();
                    worst[0] = worst[0].max(error * r.max(radius).powi(3));
                    let error = (law.potential(square, shift) - kernel.potential(r, shift)).abs();
                    worst[1] = worst[1].max(error * r.max(radius));
                }
            }
            // The sum of the polynomial cancels, the more the farther it reaches.
            assert!(worst[0] < 1e-13 && worst[1] < 1e-13, "{worst:?}");
        }
    }

    // At exactly half a box both images are equally near and beyond the cutoff.
    #[test]
    fn nearest_image_keeps_the_bits_of_the_serial_rule() {
        let l = 50.;
        for a in [0., 0.1, 24.8, 49.999] {
            for b in [0., 12.3, 30.1, 49.9] {
                let (x, y) = ([a, b, a], [b, a, b]);
                let bits = |v: Vec3| v.map(f64::to_bits);
                assert_eq!(bits(nearest(x, y, l)), bits(minimum_image(x, y, l)));
            }
        }
    }
}
