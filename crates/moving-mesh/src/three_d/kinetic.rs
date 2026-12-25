//! Exact times at which one specified five-site lifted in-sphere determinant vanishes.
//! A circuit is one predicate. Determining which circuits support actual Voronoi faces
//! requires the remaining halfspace inequalities and a complete image inventory.
use super::{Generator3, GeometryError3, Vec3, exact::D};
pub use contact::predicates::clock;
mod cloud;
pub use cloud::{
    TrajectoryStart3, frozen_periodic_cloud3, frozen_translated_periodic_cloud3,
    rounded_endpoint_velocities3, sampled_periodic_cloud3,
};
pub mod contact;
pub mod inventory;
mod polynomial;
use polynomial::Polynomial;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct DyadicRoot3 {
    /// Equal numerators denote an exact dyadic root. Otherwise the root is
    /// strictly inside (lower,upper), in units of 2^-fraction_bits.
    pub lower: u64,
    pub upper: u64,
    pub multiplicity: u8,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub enum CircuitRoots3 {
    /// The determinant is identically zero on the entire interval.
    Persistent,
    Isolated {
        degree: u8,
        fraction_bits: u8,
        start_sign: i8,
        end_sign: i8,
        first_open_sign: i8,
        /// Increasing normalized time along the supplied interval.
        roots: Vec<DyadicRoot3>,
    },
}

type Result<T> = std::result::Result<T, GeometryError3>;

fn exact_image(n: i64) -> D {
    let magnitude = D::dyadic(n.unsigned_abs(), 0);
    if n < 0 { magnitude.neg() } else { magnitude }
}

fn determinant(rows: &[Vec<Polynomial>], cols: &[usize]) -> Result<Polynomial> {
    let Some((first, others)) = rows.split_first() else {
        return Ok(Polynomial::one());
    };
    let mut sum = Polynomial::zero();
    for (j, &col) in cols.iter().enumerate() {
        let remaining: Vec<_> = cols.iter().copied().filter(|&k| k != col).collect();
        let term = first[col].mul(&determinant(others, &remaining)?)?;
        sum = sum.add(&if j % 2 == 0 { term } else { term.neg() })?;
    }
    Ok(sum)
}

/// For s in [0,1] a site is at position + winding * box_width + s * dt * velocity.
/// All binary64 inputs denote exact dyadics and each integer image is lifted
/// before multiplication. The result counts endpoint, tangent and interior
/// roots. The sign uses the four input rows 1..4 relative to the first site,
/// with columns dx, dy, dz, |d|² in that order.
pub fn circumsphere_events3(
    sites: &[Generator3; 5],
    velocities: &[Vec3; 5],
    box_width: Vec3,
    dt: f64,
    fraction_bits: u8,
) -> Result<CircuitRoots3> {
    if !dt.is_finite() || dt <= 0. || box_width.iter().any(|&x| !x.is_finite() || x <= 0.) {
        return Err(GeometryError3::InvalidDomain);
    }
    for (i, s) in sites.iter().enumerate() {
        if !s
            .position
            .iter()
            .chain(&velocities[i])
            .all(|v| v.is_finite())
        {
            return Err(GeometryError3::NonFiniteGenerator { id: s.id });
        }
        for (j, prior) in sites[..i].iter().enumerate().filter(|(_, p)| p.id == s.id) {
            if prior.winding == s.winding {
                return Err(GeometryError3::DuplicateId { id: s.id });
            }
            if prior.position != s.position || velocities[j] != velocities[i] {
                return Err(GeometryError3::InvalidTopology(
                    "inconsistent copies of a moving site",
                ));
            }
        }
    }
    let step = D::from_f64(dt);
    let base = &sites[0];
    let mut rows = Vec::with_capacity(4);
    for (site, velocity) in sites[1..].iter().zip(&velocities[1..]) {
        let mut row = Vec::with_capacity(4);
        let mut square = Polynomial::zero();
        for (k, &width) in box_width.iter().enumerate() {
            let shift = exact_image(site.winding.0[k]).sub(&exact_image(base.winding.0[k]))?;
            let start = D::from_f64(site.position[k])
                .sub(&D::from_f64(base.position[k]))?
                .add(&shift.mul(&D::from_f64(width))?)?;
            let drift = D::from_f64(velocity[k])
                .sub(&D::from_f64(velocities[0][k]))?
                .mul(&step)?;
            let delta = Polynomial::new(vec![start, drift]);
            square = square.add(&delta.mul(&delta)?)?;
            row.push(delta);
        }
        row.push(square);
        rows.push(row);
    }
    polynomial::isolate(determinant(&rows, &[0, 1, 2, 3])?, fraction_bits)
}
