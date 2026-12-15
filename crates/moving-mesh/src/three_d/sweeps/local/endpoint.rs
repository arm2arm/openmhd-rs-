//! Borrow the cells and faces required on one owner, with indices in the
//! original input. Never clone the polygons, vertex supports or cell stencils.
use super::*;
use crate::three_d::{
    Boundary3, CellGeometry3, Domain3, GeometryError3, MotionRates3, SharedFace3,
    ValidatedGeometry3,
};
use std::collections::BTreeSet;

pub(super) struct Endpoint<'a> {
    pub domain: Domain3,
    pub site_count: usize,
    pub generation: [u8; 32],
    pub trajectory: Option<[u8; 32]>,
    pub cells: Vec<(usize, &'a CellGeometry3)>,
    pub faces: Vec<(usize, &'a SharedFace3, Option<f64>)>,
}

impl<'a> Endpoint<'a> {
    pub fn owned_cells(&self) -> impl Iterator<Item = (usize, &CellGeometry3)> {
        self.cells.iter().copied()
    }

    pub fn local(
        patch: &'a LocalSupportedGeometry3,
        rates: Option<&LocalMotionRates3<'_>>,
    ) -> Self {
        let mut flux = rates.map(|r| r.faces());
        let faces = patch
            .faces()
            .iter()
            .enumerate()
            .map(|(i, f)| {
                let value = flux
                    .as_mut()
                    .map(|it| it.next().expect("paired rate").1.volume_flux);
                (i, f, value)
            })
            .collect();
        Self {
            domain: patch.domain(),
            site_count: patch.site_count,
            generation: patch.generation,
            trajectory: rates.map(|r| r.trajectory),
            cells: patch.owned_cells().collect(),
            faces,
        }
    }

    fn from_epoch(
        mesh: &'a ValidatedGeometry3,
        rates: &MotionRates3,
        owners: &[usize],
        rank: usize,
    ) -> Result<Self> {
        if mesh.domain().boundary != Boundary3::Periodic || mesh.cells().len() != owners.len() {
            return Err(SweepError3::ChangedDomainOrOwners);
        }
        if rates.epoch() != mesh.epoch() {
            return Err(GeometryError3::EpochMismatch.into());
        }
        // Process-local epoch numbers cannot identify a generation across
        // ranks. Hash the existing sites in bounded blocks, including the
        // winding and the cut. Exchange just the final digest.
        let mut tag = Encoder::new();
        tag.floats(&mesh.domain().anchor);
        tag.floats(&mesh.domain().width);
        tag.bytes(&rates.trajectory_digest());
        let mut generation = digest(&[b"integrator-sweep-v1", &tag.finish()]);
        let mut cells = Vec::new();
        let mut faces = BTreeSet::new();
        const BLOCK: usize = 512;
        for (tile, chunk) in mesh.cells().chunks(BLOCK).enumerate() {
            let mut input = Encoder::new();
            for (j, cell) in chunk.iter().enumerate() {
                let i = tile * BLOCK + j;
                let g = &cell.generator;
                input.usize(owners[i]);
                input.u64(g.id.entity().namespace());
                input.u64(g.id.entity().counter());
                input.floats(&g.position);
                for k in g.winding.0 {
                    input.u64(k as u64);
                }
                input.float(cell.volume);
                if owners[i] == rank {
                    cells.push((i, cell));
                    faces.extend(cell.incidences.iter().map(|r| r.face as usize));
                }
            }
            generation = digest(&[&generation, &input.finish()]);
        }
        let faces = faces
            .into_iter()
            .map(|j| {
                let flux = rates.face(mesh.face_ref(j)?)?.volume_flux;
                Ok((j, &mesh.faces()[j], Some(flux)))
            })
            .collect::<Result<_>>()?;
        Ok(Self {
            domain: mesh.domain(),
            site_count: owners.len(),
            generation,
            trajectory: Some(rates.trajectory_digest()),
            cells,
            faces,
        })
    }
}

impl<'a, L: Reductions> LocalSweeps3<'a, L> {
    /// Distributed sweep on the periodic epochs still needed by the magnetic
    /// stencils. The ledger contains only incident faces. Endpoint indices
    /// address the original input epochs, rebuilding the view after each cut.
    pub fn heun_incident(
        start: &ValidatedGeometry3,
        old: &MotionRates3,
        end: &ValidatedGeometry3,
        new: &MotionRates3,
        dt: f64,
        owners: &'a [usize],
        layout: &'a L,
    ) -> Result<Self> {
        let a = Endpoint::from_epoch(start, old, owners, layout.rank());
        let b = Endpoint::from_epoch(end, new, owners, layout.rank());
        layout
            .agree(&[u8::from(a.is_ok()), u8::from(b.is_ok())])
            .map_err(SweepError3::Distribution)?;
        Self::build(a?, b?, dt, owners, layout)
    }
}
