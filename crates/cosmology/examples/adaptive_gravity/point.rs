//! Common unit-cube periodic point reference for the frozen and live comparisons.
use cosmology::{ComovingParticle as Particle, Vec3, periodic_point_pair};
use mhd_vector_pot::moving3::Result;

pub(super) const EPS: f64 = 0.0015;

pub(super) fn reference(points: &[Particle]) -> Result<(f64, Vec<Vec3>)> {
    let mut energy = 0.;
    let mut field = vec![[0.; 3]; points.len()];
    for (i, p) in points.iter().enumerate() {
        for (j, q) in points.iter().enumerate().take(i) {
            let d: Vec3 = std::array::from_fn(|k| p.position()[k] - q.position()[k]);
            let nearest = d.map(|x| x - x.round());
            if mhd_core::dot(nearest, nearest) <= (2.8 * EPS).powi(2) {
                return Err("inside the softened support".into());
            }
            let (phi, force) = periodic_point_pair(d, 1.)?;
            energy += p.mass() * q.mass() * phi;
            for (k, g) in force.into_iter().enumerate() {
                field[i][k] += q.mass() * g;
                field[j][k] -= p.mass() * g;
            }
        }
    }
    Ok((energy, field))
}
