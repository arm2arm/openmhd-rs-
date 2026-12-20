//! Once the mixed stage has been sampled, neither prediction nor native
//! output needs its operators. The following Heun sweep consumes a local
//! volume per cell and a measured incident face history.
use super::*;
use parallel::layout::Layout;

pub(super) enum Endpoint {
    Live(Arc<Epoch>),
    Retained(Box<sweeps::RetainedSweep3>),
}

impl Endpoint {
    pub(super) fn live(&self) -> Result<&Arc<Epoch>> {
        match self {
            Self::Live(epoch) => Ok(epoch),
            Self::Retained(_) => Err("previous sweep has no live stage".into()),
        }
    }
}

impl MovingMetric {
    pub(in super::super) fn live(&self) -> Result<&Arc<Epoch>> {
        self.epoch.live()
    }

    pub(in super::super) fn sweep_storage(&self) -> Option<[usize; 2]> {
        match &self.epoch {
            Endpoint::Live(_) => None,
            Endpoint::Retained(start) => Some(start.counts()),
        }
    }

    pub(in super::super) fn retire(&mut self, owners: &[usize], rank: usize) -> Result<()> {
        let start = self.epoch.live()?;
        let old = sweeps::RetainedSweep3::capture(
            &start.support,
            start.magnetic.rates.cells_and_faces(),
            owners,
            rank,
            self.indexed,
        )?;
        if old.counts()[1] != self.samples.len() {
            return Err("sweep does not cover the face ledger".into());
        }
        self.epoch = Endpoint::Retained(Box::new(old));
        Ok(())
    }

    pub(in super::super) fn migrate_supports<L: Layout>(
        &mut self,
        layout: &L,
        tick: u32,
        faces: &ClockFaces,
        old: &[usize],
        next: &[usize],
    ) -> Result<()> {
        if let Endpoint::Retained(previous) = &mut self.epoch {
            previous.migrate_streamed(layout, tick, faces.pairs(), old, next)?;
        }
        // A newly distributed native replay can still have a dense epoch.
        // In that case all faces are already resident on every rank.
        Ok(())
    }
}
