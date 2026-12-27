//! Fixed-geometry O2a/b for literal matrices and the bounded dyadic design.
//! A returned audit may contain a failed condition or rank decision.

mod decision;
mod directed;
mod number;
#[cfg(test)]
mod tests;
pub mod weighted;
mod witness;

pub use decision::{Metrics, Verdict};
pub use directed::{Endpoint, Interval};
pub use number::Value;
use number::{ONE, ZERO, dot, norm};
use std::collections::BTreeSet;

pub type Matrix = Vec<Vec<Value>>;
type Result<T> = std::result::Result<T, Error>;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error {
    InvalidInput,
    ZeroScale,
    Rank,
    BoundaryQRDecisionUnresolved,
    NoInverseAction,
}

/// In the constraint case input columns are the retained L rows, transposed.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Kind {
    Constraints,
    Reduced,
}

#[derive(Clone, Debug)]
pub struct Step {
    /// Original identities, in the order of the surviving columns.
    pub scores: Vec<(usize, f64)>,
    pub tail: Value,
    pub beta_sign: i8,
    pub v: Vec<Value>,
    pub vv: Value,
    pub tau: Value,
}

impl Step {
    fn reflect(&self, xs: &mut [Value]) -> Result<()> {
        let factor = self.tau.mul(dot(&self.v, xs)?)?;
        for (x, &v) in xs.iter_mut().zip(&self.v) {
            *x = x.sub(factor.mul(v)?)?;
        }
        Ok(())
    }
}

#[derive(Clone, Debug)]
pub struct Audit {
    /// Before pivoting, column-major, in the same order as the input IDs.
    pub sizes: Vec<Value>,
    pub unit: Matrix,
    pub steps: Vec<Step>,
    pub pivots: Vec<usize>,
    /// Triangular factor, inverse and null completion are row-major.
    pub r: Matrix,
    pub metrics: Metrics,
    pub null_signs: Vec<i8>,
    pub z: Matrix,
}

#[derive(Clone, Debug)]
pub struct Factor {
    audit: Audit,
    kind: Kind,
    /// Original zero-based storage slot for each pivoted column.
    slots: Vec<usize>,
}

fn canonical(x: Value, sign: i8) -> Value {
    if sign < 0 { x.neg() } else { x }
}

fn choose(cols: &Matrix, ids: &[usize], i: usize) -> Result<(usize, Step)> {
    let mut scores = Vec::with_capacity(cols.len() - i);
    let mut best = i;
    let mut tail = ZERO;
    for j in i..cols.len() {
        let size = norm(cols[j][i..].iter().copied())?;
        scores.push((ids[j], size.score));
        if size.score > tail.score || (size.score == tail.score && ids[j] < ids[best]) {
            best = j;
            tail = size;
        }
    }
    if tail.score == 0. {
        return Err(
            if cols[i..].iter().all(|c| c[i..].iter().all(|&x| x == ZERO)) {
                Error::Rank
            } else {
                Error::BoundaryQRDecisionUnresolved
            },
        );
    }
    tail.positive()?;
    let mut v = cols[best][i..].to_vec();
    let beta_sign = if v[0].score >= 0. { -1 } else { 1 };
    v[0] = v[0].sub(canonical(tail, beta_sign))?;
    let vv = dot(&v, &v)?.positive()?;
    let tau = Value::integer(2).div(vv)?.positive()?;
    Ok((
        best,
        Step {
            scores,
            tail,
            beta_sign,
            v,
            vv,
            tau,
        },
    ))
}

fn completion(mut q: Matrix, n: usize) -> (Vec<i8>, Matrix) {
    if q.is_empty() {
        return (Vec::new(), q);
    }
    let mut signs = Vec::new();
    for j in n..q.len() {
        let mut peak = 0;
        for i in 1..q.len() {
            if q[i][j].score.abs() > q[peak][j].score.abs() {
                peak = i;
            }
        }
        let sign = if q[peak][j].score < 0. { -1 } else { 1 };
        signs.push(sign);
        for row in &mut q {
            row[j] = canonical(row[j], sign);
        }
    }
    for row in &mut q {
        row.drain(..n);
    }
    (signs, q)
}

/// Factor a nonempty, column-major literal matrix. Limits are the 30
/// coefficient columns of O2a and three observations per O1 owner.
/// Empty constraints use the identity separately. This routine makes
/// no decision about the physical admissibility of a zero nullspace.
pub fn factor(kind: Kind, ids: &[usize], columns: &[Vec<f64>]) -> Result<Factor> {
    factor_columns(kind, ids, columns, Value::input)
}

fn factor_columns<T: Copy>(
    kind: Kind,
    ids: &[usize],
    columns: &[Vec<T>],
    input: impl Fn(T) -> Result<Value>,
) -> Result<Factor> {
    let n = ids.len();
    let m = columns.first().map_or(0, Vec::len);
    let max_rows = if kind == Kind::Constraints {
        30
    } else {
        3 * 256
    };
    if n == 0
        || n > 30
        || n > m
        || m > max_rows
        || columns.len() != n
        || columns.iter().any(|c| c.len() != m)
        || ids.iter().collect::<BTreeSet<_>>().len() != n
    {
        return Err(Error::InvalidInput);
    }
    let mut unit = Vec::with_capacity(n);
    let mut sizes = Vec::with_capacity(n);
    for col in columns {
        let raw = col
            .iter()
            .copied()
            .map(&input)
            .collect::<Result<Vec<_>>>()?;
        let size = norm(raw.iter().copied())?;
        if size == ZERO {
            return Err(Error::ZeroScale);
        }
        size.positive()?;
        sizes.push(size);
        unit.push(
            raw.into_iter()
                .map(|x| x.div(size))
                .collect::<Result<Vec<_>>>()?,
        );
    }
    let mut cols = unit.clone();
    let mut pivots = ids.to_vec();
    let mut slots: Vec<_> = (0..n).collect();
    let mut steps = Vec::with_capacity(n);
    let mut q = Vec::new();
    if kind == Kind::Constraints {
        q = vec![vec![ZERO; m]; m];
        for (i, row) in q.iter_mut().enumerate() {
            row[i] = ONE;
        }
    }
    let mut r = vec![vec![ZERO; n]; n];
    for i in 0..n {
        let (winner, step) = choose(&cols, &pivots, i)?;
        pivots.swap(i, winner);
        slots.swap(i, winner);
        cols.swap(i, winner);
        // Keep previous rows in the same permutation as the working columns.
        for row in &mut r[..i] {
            row.swap(i, winner);
        }
        r[i][i] = step.tail;
        for (j, col) in cols.iter_mut().enumerate().skip(i + 1) {
            step.reflect(&mut col[i..])?;
            r[i][j] = canonical(col[i], step.beta_sign);
        }
        for row in &mut q {
            step.reflect(&mut row[i..])?;
        }
        steps.push(step);
    }
    let metrics = decision::measure(&r)?;
    let (null_signs, z) = completion(q, n);
    Ok(Factor {
        kind,
        slots,
        audit: Audit {
            sizes,
            unit,
            steps,
            pivots,
            r,
            metrics,
            null_signs,
            z,
        },
    })
}

impl Factor {
    pub fn audit(&self) -> &Audit {
        &self.audit
    }

    /// S^-1 P R^-1 Q_1^T. Rows revert to original input column order.
    /// No observation weight or physical lifting is applied here.
    pub fn left_inverse(&self) -> Result<Matrix> {
        let a = &self.audit;
        if self.kind != Kind::Reduced || a.metrics.verdict != Verdict::Admissible {
            return Err(Error::NoInverseAction);
        }
        let n = a.steps.len();
        let m = a.unit[0].len();
        let mut out = vec![vec![ZERO; m]; n];
        // Apply the reflectors in order to each coordinate RHS. Reflectors
        // act on a suffix, so no dense m by m Q is needed.
        for j in 0..m {
            let mut rhs = vec![ZERO; m];
            rhs[j] = ONE;
            for (i, step) in a.steps.iter().enumerate() {
                step.reflect(&mut rhs[i..])?;
                rhs[i] = canonical(rhs[i], step.beta_sign);
            }
            for (i, &slot) in self.slots.iter().enumerate() {
                let x = dot(&a.metrics.inverse[i], &rhs[..n])?;
                out[slot][j] = x.div(a.sizes[slot])?;
            }
        }
        Ok(out)
    }
}
