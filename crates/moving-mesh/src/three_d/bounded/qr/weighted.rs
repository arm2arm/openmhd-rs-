//! One homogeneous, non-evolving O2a coefficient map. A real-owner
//! observation belongs to exactly one column. No ghost, lift or motion.

use super::super::design::{Design, Rank};
use super::number::{ONE, ZERO, dot};
use super::{Audit, Error, Factor, Kind, Matrix, Value, Verdict, factor_columns};

#[derive(Debug)]
pub enum Refusal {
    Observations(Rank),
    ConstraintArithmetic(Error),
    Constraint(Box<Audit>),
    ReducedArithmetic(Error),
    Reduced(Box<Audit>),
    MapArithmetic(Error),
}

/// A successful fixed-support map. Keep both audits and the real owner
/// order together. Only the exact chart on the borrowed design is valid.
#[derive(Debug)]
pub struct Map<'a> {
    pub design: &'a Design,
    pub constraint: Option<Factor>,
    pub reduced: Factor,
    pub root_weights: Vec<Value>,
    /// Coefficient rows, observations in component-major support order.
    pub k: Matrix,
}

fn constraint(design: &Design) -> Result<Option<Factor>, Error> {
    let c = design.constraints();
    if c.retained.is_empty() {
        return Ok(None);
    }
    let mut cols = Vec::with_capacity(c.retained.len());
    for &i in &c.retained {
        cols.push(
            c.raw[i]
                .iter()
                .map(|x| Value::rational(x, c.divisor))
                .collect::<Result<Vec<_>, _>>()?,
        );
    }
    factor_columns(Kind::Constraints, &c.retained, &cols, Ok).map(Some)
}

fn reduced(design: &Design, z: &Matrix) -> Result<(Factor, Vec<Value>), Error> {
    let d = design.dimension();
    let mut columns: Matrix = (0..d).map(|_| Vec::with_capacity(design.rows())).collect();
    let mut weights = Vec::with_capacity(design.rows());
    let divisor = design.constraints().divisor;
    for (row, t) in design.matrix.iter().zip(&design.denominators) {
        // t = 1/W². Computing sqrt(W²) first changes binary64 tie scores.
        let w = ONE.div(Value::rational(t, 1)?.root()?)?.root()?;
        weights.push(w);
        let m = row
            .iter()
            .map(|x| Value::rational(x, divisor))
            .collect::<Result<Vec<_>, _>>()?;
        for (j, col) in columns.iter_mut().enumerate() {
            let mz = m
                .iter()
                .zip(z)
                .try_fold(ZERO, |sum, (&x, y)| sum.add(x.mul(y[j])?))?;
            col.push(w.mul(mz)?);
        }
    }
    let ids = (0..d).collect::<Vec<_>>();
    Ok((factor_columns(Kind::Reduced, &ids, &columns, Ok)?, weights))
}

fn assemble(z: &Matrix, fit: &Factor, root_weights: &[Value]) -> Result<Matrix, Error> {
    let left = fit.left_inverse()?;
    let mut k = vec![vec![ZERO; root_weights.len()]; z.len()];
    for (j, &w) in root_weights.iter().enumerate() {
        let column = left.iter().map(|row| row[j]).collect::<Vec<_>>();
        for (i, row) in z.iter().enumerate() {
            k[i][j] = dot(row, &column)?.mul(w)?;
        }
    }
    Ok(k)
}

/// Factor a single dyadic design. The caller must handle attempts in O1
/// order, including all earlier rejections, before using a larger support.
pub fn fit(design: &Design) -> Result<Map<'_>, Refusal> {
    if !matches!(design.rank(), Rank::Full(_)) {
        return Err(Refusal::Observations(design.rank()));
    }
    let constraint = constraint(design).map_err(Refusal::ConstraintArithmetic)?;
    let identity;
    let z = if let Some(f) = &constraint {
        if f.audit().metrics.verdict != Verdict::Admissible {
            return Err(Refusal::Constraint(Box::new(f.audit().clone())));
        }
        &f.audit().z
    } else {
        let d = design.dimension();
        identity = (0..d)
            .map(|i| {
                let mut row = vec![ZERO; d];
                row[i] = ONE;
                row
            })
            .collect::<Matrix>();
        &identity
    };
    let (reduced, root_weights) = reduced(design, z).map_err(Refusal::ReducedArithmetic)?;
    if reduced.audit().metrics.verdict != Verdict::Admissible {
        return Err(Refusal::Reduced(Box::new(reduced.audit)));
    }
    let k = assemble(z, &reduced, &root_weights).map_err(Refusal::MapArithmetic)?;
    Ok(Map {
        design,
        constraint,
        reduced,
        root_weights,
        k,
    })
}
