//! Experimental, hydrodynamically coupled stellar feedback.
//!
//! Reserve part of the smooth supernova budget before building the thermal
//! closure. The caller owns the unspent energy and the choice of gas pairs.
//! See `docs/galaxy/KINETIC_WINDS.md` for the source and spending rules.

use crate::{IsmError, closure::Parameters};
use libm::{hypot, sqrt};

/// Dimensionless energy fraction and target gas mass per locked stellar mass.
/// Omit this model to use the original thermal source.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Wind {
    fraction: f64,
    loading: f64,
}

impl Wind {
    /// Requires a fraction strictly between zero and one and positive loading.
    pub fn new(fraction: f64, loading: f64) -> Result<Self, IsmError> {
        if !(fraction > 0.0 && fraction < 1.0) {
            return Err(IsmError::InvalidInput("wind energy fraction"));
        }
        if !(loading.is_finite() && loading > 0.0) {
            return Err(IsmError::InvalidInput("wind mass loading"));
        }
        Ok(Self { fraction, loading })
    }

    pub fn fraction(self) -> f64 {
        self.fraction
    }

    pub fn loading(self) -> f64 {
        self.loading
    }

    // Both channels must come from the same admissible original model.
    fn split(self, original: Parameters) -> Result<(Parameters, f64), IsmError> {
        original.validate()?;
        let thermal = Parameters {
            supernova_temperature: (1.0 - self.fraction) * original.supernova_temperature,
            ..original
        };
        thermal.validate()?;
        let reserved = self.fraction * original.supernova_energy_per_star();
        if !(reserved.is_finite()
            && reserved > 0.0
            && thermal.supernova_energy_per_star() < original.supernova_energy_per_star())
        {
            return Err(IsmError::InvalidInput("wind energy partition"));
        }
        let cold = thermal.threshold_cold_fraction();
        if !(cold > 0.0 && cold < 1.0) {
            return Err(IsmError::NoThresholdRoot);
        }
        Ok((thermal, reserved))
    }

    /// Reduced parameters for the thermal source. Recompute [`Parameters::threshold`]
    /// with the chosen cooling law and rebuild the closure and pressure curve.
    /// Keep the original parameters for [`Self::credit`] and [`Self::event_energy`].
    pub fn thermal(self, original: Parameters) -> Result<Parameters, IsmError> {
        Ok(self.split(original)?.0)
    }

    /// Energy earned in J from the smooth locked mass in kg, including steps
    /// without a particle draw. Accumulate only on an accepted source step.
    pub fn credit(self, original: Parameters, expected_locked_kg: f64) -> Result<f64, IsmError> {
        if !(expected_locked_kg.is_finite() && expected_locked_kg >= 0.0) {
            return Err(IsmError::InvalidInput("expected locked mass"));
        }
        let (_, reserved) = self.split(original)?;
        let energy = reserved * expected_locked_kg;
        if !energy.is_finite() || (expected_locked_kg > 0.0 && energy == 0.0) {
            return Err(IsmError::InvalidInput("wind credit"));
        }
        Ok(energy)
    }

    /// Cost in J of one event, using the sum of the two current gas masses in kg.
    /// Spend exactly this amount when funded and carry any remainder.
    pub fn event_energy(self, original: Parameters, pair_kg: f64) -> Result<f64, IsmError> {
        if !(pair_kg.is_finite() && pair_kg > 0.0) {
            return Err(IsmError::InvalidInput("wind pair mass"));
        }
        let (_, reserved) = self.split(original)?;
        let energy = pair_kg * (reserved / self.loading);
        if !(energy.is_finite() && energy > 0.0) {
            return Err(IsmError::InvalidInput("wind event energy"));
        }
        Ok(energy)
    }
}

/// Central momentum in kg m/s to add to cell 2 and subtract from cell 1.
///
/// Supply positive masses in kg, pre-kick velocities in m/s, the nonzero
/// separation from cell 1 to cell 2 in m and the funded energy in J.
/// Zero energy leaves even an approaching pair unchanged. For positive
/// energy the final radial velocity is separating. Keep each cell's
/// thermal energy fixed when updating its total energy.
pub fn impulse(
    masses: [f64; 2],
    velocities: [[f64; 3]; 2],
    separation: [f64; 3],
    energy: f64,
) -> Result<[f64; 3], IsmError> {
    if masses.iter().any(|&m| !(m.is_finite() && m > 0.0))
        || velocities.iter().flatten().any(|v| !v.is_finite())
        || separation.iter().any(|r| !r.is_finite())
        || !(energy.is_finite() && energy >= 0.0)
    {
        return Err(IsmError::InvalidInput("wind impulse"));
    }
    // Scale before squaring to handle widely different length units.
    let scale = separation.into_iter().map(f64::abs).fold(0.0, f64::max);
    if scale == 0.0 {
        return Err(IsmError::InvalidInput("coincident wind cells"));
    }
    if energy == 0.0 {
        return Ok([0.0; 3]);
    }
    let r = separation.map(|x| x / scale);
    let length = sqrt(r.iter().map(|x| x * x).sum());
    let n = r.map(|x| x / length);
    let radial: f64 = (0..3)
        .map(|k| (velocities[1][k] - velocities[0][k]) * n[k])
        .sum();
    let small = masses[0].min(masses[1]);
    let large = masses[0].max(masses[1]);
    let reduced = small / (1.0 + small / large);

    // Solve E = j * radial + j²/(2 * reduced) for j > 0. Rationalize
    // the separating branch to avoid subtracting nearly equal speeds.
    let speed = std::f64::consts::SQRT_2 * sqrt(energy) / sqrt(reduced);
    let after = hypot(radial, speed);
    let j = if radial >= 0.0 {
        energy / (0.5 * after + 0.5 * radial)
    } else {
        reduced * after - reduced * radial
    };
    if !(j.is_finite() && j > 0.0 && (j / small).is_finite()) {
        return Err(IsmError::InvalidInput("wind impulse magnitude"));
    }
    // An elastic reversal alone would inject no energy.
    if radial < 0.0 && j <= 2.0 * (-reduced * radial) {
        return Err(IsmError::InvalidInput("unresolved wind energy"));
    }
    Ok(n.map(|x| j * x))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn invalid_budgets() {
        let p = Parameters::default();
        let wind = Wind::new(0.25, 2.0).unwrap();
        for bad in [f64::NAN, f64::INFINITY, -1.0, 0.0] {
            assert!(Wind::new(bad, 2.0).is_err());
            assert!(Wind::new(0.25, bad).is_err());
            assert!(wind.event_energy(p, bad).is_err());
            if bad != 0.0 {
                assert!(wind.credit(p, bad).is_err());
            }
        }
        assert!(Wind::new(1.0, 2.0).is_err());
        assert!(Wind::new(1.5, 2.0).is_err());
        assert!(wind.credit(p, f64::MAX).is_err());
        assert!(wind.event_energy(p, f64::MAX).is_err());
        let invalid = Parameters {
            returned_fraction: 1.0,
            ..p
        };
        assert!(wind.thermal(invalid).is_err());
        assert!(wind.credit(invalid, 1.0).is_err());
        assert!(wind.event_energy(invalid, 1.0).is_err());

        // Positive net heating alone cannot join the ordinary gas at 10⁴ K.
        let excessive = Wind::new(0.99, 2.0).unwrap();
        assert_eq!(excessive.thermal(p), Err(IsmError::NoThresholdRoot));
        assert!(excessive.credit(p, 1.0).is_err());
        assert!(Wind::new(1.0e-30, 2.0).unwrap().thermal(p).is_err());
    }

    #[test]
    fn invalid_pairs() {
        let rest = [[0.0; 3]; 2];
        let axis = [1.0, 0.0, 0.0];
        for bad in [0.0, -1.0, f64::NAN, f64::INFINITY] {
            assert!(impulse([bad, 1.0], rest, axis, 1.0).is_err());
            assert!(impulse([1.0, bad], rest, axis, 1.0).is_err());
            if bad != 0.0 {
                assert!(impulse([1.0; 2], rest, axis, bad).is_err());
            }
        }
        for bad in [f64::NAN, f64::INFINITY] {
            let mut velocities = rest;
            velocities[1][2] = bad;
            assert!(impulse([1.0; 2], velocities, axis, 1.0).is_err());
            assert!(impulse([1.0; 2], rest, [bad, 1.0, 2.0], 1.0).is_err());
        }
        assert!(impulse([1.0; 2], rest, [0.0; 3], 1.0).is_err());
        assert!(impulse([f64::MAX; 2], [axis, [0.0; 3]], axis, f64::MAX).is_err());
    }

    #[test]
    fn zero_and_small_kicks() {
        let axis = [1.0, 0.0, 0.0];
        let v = [1.0e12, 0.0, 0.0];
        let out = [[0.0; 3], v];
        let inward = [v, [0.0; 3]];
        for pair in [out, inward, [[0.0; 3]; 2]] {
            assert_eq!(impulse([1.0; 2], pair, axis, 0.0).unwrap(), [0.0; 3]);
        }
        // Direct subtraction would give zero. Evaluate work without
        // subtracting two kinetic energies of order 10²⁴ J.
        let [j, y, z] = impulse([1.0; 2], out, axis, 1.0).unwrap();
        assert_eq!([y, z], [0.0; 2]);
        assert!((j * 1.0e12 + j * j - 1.0).abs() <= 1.0e-15);
        // In the other direction the additional energy cannot be resolved
        // on top of the momentum needed just to reverse the approach.
        assert!(impulse([1.0; 2], inward, axis, 1.0).is_err());
    }
}
