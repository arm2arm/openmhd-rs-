//! Volume averages of Fourier harmonics on affine tetrahedra.
use crate::moving3::Result;
use std::f64::consts::TAU;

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
    let (s, c) = (TAU * (origin.rem_euclid(1.) + middle).rem_euclid(1.)).sin_cos();
    Ok([s * re + c * im, c * re - s * im])
}
