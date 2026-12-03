//! Exact CL2 and CL4 polynomials in normalized time on one owner path.
pub mod clock;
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
        for vertex in &initial.vertices {
            let basis = halfspaces.vertex_basis(vertex.defining.map(|row| keys[row].1))?;
            let orientation = basis.determinant.strict_sign(0, 1, 0)?;
            if orientation == 0 {
                return Ok(false);
            }
            for &(row, key) in &keys {
                if vertex.defining.contains(&row) {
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

    /// Expand the augmented minor along its offset column. Each cofactor
    /// is the oriented normal triple in the original order with row i removed.
    pub(super) fn augmented_minor_from_normals(
        &self,
        keys: [OwnerConstraint3; 4],
        cofactors: [&KineticPredicate3; 4],
    ) -> Result<KineticPredicate3> {
        let mut sum = Polynomial::zero();
        for (i, (key, cofactor)) in keys.into_iter().zip(cofactors).enumerate() {
            let term = self.row(key)?[PlaneColumn3::Offset as usize].mul(&cofactor.0)?;
            sum = sum.add(&if i % 2 == 0 { term.neg() } else { term })?;
        }
        Ok(KineticPredicate3(sum))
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
