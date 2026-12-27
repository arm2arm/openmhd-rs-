use super::super::D;
use super::number::{ONE, Value, ZERO, dot, norm};
use super::{Error::BoundaryQRDecisionUnresolved as Unknown, Matrix, Result};
use std::cmp::Ordering;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Verdict {
    Admissible,
    Condition,
    RankRatio,
    BoundaryQRDecisionUnresolved,
}

#[derive(Clone, Debug)]
pub struct Metrics {
    pub inverse: Matrix,
    pub norm_r: Value,
    pub norm_inverse: Value,
    pub rho: Vec<Value>,
    pub kappa_f: Value,
    pub verdict: Verdict,
}

// Compare each numerator / denominator to 1 / 10^10 without rounding
// the decimal threshold to its nearest binary64 neighbour.
fn below(numerator: f64, denominator: u64) -> Result<bool> {
    let order = D::from_f64(numerator)
        .mul(&D::dyadic(10_000_000_000, 0))
        .and_then(|lhs| lhs.cmp(&D::dyadic(denominator, 0)))
        .map_err(|_| Unknown)?;
    Ok(order == Ordering::Less)
}

pub(super) fn classify(
    ratios: &[[f64; 2]],
    denominator: u64,
    kappa: [f64; 2],
    divisor: [f64; 2],
) -> Verdict {
    use Verdict::*;
    let valid = |[a, b]: [f64; 2]| a.is_finite() && b.is_finite() && a <= b;
    if ratios.is_empty()
        || denominator == 0
        || !valid(divisor)
        || (divisor[0] <= 0. && divisor[1] >= 0.)
        || !valid(kappa)
        || kappa[0] < 0.
        || (kappa[0] <= 1e8 && kappa[1] > 1e8)
    {
        return BoundaryQRDecisionUnresolved;
    }
    let mut decision = if kappa[0] > 1e8 {
        Condition
    } else {
        Admissible
    };
    for &pair in ratios {
        if !valid(pair) || pair[0] < 0. {
            return BoundaryQRDecisionUnresolved;
        }
        match (below(pair[0], denominator), below(pair[1], denominator)) {
            (Ok(true), Ok(true)) => decision = RankRatio,
            (Ok(false), Ok(false)) => (),
            _ => return BoundaryQRDecisionUnresolved,
        }
    }
    decision
}

pub(super) fn measure(r: &Matrix) -> Result<Metrics> {
    let n = r.len();
    let mut inverse: Matrix = (0..n).map(|_| Vec::with_capacity(n)).collect();
    // One unit right-hand side at a time. Never use a norm estimator.
    for j in 0..n {
        let mut column = vec![ZERO; n];
        for i in (0..n).rev() {
            let rhs = if i == j { ONE } else { ZERO };
            let sum = dot(&r[i][i + 1..], &column[i + 1..])?;
            column[i] = rhs.sub(sum)?.div(r[i][i])?;
            inverse[i].push(column[i]);
        }
    }
    let frobenius = |a: &Matrix| norm((0..n).flat_map(|j| a.iter().map(move |row| row[j])));
    let norm_r = frobenius(r)?;
    let norm_inverse = frobenius(&inverse)?;
    let kappa_f = norm_r.mul(norm_inverse)?;
    let rho = (0..n)
        .map(|i| r[i][i].div(r[0][0]))
        .collect::<Result<Vec<_>>>()?;
    let ratios = rho.iter().map(|x| x.bounds).collect::<Vec<_>>();
    let verdict = classify(&ratios, 1, kappa_f.bounds, r[0][0].bounds);
    Ok(Metrics {
        inverse,
        norm_r,
        norm_inverse,
        rho,
        kappa_f,
        verdict,
    })
}
