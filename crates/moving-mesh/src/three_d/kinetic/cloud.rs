//! E0 stage coordinates from the immutable macro lift, including exact periodic recentering.
use super::{D, GeometryError3, Result, exact_image};
use crate::three_d::{Boundary3, Generator3, ValidatedGeometry3, Vec3, operator_mesh::CellId};
use std::{cmp::Ordering, collections::BTreeMap};

fn representable(value: &D) -> Result<f64> {
    let x = value.ratio(&D::one())?;
    if D::from_f64(x).cmp(value)? != Ordering::Equal {
        return Err(GeometryError3::Unrepresentable("periodic cloud recenter"));
    }
    Ok(x)
}

fn recenter(lift: f64, anchor: f64, width: f64) -> Result<(f64, i64)> {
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
    let primary = representable(&x.sub(&period.mul(&exact_image(winding))?)?)?;
    if !(anchor..hi).contains(&primary) {
        return Err(GeometryError3::Unrepresentable("periodic cloud recenter"));
    }
    Ok((primary, winding))
}

/// Evaluate RN(r0 + RN(w * elapsed)) from the original geometry for each owner.
/// Require exact dyadic equality of each backend position plus its winding times
/// the period with that evaluated lift. The elapsed argument belongs to the macro clock.
pub fn frozen_periodic_cloud3(
    original: &ValidatedGeometry3,
    velocity: &BTreeMap<CellId, Vec3>,
    elapsed: f64,
) -> Result<Vec<Generator3>> {
    let domain = original.domain();
    if domain.boundary != Boundary3::Periodic
        || !elapsed.is_finite()
        || elapsed < 0.
        || !original
            .cells()
            .iter()
            .map(|c| &c.generator.id)
            .eq(velocity.keys())
    {
        return Err(GeometryError3::InvalidTopology(
            "frozen periodic trajectory catalog",
        ));
    }
    original
        .cells()
        .iter()
        .map(|cell| {
            let mut site = cell.generator;
            for (k, w) in velocity[&site.id].into_iter().enumerate() {
                let width = domain.width[k];
                let old = site.winding.0[k];
                let start = if old == 0 {
                    site.position[k]
                } else {
                    representable(
                        &D::from_f64(site.position[k])
                            .add(&D::from_f64(width).mul(&exact_image(old))?)?,
                    )?
                };
                let displacement = w * elapsed;
                let lift = start + displacement;
                if !lift.is_finite() {
                    return Err(GeometryError3::Unrepresentable("frozen periodic drift"));
                }
                (site.position[k], site.winding.0[k]) = recenter(lift, domain.anchor[k], width)?;
            }
            Ok(site)
        })
        .collect()
}
