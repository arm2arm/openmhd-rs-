//! Bracketed scalar roots.

/// Finds a root of `function` between two points where it has opposite signs.
///
/// Chandrupatla's method: inverse quadratic interpolation where it is safe and
/// bisection elsewhere. The bracket shrinks to `tolerance` relative to the
/// root, or to neighbouring floating-point numbers. Returns `None` without a
/// change of sign or if a value is not a number. An error of `function` ends
/// the search.
pub fn bracketed<E>(
    mut function: impl FnMut(f64) -> Result<f64, E>,
    low: f64,
    high: f64,
    tolerance: f64,
) -> Result<Option<f64>, E> {
    let (mut a, mut b) = (low, high);
    let (mut fa, mut fb) = (function(a)?, function(b)?);
    if fa == 0.0 {
        return Ok(Some(a));
    }
    if fb == 0.0 {
        return Ok(Some(b));
    }
    if fa.is_nan() || fb.is_nan() || (fa > 0.0) == (fb > 0.0) {
        return Ok(None);
    }
    let mut fraction = 0.5;
    for _ in 0..200 {
        let x = a + fraction * (b - a);
        let fx = function(x)?;
        if fx.is_nan() {
            return Ok(None);
        }
        // (c, fc) is the point that left the bracket.
        let (c, fc);
        if (fx > 0.0) == (fa > 0.0) {
            (c, fc) = (a, fa);
        } else {
            (c, fc) = (b, fb);
            (b, fb) = (a, fa);
        }
        (a, fa) = (x, fx);
        let best = if fa.abs() < fb.abs() { a } else { b };
        let width = (b - a).abs();
        let smallest = (2.0 * f64::EPSILON * best.abs()).max(0.5 * tolerance * best.abs());
        if fa == 0.0 || width <= 2.0 * smallest {
            return Ok(Some(best));
        }
        let least = smallest / width;
        let xi = (a - b) / (c - b);
        let phi = (fa - fb) / (fc - fb);
        fraction = if phi * phi < xi && (1.0 - phi) * (1.0 - phi) < 1.0 - xi {
            fa / (fb - fa) * fc / (fb - fc) + (c - a) / (b - a) * fa / (fc - fa) * fb / (fc - fb)
        } else {
            0.5
        }
        .clamp(least, 1.0 - least);
    }
    Ok(None)
}

#[cfg(test)]
mod tests {
    use super::bracketed;

    fn find(function: impl Fn(f64) -> f64, low: f64, high: f64) -> Option<f64> {
        bracketed(|x| Ok::<_, ()>(function(x)), low, high, 0.0).unwrap()
    }

    #[test]
    fn finds_simple_steep_and_flat_roots() {
        assert!((find(|x| x * x - 2.0, 0.0, 2.0).unwrap() - 2.0_f64.sqrt()).abs() < 1e-15);
        assert!((find(|x| (x - 0.3).powi(3), -1.0, 1.0).unwrap() - 0.3).abs() < 1e-5);
        let steep = find(|x| (1e6 * (x - 1.0e-7)).tanh(), -1.0, 1.0).unwrap();
        assert!((steep - 1.0e-7).abs() < 1e-20);
        assert_eq!(find(|x| x, 0.0, 1.0), Some(0.0));
    }

    #[test]
    fn refuses_an_interval_without_a_change_of_sign() {
        assert_eq!(find(|x| x * x + 1.0, -1.0, 1.0), None);
        assert_eq!(find(|_| f64::NAN, -1.0, 1.0), None);
        assert_eq!(bracketed(|_| Err("stop"), 0.0, 1.0, 0.0), Err("stop"));
    }
}
