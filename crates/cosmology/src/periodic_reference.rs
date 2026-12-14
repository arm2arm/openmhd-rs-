//! Direct periodic point interaction for small independent force checks.
//! This reference has no particle assignment, tree opening or FFT.
use super::{Error, Vec3, finite_vector, positive};
use mhd_core::dot;
use std::f64::consts::{FRAC_2_SQRT_PI, PI, TAU};

/// Zero-mean Newtonian Green function of a cube with its uniform
/// background removed. Displacement is target minus source. Returns
/// (potential, acceleration) per unit source mass for G = 1. Multiply
/// by G and source mass for physical units. Excludes softened pairs
/// and rejects coincidence with any periodic copy of the source.
///
/// This is a deliberately expensive reference. Each call checks two
/// independent choices of splitting scale and reciprocal truncation.
pub fn periodic_point_pair(displacement: Vec3, length: f64) -> Result<(f64, Vec3), Error> {
    positive(length, "periodic reference box")?;
    let x = finite_vector(
        displacement.map(|v| {
            let u = v / length;
            u - u.round()
        }),
        "periodic separation",
    )?;
    positive(dot(x, x), "coincident periodic pair")?;
    let (phi, force) = sum(x, 3.5, 7);
    let (other, second) = sum(x, 4.5, 9);
    let agree = |a: f64, b: f64| (a - b).abs() <= 1e-11 * a.abs().max(1.);
    if !agree(phi, other) || !(0..3).all(|k| agree(force[k], second[k])) {
        return Err(Error::Nonrepresentable(
            "periodic reference split agreement",
        ));
    }
    let potential = phi / length;
    if !potential.is_finite() {
        return Err(Error::Nonrepresentable("periodic reference potential"));
    }
    Ok((
        potential,
        finite_vector(
            force.map(|v| v / length / length),
            "periodic reference force",
        )?,
    ))
}

fn sum(x: Vec3, alpha: f64, radius: i32) -> (f64, Vec3) {
    // The erfc image sum has spatial mean pi / alpha^2. The reciprocal
    // series has no zero mode. Use unit-box lengths throughout the sum.
    let mut phi = PI / alpha.powi(2);
    let mut force = [0.; 3];
    for a in -2..=2 {
        for b in -2..=2 {
            for c in -2..=2 {
                let d: Vec3 = std::array::from_fn(|i| x[i] + f64::from([a, b, c][i]));
                let r2 = dot(d, d);
                let r = r2.sqrt();
                let t = alpha * r;
                let term = libm::erfc(t) / r;
                phi -= term;
                let gain = (term + FRAC_2_SQRT_PI * alpha * (-t * t).exp()) / r2;
                for k in 0..3 {
                    force[k] -= d[k] * gain;
                }
            }
        }
    }
    // Real cosine and sine sums. Count the pair of modes +/- m once.
    for a in 0..=radius {
        for b in -radius..=radius {
            for c in -radius..=radius {
                if a == 0 && (b < 0 || (b == 0 && c <= 0)) {
                    continue;
                }
                let m2 = a * a + b * b + c * c;
                if m2 > radius * radius {
                    continue;
                }
                let m = [a, b, c].map(f64::from);
                let q = f64::from(m2);
                let weight = 2. * (-(PI / alpha).powi(2) * q).exp() / (PI * q);
                let (sine, cosine) = (TAU * dot(m, x)).sin_cos();
                phi -= weight * cosine;
                for k in 0..3 {
                    force[k] -= TAU * weight * m[k] * sine;
                }
            }
        }
    }
    (phi, force)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn periodic_pair_exchanges_images_and_units() -> Result<(), Error> {
        let d = [0.125, -0.25, 0.0625];
        let (u, f) = periodic_point_pair(d, 1.)?;
        let (v, g) = periodic_point_pair([-0.875, 0.75, 2.0625], 1.)?;
        assert_eq!((u, f), (v, g));
        let (w, h) = periodic_point_pair(d.map(|x| -2. * x), 2.)?;
        assert!((u - 2. * w).abs() < 1e-12);
        assert!((0..3).all(|i| (f[i] + 4. * h[i]).abs() < 1e-12));
        let (_, half) = periodic_point_pair([0.5, 0., 0.], 1.)?;
        assert!(half.into_iter().all(|v| v.abs() < 1e-12));
        let (_, close) = periodic_point_pair([1e-4, 0., 0.], 1.)?;
        assert!((close[0] * 1e-8 + 1.).abs() < 1e-10);
        Ok(())
    }

    #[test]
    fn periodic_pair_gradient_and_uniform_background() -> Result<(), Error> {
        let x = [0.19, -0.15, 0.31];
        let (u, force) = periodic_point_pair(x, 1.)?;
        let h = 0.0005;
        let mut laplacian = 0.;
        for k in 0..3 {
            let value = |offset: f64| {
                let mut d = x;
                d[k] += h * offset;
                periodic_point_pair(d, 1.).map(|z| z.0)
            };
            let (a, b, c, d) = (value(-2.)?, value(-1.)?, value(1.)?, value(2.)?);
            let slope = (a - 8. * b + 8. * c - d) / (12. * h);
            assert!((slope + force[k]).abs() < 1e-8);
            laplacian += (-a + 16. * b - 30. * u + 16. * c - d) / (12. * h * h);
        }
        assert!((laplacian + 4. * PI).abs() < 1e-6);
        Ok(())
    }

    #[test]
    fn periodic_pair_rejects_bad_geometry() {
        for d in [[0.; 3], [3., -4., 1.], [f64::NAN, 0., 1.]] {
            assert!(periodic_point_pair(d, 1.).is_err());
        }
        for length in [0., -1., f64::INFINITY, f64::NAN] {
            assert!(periodic_point_pair([0.1; 3], length).is_err());
        }
    }
}
