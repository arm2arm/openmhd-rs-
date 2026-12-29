//! Suppress the compressive strain shared by a layer and both neighbours.
//! All three widths come from the same trial, including at the periodic seam.
use super::Result;

pub(super) fn speeds(
    n: usize,
    drift: f64,
    widths: impl Fn(usize) -> (f64, f64),
) -> Result<Vec<f64>> {
    if !(drift > 0. && drift.is_finite()) {
        return Err("invalid strain stencil or drift".into());
    }
    from_velocity(n, |i| {
        let (h0, h1) = widths(i);
        (h0, h1, (h0 - h1) / drift)
    })
}

/// Take the closing velocity of each layer as given. The quotient of a small
/// width change and a short drift would amplify the rounding of the positions.
fn from_velocity(n: usize, layer: impl Fn(usize) -> (f64, f64, f64)) -> Result<Vec<f64>> {
    if n < 3 {
        return Err("invalid strain stencil or drift".into());
    }
    let mut rates = Vec::with_capacity(n);
    for i in 0..n {
        let (h0, h1, velocity) = layer(i);
        let mean = 0.5 * (h0 + h1);
        let rate = velocity.max(0.) / mean;
        if !(h0 > 0. && h1 > 0. && mean.is_finite() && velocity.is_finite() && rate.is_finite()) {
            return Err("invalid strain interval".into());
        }
        rates.push((mean, rate, velocity.max(0.)));
    }
    Ok((0..n)
        .map(|i| {
            let (mean, rate, speed) = rates[i];
            let common = rate.min(rates[(i + n - 1) % n].1).min(rates[(i + 1) % n].1);
            // Preserve the local formula at an isolated jump and avoid
            // exceeding it by a rounding error in the reciprocal product.
            if common == 0. {
                speed
            } else {
                (mean * (rate - common)).min(speed)
            }
        })
        .collect())
}

/// Closing velocities from the sum of old and new velocities at each face.
/// Heat uses the stored widths, so a layer whose width did not shrink
/// cannot carry a compression left by rounding.
pub(super) fn closing_speeds(
    n: usize,
    widths: impl Fn(usize) -> (f64, f64),
    sum: impl Fn(usize) -> f64,
) -> Result<Vec<f64>> {
    from_velocity(n, |i| {
        let (h0, h1) = widths(i);
        let closing = 0.5 * (sum(i) - sum((i + 1) % n));
        (h0, h1, if h0 > h1 { closing } else { 0. })
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::material::step::{secant, stress, stress_with_speed};

    #[test]
    fn affine_patch_across_seam() -> Result<()> {
        let model = [(2., 1.5), (1., 0.75), (1., 2.75), (4., 3.)];
        let w = speeds(4, 0.5, |i| model[i])?;
        assert_eq!(w, [0., 0.5, 0., 2.]);
        for m in [0.25, 1., 3.] {
            let s = stress_with_speed(m, w[0], 1., 2., 1.5)?;
            assert_eq!(s.pressure, secant(1., 2., 1.5)?);
            assert_eq!(s.heat, 0.);
        }
        Ok(())
    }

    #[test]
    fn strain_is_symmetric_under_material_relabeling() -> Result<()> {
        let x = [(4., 3.), (2., 1.), (1., 0.5), (1., 3.), (1., 1.5)];
        let n = x.len();
        let base = speeds(n, 0.25, |i| x[i])?;
        for origin in 0..n {
            for sign in [1, n - 1] {
                let idx = |i| (origin + sign * i) % n;
                let other = speeds(n, 0.25, |i| x[idx(i)])?;
                for (i, &v) in other.iter().enumerate() {
                    assert_eq!(v, base[idx(i)]);
                }
            }
        }
        Ok(())
    }

    #[test]
    fn partial_strain_uses_full_work() -> Result<()> {
        let x = [(4., 3.), (2., 1.), (1., 0.5), (1., 3.5)];
        let speeds = speeds(x.len(), 0.25, |i| x[i])?;
        // Central midpoint width 3/2. Its left neighbour sets the floor.
        assert!((speeds[1] - (4. - 1.5 * 4. / 3.5)).abs() < 1e-14);
        for (i, &(a, b)) in x.iter().enumerate() {
            let m = 0.125 * (i + 1) as f64;
            let old = stress(m, 0.25, 1., a, b)?;
            let new = stress_with_speed(m, speeds[i], 1., a, b)?;
            assert!(0. <= new.heat && new.heat <= old.heat);
            if i == 1 {
                assert!(new.heat > 0. && new.heat < old.heat);
            } else {
                assert_eq!(new.heat, old.heat);
            }
            let closing = 1. + new.pressure * (a - b);
            let extra = 2. * new.ratio * new.heat / (1. + new.ratio);
            assert!((closing - new.ratio - extra).abs() < 1e-14);
        }
        Ok(())
    }

    #[test]
    fn invalid_strain_inputs() {
        for d in [0., -1., f64::INFINITY, f64::NAN] {
            assert!(speeds(4, d, |_| (1., 0.9)).is_err());
            assert!(speeds(4, 1., |_| (d, 0.9)).is_err());
            assert!(speeds(4, 1., |_| (1., d)).is_err());
        }
        assert!(speeds(2, 1., |_| (1., 0.9)).is_err());
        assert!(stress_with_speed(1., 1., 1., 1., 1.01).is_err());
    }
}
