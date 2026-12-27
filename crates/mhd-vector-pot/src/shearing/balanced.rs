//! Radial pressure support for the nonmagnetic trace-contact experiment.
//! Only the two pressure states entering each Riemann problem change.
use super::{Field, Mesh, Values, Vec3};

pub(super) struct Pressure {
    centre: f64,
    source: f64,
    residual: f64,
    transverse: f64,
}

impl Pressure {
    pub(super) fn radial(
        mesh: &Mesh,
        field: &Field,
        values: &[Values],
        slopes: &[[Values; 3]],
    ) -> Vec<Self> {
        let twice = 2. * mesh.config.orbit.rate;
        // Same radial force per volume as the cell source, with peculiar vy.
        let source: Vec<_> = values
            .iter()
            .zip(&field.acceleration)
            .map(|(q, g)| [q[0] * (g[0] + twice * q[2])])
            .collect();
        // Mean of the two pressure differences after removing trapezoidal
        // support. Both neighbouring columns are sampled at fixed physical y.
        mesh.binomial(&source, 0)
            .into_iter()
            .enumerate()
            .map(|(i, [mean])| Self {
                centre: values[i][4],
                source: source[i][0],
                residual: slopes[i][0][4] - mean,
                transverse: slopes[i][1][4],
            })
            .collect()
    }

    // Both sides use one decision. On an inadmissible prediction retain the
    // ordinary clamped high and cell-average low states on the whole face.
    pub(super) fn pair(&self, other: &Self, dx: Vec3) -> Option<[[f64; 2]; 2]> {
        if dx[0] == 0. {
            return None;
        }
        let predict = |p: &Self, sign: f64| {
            let h = 0.5 * sign * dx[0];
            let base = p.centre + h * p.source;
            let trace = base + h * p.residual + 0.5 * sign * dx[1] * p.transverse;
            (base, trace)
        };
        let (a, l) = predict(self, 1.);
        let (b, r) = predict(other, -1.);
        if ![a, b, l, r].into_iter().all(|p| p.is_finite() && p > 0.) {
            return None;
        }
        let high = [l, r].map(|p| p.clamp(a.min(b), a.max(b)));
        Some([high, [a, b]])
    }
}

#[cfg(test)]
mod tests;
