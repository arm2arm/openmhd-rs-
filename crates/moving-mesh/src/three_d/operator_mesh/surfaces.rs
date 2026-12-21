//! The operator can borrow the same immutable surface catalogue as the
//! moving geometry. The face chart is evaluated in the original order.
//! Global planning reads only endpoints. An optional bitset audits which
//! metric rows the local operators consume after closure validation.
use super::{Image3, OperatorFace3, SupportedGeometry3, ValidatedGeometry3};
use std::sync::{
    Arc, OnceLock,
    atomic::{AtomicU64, Ordering},
};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct FaceEndpoints3 {
    pub left: usize,
    pub right: Option<usize>,
    pub right_image: Image3,
}

#[derive(Clone)]
pub(super) enum Surfaces {
    Stored(Vec<OperatorFace3>),
    Shared {
        support: Arc<SupportedGeometry3>,
        accessed: Option<Arc<[AtomicU64]>>,
        materialized: OnceLock<Vec<OperatorFace3>>,
    },
}

impl std::fmt::Debug for Surfaces {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_struct("Surfaces")
            .field("storage", &self.storage())
            .finish()
    }
}

pub(super) fn project(g: &ValidatedGeometry3, j: usize) -> OperatorFace3 {
    let f = g.metric_row(j, true).expect("validated operator face");
    from_row(g, &f)
}

pub(super) fn from_row(g: &ValidatedGeometry3, f: &super::super::SharedFace3) -> OperatorFace3 {
    OperatorFace3 {
        left: f.left as usize,
        right: f.right.map(|i| i as usize),
        right_image: f.right_wrapped_image,
        area: f.area,
        normal: f.normal,
        centroid: std::array::from_fn(|a| {
            g.cells()[f.left as usize].generator.position[a] + f.centroid_offset[a]
        }),
    }
}

impl Surfaces {
    pub(super) fn shared(support: Arc<SupportedGeometry3>, audit: bool) -> Self {
        let accessed = audit.then(|| {
            (0..support.geometry().face_count().div_ceil(64))
                .map(|_| AtomicU64::new(0))
                .collect()
        });
        Self::Shared {
            support,
            accessed,
            materialized: OnceLock::new(),
        }
    }

    pub(super) fn len(&self) -> usize {
        match self {
            Self::Stored(rows) => rows.len(),
            Self::Shared { support, .. } => support.geometry().face_count(),
        }
    }

    pub(super) fn endpoints(&self, j: usize) -> FaceEndpoints3 {
        match self {
            Self::Stored(rows) => {
                let f = &rows[j];
                FaceEndpoints3 {
                    left: f.left,
                    right: f.right,
                    right_image: f.right_image,
                }
            }
            Self::Shared { support, .. } => support.geometry().face_endpoints_at(j),
        }
    }

    pub(super) fn metric(&self, j: usize) -> OperatorFace3 {
        match self {
            Self::Stored(rows) => rows[j],
            Self::Shared { support, .. } => project(support.geometry(), j),
        }
    }

    pub(super) fn local(&self, j: usize) -> Option<OperatorFace3> {
        match self {
            Self::Stored(rows) => rows.get(j).copied(),
            Self::Shared { support, .. } => {
                let g = support.geometry();
                Some(from_row(g, g.metric_row(j, false).ok()?.as_ref()))
            }
        }
    }

    pub(super) fn read(&self, j: usize) -> OperatorFace3 {
        // A direct public request outside the operator cut keeps its
        // original value. The packed constructor checks all retained fans.
        let row = self.local(j).unwrap_or_else(|| self.metric(j));
        if let Self::Shared {
            accessed: Some(bits),
            ..
        } = self
        {
            bits[j / 64].fetch_or(1 << (j % 64), Ordering::Relaxed);
        }
        row
    }

    pub(super) fn slice(&self) -> &[OperatorFace3] {
        match self {
            Self::Stored(rows) => rows,
            Self::Shared { materialized, .. } => {
                materialized.get_or_init(|| (0..self.len()).map(|j| self.read(j)).collect())
            }
        }
    }

    pub(super) fn storage(&self) -> [usize; 5] {
        let (slots, shared, used) = match self {
            Self::Stored(rows) => (rows.capacity(), 0, 0),
            Self::Shared {
                accessed,
                materialized,
                ..
            } => (
                materialized.get().map_or(0, Vec::capacity),
                1,
                accessed
                    .iter()
                    .flat_map(|words| words.iter())
                    .map(|x| x.load(Ordering::Relaxed).count_ones() as usize)
                    .sum(),
            ),
        };
        [
            self.len(),
            slots,
            std::mem::size_of::<OperatorFace3>(),
            shared,
            used,
        ]
    }
}
