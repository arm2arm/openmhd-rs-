//! A sufficient, exact certificate for one triangular face with two transitions.
use super::{KineticHalfspaces3, KineticPredicate3, VertexBasis3};
use crate::three_d::{
    GeometryError3,
    kinetic::{CircuitRoots3, DyadicRoot3, Result, contact::OwnerConstraint3},
};

/// The positive contact occupies the open interval between the two roots.
/// At each root the triangle collapses to one feasible vertex. The proof
/// applies to the nominated face of this owner and the complete retained row set.
pub struct TransientTriangle3<'a> {
    pub roots: [DyadicRoot3; 2],
    pub fraction_bits: u8,
    pub contact_polynomial: KineticPredicate3,
    pub vertices: [VertexBasis3<'a>; 3],
    pub determinant_sign: i8,
    /// Distinct strict guard checks at all three vertices of the triangle.
    pub guard_checks: usize,
}

impl KineticHalfspaces3 {
    /// Intersect the nominated plane with three candidate side halfspaces.
    /// Certify the resulting triangle against every guard on its complete
    /// existence interval. A different face shape or a failed clearance
    /// proof returns an error; a sampled polygon cannot certify the path.
    pub fn transient_triangle(
        &self,
        face: OwnerConstraint3,
        sides: [OwnerConstraint3; 3],
        fraction_bits: u8,
    ) -> Result<TransientTriangle3<'_>> {
        if !(1..=60).contains(&fraction_bits) {
            return Err(GeometryError3::InvalidTopology(
                "invalid triangle root clock",
            ));
        }
        let unit = 1_u64 << fraction_bits;
        let [u, v, w] = sides;
        let vertices = [
            self.vertex_basis([face, v, w])?,
            self.vertex_basis([face, w, u])?,
            self.vertex_basis([face, u, v])?,
        ];
        let sign = vertices[0]
            .determinant
            .strict_sign(0, unit, fraction_bits)?;
        if sign == 0 {
            return Err(GeometryError3::InvalidTopology(
                "singular triangle side pair",
            ));
        }
        for vertex in &vertices[1..] {
            if vertex.determinant.strict_sign(0, unit, fraction_bits)? != sign {
                return Err(GeometryError3::InvalidTopology(
                    "triangle sides do not positively span the face plane",
                ));
            }
        }
        // The three remaining-side slacks have the same block determinant:
        // det[face,v,w,u] = det[face,w,u,v] = det[face,u,v,w].
        let contact = vertices[0].slack(u)?;
        let roots = match contact.roots(fraction_bits)? {
            CircuitRoots3::Isolated {
                start_sign,
                end_sign,
                roots,
                ..
            } if start_sign == -sign && end_sign == -sign => roots,
            _ => {
                return Err(GeometryError3::InvalidTopology(
                    "expected initially and finally empty triangle",
                ));
            }
        };
        let roots: [DyadicRoot3; 2] = roots.try_into().map_err(|_| {
            GeometryError3::InvalidTopology("expected one positive triangle interval")
        })?;
        let [birth, death] = roots;
        if birth.multiplicity != 1 || death.multiplicity != 1 || birth.upper >= death.lower {
            return Err(GeometryError3::InvalidTopology(
                "triangle roots unresolved or not simple",
            ));
        }
        let mut checks = 0usize;
        for key in self
            .constraints()
            .filter(|key| *key != face && !sides.contains(key))
        {
            for vertex in &vertices {
                let slack = vertex.slack(key)?;
                if slack.strict_sign(birth.lower, death.upper, fraction_bits)? != sign {
                    return Err(GeometryError3::InvalidTopology(
                        "another constraint touches or clips the candidate triangle",
                    ));
                }
                checks += 1;
            }
        }
        Ok(TransientTriangle3 {
            roots,
            fraction_bits,
            contact_polynomial: contact,
            vertices,
            determinant_sign: sign,
            guard_checks: checks,
        })
    }
}
