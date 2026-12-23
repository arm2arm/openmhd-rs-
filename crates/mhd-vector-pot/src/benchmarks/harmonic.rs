//! Volume averages of Fourier harmonics on affine tetrahedra.
use crate::moving3::Result;
use mhd_core::{cross, dot};
use moving_mesh::three_d::{CellRef3, ValidatedGeometry3, Vec3};
use std::f64::consts::TAU;

/// Common evaluation for the volume integral and centroid potential.
pub(super) fn phase_sin_cos(turns: f64) -> (f64, f64) {
    let angle = TAU * turns.rem_euclid(1.);
    #[cfg(feature = "portable-wave")]
    let sin_cos = libm::sincos;
    #[cfg(not(feature = "portable-wave"))]
    let sin_cos = f64::sin_cos;
    sin_cos(angle)
}

/// Tetrahedron-volume means of sin and cos of a single fundamental mode.
/// For four barycentric coordinates the nth exponential-series term is
/// i^n 6 h_n(d)/(n+3)!, with h_n the complete homogeneous polynomial.
/// Centering the four phases keeps the remainder small for coincident and
/// distinct projections alike.
pub fn tetra_harmonic(origin: f64, offsets: [f64; 4]) -> Result<[f64; 2]> {
    const DEGREE: usize = 40;
    if !origin.is_finite() || !offsets.iter().all(|x| x.is_finite()) {
        return Err("nonfinite tetrahedron phase".into());
    }
    let lo = offsets.into_iter().fold(f64::INFINITY, f64::min);
    let hi = offsets.into_iter().fold(f64::NEG_INFINITY, f64::max);
    let middle = 0.5 * (lo + hi);
    let phases = offsets.map(|x| TAU * (x - middle));
    let radius = phases.into_iter().fold(0_f64, |r, x| r.max(x.abs()));
    let remainder = (1..=DEGREE + 1).fold(1., |r, k| r * (radius / k as f64));
    if !remainder.is_finite() || remainder > 1e-15 {
        return Err("tetrahedron Fourier remainder exceeds the initial integration bound".into());
    }
    let mut h = [0.; DEGREE + 1];
    h[0] = 1.;
    for phase in phases {
        for n in 1..=DEGREE {
            h[n] += phase * h[n - 1];
        }
    }
    let mut re = 1.;
    let mut im = 0.;
    let mut weight = 1.;
    for (n, value) in h.into_iter().enumerate().skip(1) {
        weight /= (n + 3) as f64;
        match n % 4 {
            0 => re += weight * value,
            1 => im += weight * value,
            2 => re -= weight * value,
            _ => im -= weight * value,
        }
    }
    let (s, c) = phase_sin_cos(origin.rem_euclid(1.) + middle);
    Ok([s * re + c * im, c * re - s * im])
}

/// As [`tetra_harmonic`] for any spread. The edge with the largest phase
/// difference is halved until the series applies.
fn wide_harmonic(origin: f64, offsets: [f64; 4]) -> Result<[f64; 2]> {
    let (mut low, mut high) = (0, 0);
    for k in 1..4 {
        if offsets[k] < offsets[low] {
            low = k;
        }
        if offsets[k] > offsets[high] {
            high = k;
        }
    }
    let spread = offsets[high] - offsets[low];
    if !spread.is_finite() || spread <= 1.9 {
        return tetra_harmonic(origin, offsets);
    }
    if spread > 1e3 {
        return Err("too many wavelengths in one cell".into());
    }
    let middle = 0.5 * (offsets[low] + offsets[high]);
    let half = |k: usize| {
        let mut part = offsets;
        part[k] = middle;
        wide_harmonic(origin, part)
    };
    let (a, b) = (half(low)?, half(high)?);
    Ok([0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1])])
}

/// Integrals of sin and cos of `turns + wave · x` over one cell, with x from
/// its generator, and the volume they were summed on. Face offsets belong to
/// the generator's local chart, also across periodic seams.
pub fn cell_harmonic(
    geometry: &ValidatedGeometry3,
    owner: CellRef3,
    wave: Vec3,
    turns: f64,
) -> Result<([f64; 2], f64)> {
    let cell = geometry.cell(owner)?;
    let mut volume = 0.;
    let mut sine = 0.;
    let mut cosine = 0.;
    for face in geometry.oriented_faces(owner)? {
        let mut vertices = face.vertices();
        let a = vertices.next().ok_or("missing wave-cell face pivot")?;
        let mut b = vertices.next().ok_or("missing wave-cell face edge")?;
        let ka = dot(wave, a);
        let mut kb = dot(wave, b);
        for (i, c) in vertices.enumerate() {
            let dv = face
                .retained_tetrahedron_volume(i)
                .unwrap_or_else(|| dot(a, cross(b, c)) / 6.);
            let kc = dot(wave, c);
            if !dv.is_finite() || dv < 0. {
                return Err("invalid oriented volume in C02 cell".into());
            }
            if dv > 0. {
                let [s, co] = wide_harmonic(turns, [0., ka, kb, kc])?;
                sine += dv * s;
                cosine += dv * co;
                volume += dv;
            }
            b = c;
            kb = kc;
        }
    }
    if volume <= 0. || !volume.is_finite() || (volume - cell.volume).abs() > 2e-12 * cell.volume {
        return Err("C02 tetrahedra do not reproduce the cell volume".into());
    }
    Ok(([sine, cosine], volume))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn centroid_and_constant_tetrahedral_phases_are_periodic() {
        let q = std::f64::consts::FRAC_1_SQRT_2;
        for (turns, expected) in [(0., [0., 1.]), (0.25, [1., 0.]), (-0.125, [-q, q])] {
            let (s, c) = phase_sin_cos(turns);
            assert!((s - expected[0]).abs() <= 3. * f64::EPSILON);
            assert!((c - expected[1]).abs() <= 3. * f64::EPSILON);
            for shift in [-5., 0., 17.] {
                assert_eq!(phase_sin_cos(turns + shift), (s, c));
                assert_eq!(tetra_harmonic(turns + shift, [0.; 4]).unwrap(), [s, c]);
                assert_eq!(tetra_harmonic(shift, [turns; 4]).unwrap(), [s, c]);
            }
        }
        assert!(tetra_harmonic(f64::NAN, [0.; 4]).is_err());
    }

    #[test]
    fn wide_tetrahedra_match_the_divided_differences() {
        // For distinct phases x the mean of exp(ix) is 6/i³ times the sum of
        // exp(ix_j) over the products of x_j - x_k.
        for scale in [0.3, 1., 4., 9.] {
            let turns = [0., 0.41, 0.77, 1.].map(|x| scale * x);
            let x = turns.map(|t| TAU * t);
            let mut sum = [0.; 2];
            for j in 0..4 {
                let product: f64 = (0..4).filter(|&k| k != j).map(|k| x[j] - x[k]).product();
                sum[0] += x[j].cos() / product;
                sum[1] += x[j].sin() / product;
            }
            // 6/i³ = 6i.
            let [s, c] = wide_harmonic(0., turns).unwrap();
            assert!((c + 6. * sum[1]).abs() < 1e-12, "{scale}");
            assert!((s - 6. * sum[0]).abs() < 1e-12, "{scale}");
        }
        assert!(wide_harmonic(0., [0., 2e3, 0., 0.]).is_err());
    }
}
