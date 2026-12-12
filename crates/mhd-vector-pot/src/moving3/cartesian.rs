//! Optional high-order face **averages** on regular periodic cubes.
//! A one-dimensional reconstruction of the transversely integrated quantity
//! needs only cell averages on the line normal to the face.
use super::*;
use moving_mesh::three_d::operator_mesh::OperatorMesh3;

pub(super) struct Lines(Vec<[usize; 10]>);

impl Lines {
    pub(super) fn build(mesh: &OperatorMesh3) -> Result<Self> {
        let h = mesh.cells()[0].volume.cbrt();
        let err = "Cartesian HLLD requires uniform periodic cubic cells";
        let mut next = vec![[usize::MAX; 6]; mesh.cells().len()];
        let mut directions = Vec::with_capacity(mesh.faces().len());
        for f in mesh.faces() {
            let r = f.right.ok_or(err)?;
            let l = f.left;
            let axis = f.normal.iter().position(|v| v.abs() == 1.).ok_or(err)?;
            let direction = 2 * axis + usize::from(f.normal[axis] < 0.);
            let left = mesh.cells()[l].centroid;
            let right = mesh.lifted(r, f.right_image);
            if l == r
                || next[l][direction] != usize::MAX
                || next[r][direction ^ 1] != usize::MAX
                || (f.area / h.powi(2) - 1.).abs() > 1e-12
                || (0..3).any(|k| {
                    let step = if k == axis { h * f.normal[k] } else { 0. };
                    (right[k] - left[k] - step).abs() > 1e-12 * h
                        || (f.centroid[k] - left[k] - 0.5 * step).abs() > 1e-12 * h
                })
            {
                return Err(err.into());
            }
            next[l][direction] = r;
            next[r][direction ^ 1] = l;
            directions.push(direction);
        }
        if next.iter().flatten().any(|&s| s == usize::MAX) {
            return Err(err.into());
        }
        let lines = mesh
            .faces()
            .iter()
            .zip(directions)
            .map(|(f, d)| {
                let mut line = [f.left; 10];
                for i in (0..4).rev() {
                    line[i] = next[line[i + 1]][d ^ 1];
                }
                for i in 5..10 {
                    line[i] = next[line[i - 1]][d];
                }
                line
            })
            .collect();
        Ok(Self(lines))
    }

    pub(super) fn traces(
        &self,
        face: usize,
        gas: &[[f64; 8]],
        averages: &[[f64; 8]],
        compact: [[f64; 8]; 2],
    ) -> [[f64; 8]; 2] {
        let line = self.0[face];
        let mut weight = 1.0_f64;
        for pair in line.windows(2) {
            weight = weight.min(smooth_weight(gas[pair[0]], gas[pair[1]]));
            if weight == 0. {
                return compact;
            }
        }
        std::array::from_fn(|s| {
            std::array::from_fn(|k| {
                let high = face_average(std::array::from_fn(|i| {
                    averages[line[if s == 0 { i } else { 9 - i }]][k]
                }));
                compact[s][k] + weight * (high - compact[s][k])
            })
        })
    }
}

/// Evaluate the degree-eight polynomial matching the nine cell means at
/// the right edge of cell 4. Center the differences to preserve constants.
fn face_average(q: [f64; 9]) -> f64 {
    let weights = [4., -41., 199., -641., 1879., 1375., -305., 55., -5.];
    q[4] + (0..9).map(|i| weights[i] * (q[i] - q[4])).sum::<f64>() / 2520.
}

/// Dimensionless, symmetric and invariant to a common velocity shift.
fn smooth_weight(left: [f64; 8], right: [f64; 8]) -> f64 {
    let rho = left[0].min(right[0]);
    let pressure = left[4].min(right[4]);
    let mut jump = ((left[4] - right[4]) / pressure)
        .abs()
        .max(((left[0] - right[0]) / rho).abs());
    for k in 1..4 {
        jump = jump
            .max((left[k] - right[k]).abs() * (rho / pressure).sqrt())
            .max((left[k + 4] - right[k + 4]).abs() / pressure.sqrt());
    }
    (2. - 32. * jump).clamp(0., 1.)
}

/// Reduce extrapolation near a strong pressure discontinuity. A single
/// HLLD weight is applied to every flux channel on the canonical face.
pub(super) fn shock_weights(ratio: f64) -> (f64, f64) {
    (
        (4. * ratio - 1.).clamp(0., 1.),
        (8. * ratio - 1.).clamp(0., 1.),
    )
}

/// Relative thermal energy, evaluated on the *cell* states. Use magnetic
/// energy alone as the comparison scale, so a chart boost cannot turn on
/// the switch. Vanish with the pressure jump to keep smooth traces accurate.
pub(super) fn cold_weight(left: [f64; 8], right: [f64; 8], ratio: f64, gamma: f64) -> f64 {
    let cold = |q: [f64; 8]| {
        let field = [q[5], q[6], q[7]];
        let threshold = crate::dual_energy::DualEnergy::V1.cold_fraction * 0.5 * dot(field, field);
        let thermal = q[4] / (gamma - 1.);
        if thermal >= threshold {
            0.
        } else {
            1. - thermal / threshold
        }
    };
    cold(left).max(cold(right)) * (8. * (1. - ratio)).clamp(0., 1.)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn nine_cell_average_reconstruction_is_exact_through_degree_eight() {
        for p in 0_i32..=8 {
            let q = std::array::from_fn(|i| {
                let x = (i as f64 - 4.) / 4.;
                4. * ((x + 0.125).powi(p + 1) - (x - 0.125).powi(p + 1)) / f64::from(p + 1)
            });
            assert!(
                (face_average(q) - 0.125_f64.powi(p)).abs() < 2e-15,
                "degree {p}"
            );
        }
        assert_eq!(face_average([3.125; 9]), 3.125);
    }
    #[test]
    fn cold_shock_uses_neither_bulk_velocity_nor_magnetic_polarity() {
        let warm = [1., 0., 0., 0., 10., 0., 0., 0.];
        let mut cold = [1., 0., 0., 0., 1., 0., 10., 0.];
        assert_eq!(cold_weight(warm, warm, 0., 1.5), 0.);
        assert_eq!(cold_weight(warm, cold, 1., 1.5), 0.);
        assert_eq!(cold_weight(warm, cold, 0.5, 1.5), 0.6);
        cold[1] = -100.;
        cold[6] = -10.;
        assert_eq!(cold_weight(cold, warm, 0.9375, 1.5), 0.3);
        cold[4] = 2.5;
        assert_eq!(cold_weight(cold, warm, 0., 1.5), 0.);
    }
    #[test]
    fn transitions_are_bounded_symmetric_and_frame_independent() {
        let a = [1., 0., 0., 0., 1., 0., 0., 0.];
        let mut b = a;
        assert_eq!(smooth_weight(a, b), 1.);
        b[1] = 3. / 64.;
        assert_eq!(smooth_weight(a, b), 0.5);
        let mut c = a;
        c[1] += 10.;
        b[1] += 10.;
        assert_eq!(smooth_weight(b, c), 0.5);
        b[4] = 100.;
        assert_eq!(smooth_weight(c, b), 0.);
        assert_eq!(shock_weights(0.01), (0., 0.));
        assert_eq!(shock_weights(0.375), (0.5, 1.));
        assert_eq!(shock_weights(1.), (1., 1.));
    }
}
