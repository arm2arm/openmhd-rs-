//! Pair law of the serial short force with a tabulated Gaussian screen.
//! screen(t) = erfc(t) + 2 t exp(-t^2) / sqrt(pi), t = r / (2 r_s).
use crate::{
    Vec3,
    split::{ShortRangeKernel, tree::Opening},
};
use std::f64::consts::{FRAC_2_SQRT_PI, PI};

const PANELS: usize = 128;
const TERMS: usize = 8;

pub(super) struct Law {
    pub kernel: ShortRangeKernel,
    pub opening: Opening,
    pub gravity: f64,
    /// Polynomial coefficients in the local coordinate -1..1 of each panel.
    screen: Vec<[f64; TERMS]>,
    panels: f64,
}

fn exact(t: f64) -> f64 {
    libm::erfc(t) + FRAC_2_SQRT_PI * t * (-t * t).exp()
}

/// Interpolate at the Chebyshev points, then collect powers.
fn panel(middle: f64, half: f64) -> [f64; TERMS] {
    let n = TERMS as f64;
    let angle = |k: usize| PI * (k as f64 + 0.5) / n;
    let values: [f64; TERMS] = std::array::from_fn(|k| exact(middle + half * libm::cos(angle(k))));
    let mut out = [0.; TERMS];
    // Powers of the two latest Chebyshev polynomials.
    let (mut before, mut now) = ([0.; TERMS], [0.; TERMS]);
    now[0] = 1.;
    for j in 0..TERMS {
        let sum: f64 = (0..TERMS)
            .map(|k| values[k] * libm::cos(j as f64 * angle(k)))
            .sum();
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

impl Law {
    pub fn new(kernel: ShortRangeKernel, opening: Opening, gravity: f64) -> Self {
        let width = kernel.cutoff * kernel.inv_diameter / PANELS as f64;
        let screen = (0..PANELS)
            .map(|i| panel((i as f64 + 0.5) * width, 0.5 * width))
            .collect();
        Self {
            kernel,
            opening,
            gravity,
            screen,
            panels: PANELS as f64 / kernel.cutoff,
        }
    }

    /// `ShortRangeKernel::radial_factor` for 0 <= r < cutoff.
    #[inline]
    pub fn radial(&self, square: f64) -> f64 {
        let r = square.sqrt();
        if r < self.kernel.spline_radius {
            return self.kernel.radial_factor(r);
        }
        let x = r * self.panels;
        let i = (x as usize).min(PANELS - 1);
        let s = 2. * (x - i as f64) - 1.;
        let c = &self.screen[i];
        let s2 = s * s;
        let s4 = s2 * s2;
        let screen = (c[0] + c[1] * s + (c[2] + c[3] * s) * s2)
            + (c[4] + c[5] * s + (c[6] + c[7] * s) * s2) * s4;
        screen / (r * square)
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
    fn tabulated_law_matches_the_error_function_everywhere() {
        for softening in [1e-4, 0.01] {
            let mesh = ParticleMesh::gaussian_split_tsc(32, 1., softening)
                .unwrap()
                .with_octree(0.5, Multipole::Quadrupole)
                .unwrap();
            let kernel = mesh.short_kernel().unwrap();
            let law = Law::new(kernel, mesh.opening.unwrap(), 1.);
            for i in 0..200_000 {
                let r = kernel.cutoff * (i as f64 + 0.5) / 200_000.;
                let square = r * r;
                let r = square.sqrt();
                let (fast, slow) = (law.radial(square), kernel.radial_factor(r));
                // Relative to the unscreened 1/r^2, the size of the error
                // that enters a force. The far tail itself is below 1e-6.
                let error = (fast - slow).abs() * r.powi(3).max(kernel.spline_radius.powi(3));
                assert!(error < 1e-14, "{r} {fast} {slow}");
            }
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
