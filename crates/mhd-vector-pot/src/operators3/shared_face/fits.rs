//! Quadratic fits of all cells, or of those a process has asked for.
use super::*;
use moving_mesh::{parallel::peers, three_d::operator_mesh::MetricIndex3};
use std::{ops::Range, sync::OnceLock};

type Fitted = Result<Box<MeshFit3>, FitError3>;

// One value exists per operator, so its size does not matter.
#[allow(clippy::large_enum_variant)]
pub(super) enum Fits {
    Complete(Arc<[MeshFit3]>),
    /// Peers share the values derived from fits instead of the fits. Each one
    /// builds the fits of its own cells and their neighbours on first use.
    OnDemand {
        metric: Option<MetricIndex3>,
        cells: Vec<OnceLock<Fitted>>,
        complete: OnceLock<Vec<MeshFit3>>,
    },
}

impl Fits {
    pub(super) fn build(
        mesh: &OperatorMesh3,
        radius: Option<MetricRadius3>,
    ) -> Result<Self, FitError3> {
        let metric = radius.map(|r| MetricIndex3::new(mesh, r)).transpose()?;
        let count = mesh.cell_count();
        if peers::current().is_some_and(|p| p.size() > 1) {
            return Ok(Self::OnDemand {
                metric,
                cells: (0..count).map(|_| OnceLock::new()).collect(),
                complete: OnceLock::new(),
            });
        }
        let one = |i| fit(mesh, metric.as_ref(), i);
        let fits = parallel::map_indexed(count, std::num::NonZeroUsize::MIN, one);
        Ok(Self::Complete(fits.into_iter().collect::<Result<_, _>>()?))
    }

    pub(super) fn len(&self) -> usize {
        match self {
            Self::Complete(fits) => fits.len(),
            Self::OnDemand { cells, .. } => cells.len(),
        }
    }

    /// Entry `slot`. On demand the slots are the cells of `mesh`.
    pub(super) fn get(&self, mesh: &OperatorMesh3, slot: usize) -> Result<&MeshFit3, FitError3> {
        match self {
            Self::Complete(fits) => fits.get(slot).ok_or(FitError3::InvalidSample),
            Self::OnDemand { metric, cells, .. } => cells
                .get(slot)
                .ok_or(FitError3::InvalidSample)?
                // One fit does not enter the thread team, so a waiting
                // member never holds the cell it waits for.
                .get_or_init(|| fit(mesh, metric.as_ref(), slot).map(Box::new))
                .as_deref()
                .map_err(|&error| error),
        }
    }

    /// The fits of all cells. On demand this builds and keeps every one.
    pub(super) fn all(&self, mesh: &OperatorMesh3) -> Result<&[MeshFit3], FitError3> {
        match self {
            Self::Complete(fits) => Ok(fits),
            Self::OnDemand {
                metric, complete, ..
            } => {
                if let Some(fits) = complete.get() {
                    return Ok(fits);
                }
                let one = |i| fit(mesh, metric.as_ref(), i);
                let fits =
                    parallel::map_indexed(mesh.cell_count(), std::num::NonZeroUsize::MIN, one)
                        .into_iter()
                        .collect::<Result<_, _>>()?;
                Ok(complete.get_or_init(|| fits))
            }
        }
    }

    #[cfg(test)]
    pub(super) fn complete(&mut self) -> &mut Arc<[MeshFit3]> {
        match self {
            Self::Complete(fits) => fits,
            Self::OnDemand { .. } => panic!("fits on demand"),
        }
    }

    pub(super) fn on_demand(&self) -> bool {
        matches!(self, Self::OnDemand { .. })
    }
}

fn fit(
    mesh: &OperatorMesh3,
    metric: Option<&MetricIndex3>,
    i: usize,
) -> Result<MeshFit3, FitError3> {
    match metric {
        Some(metric) => metric.fit(mesh, i),
        None => mesh.fit(i, FitOrder3::Quadratic),
    }
}

impl SharedFaceCurl3 {
    /// Whether peers build only the fits they use. Values derived from the
    /// fits of all cells then have to be shared.
    pub(crate) fn on_demand(&self) -> bool {
        self.fits.on_demand()
    }

    /// The curl of the cells in `own`, with the sums of
    /// [`accumulate_face_potential`] in the same face order.
    pub(super) fn curl_of(&self, a: &[Vec3], own: Range<usize>) -> Result<Vec<Vec3>, FitError3> {
        let mesh = &self.mesh;
        let grain = std::num::NonZeroUsize::new(32).expect("positive");
        let mut slots = vec![usize::MAX; mesh.cell_count()];
        let mut needed = Vec::new();
        for i in own.clone() {
            for &(j, _) in mesh.incidences(i) {
                let ends = mesh.endpoints_at(j);
                let right = ends.right.ok_or(FitError3::UnsupportedBoundary)?;
                for end in [ends.left, right] {
                    if slots[end] == usize::MAX {
                        slots[end] = needed.len();
                        needed.push(end);
                    }
                }
            }
        }
        let jets = parallel::map_indexed(needed.len(), grain, |k| self.jet(needed[k], |j| a[j]))
            .into_iter()
            .collect::<Result<Vec<_>, _>>()?;
        parallel::map_indexed(own.len(), grain, |k| {
            let i = own.start + k;
            let mut sum = [0.; 3];
            for &(j, forward) in mesh.incidences(i) {
                let f = &mesh.face_at(j);
                if f.right == Some(f.left) {
                    continue;
                }
                let value = self.face_value(f, &self.covariances[j], |i| jets[slots[i]]);
                let flux = cross(f.normal.map(|n| n * f.area), value);
                for (x, term) in sum.iter_mut().zip(flux) {
                    if forward {
                        *x += term;
                    } else {
                        *x -= term;
                    }
                }
            }
            let sum = sum.map(|x| x / mesh.cell_at(i).volume);
            if finite(&[sum]) {
                Ok(sum)
            } else {
                Err(FitError3::NonFinite)
            }
        })
        .into_iter()
        .collect()
    }
}
