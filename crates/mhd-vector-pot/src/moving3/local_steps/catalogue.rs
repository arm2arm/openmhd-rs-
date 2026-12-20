//! The accepted first ring is shared with the magnetic operators. The
//! time bins add no endpoint array on this path. Dense schedules remain
//! available for the other stencils and for native serial verification.
use super::*;
use stage::routing::Incident;
#[cfg(test)]
use std::borrow::Cow;

#[derive(Clone)]
pub(super) enum ClockFaces {
    Dense(Vec<[usize; 2]>),
    Shared {
        keys: Arc<StencilKeys3>,
        count: usize,
    },
}

impl std::fmt::Debug for ClockFaces {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_tuple("ClockFaces").field(&self.storage()).finish()
    }
}

impl ClockFaces {
    // Avoid requesting face metrics here. Opening a clock needs only
    // canonical endpoint ordinals, including repeated image pairs.
    fn endpoints(epoch: &Epoch) -> impl ExactSizeIterator<Item = [usize; 2]> + '_ {
        epoch
            .magnetic
            .samples()
            .mesh()
            .face_endpoints()
            .map(|f| [f.left, f.right.expect("periodic MHD face")])
    }

    pub(super) fn dense(epoch: &Epoch) -> Self {
        Self::Dense(Self::endpoints(epoch).collect())
    }

    /// Certify the retained first ring while the opening geometry is live.
    /// The immutable keys then supply every pass of the 2:1 limiter.
    pub(super) fn opening(epoch: &Epoch, keys: &Arc<StencilKeys3>) -> Result<Self> {
        let pairs = Self::endpoints(epoch);
        let count = pairs.len();
        Self::checked(keys, epoch.support.geometry().cells().len(), count, pairs)
    }

    pub(super) fn len(&self) -> usize {
        match self {
            Self::Dense(v) => v.len(),
            Self::Shared { count, .. } => *count,
        }
    }

    pub(super) fn storage(&self) -> [usize; 3] {
        match self {
            Self::Dense(v) => [v.len(), v.len(), v.capacity() * size_of::<[usize; 2]>()],
            Self::Shared { count, .. } => [*count, 0, 0],
        }
    }

    /// Equality includes both cardinality and order. The keys are immutable
    /// for the entire accepted window, independently of cell migrations.
    pub(super) fn share(&self, keys: &Arc<StencilKeys3>, cells: usize) -> Result<Self> {
        if matches!(self, Self::Shared { keys: held, .. } if Arc::ptr_eq(held, keys))
            && keys.has_direct_rows(cells)
        {
            return Ok(self.clone());
        }
        Self::checked(keys, cells, self.len(), self.pairs())
    }

    fn checked(
        keys: &Arc<StencilKeys3>,
        cells: usize,
        count: usize,
        pairs: impl Iterator<Item = [usize; 2]>,
    ) -> Result<Self> {
        if !keys.has_direct_rows(cells) || keys.canonical_pairs().ne(pairs) {
            return Err("first ring does not cover the clock faces in order".into());
        }
        Ok(Self::Shared {
            keys: Arc::clone(keys),
            count,
        })
    }

    pub(super) fn at(&self, stage: &ValidatedGeometry3, j: usize) -> [usize; 2] {
        match self {
            Self::Dense(v) => v[j],
            Self::Shared { .. } => {
                let f = &stage.faces()[j];
                [
                    f.left as usize,
                    f.right.expect("periodic MHD face") as usize,
                ]
            }
        }
    }

    pub(super) fn pairs(&self) -> impl Iterator<Item = [usize; 2]> + Clone + '_ {
        let (dense, keys) = match self {
            Self::Dense(v) => (v.as_slice(), None),
            Self::Shared { keys, .. } => (&[][..], Some(keys.as_ref())),
        };
        dense
            .iter()
            .copied()
            .chain(keys.into_iter().flat_map(StencilKeys3::canonical_pairs))
    }

    pub(super) fn incident(&self, owners: &[usize], rank: usize) -> Result<Incident> {
        match self {
            Self::Dense(v) => Incident::new(v, owners, rank),
            Self::Shared { keys, .. } => {
                Incident::from_faces(keys.canonical_pairs().map(Ok), owners, rank)
            }
        }
    }

    /// Dense reference for comparison with the streamed production order.
    #[cfg(test)]
    pub(super) fn migration(&self) -> Cow<'_, [[usize; 2]]> {
        match self {
            Self::Dense(v) => Cow::Borrowed(v),
            Self::Shared { keys, .. } => Cow::Owned(keys.canonical_pairs().collect()),
        }
    }
}
