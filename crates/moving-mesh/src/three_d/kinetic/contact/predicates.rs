//! Exact CL2 and CL4 polynomials in normalized time on one owner path.
pub mod clock;
mod separated;
mod triangle;
use super::{KineticCellPath3, MovingPlane, OwnerConstraint3};
use crate::three_d::{
    Boundary3, GeometryError3,
    exact::D,
    kinetic::{
        CircuitRoots3, Result, determinant,
        polynomial::{self, Polynomial},
    },
};
use std::{cmp::Ordering, collections::BTreeMap};
pub use triangle::TransientTriangle3;

/// Components of the augmented row [a_x, a_y, a_z, b] for a·y <= b.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum PlaneColumn3 {
    X,
    Y,
    Z,
    Offset,
}

/// The coefficients retain their oriented sign and physical row scaling.
#[derive(Clone, Debug)]
pub struct KineticPredicate3(Polynomial);

impl KineticPredicate3 {
    /// Ascending powers of normalized time. Each value is sign × u32 limbs
    /// (least significant first) × 2^exponent. A persistent zero has no terms.
    pub fn coefficients(&self) -> impl ExactSizeIterator<Item = (i8, i32, &[u32])> {
        self.0.coefficients().iter().map(D::components)
    }

    pub fn roots(&self, fraction_bits: u8) -> Result<CircuitRoots3> {
        polynomial::isolate(self.0.clone(), fraction_bits)
    }

    pub fn sign_at_dyadic(&self, tag: u64, fraction_bits: u8) -> Result<i8> {
        if fraction_bits > 60 || tag > 1_u64 << fraction_bits {
            return Err(GeometryError3::InvalidTopology(
                "predicate time outside interval",
            ));
        }
        self.0.sign_at(&D::dyadic(tag, fraction_bits))
    }

    /// One common strict sign throughout a closed dyadic interval. Zero
    /// indicates an attained root, including a persistent zero or tangency.
    pub fn strict_sign(&self, lower: u64, upper: u64, bits: u8) -> Result<i8> {
        if bits > 60 || lower > upper || upper > 1_u64 << bits {
            return Err(GeometryError3::InvalidTopology(
                "invalid kinetic sign interval",
            ));
        }
        if lower == upper {
            return self.sign_at_dyadic(lower, bits);
        }
        polynomial::strict_sign(&self.0, &D::dyadic(lower, bits), &D::dyadic(upper, bits))
    }

    /// Exact sign at the indexed distinct root of another polynomial on
    /// [0,1]. The defining root must have its own isolator. A signed
    /// remainder sequence distinguishes overlap from exact coincidence.
    pub fn sign_at_root(&self, defining: &Self, index: usize, fraction_bits: u8) -> Result<i8> {
        polynomial::sign_at_root(&self.0, &defining.0, index, fraction_bits)
    }

    pub(super) fn compare_roots_in_bin(
        &self,
        other: &Self,
        bounds: [u64; 2],
        bits: u8,
    ) -> Result<Ordering> {
        let [lo, hi] = bounds.map(|tag| D::dyadic(tag, bits));
        polynomial::compare_to_isolated_root(&self.0, &lo, &hi, &other.0, &lo)
    }
}

pub struct KineticHalfspaces3 {
    duration: f64,
    rows: BTreeMap<OwnerConstraint3, Vec<Polynomial>>,
}

impl KineticCellPath3 {
    /// Prove that the owner cell has the same labelled vertex supports over
    /// the entire closed path. An inactive plane must keep strictly positive
    /// slack. Each additional active plane must coincide at the vertex
    /// throughout the path, including persistent lower-dimensional contacts.
    ///
    /// The tracked vertices stay distinct and extreme. Each original edge
    /// remains the intersection of its two original facets, so each original
    /// facet retains its closed boundary. The facet adjacency graph of the
    /// bounded convex cell is connected, which excludes additional facets.
    /// `false` leaves the interval uncertified, including a possible change
    /// of defining basis with unchanged geometry.
    pub fn certifies_fixed_vertex_supports(&self) -> Result<bool> {
        self.fixed_vertex_supports(&self.at(0, 0)?)
    }

    pub(super) fn fixed_vertex_supports(&self, initial: &super::KineticCell3<'_>) -> Result<bool> {
        let halfspaces = self.predicate_rows(1.0)?;
        let mut keys: Vec<_> = self.indices.iter().map(|(&key, &row)| (row, key)).collect();
        keys.sort_unstable_by_key(|&(row, _)| row);
        // One enclosure per competitor for this entire owner path.
        let mut guards = Vec::with_capacity(keys.len());
        for &(_, key) in &keys {
            let row = halfspaces.row(key)?;
            guards.push(separated::Bounds::of([&row[0], &row[1], &row[2], &row[3]]));
        }
        for vertex in &initial.vertices {
            let basis = halfspaces.vertex_basis(vertex.defining.map(|row| keys[row].1))?;
            let orientation = basis.determinant.strict_sign(0, 1, 0)?;
            if orientation == 0 {
                return Ok(false);
            }
            let [x, y, z] = &basis.numerators;
            let position = separated::Bounds::of([&x.0, &y.0, &z.0, &basis.determinant.0]);
            for (&(row, key), guard) in keys.iter().zip(&guards) {
                if vertex.defining.contains(&row) {
                    continue;
                }
                if guard
                    .as_ref()
                    .zip(position.as_ref())
                    .is_some_and(|(plane, point)| plane.strictly_inside(point, orientation))
                {
                    // Every shortcut in the mesh regression suite also runs
                    // the original polynomial check as an independent witness.
                    #[cfg(test)]
                    assert_eq!(basis.slack(key)?.strict_sign(0, 1, 0)?, orientation);
                    continue;
                }
                let slack = basis.slack(key)?;
                if !slack.0.coefficients().is_empty() && slack.strict_sign(0, 1, 0)? != orientation
                {
                    return Ok(false);
                }
            }
        }
        Ok(true)
    }

    /// Construct the [2d, d·d] rows of every retained competitor, including
    /// the six axial own images and lower-dimensional own-image aliases.
    /// A bounded wall uses the supplied fixed length to scale its unit normal.
    pub fn predicate_rows(&self, wall_reference_length: f64) -> Result<KineticHalfspaces3> {
        if !wall_reference_length.is_finite() || wall_reference_length <= 0. {
            return Err(GeometryError3::InvalidDomain);
        }
        let mut rows = BTreeMap::new();
        for (&key, &index) in &self.indices {
            let row = match &self.rows[index] {
                MovingPlane::Box {
                    axis,
                    positive,
                    offset,
                    drift,
                } => {
                    let scale = if self.boundary == Boundary3::Periodic {
                        self.width[*axis].add(&self.width[*axis])?
                    } else {
                        D::from_f64(wall_reference_length)
                    };
                    let mut columns = vec![Polynomial::zero(); 3];
                    columns[*axis] = Polynomial::new(vec![if *positive {
                        scale.clone()
                    } else {
                        scale.neg()
                    }]);
                    columns.push(Polynomial::new(vec![
                        offset.mul(&scale)?,
                        drift.mul(&scale)?,
                    ]));
                    columns
                }
                MovingPlane::Bisector { start, drift } => {
                    let mut columns = Vec::with_capacity(4);
                    let mut norm_squared = Polynomial::zero();
                    for k in 0..3 {
                        let d = Polynomial::new(vec![start[k].clone(), drift[k].clone()]);
                        columns.push(d.add(&d)?);
                        norm_squared = norm_squared.add(&d.mul(&d)?)?;
                    }
                    columns.push(norm_squared);
                    columns
                }
            };
            rows.insert(key, row);
        }
        Ok(KineticHalfspaces3 {
            duration: self.duration,
            rows,
        })
    }
}

impl KineticHalfspaces3 {
    pub fn constraints(&self) -> impl ExactSizeIterator<Item = OwnerConstraint3> + '_ {
        self.rows.keys().copied()
    }

    fn row(&self, key: OwnerConstraint3) -> Result<&Vec<Polynomial>> {
        self.rows.get(&key).ok_or(GeometryError3::InvalidTopology(
            "constraint absent from kinetic plane inventory",
        ))
    }

    /// Oriented square minor in the caller's row and column order. This
    /// includes lower-order minors for persistent non-simple intersections.
    pub fn minor(
        &self,
        keys: &[OwnerConstraint3],
        columns: &[PlaneColumn3],
    ) -> Result<KineticPredicate3> {
        if !(1..=4).contains(&keys.len())
            || keys.len() != columns.len()
            || keys.iter().enumerate().any(|(i, k)| keys[..i].contains(k))
            || columns
                .iter()
                .enumerate()
                .any(|(i, c)| columns[..i].contains(c))
        {
            return Err(GeometryError3::InvalidTopology(
                "invalid kinetic minor indices",
            ));
        }
        let rows = keys
            .iter()
            .map(|&key| self.row(key).cloned())
            .collect::<Result<Vec<_>>>()?;
        let indices = columns.iter().map(|&c| c as usize).collect::<Vec<_>>();
        Ok(KineticPredicate3(determinant(&rows, &indices)?))
    }

    /// Homogeneous vertex (N, Δ) of an ordered triple. A singular triple
    /// retains its determinant polynomial, including a persistent zero.
    pub fn vertex_basis(&self, keys: [OwnerConstraint3; 3]) -> Result<VertexBasis3<'_>> {
        use PlaneColumn3::{Offset, X, Y, Z};
        Ok(VertexBasis3 {
            planes: self,
            determinant: self.minor(&keys, &[X, Y, Z])?,
            numerators: [
                self.minor(&keys, &[Offset, Y, Z])?,
                self.minor(&keys, &[X, Offset, Z])?,
                self.minor(&keys, &[X, Y, Offset])?,
            ],
        })
    }
}

/// Oriented minors over one fixed row order with ascending columns, for a
/// lexicographic enumeration of row subsets. Each minor is expanded along
/// its last row. The lower-order minors of the leading rows are kept only
/// while that prefix is current, so an enumeration computes each of them
/// once per prefix rather than once per enclosing minor. All coefficients
/// are exact and normalized, so every result is the same polynomial as the
/// direct cofactor expansion in [`KineticHalfspaces3::minor`].
pub(super) struct PrefixMinors3<'a> {
    rows: Vec<&'a [Polynomial]>,
    /// Entry k holds minors of order k + 1 of the listed leading rows,
    /// indexed by column mask (bit c selects column c of [x, y, z, b]).
    prefixes: [(Vec<usize>, [Option<Polynomial>; 16]); 3],
}

impl<'a> PrefixMinors3<'a> {
    pub(super) fn new(planes: &'a KineticHalfspaces3, keys: &[OwnerConstraint3]) -> Result<Self> {
        let rows = keys
            .iter()
            .map(|&key| planes.row(key).map(Vec::as_slice))
            .collect::<Result<_>>()?;
        Ok(Self {
            rows,
            prefixes: Default::default(),
        })
    }

    /// The minor of the indexed rows, in the given order, and the columns
    /// selected by `mask` in ascending order.
    pub(super) fn minor(&mut self, rows: &[usize], mask: u8) -> Result<KineticPredicate3> {
        if !(1..=4).contains(&rows.len())
            || mask >= 16
            || mask.count_ones() as usize != rows.len()
            || rows.iter().any(|&row| row >= self.rows.len())
            || rows.iter().enumerate().any(|(i, r)| rows[..i].contains(r))
        {
            return Err(GeometryError3::InvalidTopology(
                "invalid kinetic minor indices",
            ));
        }
        Ok(KineticPredicate3(self.polynomial(rows, mask)?))
    }

    fn polynomial(&mut self, rows: &[usize], mask: u8) -> Result<Polynomial> {
        let order = rows.len();
        let last: &'a [Polynomial] = self.rows[rows[order - 1]];
        let columns = (0..4).filter(|column| mask & (1 << column) != 0);
        if order == 1 {
            return Ok(last[mask.trailing_zeros() as usize].clone());
        }
        let prefix = &rows[..order - 1];
        let level = order - 2;
        if self.prefixes[level].0 != prefix {
            self.prefixes[level] = (prefix.to_vec(), Default::default());
        }
        let mut sum = Polynomial::zero();
        for (position, column) in columns.enumerate() {
            let entry = &last[column];
            // A zero entry contributes an exact zero term.
            if entry.coefficients().is_empty() {
                continue;
            }
            let rest = usize::from(mask & !(1 << column));
            if self.prefixes[level].1[rest].is_none() {
                let value = self.polynomial(prefix, rest as u8)?;
                self.prefixes[level].1[rest] = Some(value);
            }
            let Some(cofactor) = &self.prefixes[level].1[rest] else {
                unreachable!("the prefix minor was stored above");
            };
            let term = entry.mul(cofactor)?;
            sum = sum.add(&if (order - 1 + position) % 2 == 0 {
                term
            } else {
                term.neg()
            })?;
        }
        Ok(sum)
    }
}

pub struct VertexBasis3<'a> {
    planes: &'a KineticHalfspaces3,
    pub determinant: KineticPredicate3,
    pub numerators: [KineticPredicate3; 3],
}

impl VertexBasis3<'_> {
    /// P_j = b_j Δ − a_j·N. For Δ != 0, sign(P_j) × sign(Δ)
    /// is the physical halfspace slack sign at the candidate vertex.
    pub fn slack(&self, key: OwnerConstraint3) -> Result<KineticPredicate3> {
        let row = self.planes.row(key)?;
        let mut result = row[3].mul(&self.determinant.0)?;
        for (coefficient, numerator) in row.iter().zip(&self.numerators) {
            result = result.add(&coefficient.mul(&numerator.0)?.neg())?;
        }
        Ok(KineticPredicate3(result))
    }
}
