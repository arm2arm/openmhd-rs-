//! Weighted free-intercept cubic fits in a scaled owner chart.
use super::{FitError3, Vec3, bounds::Bound, qr::Qr};

const POWERS: [[usize; 3]; 20] = [
    [0, 0, 0],
    [0, 0, 1],
    [0, 1, 0],
    [1, 0, 0],
    [0, 0, 2],
    [0, 1, 1],
    [0, 2, 0],
    [1, 0, 1],
    [1, 1, 0],
    [2, 0, 0],
    [0, 0, 3],
    [0, 1, 2],
    [0, 2, 1],
    [0, 3, 0],
    [1, 0, 2],
    [1, 1, 1],
    [1, 2, 0],
    [2, 0, 1],
    [2, 1, 0],
    [3, 0, 0],
];

pub const CUBIC_TERMS: usize = POWERS.len();

/// Total degree order, with increasing x and then y exponents within a degree.
pub fn cubic_basis([x, y, z]: Vec3) -> [f64; CUBIC_TERMS] {
    let powers = [x, y, z].map(|v| [1., v, v * v, v * v * v]);
    POWERS.map(|[i, j, k]| powers[0][i] * powers[1][j] * powers[2][k])
}

fn basis_bounds(x: [Bound; 3]) -> [Bound; CUBIC_TERMS] {
    let powers = x.map(|v| [Bound::point(1.), v, v.mul(v), v.mul(v).mul(v)]);
    POWERS.map(|[i, j, k]| powers[0][i].mul(powers[1][j]).mul(powers[2][k]))
}

/// Return the coefficient map from the supplied observations to cubic_basis.
/// The residual weights are 1/(1+|d|²) for dimensionless displacements d.
pub fn cubic_weights(displacements: &[Vec3]) -> Result<Vec<Vec<f64>>, FitError3> {
    if displacements.len() < CUBIC_TERMS {
        return Err(FitError3::InsufficientSamples);
    }
    if displacements.iter().flatten().any(|d| !d.is_finite()) {
        return Err(FitError3::NonFinite);
    }
    let mut columns: Vec<_> = (0..CUBIC_TERMS)
        .map(|_| Vec::with_capacity(displacements.len()))
        .collect();
    let mut bounds: Vec<_> = (0..CUBIC_TERMS)
        .map(|_| Vec::with_capacity(displacements.len()))
        .collect();
    let mut weights = Vec::with_capacity(displacements.len());
    for &d in displacements {
        let w = 1. / (1. + d.into_iter().map(|x| x * x).sum::<f64>());
        let chart = d.map(Bound::point);
        let squared = chart
            .into_iter()
            .fold(Bound::point(1.), |s, x| s.add(x.mul(x)));
        let weight_bound = Bound::point(1.).div(squared);
        weights.push(w);
        for (c, a) in columns.iter_mut().zip(cubic_basis(d)) {
            c.push(w * a);
        }
        for (c, a) in bounds.iter_mut().zip(basis_bounds(chart)) {
            c.push(weight_bound.mul(a));
        }
    }
    Ok(Qr::build(columns, bounds, &weights)?.map)
}
