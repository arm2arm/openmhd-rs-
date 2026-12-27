//! Symbolic conducting-wall rows and exact first-independent elimination.
//! This is the constraint stage of O2a. No numerical QR decision is made.

use super::{BoundaryPatch3, D, Error, Field, Support};

#[cfg(test)]
mod tests;

type Power = [u8; 3];
pub(super) const P2: [Power; 10] = [
    [0, 0, 0],
    [1, 0, 0],
    [0, 1, 0],
    [0, 0, 1],
    [2, 0, 0],
    [0, 2, 0],
    [0, 0, 2],
    [1, 1, 0],
    [1, 0, 1],
    [0, 1, 1],
];
pub(super) const P3: [Power; 20] = [
    [0, 0, 0],
    [1, 0, 0],
    [0, 1, 0],
    [0, 0, 1],
    [2, 0, 0],
    [1, 1, 0],
    [1, 0, 1],
    [0, 2, 0],
    [0, 1, 1],
    [0, 0, 2],
    [3, 0, 0],
    [2, 1, 0],
    [2, 0, 1],
    [1, 2, 0],
    [1, 1, 1],
    [1, 0, 2],
    [0, 3, 0],
    [0, 2, 1],
    [0, 1, 2],
    [0, 0, 3],
];

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Trace {
    Scalar,
    Tangential(u8),
    NormalDerivative,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Identity {
    pub plane: BoundaryPatch3,
    pub trace: Trace,
    /// Normal exponent zero, factorial basis on the two remaining axes.
    pub tangential: [u8; 3],
}

/// Sign, exponent and little-endian 32-bit limbs of an exact dyadic value.
/// The represented value is sign times the limb integer times 2^exponent.
pub type Parts<'a> = (i8, i32, &'a [u32]);

/// Each rejected raw row is the weighted sum of earlier independent raw
/// rows. All nonzero numerator terms share this positive denominator.
#[derive(Clone, Debug)]
pub struct Dependency {
    pub row: usize,
    denominator: D,
    numerators: Vec<(usize, D)>,
}

impl Dependency {
    pub fn denominator(&self) -> Parts<'_> {
        self.denominator.components()
    }

    pub fn numerators(&self) -> impl Iterator<Item = (usize, Parts<'_>)> {
        self.numerators.iter().map(|(i, v)| (*i, v.components()))
    }

    fn verify(&self, raw: &[Vec<D>], retained: &[usize]) -> Result<(), Error> {
        if self.denominator.sign() != 1
            || self
                .numerators
                .iter()
                .any(|(i, _)| *i >= self.row || retained.binary_search(i).is_err())
        {
            return Err(Error::Arithmetic);
        }
        for (k, x) in raw[self.row].iter().enumerate() {
            let mut residual = self.denominator.mul(x)?;
            for (i, coefficient) in &self.numerators {
                residual = residual.sub(&raw[*i][k].mul(coefficient)?)?;
            }
            if residual.sign() != 0 {
                return Err(Error::Arithmetic);
            }
        }
        Ok(())
    }
}

/// Exact L in declared basis order. Every stored entry is L times
/// `divisor`. There is no scaling difference between rows.
#[derive(Clone, Debug)]
pub struct Constraints {
    pub columns: usize,
    pub divisor: u8,
    pub identities: Vec<Identity>,
    pub retained: Vec<usize>,
    pub dependencies: Vec<Dependency>,
    pub(super) raw: Vec<Vec<D>>,
}

impl Constraints {
    /// Numerator of L[row,column] with the common divisor above.
    pub fn entry(&self, row: usize, column: usize) -> Option<Parts<'_>> {
        Some(self.raw.get(row)?.get(column)?.components())
    }
}

impl Support {
    pub fn constraints(&self) -> Result<Constraints, Error> {
        assemble(self.field, &self.walls)
    }
}

fn assemble(field: Field, walls: &[(BoundaryPatch3, f64)]) -> Result<Constraints, Error> {
    let cubic = field == Field::CleaningScalar && walls.len() == 3;
    let powers: &[Power] = if cubic { &P3 } else { &P2 };
    let divisor = if cubic { 3 } else { 1 };
    let columns = if field == Field::VectorPotential {
        30
    } else {
        powers.len()
    };
    let mut identities = Vec::new();
    let mut raw = Vec::<Vec<D>>::new();
    let mut previous = None;
    for &(plane, offset) in walls {
        let axis = usize::from(plane.0 / 2);
        if axis >= 3
            || previous.is_some_and(|k| k >= axis)
            || !offset.is_finite()
            || offset == 0.
            || (offset < 0.) != (plane.0 % 2 == 0)
        {
            return Err(Error::InvalidWallChart);
        }
        previous = Some(axis);
        let x = D::from_f64(offset);
        let one = D::from_f64(f64::from(divisor));
        let x2 = x.mul(&x)?.half();
        let normal = [
            one.clone(),
            x.mul(&one)?,
            x2.mul(&one)?,
            // Only used for P3, where L is stored multiplied by three.
            if cubic { x2.mul(&x)? } else { D::zero() },
        ];
        let mut append = |trace, channel: usize| {
            let start = identities.len();
            for (j, &power) in powers.iter().enumerate() {
                let derivative = u8::from(trace == Trace::NormalDerivative);
                let Some(exponent) = power[axis].checked_sub(derivative) else {
                    continue;
                };
                let mut tangential = power;
                tangential[axis] = 0;
                let id = Identity {
                    plane,
                    trace,
                    tangential,
                };
                let row = match identities[start..].iter().position(|k| k == &id) {
                    Some(i) => start + i,
                    None => {
                        identities.push(id);
                        raw.push(vec![D::zero(); columns]);
                        raw.len() - 1
                    }
                };
                raw[row][channel * powers.len() + j] = normal[usize::from(exponent)].clone();
            }
        };
        match field {
            Field::CleaningScalar => append(Trace::Scalar, 0),
            Field::VectorPotential => {
                for k in 0..3 {
                    if k != axis {
                        append(Trace::Tangential(k as u8), k);
                    }
                }
                // Differentiating the normal component in the normal
                // direction cancels the plane sign twice.
                append(Trace::NormalDerivative, axis);
            }
        }
    }
    let (retained, dependencies) = eliminate(&raw, columns)?;
    Ok(Constraints {
        columns,
        divisor,
        identities,
        retained,
        dependencies,
        raw,
    })
}

/// At each pivot, [L | I] becomes [U | T] with U = T L. A vanishing
/// row of U gives the exact raw dependency. No pivot divisions are needed.
fn eliminate(raw: &[Vec<D>], columns: usize) -> Result<(Vec<usize>, Vec<Dependency>), Error> {
    let mut retained = Vec::new();
    let mut dependencies = Vec::new();
    let mut pivots: Vec<(usize, Vec<D>)> = Vec::new();
    for (i, input) in raw.iter().enumerate() {
        let mut row = input.clone();
        row.resize(columns + raw.len(), D::zero());
        row[columns + i] = D::one();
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
        if let Some(k) = row[..columns].iter().position(|x| x.sign() != 0) {
            retained.push(i);
            pivots.push((k, row));
        } else {
            let denominator = row[columns + i].clone();
            let flip = denominator.sign() < 0;
            let relation = Dependency {
                row: i,
                denominator: if flip { denominator.neg() } else { denominator },
                numerators: row[columns..columns + i]
                    .iter()
                    .enumerate()
                    .filter(|(_, x)| x.sign() != 0)
                    .map(|(k, x)| (k, if flip { x.clone() } else { x.neg() }))
                    .collect(),
            };
            relation.verify(raw, &retained)?;
            dependencies.push(relation);
        }
    }
    Ok((retained, dependencies))
}
