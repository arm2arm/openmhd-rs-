//! Exact incidence along the linear generator path at a multiple periodic vertex.
use super::exact::{self, D};
use super::moments::{cross, dot, norm, scale};
use super::oracle::separation;
use super::{GeometryError3, ValidatedGeometry3, Vec3, VertexPlane3};

type Result<T> = std::result::Result<T, GeometryError3>;
type ExactRow = [D; 3];

fn exact_plane(
    geometry: &ValidatedGeometry3,
    velocities: &[Vec3],
    left: usize,
    plane: VertexPlane3,
    width: &ExactRow,
) -> Result<(ExactRow, ExactRow)> {
    let j = plane.neighbour as usize;
    let d = separation(
        geometry.cells()[left].generator,
        geometry.cells()[j].generator,
        plane.image,
        width,
    )?;
    let slope = |k: usize| D::from_f64(velocities[j][k]).sub(&D::from_f64(velocities[left][k]));
    Ok((d, [slope(0)?, slope(1)?, slope(2)?]))
}

fn exact_basis(rows: &[ExactRow]) -> Result<[usize; 3]> {
    for i in 0..rows.len() {
        for j in i + 1..rows.len() {
            for k in j + 1..rows.len() {
                let indices = [i, j, k];
                if exact::det(&indices.map(|r| rows[r].clone()))?.sign() != 0 {
                    return Ok(indices);
                }
            }
        }
    }
    Err(GeometryError3::SingularIntersection)
}

fn cramer(rows: &[ExactRow; 3], rhs: &[D; 3]) -> Result<ExactRow> {
    let numerator = |axis: usize| {
        let mut matrix = (*rows).clone();
        for (row, value) in matrix.iter_mut().zip(rhs) {
            row[axis] = value.clone();
        }
        exact::det(&matrix)
    };
    Ok([numerator(0)?, numerator(1)?, numerator(2)?])
}

/// Differentiate the exact local bisectors for a poorly conditioned basis.
/// If x = X/Δ solves d.x = |d|²/2, then Δ*d.x' = Δ*d'.d - d'.X.
/// Cramer's rule gives x' directly with denominator Δ².
pub(super) fn exact_velocity(
    geometry: &ValidatedGeometry3,
    velocities: &[Vec3],
    left: usize,
    active: &[VertexPlane3],
    basis: [VertexPlane3; 3],
) -> Result<Vec3> {
    let width = geometry.domain().width.map(D::from_f64);
    let p = |i: usize| exact_plane(geometry, velocities, left, basis[i], &width);
    let [(d0, u0), (d1, u1), (d2, u2)] = [p(0)?, p(1)?, p(2)?];
    let rows = [d0, d1, d2];
    let denominator = exact::det(&rows)?;
    if denominator.sign() == 0 {
        return Err(GeometryError3::SingularIntersection);
    }
    let half = D::from_f64(0.5);
    let offset = |d: &ExactRow| exact::dot(d, d)?.mul(&half);
    let rhs = [offset(&rows[0])?, offset(&rows[1])?, offset(&rows[2])?];
    let vertex = cramer(&rows, &rhs)?;
    let rate = |d: &ExactRow, u: &ExactRow| {
        denominator
            .mul(&exact::dot(d, u)?)?
            .sub(&exact::dot(u, &vertex)?)
    };
    let rhs_rate = [
        rate(&rows[0], &u0)?,
        rate(&rows[1], &u1)?,
        rate(&rows[2], &u2)?,
    ];
    let velocity = cramer(&rows, &rhs_rate)?;
    for &plane in active {
        let (d, u) = exact_plane(geometry, velocities, left, plane, &width)?;
        if exact::dot(&d, &vertex)?
            .sub(&denominator.mul(&offset(&d)?)?)?
            .sign()
            != 0
            || exact::dot(&d, &velocity)?
                .sub(&denominator.mul(&rate(&d, &u)?)?)?
                .sign()
                != 0
        {
            return Err(GeometryError3::InvalidTopology(
                "inconsistent exact vertex tangent",
            ));
        }
    }
    let squared = denominator.mul(&denominator)?;
    Ok([
        velocity[0].ratio(&squared)?,
        velocity[1].ratio(&squared)?,
        velocity[2].ratio(&squared)?,
    ])
}

pub(super) fn basis(
    geometry: &ValidatedGeometry3,
    velocities: &[Vec3],
    left: usize,
    active: &[VertexPlane3],
) -> Result<[VertexPlane3; 3]> {
    if let Ok(simple) = active.try_into() {
        return Ok(simple);
    }
    let owner = geometry.cells()[left].generator;
    let width = geometry.domain().width.map(D::from_f64);
    let mut offsets = Vec::new();
    let mut slopes = Vec::new();
    let mut normals = Vec::new();
    for plane in active {
        let j = plane.neighbour as usize;
        let peer = geometry.cells()[j].generator;
        let (offset, slope) = exact_plane(geometry, velocities, left, *plane, &width)?;
        offsets.push(offset);
        slopes.push(slope);
        let d = std::array::from_fn(|k| {
            (peer.position[k] - owner.position[k])
                + plane.image.0[k] as f64 * geometry.domain().width[k]
        });
        normals.push(scale(d, 1.0 / norm(d)));
    }
    let indices = (0..active.len()).find_map(|i| {
        (i + 1..active.len()).find_map(|j| {
            (j + 1..active.len())
                .find(|&k| dot(normals[i], cross(normals[j], normals[k])).abs() > 1e-10)
                .map(|k| [i, j, k])
        })
    });
    let indices = match indices {
        Some(i) if exact::det(&i.map(|r| offsets[r].clone()))?.sign() != 0 => i,
        _ => exact_basis(&offsets)?,
    };
    // d(t) is affine. The augmented 4x4 determinant with rows
    // [d_x, d_y, d_z, |d|^2] has degree at most five. Six exact, distinct
    // substitutions certify the identity even when a basis is singular at a
    // nonzero sample. They do not approximate a time derivative.
    for t in 0..=5 {
        let tau = D::from_f64(f64::from(t));
        let mut rows = Vec::new();
        let mut rhs = Vec::new();
        for (d, v) in offsets.iter().zip(&slopes) {
            let component = |k: usize| d[k].add(&v[k].mul(&tau)?);
            let r: ExactRow = [component(0)?, component(1)?, component(2)?];
            rhs.push(exact::dot(&r, &r)?);
            rows.push(r);
        }
        let basis = indices.map(|i| rows[i].clone());
        let det = exact::det(&basis)?;
        if t == 0 && det.sign() == 0 {
            return Err(GeometryError3::SingularIntersection);
        }
        let doubled_vertex = cramer(&basis, &indices.map(|i| rhs[i].clone()))?;
        for (i, r) in rows.iter().enumerate() {
            if !indices.contains(&i)
                && exact::dot(r, &doubled_vertex)?
                    .sub(&det.mul(&rhs[i])?)?
                    .sign()
                    != 0
            {
                return Err(GeometryError3::InvalidTopology(
                    "non-simple moving periodic vertex",
                ));
            }
        }
    }
    Ok(indices.map(|i| active[i]))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::three_d::{Boundary3, Domain3, Generator3, HalfSpaceOracle3, Image3};
    use galaxy_types::{CellId, EntityId};

    #[test]
    fn exactly_dependent_rounded_basis_still_fails() {
        let rows = [[1., 0., 0.], [0., 1., 0.], [1., 1., 0.]].map(|r| r.map(D::from_f64));
        assert_eq!(
            exact_basis(&rows),
            Err(GeometryError3::SingularIntersection)
        );
    }

    #[test]
    fn matching_first_derivatives_do_not_certify_persistent_incidence() {
        let sites: Vec<_> = (0..8)
            .map(|i| Generator3 {
                id: CellId::new(EntityId::new(9, i)),
                position: std::array::from_fn(|k| if (i >> k) & 1 == 0 { 0.25 } else { 0.75 }),
                winding: Image3::ZERO,
            })
            .collect();
        let s = HalfSpaceOracle3::build_supported_periodic(
            Domain3 {
                anchor: [0.; 3],
                width: [1.; 3],
                boundary: Boundary3::Periodic,
            },
            &sites,
        )
        .unwrap();
        let g = s.geometry();
        let mut w = vec![[0.0; 3]; 8];
        w[7] = [0.125, -0.125, 0.0];
        for (i, f) in g.faces().iter().enumerate().filter(|(_, f)| f.left == 0) {
            let h = g.face_ref(i).unwrap();
            for (p, active) in f.polygon.iter().zip(s.vertex_supports(h).unwrap()) {
                if *p == [0.25; 3] {
                    assert_eq!(active.len(), 7);
                    for a in active {
                        let j = a.neighbour as usize;
                        let d = std::array::from_fn(|k| {
                            sites[j].position[k] - sites[0].position[k] + a.image.0[k] as f64 - p[k]
                        });
                        assert_eq!(dot(w[j], d), 0.0);
                    }
                    assert!(matches!(
                        basis(g, &w, 0, active),
                        Err(GeometryError3::InvalidTopology(
                            "non-simple moving periodic vertex"
                        ))
                    ));
                    return;
                }
            }
        }
        panic!("no positive octant vertex");
    }
}
