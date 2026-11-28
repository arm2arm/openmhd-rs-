//! Time-resolved exposure of the numerical face flux on accepted periodic Heun steps.
use super::{AcceptedStages, Result};
use moving_mesh::three_d::{FaceKey3, GeometryEpoch3};
use std::collections::BTreeMap;

/// Rates include face area, and are oriented outward from the canonical left owner.
/// Components are mass, three momenta, energy and three completed induction fluxes.
#[derive(Clone, Copy, Debug)]
pub struct FaceStageSample3 {
    pub area: f64,
    pub rate: [f64; 8],
}

#[derive(Clone, Copy, Debug)]
pub struct HeunFaceExchange3 {
    pub old: FaceStageSample3,
    pub predictor: FaceStageSample3,
    /// Full accepted step only, in volume units.
    pub swept_volume_correction: f64,
    /// Full accepted step only, in the same integrated units as the physical flux.
    pub gcl_exchange: [f64; 8],
}

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct FaceExposure3 {
    pub signed: [f64; 8],
    /// Integral of the absolute net rate, separately for each component.
    pub absolute_net: [f64; 8],
    /// Time integral of the sampled face area.
    pub area_time: f64,
}

#[derive(Debug)]
pub struct HeunFaceLedger3 {
    start: f64,
    end: f64,
    dt: f64,
    epochs: [GeometryEpoch3; 2],
    faces: BTreeMap<FaceKey3, HeunFaceExchange3>,
}

impl HeunFaceLedger3 {
    pub(super) fn capture(s: AcceptedStages<'_>) -> Result<Self> {
        let first = s.old.geometry();
        let old = &s.old.staged;
        // Applying the actual sweep to zero physical transport gives the
        // independent correction, including the production self-image rule.
        let zero = old.face_flux.keys().map(|&key| (key, [0.; 8])).collect();
        let gcl = s
            .sweep
            .exchanges(&zero, &old.averages, Some(&s.rates.averages))?;
        let faces = first
            .faces()
            .iter()
            .zip(s.endpoint.faces())
            .map(|(a, b)| {
                // check_smooth_successor has already matched the two ordered key catalogs.
                let key = a.key;
                (
                    key,
                    HeunFaceExchange3 {
                        old: FaceStageSample3 {
                            area: a.area,
                            rate: old.face_flux[&key],
                        },
                        predictor: FaceStageSample3 {
                            area: b.area,
                            rate: s.rates.face_flux[&key],
                        },
                        swept_volume_correction: s.sweep.faces()[&key].correction,
                        gcl_exchange: gcl.faces[&key],
                    },
                )
            })
            .collect();
        Ok(Self {
            start: s.old.time,
            end: s.old.time + s.dt,
            dt: s.dt,
            epochs: [first.epoch(), s.endpoint.epoch()],
            faces,
        })
    }

    pub fn interval(&self) -> [f64; 2] {
        [self.start, self.end]
    }

    pub fn faces(&self) -> &BTreeMap<FaceKey3, HeunFaceExchange3> {
        &self.faces
    }

    /// Integrate the straight line through the two sampled physical rates
    /// over a bin contained in this step. An absent canonical image has zero exposure.
    /// The clock endpoints locate the bin and the original Heun dt weights it.
    pub fn exposure(&self, key: FaceKey3, start: f64, end: f64) -> Result<FaceExposure3> {
        if !(self.start <= start && start <= end && end <= self.end) {
            return Err("face exposure bin outside the accepted timestep".into());
        }
        let mut result = FaceExposure3::default();
        let Some(face) = self.faces.get(&key) else {
            return Ok(result);
        };
        if start == end {
            return Ok(result);
        }
        let span = self.end - self.start;
        let from = (start - self.start) / span;
        let to = (end - self.start) / span;
        let width = self.dt * ((end - start) / span);
        for k in 0..8 {
            let a = interpolate(face.old.rate[k], face.predictor.rate[k], from);
            let b = interpolate(face.old.rate[k], face.predictor.rate[k], to);
            (result.signed[k], result.absolute_net[k]) = linear_exposure(a, b, width);
        }
        let area_a = interpolate(face.old.area, face.predictor.area, from);
        let area_b = interpolate(face.old.area, face.predictor.area, to);
        result.area_time = width * area_a.midpoint(area_b);
        if !result
            .signed
            .iter()
            .chain(&result.absolute_net)
            .chain([&result.area_time])
            .all(|x| x.is_finite())
        {
            return Err("nonfinite face exposure".into());
        }
        Ok(result)
    }

    /// Split a comparison bin at every accepted step boundary in a single
    /// trajectory. The in-memory geometry epochs detect gaps and mixed branches.
    pub fn exposure_across(
        steps: &[Self],
        key: FaceKey3,
        start: f64,
        end: f64,
    ) -> Result<FaceExposure3> {
        let (Some(first), Some(last)) = (steps.first(), steps.last()) else {
            return Err("empty face ledger history".into());
        };
        if !(first.start <= start && start <= end && end <= last.end) {
            return Err("comparison bin outside the face ledger history".into());
        }
        if !steps
            .windows(2)
            .all(|p| p[0].end == p[1].start && p[0].epochs[1] == p[1].epochs[0])
        {
            return Err("disconnected face ledger history".into());
        }
        let mut total = [0.0_f64; 17];
        let mut residual = [0.0_f64; 17];
        for step in steps {
            let (a, b) = (start.max(step.start), end.min(step.end));
            if a >= b {
                continue;
            }
            let x = step.exposure(key, a, b)?;
            // Deterministic Neumaier sums retain small signed contributions between large cancellations.
            for (k, v) in x
                .signed
                .into_iter()
                .chain(x.absolute_net)
                .chain([x.area_time])
                .enumerate()
            {
                let prev = total[k];
                let next = prev + v;
                residual[k] += if prev.abs() >= v.abs() {
                    (prev - next) + v
                } else {
                    (v - next) + prev
                };
                total[k] = next;
            }
        }
        for (a, b) in total.iter_mut().zip(residual) {
            *a += b;
        }
        if !total.iter().all(|x| x.is_finite()) {
            return Err("nonfinite accumulated face exposure".into());
        }
        Ok(FaceExposure3 {
            signed: std::array::from_fn(|k| total[k]),
            absolute_net: std::array::from_fn(|k| total[8 + k]),
            area_time: total[16],
        })
    }
}

fn interpolate(a: f64, b: f64, fraction: f64) -> f64 {
    (1. - fraction) * a + fraction * b
}

fn linear_exposure(a: f64, b: f64, width: f64) -> (f64, f64) {
    let signed = width * a.midpoint(b);
    // The two triangles on either side of a zero have lengths proportional
    // to |a| and |b|. Scale by the larger height before taking the square.
    let absolute = if (a < 0. && b > 0.) || (a > 0. && b < 0.) {
        let largest = a.abs().max(b.abs());
        let ratio = a.abs().min(b.abs()) / largest;
        width * (largest * (0.5 * (1. + ratio * ratio) / (1. + ratio)))
    } else {
        signed.abs()
    };
    (signed, absolute)
}

#[cfg(test)]
mod tests {
    use super::{interpolate, linear_exposure};

    #[test]
    fn signed_cancellation_keeps_both_absolute_triangles() {
        // X(t)=3-4t, t in [0,1]. The positive and negative triangles
        // have areas 9/8 and 1/8, respectively.
        assert_eq!(linear_exposure(3., -1., 1.), (1., 1.25));
        assert_eq!(linear_exposure(-3., 1., 1.), (-1., 1.25));
        assert_eq!(linear_exposure(2., -2., 1.), (0., 1.));
        let middle = interpolate(3., -1., 0.5);
        let left = linear_exposure(3., middle, 0.5);
        let right = linear_exposure(middle, -1., 0.5);
        assert_eq!((left.0 + right.0, left.1 + right.1), (1., 1.25));
        assert_eq!(linear_exposure(-4., 0., 0.5), (-1., 1.));
    }

    #[test]
    fn large_finite_rates_do_not_overflow_the_zero_crossing_formula() {
        let a = f64::MAX;
        assert_eq!(linear_exposure(a, -a, 1.), (0., 0.5 * a));
        assert_eq!(linear_exposure(a, a, 0.25), (0.25 * a, 0.25 * a));
    }
}
