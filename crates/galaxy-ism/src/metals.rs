//! Metals of a gas cell that forms stars, as a passive tracer.

use crate::IsmError;
use libm::log1p;

/// Largest metal fraction for which the primordial cooling rates are used by
/// default. Galaxies may choose a higher limit and then neglect metal cooling.
pub const LARGEST_METAL_FRACTION: f64 = 0.02;

/// Metal fractions after a mass was locked into stars.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Enrichment {
    /// Metal fraction of the remaining gas.
    pub gas: f64,
    /// Metal fraction of the new stars, averaged over their formation.
    pub stars: f64,
}

/// Locks the fraction `locked` of the gas into stars.
///
/// Eq. (40) of Springel & Hernquist (2003), integrated for a closed box: each
/// unit of locked mass returns `metal_yield` units of new metals to the gas.
/// Fractions above `limit` are refused.
pub fn enrich(
    fraction: f64,
    locked: f64,
    metal_yield: f64,
    limit: f64,
) -> Result<Enrichment, IsmError> {
    if !(0.0..=limit).contains(&fraction) {
        return Err(IsmError::TracerRange(fraction));
    }
    if !(0.0..1.0).contains(&locked) {
        return Err(IsmError::InvalidInput("locked mass fraction"));
    }
    if locked == 0.0 {
        return Ok(Enrichment {
            gas: fraction,
            stars: fraction,
        });
    }
    let gas = fraction - metal_yield * log1p(-locked);
    let stars = fraction + metal_yield * mean_gain(locked);
    if gas > limit {
        return Err(IsmError::TracerRange(gas));
    }
    Ok(Enrichment { gas, stars })
}

/// `1 + (1 - r) ln(1 - r) / r`, with a series where the terms nearly cancel.
fn mean_gain(r: f64) -> f64 {
    if r <= 1.0 / 256.0 {
        (1..=8)
            .rev()
            .fold(0.0, |sum, k| (sum + 1.0 / f64::from(k * (k + 1))) * r)
    } else {
        1.0 + (1.0 - r) * log1p(-r) / r
    }
}

#[cfg(test)]
mod tests {
    use super::{IsmError, LARGEST_METAL_FRACTION as LIMIT, enrich, mean_gain};

    #[test]
    fn gas_and_stars_share_the_old_and_new_metals() {
        for metal_yield in [0.0, 0.02] {
            for r in [
                0.0,
                2.0_f64.powi(-52),
                2.0_f64.powi(-20),
                2.0_f64.powi(-8),
                0.01,
                0.1,
            ] {
                let result = enrich(0.001, r, metal_yield, LIMIT).unwrap();
                let total = (1.0 - r) * result.gas + r * result.stars;
                assert!(
                    (total - 0.001 - metal_yield * r).abs() <= 1e-10 * 0.001,
                    "{r}"
                );
                if metal_yield == 0.0 {
                    assert_eq!((result.gas, result.stars), (0.001, 0.001));
                }
            }
        }
    }

    #[test]
    fn series_and_logarithm_agree_where_they_meet() {
        let r: f64 = 1.0 / 256.0;
        let logarithm = 1.0 + (1.0 - r) * (-r).ln_1p() / r;
        assert!((mean_gain(r) - logarithm).abs() < 1e-15);
        assert_eq!(mean_gain(2.0_f64.powi(-52)), 2.0_f64.powi(-53));
    }

    #[test]
    fn values_outside_the_tracer_range_are_refused() {
        assert_eq!(
            enrich(-1e-6, 0.0, 0.02, LIMIT),
            Err(IsmError::TracerRange(-1e-6))
        );
        assert_eq!(
            enrich(0.020_001, 0.0, 0.02, LIMIT),
            Err(IsmError::TracerRange(0.020_001))
        );
        assert!(matches!(
            enrich(0.0199, 0.1, 0.02, LIMIT),
            Err(IsmError::TracerRange(_))
        ));
        assert!(matches!(
            enrich(0.001, 1.0, 0.02, LIMIT),
            Err(IsmError::InvalidInput(_))
        ));
    }
}
