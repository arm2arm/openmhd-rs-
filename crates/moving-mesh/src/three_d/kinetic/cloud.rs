//! E0 stage coordinates from the immutable macro lift and periodic chart.
use super::{D, GeometryError3, Result, exact_image};
use crate::three_d::{
    Boundary3, Domain3, Generator3, GeneratorPath3, ValidatedGeometry3, Vec3, operator_mesh::CellId,
};
use std::{cmp::Ordering, collections::BTreeMap};

/// Where a trajectory starts: the domain and its generators in permanent-ID
/// order. A path keeps nothing else of the mesh it was taken from.
pub trait TrajectoryStart3 {
    fn domain(&self) -> Domain3;
    fn sites(&self) -> impl ExactSizeIterator<Item = Generator3>;
}

impl TrajectoryStart3 for ValidatedGeometry3 {
    fn domain(&self) -> Domain3 {
        self.domain()
    }
    fn sites(&self) -> impl ExactSizeIterator<Item = Generator3> {
        self.cells().iter().map(|c| c.generator)
    }
}

impl TrajectoryStart3 for GeneratorPath3 {
    fn domain(&self) -> Domain3 {
        self.domain()
    }
    fn sites(&self) -> impl ExactSizeIterator<Item = Generator3> {
        self.sites().iter().copied()
    }
}

fn representable(value: &D) -> Result<f64> {
    let x = value.ratio(&D::one())?;
    if D::from_f64(x).cmp(value)? != Ordering::Equal {
        return Err(GeometryError3::Unrepresentable("periodic cloud recenter"));
    }
    Ok(x)
}

fn lifted_coordinate(site: Generator3, axis: usize, width: f64) -> Result<f64> {
    let position = site.position[axis];
    let image = site.winding.0[axis];
    if image == 0 {
        return Ok(position);
    }
    representable(&D::from_f64(position).add(&D::from_f64(width).mul(&exact_image(image))?)?)
}

fn recenter(lift: f64, anchor: f64, width: f64, round_primary: bool) -> Result<(f64, i64)> {
    let hi = anchor + width;
    if (anchor..hi).contains(&lift) {
        return Ok((lift, 0));
    }
    let x = D::from_f64(lift);
    let period = D::from_f64(width);
    let offset = x.sub(&D::from_f64(anchor))?;
    let lower = period.mul(&exact_image(i64::MIN))?;
    if offset.cmp(&lower)? == Ordering::Less || offset.cmp(&lower.neg())? != Ordering::Less {
        return Err(GeometryError3::ImageOverflow);
    }
    // Floor the exact quotient, including exact negative seams and windings beyond 2^53.
    let mut lo = i128::from(i64::MIN);
    let mut upper = i128::from(i64::MAX) + 1;
    while upper - lo > 1 {
        let mid = lo + (upper - lo) / 2;
        if period.mul(&exact_image(mid as i64))?.cmp(&offset)? == Ordering::Greater {
            upper = mid;
        } else {
            lo = mid;
        }
    }
    let winding = lo as i64;
    let reduced = x.sub(&period.mul(&exact_image(winding))?)?;
    let round_primary = round_primary && anchor == 0. && width == 1.;
    let primary = if round_primary {
        reduced.rounded_binary64()?
    } else {
        representable(&reduced)?
    };
    if round_primary && primary == hi {
        return Ok((
            anchor,
            winding
                .checked_add(1)
                .ok_or(GeometryError3::ImageOverflow)?,
        ));
    }
    if !(anchor..hi).contains(&primary) {
        return Err(GeometryError3::Unrepresentable("periodic cloud recenter"));
    }
    Ok((primary, winding))
}

/// Evaluate RN(r0 + RN(w * elapsed)) from the original geometry for each owner.
/// Require exact dyadic equality of each backend position plus its winding times
/// the period with that evaluated lift. The elapsed argument belongs to the macro clock.
pub fn frozen_periodic_cloud3(
    original: &impl TrajectoryStart3,
    velocity: &BTreeMap<CellId, Vec3>,
    elapsed: f64,
) -> Result<Vec<Generator3>> {
    evaluate_cloud(original, velocity, elapsed, false, |start, w, _| {
        // The historical path rounds displacement and addition separately.
        Ok(start + w * elapsed)
    })
}

/// The same path for samples that certify no contact. A small negative lift
/// has more digits than the upper end of a unit chart can hold, so its
/// remainder is rounded once there, by at most 2^-54. Every position that
/// `frozen_periodic_cloud3` accepts is returned unchanged. Other charts still
/// need an exact remainder.
pub fn sampled_periodic_cloud3(
    original: &impl TrajectoryStart3,
    velocity: &BTreeMap<CellId, Vec3>,
    elapsed: f64,
) -> Result<Vec<Generator3>> {
    evaluate_cloud(original, velocity, elapsed, true, |start, w, _| {
        Ok(start + w * elapsed)
    })
}

/// Evaluate each exact sum `r0 + elapsed * (deformation + translation)` with
/// one binary64 rounding before periodic recentering. The affine separation
/// of two owners depends only on their deformation velocities. The
/// `rounded-unit-periodic-chart` feature rounds the periodic remainder in a unit
/// chart, which can require a second rounding for a negative seam crossing.
pub fn frozen_translated_periodic_cloud3(
    original: &impl TrajectoryStart3,
    deformation: &BTreeMap<CellId, Vec3>,
    translation: Vec3,
    elapsed: f64,
) -> Result<Vec<Generator3>> {
    if !elapsed.is_finite() || !translation.into_iter().all(f64::is_finite) {
        return Err(GeometryError3::Unrepresentable(
            "periodic cloud translation",
        ));
    }
    let common = translation.map(D::from_f64);
    let time = D::from_f64(elapsed);
    evaluate_cloud(
        original,
        deformation,
        elapsed,
        cfg!(feature = "rounded-unit-periodic-chart"),
        |start, w, axis| {
            D::from_f64(start)
                .add(&D::from_f64(w).add(&common[axis])?.mul(&time)?)?
                .rounded_binary64()
        },
    )
}

fn evaluate_cloud(
    original: &impl TrajectoryStart3,
    velocity: &BTreeMap<CellId, Vec3>,
    elapsed: f64,
    round_primary: bool,
    lift_at: impl Fn(f64, f64, usize) -> Result<f64>,
) -> Result<Vec<Generator3>> {
    let domain = original.domain();
    if domain.boundary != Boundary3::Periodic
        || !elapsed.is_finite()
        || elapsed < 0.
        || !original
            .sites()
            .map(|site| site.id)
            .eq(velocity.keys().copied())
    {
        return Err(GeometryError3::InvalidTopology(
            "frozen periodic trajectory catalog",
        ));
    }
    original
        .sites()
        .map(|mut site| {
            for (k, w) in velocity[&site.id].into_iter().enumerate() {
                let width = domain.width[k];
                let start = lifted_coordinate(site, k, width)?;
                if !w.is_finite() {
                    return Err(GeometryError3::Unrepresentable("frozen periodic drift"));
                }
                let lift = lift_at(start, w, k)?;
                if !lift.is_finite() {
                    return Err(GeometryError3::Unrepresentable("frozen periodic drift"));
                }
                (site.position[k], site.winding.0[k]) =
                    recenter(lift, domain.anchor[k], width, round_primary)?;
            }
            Ok(site)
        })
        .collect()
}

/// Bind an affine trajectory to its proposed rounded endpoint in the same
/// periodic lift. The exact chord speed must be binary64, and the separated
/// drift and recentering must reproduce the proposed endpoint words.
pub fn rounded_endpoint_velocities3(
    original: &ValidatedGeometry3,
    predicted: &BTreeMap<CellId, Vec3>,
    duration: f64,
) -> Result<BTreeMap<CellId, Vec3>> {
    if !duration.is_finite() || duration <= 0. {
        return Err(GeometryError3::InvalidTopology("rounded endpoint duration"));
    }
    let endpoint = frozen_periodic_cloud3(original, predicted, duration)?;
    let widths = original.domain().width;
    let mut velocity = BTreeMap::new();
    for (cell, &end) in original.cells().iter().zip(&endpoint) {
        let mut speed = [0.; 3];
        for (axis, (component, width)) in speed.iter_mut().zip(widths).enumerate() {
            let a = lifted_coordinate(cell.generator, axis, width)?;
            let b = lifted_coordinate(end, axis, width)?;
            let displacement = D::from_f64(b).sub(&D::from_f64(a))?;
            *component = displacement.exact_quotient_f64(duration)?.ok_or(
                GeometryError3::Unrepresentable("rounded endpoint chord speed"),
            )?;
        }
        velocity.insert(end.id, speed);
    }
    let observed = frozen_periodic_cloud3(original, &velocity, duration)?;
    if !endpoint.iter().zip(&observed).all(|(expected, actual)| {
        expected.id == actual.id
            && expected.winding == actual.winding
            && expected.position.map(f64::to_bits) == actual.position.map(f64::to_bits)
    }) {
        return Err(GeometryError3::Unrepresentable(
            "rounded endpoint cloud replay",
        ));
    }
    Ok(velocity)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::three_d::{Domain3, HalfSpaceOracle3, Image3};
    use galaxy_types::EntityId;

    fn product(x: f64) -> ValidatedGeometry3 {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let sites = [0.25, 0.75].map(|y| Generator3 {
            id: CellId::new(EntityId::new(1, u64::from(y > 0.5))),
            position: [x, y, 0.5],
            winding: Image3::ZERO,
        });
        HalfSpaceOracle3::build(domain, &sites).unwrap()
    }

    #[test]
    fn rounded_endpoint_chord_keeps_the_layer_and_crosses_the_same_seam() {
        let geometry = product(0.9375);
        let motion = BTreeMap::from([
            (geometry.cells()[0].generator.id, [1., 0., 0.]),
            (
                geometry.cells()[1].generator.id,
                [f64::from_bits(1_f64.to_bits() + 1), 0., 0.],
            ),
        ]);
        let duration = 3. / 32.;
        let anchored = rounded_endpoint_velocities3(&geometry, &motion, duration).unwrap();
        assert!(anchored.values().all(|v| *v == [1., 0., 0.]));
        let cloud = frozen_periodic_cloud3(&geometry, &anchored, duration).unwrap();
        assert!(
            cloud
                .iter()
                .all(|g| g.position[0] == 0.03125 && g.winding == Image3([1, 0, 0]))
        );
    }

    #[test]
    fn rounded_endpoint_chord_rejects_a_nondyadic_speed() {
        let geometry = product(0.5);
        let motion = geometry
            .cells()
            .iter()
            .map(|c| (c.generator.id, [2_f64.powi(-50), 0., 0.]))
            .collect();
        assert!(matches!(
            rounded_endpoint_velocities3(&geometry, &motion, 3. / 32.),
            Err(GeometryError3::Unrepresentable(
                "rounded endpoint chord speed"
            ))
        ));
    }

    #[test]
    fn sampled_path_rounds_only_what_the_exact_chart_rejects() {
        let geometry = product(0.0625);
        let cloud = |sampled: bool, w: f64| {
            let cells = geometry.cells().iter();
            let motion = cells.map(|c| (c.generator.id, [w, 0., 0.])).collect();
            if sampled {
                sampled_periodic_cloud3(&geometry, &motion, 0.5)
            } else {
                frozen_periodic_cloud3(&geometry, &motion, 0.5)
            }
        };
        let words = |sites: Vec<Generator3>| -> Vec<_> {
            let word = |s: Generator3| (s.position.map(f64::to_bits), s.winding);
            sites.into_iter().map(word).collect()
        };
        for w in [0., 0.7, -0.1, -0.125, -0.25, 1.9, -2.] {
            assert_eq!(
                words(cloud(true, w).unwrap()),
                words(cloud(false, w).unwrap())
            );
        }
        let w = -0.126_f64;
        assert!(matches!(
            cloud(false, w),
            Err(GeometryError3::Unrepresentable("periodic cloud recenter"))
        ));
        let lift = 0.0625 + w * 0.5;
        for site in cloud(true, w).unwrap() {
            assert_eq!(site.winding, Image3([-1, 0, 0]));
            assert_eq!(site.position[0].to_bits(), (1. + lift).to_bits());
            assert!((site.position[0] - 1. - lift).abs() <= 2_f64.powi(-54));
        }
    }

    #[test]
    fn split_periodic_translation_retains_small_motion_and_exact_windings() {
        let geometry = product(0.5);
        let motion = geometry
            .cells()
            .iter()
            .map(|cell| (cell.generator.id, [2_f64.powi(-55), 0., 0.]))
            .collect();
        let displaced =
            frozen_translated_periodic_cloud3(&geometry, &motion, [-0.5, 0., 0.], 1.).unwrap();
        assert!(
            displaced.iter().all(|cell| {
                cell.position[0] == 2_f64.powi(-55) && cell.winding == Image3::ZERO
            })
        );

        let motion = geometry
            .cells()
            .iter()
            .map(|cell| (cell.generator.id, [0.125, 0., 0.]))
            .collect();
        let wrapped =
            frozen_translated_periodic_cloud3(&geometry, &motion, [1., 0., 0.], 0.5).unwrap();
        assert!(
            wrapped
                .iter()
                .all(|cell| cell.position[0] == 0.0625 && cell.winding == Image3([1, 0, 0]))
        );
    }

    #[test]
    fn translated_unit_chart_handles_the_recorded_negative_seam() {
        let geometry = product(f64::from_bits(0x3f75_87da_9b7d_1764));
        let deformation = geometry
            .cells()
            .iter()
            .map(|cell| {
                (
                    cell.generator.id,
                    [f64::from_bits(0xbfa7_a6bc_a5c2_0a9f), 0., 0.],
                )
            })
            .collect();
        let cloud = frozen_translated_periodic_cloud3(
            &geometry,
            &deformation,
            [-3., 0., 0.],
            f64::from_bits(0x3f5c_5466_abe7_3be6),
        );
        if cfg!(feature = "rounded-unit-periodic-chart") {
            assert!(cloud.unwrap().iter().all(|cell| {
                cell.position[0].to_bits() == 0x3fef_ffe9_9900_0934
                    && cell.winding == Image3([-1, 0, 0])
            }));
        } else {
            assert!(matches!(
                cloud,
                Err(GeometryError3::Unrepresentable("periodic cloud recenter"))
            ));
        }
    }

    #[test]
    fn rounded_chart_canonicalizes_a_primary_that_rounds_to_the_upper_seam() {
        let lift = -2_f64.powi(-55);
        assert!(matches!(
            recenter(lift, 0., 1., false),
            Err(GeometryError3::Unrepresentable("periodic cloud recenter"))
        ));
        assert_eq!(recenter(lift, 0., 1., true).unwrap(), (0., 0));
        assert!(matches!(
            recenter(lift, 0., 2., true),
            Err(GeometryError3::Unrepresentable("periodic cloud recenter"))
        ));
    }
}
