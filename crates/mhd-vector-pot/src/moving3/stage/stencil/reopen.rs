//! A Lloyd velocity refresh changes the rates but uses exactly the accepted
//! cut until the new bins are selected. Keep only the local routing indices.
//! Never reuse a gas row, magnetic sample, trace value or receipt.
use super::*;
use routing::CellPlan;
use std::sync::Weak;

pub(in crate::moving3) struct ReopenRoutes {
    support: Weak<SupportedGeometry3>,
    curve: parallel::partition::Curve,
    faces: Arc<FaceRoutes>,
    cells: CellPlan,
    gas: Box<[usize]>,
    traces: Box<[usize]>,
    fits: bool,
}

impl ReopenRoutes {
    pub fn capture(
        epoch: &Epoch,
        stencil: &Stencil,
        cells: CellPlan,
        curve: parallel::partition::Curve,
    ) -> Result<Self> {
        let (FaceDelivery::Local(faces), CellPlan::Local(plan)) = (&stencil.delivery, &cells)
        else {
            return Err("cannot retain global Lloyd routes".into());
        };
        if epoch.lines.is_some()
            || plan.rank() != faces.rank()
            || plan.count() != stencil.cell_count()
            || plan.send().len() != faces.send().len()
            || faces.count() != epoch.support.geometry().faces().len()
        {
            return Err("inconsistent closing routes".into());
        }
        Ok(Self {
            support: Arc::downgrade(&epoch.support),
            curve,
            faces: Arc::clone(faces),
            cells,
            gas: stencil.gas.clone().into_boxed_slice(),
            traces: stencil.traces.clone().into_boxed_slice(),
            fits: epoch.face_fits.is_some(),
        })
    }

    /// Check the exact support allocation, communicator and local owners.
    /// All ranks must agree before use, so a migration entirely between
    /// other ranks also rejects these routes.
    pub fn jobs(
        &self,
        support: &Arc<SupportedGeometry3>,
        cut: FacePartition,
        owners: &[usize],
    ) -> Result<&[usize]> {
        let CellPlan::Local(plan) = &self.cells else {
            return Err("missing local Lloyd gas routes".into());
        };
        if self.support.as_ptr() != Arc::as_ptr(support)
            || self.curve != cut.curve
            || self.faces.rank() != cut.rank
            || self.faces.send().len() != cut.size.get()
            || plan.local() != owners
        {
            return Err("changed Lloyd geometry or ownership at reopen".into());
        }
        Ok(self.faces.local())
    }

    pub fn open(&self, epoch: &Epoch) -> Result<(Stencil, &CellPlan)> {
        if self.support.as_ptr() != Arc::as_ptr(&epoch.support)
            || self.fits != epoch.face_fits.is_some()
            || epoch.lines.is_some()
        {
            return Err("changed gas stencil at Lloyd reopen".into());
        }
        let stencil = Stencil::with_rows(
            epoch.support.geometry().cells().len(),
            FaceDelivery::Local(Arc::clone(&self.faces)),
            self.gas.to_vec(),
            self.traces.to_vec(),
        )?;
        Ok((stencil, &self.cells))
    }

    /// Heap payload of local peer ordinals, peer headers and sorted receiver
    /// rows. Excludes inline fields, allocator overhead and Arc bookkeeping.
    pub fn inventory(&self) -> [usize; 3] {
        let CellPlan::Local(plan) = &self.cells else {
            unreachable!()
        };
        [
            self.faces.count(),
            self.faces.local().len(),
            self.faces.storage()
                + plan.storage()
                + (self.gas.len() + self.traces.len()) * size_of::<usize>(),
        ]
    }
}
