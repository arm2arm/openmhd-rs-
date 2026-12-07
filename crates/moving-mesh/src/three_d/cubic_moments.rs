//! Central cubic surface integrals on the verified face fan.
use super::fit::CUBIC_TERMS3;
use super::moments::{Sum, add, cross, dot, scale, sub};
use super::{GeometryError3, SharedFace3, Vec3};

pub(super) struct FanMotion<'a> {
    pub velocities: &'a [Vec3],
    pub centroid_velocity: Vec3,
    pub area_rate: f64,
}

pub(super) fn triangle_edges_and_area(
    face: &SharedFace3,
    k: usize,
    p: [Vec3; 3],
) -> (Vec3, Vec3, f64) {
    match &face.local_fan {
        Some(fan) => (
            fan.offsets[k],
            fan.offsets[k + 1],
            fan.triangle_areas[k - 1],
        ),
        None => {
            let u = sub(p[1], p[0]);
            let v = sub(p[2], p[0]);
            (u, v, 0.5 * dot(cross(u, v), face.normal))
        }
    }
}

impl SharedFace3 {
    /// Surface-average third central moments in the order of the cubic fit.
    /// Use the same positive fan weights as the geometry, including the
    /// exact-displacement offsets used for thin faces.
    pub fn central_third_moments(&self) -> Result<[f64; 10], GeometryError3> {
        Ok(third_moments(self, None)?.0)
    }
}

pub(super) fn third_moments(
    face: &SharedFace3,
    motion: Option<FanMotion<'_>>,
) -> Result<([f64; 10], [f64; 10]), GeometryError3> {
    let size = face.polygon.len();
    if size < 3
        || !(face.area.is_finite() && face.area > 0.)
        || face
            .local_fan
            .as_ref()
            .is_some_and(|fan| fan.offsets.len() != size || fan.triangle_areas.len() != size - 2)
        || motion.as_ref().is_some_and(|m| m.velocities.len() != size)
    {
        return Err(GeometryError3::Unrepresentable("cubic face fan"));
    }
    let dilation = motion.as_ref().map_or(0., |m| m.area_rate / face.area);
    let point = |k| match &face.local_fan {
        Some(fan) => sub(fan.offsets[k], fan.centroid),
        None => sub(face.polygon[k], face.centroid_offset),
    };
    let v_at = |k| {
        motion
            .as_ref()
            .map_or([0.; 3], |m| sub(m.velocities[k], m.centroid_velocity))
    };
    let mut value = [Sum::default(); 10];
    let mut rate = [Sum::default(); 10];
    for k in 1..face.polygon.len() - 1 {
        let p = [point(0), point(k), point(k + 1)];
        let v = [v_at(0), v_at(k), v_at(k + 1)];
        let (u, w, area) = triangle_edges_and_area(face, k, p);
        if !(area.is_finite() && area > 0.) {
            return Err(GeometryError3::Unrepresentable("cubic face triangle area"));
        }
        let area_rate = 0.5
            * dot(
                add(cross(sub(v[1], v[0]), w), cross(u, sub(v[2], v[0]))),
                face.normal,
            );
        let fraction = area / face.area;
        let fraction_rate = area_rate / face.area - fraction * dilation;
        let p_sum = add(add(p[0], p[1]), p[2]);
        let v_sum = add(add(v[0], v[1]), v[2]);
        // The degree-three triangle rule has a centroid node and three
        // permutations of the barycentric coordinates (3/5, 1/5, 1/5).
        let mut accumulate = |a: Vec3, da: Vec3, weight: f64| {
            for ((m, dm), [i, j, k]) in value.iter_mut().zip(&mut rate).zip(CUBIC_TERMS3) {
                let monomial = a[i] * a[j] * a[k];
                let derivative = da[i] * a[j] * a[k] + a[i] * da[j] * a[k] + a[i] * a[j] * da[k];
                m.add(weight * fraction * monomial);
                dm.add(weight * (fraction_rate * monomial + fraction * derivative));
            }
        };
        accumulate(scale(p_sum, 1. / 3.), scale(v_sum, 1. / 3.), -9. / 16.);
        for (x, dx) in p.into_iter().zip(v) {
            accumulate(
                scale(add(p_sum, scale(x, 2.)), 0.2),
                scale(add(v_sum, scale(dx, 2.)), 0.2),
                25. / 48.,
            );
        }
    }
    let value = value.map(Sum::get);
    let rate = rate.map(Sum::get);
    if value.iter().chain(&rate).all(|x| x.is_finite()) {
        Ok((value, rate))
    } else {
        Err(GeometryError3::Unrepresentable("cubic face moments"))
    }
}
