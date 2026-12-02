//! Certified static outer cells on dyadic parts of a moving owner's path.
use super::{KineticCellPath3, Result, minor_count};
use crate::three_d::{
    exact::{D, Point, dot},
    kinetic::contact::{Equation, MovingPlane, clip_equations},
};
use std::collections::BTreeSet;

struct SweptPlane {
    ends: [Equation; 2],
    middle: Equation,
}

fn larger<'a>(a: &'a D, b: &'a D) -> Result<&'a D> {
    Ok(if a.cmp(b)?.is_lt() { b } else { a })
}

impl SweptPlane {
    fn new(row: &MovingPlane, begin: &D, end: &D) -> Result<Self> {
        let left = row.at(begin)?;
        let right = row.at(end)?;
        let mut normal = left.n.clone();
        for (i, value) in normal.iter_mut().enumerate() {
            *value = value.add(&right.n[i])?.half();
        }
        let midpoint_offset = match row {
            MovingPlane::Box { .. } => left.h.add(&right.h)?.half(),
            MovingPlane::Bisector { .. } => dot(&left.n, &right.n)?.half(),
        };
        Ok(Self {
            ends: [left, right],
            // Coefficient of the middle quadratic Bernstein basis function.
            middle: Equation {
                n: normal,
                h: midpoint_offset,
            },
        })
    }

    fn envelope(&self, box_radius: &[D; 3]) -> Result<Equation> {
        let [left, right] = &self.ends;
        // The bisector offset is convex in path time and the wall offset
        // is linear. Either has its maximum at one of the two ends.
        let mut h = larger(&left.h, &right.h)?.clone();
        for (i, radius) in box_radius.iter().enumerate() {
            let delta = right.n[i].sub(&left.n[i])?.half();
            let abs_delta = if delta.sign() < 0 { delta.neg() } else { delta };
            h = h.add(&abs_delta.mul(radius)?)?;
        }
        Ok(Equation {
            n: self.middle.n.clone(),
            h,
        })
    }

    fn strictly_outside(&self, point: &Point) -> Result<bool> {
        // A positive slack at every Bernstein coefficient gives strict
        // exclusion on the entire closed time slab at this exact vertex.
        for coefficient in [&self.ends[0], &self.middle, &self.ends[1]] {
            let slack = coefficient
                .h
                .mul(&point.denominator)?
                .sub(&dot(&coefficient.n, &point.numerator)?)?;
            if slack.sign() <= 0 {
                return Ok(false);
            }
        }
        Ok(true)
    }
}

impl KineticCellPath3 {
    /// Discard a row only after strict exclusion on every covered slab.
    /// The static envelopes are supersets of the actual cell even when
    /// the moving active set changes within the slab.
    pub(super) fn restrict_by_swept_enclosures(&self, max_minors: usize) -> Result<Option<Self>> {
        let mut narrowed = None;
        for bits in [0, 2, 4] {
            let path = narrowed.as_ref().unwrap_or(self);
            let mut keep: BTreeSet<_> = (0..6).collect();
            for index in 0..1_u64 << bits {
                path.include_possible_slab_contacts(index, bits, &mut keep)?;
                if keep.len() == path.rows.len() {
                    break;
                }
            }
            if keep.len() < path.rows.len() {
                narrowed = Some(path.subset(&keep));
            }
            if minor_count(keep.len(), max_minors).is_ok() {
                break;
            }
        }
        Ok(narrowed)
    }

    fn include_possible_slab_contacts(
        &self,
        index: u64,
        bits: u8,
        keep: &mut BTreeSet<usize>,
    ) -> Result<()> {
        let begin = D::dyadic(index, bits);
        let end = D::dyadic(index + 1, bits);
        let slabs = self
            .rows
            .iter()
            .map(|row| SweptPlane::new(row, &begin, &end))
            .collect::<Result<Vec<_>>>()?;
        let mut bounds = std::array::from_fn(|_| D::zero());
        for (axis, radius) in bounds.iter_mut().enumerate() {
            for plane in &slabs[2 * axis..2 * axis + 2] {
                for edge in &plane.ends {
                    *radius = larger(radius, &edge.h)?.clone();
                }
            }
        }
        let outer = slabs
            .iter()
            .map(|row| row.envelope(&bounds))
            .collect::<Result<Vec<_>>>()?;
        let (vertices, _) = clip_equations(&outer)?;
        for (i, slab) in slabs.iter().enumerate().skip(6) {
            if keep.contains(&i) {
                continue;
            }
            for vertex in &vertices {
                if !slab.strictly_outside(&vertex.point)? {
                    keep.insert(i);
                    break;
                }
            }
        }
        Ok(())
    }
}
