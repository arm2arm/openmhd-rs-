//! The old endpoint of a fixed-incidence Heun sweep. The gas ledger already
//! owns its flux samples. Keep only the volume of each owned cell and each
//! incident face's identity, normal, area and instantaneous volume flux.
//! No mesh epoch, polygon, fit or remote cell is retained.
use super::{
    LocalSweeps3, Reductions, SweepError3,
    endpoint::{CellRow, Endpoint},
};
use crate::three_d::{Domain3, FaceKey3, MotionRates3, SupportedGeometry3, Vec3};
use mhd_io::{Encoder, digest};
use mhd_parallel::layout::Layout;

mod routes;
#[cfg(test)]
mod tests;

#[derive(Clone, Debug, PartialEq)]
struct Face {
    ordinal: usize,
    pair: [usize; 2],
    area: f64,
    normal: Vec3,
    flux: f64,
    identity: Box<[u8]>,
}

/// A fixed-incidence starting endpoint on a single cell cut. Created only
/// from validated periodic geometry and motion rates from that same epoch.
/// Moving to a different cut transfers the missing measures before the next
/// geometric conservation solve. A topology change requires a new window.
pub struct RetainedSweep3 {
    rank: usize,
    domain: Domain3,
    site_count: usize,
    face_count: usize,
    generation: [u8; 32],
    trajectory: [u8; 32],
    indexed: bool,
    cells: Vec<CellRow>,
    faces: Vec<Face>,
}

// Keep exact identities, including the signed lifted images and all vertex
// boundaries. A digest protects transport but never replaces this comparison.
fn identity(support: &SupportedGeometry3, j: usize, indexed: bool) -> super::Result<Box<[u8]>> {
    let g = support.geometry();
    let face = g.face_ref(j)?;
    let FaceKey3::Interior { lo, hi, hi_image } = g.face(face)?.key else {
        return Err(SweepError3::ChangedDomainOrOwners);
    };
    let mut w = Encoder::new();
    for id in [lo, hi] {
        w.u64(id.entity().namespace());
        w.u64(id.entity().counter());
    }
    for n in hi_image.0 {
        w.u64(n as u64);
    }
    if indexed {
        let vertices = support.periodic_vertex_supports(face)?;
        w.usize(vertices.len());
        for vertex in vertices {
            w.usize(vertex.len());
            for (id, image) in vertex {
                w.u64(id.entity().namespace());
                w.u64(id.entity().counter());
                for n in image.0 {
                    w.u64(n as u64);
                }
            }
        }
    }
    Ok(w.finish().into_boxed_slice())
}

impl RetainedSweep3 {
    /// Preserve the incident endpoint in canonical face order. Indexed
    /// branches check the full lifted vertex sets at each accepted drift.
    pub fn capture(
        support: &SupportedGeometry3,
        rates: &MotionRates3,
        owners: &[usize],
        rank: usize,
        indexed: bool,
    ) -> super::Result<Self> {
        let g = support.geometry();
        let start = Endpoint::from_epoch(g, rates, owners, rank)?;
        if let Some(selected) = support.support_ordinals() {
            if selected.iter().copied().ne(start.faces.iter().map(|r| r.0)) {
                return Err(SweepError3::ExchangeCatalog);
            }
        }
        let faces =
            crate::parallel::map_indexed(start.faces.len(), std::num::NonZeroUsize::MIN, |s| {
                let (j, f, input) = start.faces[s];
                let (area, flux) = input.ok_or(SweepError3::ExchangeCatalog)?;
                Ok(Face {
                    ordinal: j,
                    pair: [
                        f.left as usize,
                        f.right.ok_or(SweepError3::ChangedDomainOrOwners)? as usize,
                    ],
                    area,
                    normal: f.normal,
                    flux,
                    identity: identity(support, j, indexed)?,
                })
            })
            .into_iter()
            .collect::<super::Result<Vec<_>>>()?;
        Ok(Self {
            rank,
            domain: start.domain,
            site_count: start.site_count,
            face_count: g.faces().len(),
            generation: start.generation,
            trajectory: rates.trajectory_digest(),
            indexed,
            cells: start.cells,
            faces,
        })
    }

    /// Numbers of resident cell volumes and incident faces.
    pub fn counts(&self) -> [usize; 2] {
        [self.cells.len(), self.faces.len()]
    }

    /// Old area and normal for the oriented time integral. Both the local
    /// position and global face ordinal must match the new subscription.
    pub fn measure(&self, slot: usize, ordinal: usize) -> super::Result<(f64, Vec3)> {
        self.faces
            .get(slot)
            .filter(|f| f.ordinal == ordinal)
            .map(|f| (f.area, f.normal))
            .ok_or(SweepError3::ExchangeCatalog)
    }

    fn previous<'a>(
        &self,
        support: &SupportedGeometry3,
        end: &Endpoint<'a>,
        rank: usize,
    ) -> super::Result<Endpoint<'a>> {
        if self.rank != rank
            || self.domain != end.domain
            || self.site_count != end.site_count
            || self.face_count != support.geometry().faces().len()
            || self.cells.len() != end.cells.len()
            || self.faces.len() != end.faces.len()
            || self
                .cells
                .iter()
                .map(|&(i, id, _)| (i, id))
                .ne(end.owned_cells())
        {
            return Err(SweepError3::ChangedDomainOrOwners);
        }
        // Every global face is covered at least by its left owner. Borrow
        // only its incidence and key after verifying them on this rank.
        let faces = self
            .faces
            .iter()
            .zip(&end.faces)
            .map(|(old, &(j, f, _))| {
                if j != old.ordinal
                    || f.left as usize != old.pair[0]
                    || f.right != Some(old.pair[1] as u32)
                    || old.identity != identity(support, j, self.indexed)?
                {
                    return Err(SweepError3::ExchangeCatalog);
                }
                Ok((j, f, Some((old.area, old.flux))))
            })
            .collect::<super::Result<_>>()?;
        Ok(Endpoint {
            domain: self.domain,
            site_count: self.site_count,
            generation: self.generation,
            trajectory: Some(self.trajectory),
            cells: self.cells.clone(),
            faces,
        })
    }
}

impl<'a, L: Reductions> LocalSweeps3<'a, L> {
    /// Advance from the owner-local previous endpoint on a smooth path.
    /// Agree on the complete identity check before entering the graph solve.
    pub fn heun_retained(
        old: &RetainedSweep3,
        end: &SupportedGeometry3,
        new: &MotionRates3,
        dt: f64,
        owners: &'a [usize],
        layout: &'a L,
    ) -> super::Result<Self> {
        let pair = (|| {
            let b = Endpoint::from_epoch(end.geometry(), new, owners, layout.rank())?;
            let a = old.previous(end, &b, layout.rank())?;
            Ok::<_, SweepError3>((a, b))
        })();
        layout
            .agree(&[u8::from(pair.is_ok())])
            .map_err(SweepError3::Distribution)?;
        let (a, b) = pair?;
        Self::build(a, b, dt, owners, layout)
    }
}
