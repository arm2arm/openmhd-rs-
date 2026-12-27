//! Exact rank and observation inputs for the bounded dyadic fixtures.
//! The returned design is for one support attempt and supplies no fit.

use super::trace::{Constraints, P2, P3, Parts};
use super::{Attempt, CellId, D, Error, Field, Graph, Support};

#[cfg(test)]
mod tests;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Rank {
    ZeroSpace,
    InsufficientSurplus,
    Deficient(usize),
    Full(usize),
}

#[derive(Clone, Debug)]
pub struct Design {
    support: Support,
    constraints: Constraints,
    pub(super) matrix: Vec<Vec<D>>,
    pub(super) denominators: Vec<D>,
    rank: Rank,
}

impl Design {
    pub fn support(&self) -> &Support {
        &self.support
    }
    pub fn constraints(&self) -> &Constraints {
        &self.constraints
    }
    pub fn rank(&self) -> Rank {
        self.rank
    }
    pub fn rows(&self) -> usize {
        self.matrix.len()
    }
    pub fn dimension(&self) -> usize {
        self.constraints.columns - self.constraints.retained.len()
    }
    /// Exact numerator of M in the same units as L. Divide by constraints.divisor.
    pub fn entry(&self, row: usize, col: usize) -> Option<Parts<'_>> {
        Some(self.matrix.get(row)?.get(col)?.components())
    }
    /// Exact denominator of W². All numerators are one.
    pub fn denominator(&self, row: usize) -> Option<Parts<'_>> {
        Some(self.denominators.get(row)?.components())
    }
}

impl Graph<'_> {
    /// Check that the O1 chart really is dyadic at binary64 precision.
    /// The physical plane is defined by the exact stored anchor and extent.
    fn verify_chart(&self, s: &Support) -> Result<(), Error> {
        let target = self.cells[&s.target];
        let h = D::from_f64(s.h);
        let same = |a: D, b: D| -> Result<(), Error> {
            if a.cmp(&b)?.is_eq() {
                Ok(())
            } else {
                Err(Error::InexactChart)
            }
        };
        same(h.mul(&h)?.mul(&h)?, D::from_f64(target.volume))?;
        for r in &s.rows {
            let other = self.cells[&r.owner];
            for (k, dx) in r.displacement.iter().enumerate() {
                let delta = D::from_f64(other.centre[k]).sub(&D::from_f64(target.centre[k]))?;
                same(h.mul(&D::from_f64(*dx))?, delta)?;
            }
        }
        for &(plane, offset) in &s.walls {
            let k = usize::from(plane.0 / 2);
            let mut x = D::from_f64(self.domain.anchor[k]);
            if plane.0 % 2 == 1 {
                x = x.add(&D::from_f64(self.domain.width[k]))?;
            }
            same(
                h.mul(&D::from_f64(offset))?,
                x.sub(&D::from_f64(target.centre[k]))?,
            )?;
        }
        Ok(())
    }

    /// Build one registered dyadic design, in component-major real-owner order.
    /// A rank pass still requires the separate conditioning and physical gates.
    pub fn dyadic_design(
        &self,
        target: CellId,
        field: Field,
        attempt: Attempt,
    ) -> Result<Design, Error> {
        let support = self.support(target, field, attempt)?;
        self.verify_chart(&support)?;
        let constraints = support.constraints()?;
        let components = if field == Field::VectorPotential {
            3
        } else {
            1
        };
        let cubic = constraints.divisor == 3;
        let powers: &[[u8; 3]] = if cubic { &P3 } else { &P2 };
        let n = support.rows.len();
        let mut matrix = vec![vec![D::zero(); constraints.columns]; n * components];
        let mut denominators = vec![D::one(); n * components];
        for (i, row) in support.rows.iter().enumerate() {
            let d = row.displacement.map(D::from_f64);
            let mut denominator = D::one();
            for x in &d {
                denominator = denominator.add(&x.mul(x)?)?;
            }
            for channel in 0..components {
                denominators[channel * n + i] = denominator.clone();
            }
            for (j, power) in powers.iter().enumerate() {
                // In a cubic pure power, the common 3 cancels the 3 in
                // 3! exactly. No other degree-three term has that divisor.
                let mut value = if cubic && !power.contains(&3) {
                    D::dyadic(3, 0)
                } else {
                    D::one()
                };
                for (x, &k) in d.iter().zip(power) {
                    for _ in 0..k {
                        value = value.mul(x)?;
                    }
                    if k >= 2 {
                        value = value.half();
                    }
                }
                for channel in 0..components {
                    matrix[channel * n + i][channel * powers.len() + j] = value.clone();
                }
            }
        }
        let rank = check_rank(&constraints, &matrix, components)?;
        Ok(Design {
            support,
            constraints,
            matrix,
            denominators,
            rank,
        })
    }
}

/// Restricting M to ker L gives rank([L;M]) minus rank(L). Only
/// independent rows need storage. Never infer rank from a tolerance.
fn check_rank(c: &Constraints, matrix: &[Vec<D>], components: usize) -> Result<Rank, Error> {
    let dimension = c.columns - c.retained.len();
    if dimension == 0 {
        return Ok(Rank::ZeroSpace);
    }
    if matrix.len() < dimension + 2 * components {
        return Ok(Rank::InsufficientSurplus);
    }
    let mut pivots: Vec<(usize, Vec<D>)> = Vec::new();
    for input in c.retained.iter().map(|&i| &c.raw[i]).chain(matrix) {
        let mut row = input.clone();
        for (k, pivot) in &pivots {
            if row[*k].sign() == 0 {
                continue;
            }
            let scale = row[*k].clone();
            for (a, b) in row.iter_mut().zip(pivot) {
                *a = a.mul(&pivot[*k])?.sub(&b.mul(&scale)?)?;
            }
            D::remove_common_content(&mut row)?;
        }
        if let Some(k) = row.iter().position(|x| x.sign() != 0) {
            pivots.push((k, row));
            if pivots.len() == c.columns {
                return Ok(Rank::Full(dimension));
            }
        }
    }
    let rank = pivots
        .len()
        .checked_sub(c.retained.len())
        .ok_or(Error::Arithmetic)?;
    Ok(Rank::Deficient(rank))
}
