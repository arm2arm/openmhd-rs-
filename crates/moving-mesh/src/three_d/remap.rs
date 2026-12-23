//! Exact overlap relation for one periodic Voronoi insertion or its inverse.
//! The other sites must not move. Adding one site intersects each old cell
//! with its bisectors, so the part retained by its owner is nested inside
//! the old cell. Volume differences then include all periodic images.
use super::{Boundary3, CellRef3, Generator3, GeometryError3, ValidatedGeometry3, advance};
use galaxy_types::CellId;
use std::collections::BTreeSet;

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct SiteOverlap3 {
    /// An owner present in both meshes.
    pub owner: CellId,
    /// Volume changing hands between this owner and the inserted/removed site.
    pub volume: f64,
}

#[derive(Clone, Debug, PartialEq)]
pub struct SiteOverlaps3 {
    pub transfers: Vec<SiteOverlap3>,
    /// Absolute volume closure residual relative to the inserted/removed cell.
    pub relative_residual: f64,
}

impl ValidatedGeometry3 {
    /// Place one new site in the lift of the target's farthest Voronoi
    /// vertex. Equal distances are resolved by lexicographic local offset.
    pub fn refinement_site(
        &self,
        target: CellRef3,
        id: CellId,
    ) -> Result<Generator3, GeometryError3> {
        let (site, displacement) = self.farthest_vertex(target, id)?;
        advance::drift(self.domain(), site, displacement, 1.)
    }

    fn farthest_vertex(
        &self,
        target: CellRef3,
        id: CellId,
    ) -> Result<(Generator3, super::Vec3), GeometryError3> {
        if self.domain().boundary != Boundary3::Periodic {
            return Err(GeometryError3::InvalidDomain);
        }
        if self.cell_by_id(id).is_some() {
            return Err(GeometryError3::DuplicateId { id });
        }
        let mut site = self.cell(target)?.generator;
        let mut best = None;
        for face in self.oriented_faces(target)? {
            for d in face.vertices() {
                let r = super::moments::norm(d);
                if !r.is_finite() || r <= 0. {
                    return Err(GeometryError3::Unrepresentable("refinement radius"));
                }
                if best.is_none_or(|old| (r, d) > old) {
                    best = Some((r, d));
                }
            }
        }
        let (_, displacement) =
            best.ok_or(GeometryError3::InvalidTopology("no refinement vertex"))?;
        site.id = id;
        Ok((site, displacement))
    }

    /// The same site rounded to a multiple of 2^-44 in the unit box. It then
    /// has an exact lift in every image that a later motion can ask for, also
    /// next to a seam.
    pub fn rounded_refinement_site(
        &self,
        target: CellRef3,
        id: CellId,
    ) -> Result<Generator3, GeometryError3> {
        const GRID: f64 = (1_u64 << 44) as f64;
        let domain = self.domain();
        if domain.anchor != [0.; 3] || domain.width != [1.; 3] {
            return Err(GeometryError3::InvalidDomain);
        }
        let (mut site, displacement) = self.farthest_vertex(target, id)?;
        for (k, d) in displacement.into_iter().enumerate() {
            let x = ((site.position[k] + d) * GRID).round() / GRID;
            let turns = x.floor();
            if !x.is_finite() || turns.abs() > 1. {
                return Err(GeometryError3::Unrepresentable("refinement site"));
            }
            site.position[k] = x - turns;
            site.winding.0[k] = site.winding.0[k]
                .checked_add(turns as i64)
                .ok_or(GeometryError3::ImageOverflow)?;
        }
        Ok(site)
    }

    /// Call on the mesh containing the extra site, also for removal. Neither
    /// the target's original neighbour list nor one nearest cell suffices.
    pub fn site_overlaps(
        &self,
        extra: CellRef3,
        without: &Self,
    ) -> Result<SiteOverlaps3, GeometryError3> {
        const LIMIT: f64 = 1e-10;
        let cell = self.cell(extra)?;
        if self.domain() != without.domain()
            || self.domain().boundary != Boundary3::Periodic
            || self.cells().len() != without.cells().len() + 1
            || without.cell_by_id(cell.generator.id).is_some()
        {
            return Err(GeometryError3::InvalidTopology(
                "expected exactly one periodic site edit",
            ));
        }
        let adjacent = cell
            .checked_incidences()?
            .iter()
            .filter_map(|inc| inc.neighbour.map(|v| v.0))
            .collect::<BTreeSet<_>>();
        let mut transfers = Vec::new();
        let mut total = 0.;
        let mut roundoff = 0.;
        for (small, large) in self
            .cells()
            .iter()
            .filter(|c| c.generator.id != cell.generator.id)
            .zip(without.cells())
        {
            if small.generator != large.generator {
                return Err(GeometryError3::InvalidTopology(
                    "site edit moved a surviving generator",
                ));
            }
            let owner = small.generator.id;
            let diff = large.volume - small.volume;
            let scale = large.volume.max(small.volume);
            if !diff.is_finite()
                || diff < -LIMIT * scale
                || (!adjacent.contains(&owner) && diff.abs() > LIMIT * scale)
            {
                return Err(GeometryError3::NumericalValidation {
                    quantity: "non-nested single-site volumes",
                    residual: diff / scale,
                });
            }
            if diff > 0. && adjacent.contains(&owner) {
                transfers.push(SiteOverlap3 {
                    owner,
                    volume: diff,
                });
                let term = diff - roundoff;
                let next = total + term;
                roundoff = (next - total) - term;
                total = next;
            }
        }
        let relative_residual = (total - cell.volume).abs() / cell.volume;
        if transfers.is_empty() || !relative_residual.is_finite() || relative_residual > LIMIT {
            return Err(GeometryError3::NumericalValidation {
                quantity: "single-site overlap closure",
                residual: relative_residual,
            });
        }
        Ok(SiteOverlaps3 {
            transfers,
            relative_residual,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::three_d::{Domain3, HalfSpaceOracle3, Image3, fit::SampleKey3};

    fn id(i: u64) -> CellId {
        SampleKey3::from_words(9, i, Image3::ZERO).owner
    }

    fn cube() -> (Domain3, Vec<Generator3>) {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let sites = (0..64)
            .map(|i| Generator3 {
                id: id(i),
                position: [i % 4, i / 4 % 4, i / 16].map(|j| (j as f64 + 0.5) / 4.),
                winding: Image3::ZERO,
            })
            .collect();
        (domain, sites)
    }

    #[test]
    fn seam_octahedron_has_eight_equal_overlap_fractions() -> Result<(), GeometryError3> {
        let (d, mut sites) = cube();
        let base = HalfSpaceOracle3::build(d, &sites)?;
        let target = base.cell_by_id(id(63)).unwrap();
        let corner = base.refinement_site(target, id(91))?;
        assert_eq!(corner.position, [0.; 3]);
        assert_eq!(corner.winding, Image3([1; 3]));
        sites.push(corner);
        let mesh = HalfSpaceOracle3::build(d, &sites)?;
        let extra = mesh.cell_by_id(id(91)).unwrap();
        // Eight octants, each an axis-aligned tetrahedron with edge 3h/4.
        let piece = (3_f64 / 16.).powi(3) / 6.;
        assert!((mesh.cell(extra)?.volume - 8. * piece).abs() < 1e-14);
        let map = mesh.site_overlaps(extra, &base)?;
        assert_eq!(map.transfers.len(), 8);
        for (row, i) in map.transfers.iter().zip([0, 3, 12, 15, 48, 51, 60, 63]) {
            assert_eq!(row.owner, id(i));
            assert!((row.volume - piece).abs() < 1e-14);
        }
        assert!(map.relative_residual < 1e-12);
        assert!(mesh.site_overlaps(target, &base).is_err());
        assert!(mesh.site_overlaps(extra, &mesh).is_err());
        assert!(base.refinement_site(target, id(0)).is_err());
        Ok(())
    }

    #[test]
    fn moving_another_generator_invalidates_the_overlap_identity() -> Result<(), GeometryError3> {
        let (d, mut sites) = cube();
        let base = HalfSpaceOracle3::build(d, &sites)?;
        sites.push(base.refinement_site(base.cell_ref(21)?, id(99))?);
        sites[4].position[0] += 0.01;
        let edited = HalfSpaceOracle3::build(d, &sites)?;
        assert!(
            edited
                .site_overlaps(edited.cell_by_id(id(99)).unwrap(), &base)
                .is_err()
        );
        Ok(())
    }
}
