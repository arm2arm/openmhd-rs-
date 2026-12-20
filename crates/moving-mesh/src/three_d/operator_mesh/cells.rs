//! Project the centroid in the same chart as the dense cell catalogue.
//! Only an explicit slice request retains all projected rows.
use super::{OperatorCell3, SupportedGeometry3, ValidatedGeometry3};
use std::sync::{Arc, OnceLock};

#[derive(Clone)]
pub(super) enum Cells {
    Stored(Vec<OperatorCell3>),
    Shared {
        support: Arc<SupportedGeometry3>,
        materialized: OnceLock<Box<[OperatorCell3]>>,
    },
}

impl std::fmt::Debug for Cells {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_struct("Cells")
            .field("storage", &self.storage())
            .finish()
    }
}

#[inline]
fn project(g: &ValidatedGeometry3, i: usize) -> OperatorCell3 {
    let c = &g.cells()[i];
    OperatorCell3 {
        id: c.generator.id,
        volume: c.volume,
        winding: c.generator.winding,
        centroid: std::array::from_fn(|a| c.generator.position[a] + c.centroid_offset[a]),
    }
}

impl Cells {
    pub(super) fn dense(g: &ValidatedGeometry3) -> Self {
        Self::Stored((0..g.cells().len()).map(|i| project(g, i)).collect())
    }

    pub(super) fn shared(support: &Arc<SupportedGeometry3>) -> Self {
        Self::Shared {
            support: Arc::clone(support),
            materialized: OnceLock::new(),
        }
    }

    pub(super) fn len(&self) -> usize {
        match self {
            Self::Stored(cells) => cells.len(),
            Self::Shared { support, .. } => support.geometry().cells().len(),
        }
    }

    #[inline]
    pub(super) fn at(&self, i: usize) -> OperatorCell3 {
        match self {
            Self::Stored(cells) => cells[i],
            Self::Shared { support, .. } => project(support.geometry(), i),
        }
    }

    pub(super) fn get(&self, i: usize) -> Option<OperatorCell3> {
        (i < self.len()).then(|| self.at(i))
    }

    pub(super) fn iter(&self) -> impl ExactSizeIterator<Item = OperatorCell3> + '_ {
        (0..self.len()).map(|i| self.at(i))
    }

    pub(super) fn slice(&self) -> &[OperatorCell3] {
        match self {
            Self::Stored(cells) => cells,
            Self::Shared { materialized, .. } => materialized.get_or_init(|| self.iter().collect()),
        }
    }

    pub(super) fn storage(&self) -> [usize; 4] {
        let (slots, shared) = match self {
            Self::Stored(cells) => (cells.capacity(), 0),
            Self::Shared { materialized, .. } => (materialized.get().map_or(0, |v| v.len()), 1),
        };
        [self.len(), slots, size_of::<OperatorCell3>(), shared]
    }
}
