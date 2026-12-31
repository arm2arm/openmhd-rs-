//! Optional high-order face **averages** on regular periodic cubes or
//! explicitly checked rectangular products.
//! A one-dimensional reconstruction of the transversely integrated quantity
//! needs only cell averages on the line normal to the face.
use super::*;
use moving_mesh::three_d::operator_mesh::OperatorMesh3;
mod product;

struct Line {
    owners: [usize; 16],
    width: usize,
}

pub(super) struct Lines(Vec<Line>, Option<Vec<product::Pair>>);

/// Each side needs width-1 cells. Use only a stencil whose union fits
/// before the first wrap, even in a rectangular periodic domain.
fn distinct_width(owners: &[usize; 16]) -> usize {
    let count = owners[1..]
        .iter()
        .position(|&i| i == owners[0])
        .map_or(16, |i| i + 1);
    match count {
        16 => 16,
        10.. => 10,
        8.. => 8,
        4.. => 4,
        _ => 0,
    }
}

impl Lines {
    pub(super) fn product(mesh: &OperatorMesh3) -> Result<Self> {
        product::build(mesh)
    }

    pub(super) fn build(mesh: &OperatorMesh3, distinct: bool) -> Result<Self> {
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
                let mut line = [f.left; 16];
                for i in (0..7).rev() {
                    line[i] = next[line[i + 1]][d ^ 1];
                }
                for i in 8..16 {
                    line[i] = next[line[i - 1]][d];
                }
                Line {
                    owners: line,
                    width: if distinct { distinct_width(&line) } else { 10 },
                }
            })
            .collect();
        Ok(Self(lines, None))
    }

    pub(super) fn stencil(&self, j: usize) -> &[usize] {
        let line = &self.0[j];
        &line.owners[8 - line.width / 2..8 + line.width / 2]
    }

    pub(super) fn traces(
        &self,
        face: usize,
        gas: &(impl std::ops::Index<usize, Output = [f64; 8]> + ?Sized),
        averages: &(impl std::ops::Index<usize, Output = [f64; 8]> + ?Sized),
        compact: [[f64; 8]; 2],
        slip: f64,
        center: f64,
    ) -> [[f64; 8]; 2] {
        let Line { owners, width } = &self.0[face];
        if *width == 0 {
            return compact;
        }
        let line = &owners[8 - width / 2..8 + width / 2];
        let mut weight = 1.0_f64;
        for pair in line.windows(2) {
            weight = weight.min(smooth_weight(gas[pair[0]], gas[pair[1]]));
            if weight == 0. {
                break;
            }
        }
        if let Some(coeff) = &self.1 {
            if weight == 0. {
                return compact;
            }
            return std::array::from_fn(|s| {
                std::array::from_fn(|k| {
                    let high = face_average(&coeff[face][s], 1., |i| {
                        averages[line[if s == 0 { i } else { 5 - i }]][k]
                    });
                    compact[s][k] + weight * (high - compact[s][k])
                })
            });
        }
        // The narrow union is used only when six distinct owners exist.
        let compact = if weight < 1. && slip > 0. && *width >= 6 {
            let local = &owners[5..11];
            let weight = local.windows(2).fold(slip, |w, pair| {
                w.min((2. - 4. * scaled_jump(gas[pair[0]], gas[pair[1]])).clamp(0., 1.))
            });
            blend_line(local, averages, compact, weight)
        } else {
            compact
        };
        let compact = if center > 0. && weight < 1. {
            center_pair(compact, center)
        } else {
            compact
        };
        blend_line(line, averages, compact, weight)
    }
}

/// Remove at most half the reconstructed jump while retaining the
/// two-sided mean of every conserved channel. Taper before strong shocks.
pub(super) fn center_fraction(slip: f64, pressure_ratio: f64) -> f64 {
    0.25 * slip * (4. * pressure_ratio - 2.).clamp(0., 1.)
}

fn center_pair([a, b]: [[f64; 8]; 2], fraction: f64) -> [[f64; 8]; 2] {
    [axpy(a, fraction, sub(b, a)), axpy(b, fraction, sub(a, b))]
}

fn blend_line(
    line: &[usize],
    averages: &(impl std::ops::Index<usize, Output = [f64; 8]> + ?Sized),
    base: [[f64; 8]; 2],
    weight: f64,
) -> [[f64; 8]; 2] {
    if weight == 0. {
        return base;
    }
    let (weights, denominator) = stencil(line.len());
    std::array::from_fn(|s| {
        std::array::from_fn(|k| {
            let high = face_average(weights, denominator, |i| {
                averages[line[if s == 0 { i } else { line.len() - 1 - i }]][k]
            });
            base[s][k] + weight * (high - base[s][k])
        })
    })
}

/// Relative normal advection speed in units of a fast wave speed bound.
pub(super) fn slip_weight(
    mean_normal: f64,
    mesh_normal: f64,
    gamma: f64,
    left: [f64; 8],
    right: [f64; 8],
) -> f64 {
    let fast_squared = |q: [f64; 8]| {
        let b = [q[5], q[6], q[7]];
        (gamma * q[4] + dot(b, b)) / q[0]
    };
    (2. * (mean_normal - mesh_normal).abs() / fast_squared(left).max(fast_squared(right)).sqrt())
        .min(1.)
}

/// Differentiate the Lagrange interpolant of the primitive integral at
/// the right edge of the central cell. Each coefficient sums the derivative
/// weights of the cell boundaries beyond the given average.
fn stencil(width: usize) -> (&'static [f64], f64) {
    match width {
        4 => (&[-1., 5., 2.], 6.),
        6 => (&[2., -13., 47., 27., -3.], 60.),
        8 => (&[-3., 25., -101., 319., 214., -38., 4.], 420.),
        10 => (
            &[4., -41., 199., -641., 1879., 1375., -305., 55., -5.],
            2520.,
        ),
        16 => (
            &[
                -7., 113., -867., 4229., -14881., 41175., -98965., 261395., 216350., -63930.,
                20154., -5326., 1044., -132., 8.,
            ],
            360360.,
        ),
        _ => unreachable!("internal Cartesian stencil"),
    }
}

fn face_average(weights: &[f64], denominator: f64, q: impl Fn(usize) -> f64) -> f64 {
    let center = q(weights.len() / 2);
    center
        + weights
            .iter()
            .enumerate()
            .map(|(i, w)| w * (q(i) - center))
            .sum::<f64>()
            / denominator
}

/// Dimensionless, symmetric and invariant to a common velocity shift.
fn scaled_jump(left: [f64; 8], right: [f64; 8]) -> f64 {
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
    jump
}

fn smooth_weight(left: [f64; 8], right: [f64; 8]) -> f64 {
    (2. - 32. * scaled_jump(left, right)).clamp(0., 1.)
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

/// Blend a first-order HLL flux into the complete face flux. The guide
/// Alfvén speed squared divided by the sum of that and the sound speed
/// squared at the lower pressure is independent of density. A pressure
/// jump is necessary, so the extra diffusion vanishes in a uniform state.
pub(super) fn guide_weight(
    guide_squared: f64,
    gamma: f64,
    pressure: [f64; 2],
    ratio: f64,
    cold: f64,
) -> f64 {
    if guide_squared == 0. {
        return 0.;
    }
    let fraction = guide_squared / (guide_squared + gamma * pressure[0].min(pressure[1]));
    0.5 * (1. - cold) * fraction * (8. * (1. - ratio)).clamp(0., 1.)
}

/// Shift the normal Riemann sampling speed towards the mass frame. Retain
/// the baseline in smooth regions and where pressure or cold-gas control
/// is active. The centered transport part stays subsonic in both cells.
pub(super) fn drift_speed(
    slip: f64,
    gamma: f64,
    [l, r]: [[f64; 8]; 2],
    ratio: f64,
    cold: f64,
) -> f64 {
    let bound = 0.5 * (gamma * (l[4] / l[0]).min(r[4] / r[0])).sqrt();
    let weight = (1. - smooth_weight(l, r)) * (4. * ratio - 2.).clamp(0., 1.) * (1. - cold);
    slip.clamp(-bound, bound) * weight
}

/// One Riemann solve at w' = w + delta n. Return its flux to the real
/// face via F(w) = F(w') + delta U, with the symmetric conserved trace
/// for U. The normal field is the same single value as in the fan.
pub(super) fn drift_flux(
    eos: IdealGas,
    [left, right]: [mhd_core::Primitive; 2],
    normal: Vec3,
    velocity: Vec3,
    delta: f64,
    hlld: f64,
) -> Result<mhd_core::FaceFlux> {
    let mut flux = mhd_core::riemann_with_pressure_blend(
        eos,
        left,
        right,
        normal,
        axpy(velocity, delta, normal),
        mhd_core::FaceCompletion::SignalWeighted,
        hlld,
    )?;
    let field = add(left.magnetic, right.magnetic).map(|x| 0.5 * x);
    let bn = dot(normal, field);
    let common = |mut q: mhd_core::Primitive| {
        q.magnetic = axpy(q.magnetic, bn - dot(normal, q.magnetic), normal);
        eos.conservative(q)
    };
    flux.fluid = axpy(flux.fluid, 0.5 * delta, add(common(left)?, common(right)?));
    flux.induction = axpy(flux.induction, delta, field);
    // Keep the completion state and normal EMF. The tangential correction
    // enforces n x (F_B + B_n w) = (E - w x B)_t in the actual face frame.
    flux.electromotive = axpy(
        flux.electromotive,
        delta,
        cross(normal, sub(field, flux.magnetic)),
    );
    flux.max_speed += delta.abs();
    if !flux.max_speed.is_finite()
        || !flux
            .fluid
            .iter()
            .chain(&flux.induction)
            .chain(&flux.electromotive)
            .all(|x| x.is_finite())
    {
        return Err("nonfinite Cartesian drift flux".into());
    }
    Ok(flux)
}

#[cfg(test)]
mod tests {
    use super::*;
    fn drift_states() -> [mhd_core::Primitive; 2] {
        [
            mhd_core::Primitive {
                density: 1.25,
                pressure: 0.75,
                velocity: [0.5, -0.75, 0.125],
                magnetic: [0.25, 0.5, -0.25],
            },
            mhd_core::Primitive {
                density: 0.875,
                pressure: 0.625,
                velocity: [-0.125, 0.25, 0.625],
                magnetic: [0.375, -0.125, 0.25],
            },
        ]
    }

    fn close<const N: usize>(a: [f64; N], b: [f64; N]) {
        for (x, y) in a.into_iter().zip(b) {
            assert!(
                (x - y).abs() <= 2e-13 * x.abs().max(y.abs()).max(1.),
                "{x} != {y}"
            );
        }
    }

    #[test]
    fn drift_speed_respects_cell_bounds_and_uses_no_absolute_velocity() {
        let a = [1., 0.125, -0.25, 0., 1., 0., 0., 0.];
        let mut b = a;
        b[1] += 0.25;
        assert_eq!(drift_speed(1., 1.5, [a, a], 1., 0.), 0.);
        assert_eq!(drift_speed(1., 1.5, [a, b], 0.5, 0.), 0.);
        assert_eq!(drift_speed(1., 1.5, [a, b], 1., 1.), 0.);
        assert_eq!(drift_speed(0., 1.5, [a, b], 1., 0.), 0.);
        let d = drift_speed(2., 1.5, [a, b], 1., 0.);
        assert_eq!(d, 0.5 * 1.5f64.sqrt());
        let boost = |mut q: [f64; 8]| {
            q[1] += 10.;
            q[3] -= 4.;
            q
        };
        assert_eq!(drift_speed(-2., 1.5, [boost(b), boost(a)], 1., 0.), -d);
    }

    #[test]
    fn drift_uniform_state_matches_the_unsplit_ale_flux() {
        let gas = IdealGas::new(5. / 3.).unwrap();
        let q = drift_states()[0];
        let v = [0.125, 0.25, -0.25];
        for n in [[1., 0., 0.], [0., -1., 0.], [0., 0., 1.]] {
            let expected = mhd_core::riemann_with_pressure_blend(
                gas,
                q,
                q,
                n,
                v,
                mhd_core::FaceCompletion::SignalWeighted,
                1.,
            )
            .unwrap();
            for delta in [-0.375, 0., 0.25] {
                let f = drift_flux(gas, [q, q], n, v, delta, 1.).unwrap();
                close(f.fluid, expected.fluid);
                close(f.induction, expected.induction);
                close(f.electromotive, expected.electromotive);
                close(f.magnetic, expected.magnetic);
                assert!(f.max_speed + 1e-14 >= expected.max_speed);
            }
        }
    }

    #[test]
    fn drift_flux_reverses_and_galilean_transforms_as_one_face() {
        let gas = IdealGas::new(5. / 3.).unwrap();
        let [a, b] = drift_states();
        let n = [1., 0., 0.];
        let w = [0.125, -0.25, 0.5];
        let shift = [2., -1., 0.5];
        let boost = |mut q: mhd_core::Primitive| {
            q.velocity = add(q.velocity, shift);
            q
        };
        for weight in [0., 0.75, 1.] {
            let f = drift_flux(gas, [a, b], n, w, 0.25, weight).unwrap();
            let r = drift_flux(gas, [b, a], n.map(|x| -x), w, -0.25, weight).unwrap();
            close(f.fluid, r.fluid.map(|x| -x));
            close(f.induction, r.induction.map(|x| -x));
            close(f.electromotive, r.electromotive);
            close(f.magnetic, r.magnetic);
            let e = sub(f.electromotive, cross(w, f.magnetic));
            let bn = dot(n, f.magnetic);
            close(cross(n, axpy(f.induction, bn, w)), axpy(e, -dot(n, e), n));
            let g = drift_flux(gas, [boost(a), boost(b)], n, add(w, shift), 0.25, weight).unwrap();
            let [m, x, y, z, energy] = f.fluid;
            let [px, py, pz] = axpy([x, y, z], m, shift);
            close(
                g.fluid,
                [
                    m,
                    px,
                    py,
                    pz,
                    energy + dot(shift, [x, y, z]) + 0.5 * m * dot(shift, shift),
                ],
            );
            close(g.induction, axpy(f.induction, -bn, shift));
            close(
                g.electromotive,
                add(f.electromotive, cross(shift, f.magnetic)),
            );
            close(g.magnetic, f.magnetic);
        }
    }

    #[test]
    fn face_average_matches_every_resolved_polynomial() {
        for width in [4, 6, 8, 10, 16] {
            let (weights, denominator) = stencil(width);
            let half = (width / 2 - 1) as f64;
            let h = 2. / (width as f64);
            for p in 0..(width - 1) as i32 {
                let means = |i: usize| {
                    let x = (i as f64 - half) * h;
                    ((x + h / 2.).powi(p + 1) - (x - h / 2.).powi(p + 1)) / (h * f64::from(p + 1))
                };
                assert!(
                    (face_average(weights, denominator, means) - (h / 2.).powi(p)).abs() < 2e-15,
                    "width {width}, degree {p}"
                );
            }
            assert_eq!(face_average(weights, denominator, |_| 3.125), 3.125);
        }
    }

    #[test]
    fn stencil_union_never_uses_an_owner_twice() {
        for n in 2..=32 {
            let owners = std::array::from_fn(|i| i % n);
            let width = distinct_width(&owners);
            let line = &owners[8 - width / 2..8 + width / 2];
            assert_eq!(
                line.iter().collect::<std::collections::BTreeSet<_>>().len(),
                width
            );
            assert_eq!(
                width,
                [4, 8, 10, 16]
                    .into_iter()
                    .filter(|&w| w <= n)
                    .max()
                    .unwrap_or(0)
            );
        }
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
    fn bounded_centering_retains_the_mean_and_does_not_invert_the_jump() {
        let a = [1., -2., 3., 4., 5., -6., 7., 8.];
        let b = [-2., 4., 8., 1., 9., 7., -5., 3.];
        let fraction = center_fraction(1., 1.);
        assert_eq!(center_fraction(1., 0.5), 0.);
        assert_eq!(center_fraction(0., 1.), 0.);
        assert_eq!(center_fraction(0.5, 0.625), 0.0625);
        assert_eq!(fraction, 0.25);
        let [l, r] = center_pair([a, b], fraction);
        assert_eq!(add(l, r), add(a, b));
        assert_eq!(sub(l, r), sub(a, b).map(|v| 0.5 * v));
        assert_eq!(center_pair([b, a], fraction), [r, l]);
        assert_eq!(center_pair([a, a], fraction), [a, a]);
    }
    #[test]
    fn slip_trace_is_orientation_symmetric_and_preserves_a_common_boost() {
        let a = [1., 0., 0., 0., 2., 0., 0., 0.];
        let b = [1., 0., 0., 0., 2., 0., 1., 0.];
        assert_eq!(slip_weight(0.5, 0., 1.5, a, b), 0.5);
        assert_eq!(slip_weight(2.5, 2., 1.5, a, b), 0.5);
        assert_eq!(slip_weight(-0.5, 0., 1.5, b, a), 0.5);
        assert_eq!(slip_weight(0.5, 0.5, 1.5, a, b), 0.);
        let ids = std::array::from_fn(|i| i);
        let lines = Lines(
            vec![
                Line {
                    owners: ids,
                    width: 16,
                },
                Line {
                    owners: std::array::from_fn(|i| 15 - i),
                    width: 16,
                },
            ],
            None,
        );
        let mut gas = [a; 16];
        for (i, q) in gas.iter_mut().enumerate() {
            q[1] = (i as f64) / 8.;
        }
        let base = [[0.; 8]; 2];
        assert_eq!(lines.traces(0, &gas, &gas, base, 0., 0.), base);
        let [left, right] = lines.traces(0, &gas, &gas, base, 0.5, 0.);
        assert_eq!(left[0], 0.5);
        assert_eq!(lines.traces(1, &gas, &gas, base, 0.5, 0.), [right, left]);
        gas[9][4] = 50.;
        assert_eq!(lines.traces(0, &gas, &gas, base, 1., 0.), base);
    }
    #[test]
    fn guide_diffusion_is_symmetric_bounded_and_vanishes_for_smooth_pressure() {
        let pressures = [2., 8.];
        assert_eq!(guide_weight(0., 1.5, pressures, 0.25, 0.), 0.);
        assert_eq!(guide_weight(3., 1.5, [2., 2.], 1., 0.), 0.);
        assert_eq!(guide_weight(3., 1.5, pressures, 0.25, 0.), 0.25);
        assert_eq!(guide_weight(3., 1.5, [8., 2.], 0.25, 0.), 0.25);
        assert_eq!(guide_weight(3., 1.5, pressures, 0.25, 0.5), 0.125);
        assert_eq!(guide_weight(3., 1.5, [2., 2.125], 0.9375, 0.), 0.125);
        assert_eq!(guide_weight(3., 1.5, pressures, 0.25, 1.), 0.);
        assert!(guide_weight(1e30, 1.5, pressures, 0., 0.) <= 0.5);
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
