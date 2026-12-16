//! Static curl coefficients at a verified synchronization point.
//! Only the velocity changes before the first rates of the next trial.
//! An opening retry borrows the same local operator. The first accepted
//! tick drops this cache together with the old closing cut.
use super::*;

pub(in super::super) struct Retained {
    support: Arc<SupportedGeometry3>,
    ids: Vec<usize>,
    rows: Coefficients,
    transpose: Coefficients,
    diagonal: Vec<Vec3>,
    scales: Option<Vec<f64>>,
    method: InductionCorrection3,
    require_true_residual: bool,
}

impl Retained {
    pub(in super::super) fn capture(epoch: &Epoch, ids: &[usize]) -> Result<Self> {
        Self::select(&epoch.screen, &epoch.support, ids)
    }

    fn select(
        screen: &ScreenedCurl,
        support: &Arc<SupportedGeometry3>,
        ids: &[usize],
    ) -> Result<Self> {
        let n = support.geometry().cells().len();
        if screen.restricted.is_some()
            || screen.pending.is_some()
            || screen.uses_fourier()
            || screen.rows.len() != n
            || screen.transpose.len() != n
            || screen.diagonal.len() != n
            || ids.last().is_some_and(|&i| i >= n)
            || ids.windows(2).any(|p| p[0] >= p[1])
        {
            return Err("invalid static projection cut".into());
        }
        let restrict = |all: &Coefficients| -> Coefficients {
            let mut selected = vec![Vec::new(); n];
            for &i in ids {
                selected[i].clone_from(&all[i]);
            }
            selected.into()
        };
        Ok(Self {
            support: Arc::clone(support),
            ids: ids.to_vec(),
            rows: restrict(&screen.rows),
            transpose: restrict(&screen.transpose),
            diagonal: ids.iter().map(|&i| screen.diagonal[i]).collect(),
            scales: screen.screen_scales.clone(),
            method: screen.method,
            require_true_residual: screen.require_true_residual,
        })
    }

    pub(in super::super) fn open(
        &self,
        support: &SupportedGeometry3,
        ids: &[usize],
        method: InductionCorrection3,
    ) -> Result<ScreenedCurl> {
        // Keep a strong reference until the successful handoff. Equal
        // sizes and cell ordinals alone cannot identify a moving geometry.
        if !std::ptr::eq(self.support.as_ref(), support) || ids != self.ids || method != self.method
        {
            return Err("changed Lloyd projection geometry, cut or correction".into());
        }
        let mut diagonal = vec![[0.; 3]; self.rows.len()];
        for (&i, &d) in ids.iter().zip(&self.diagonal) {
            diagonal[i] = d;
        }
        Ok(ScreenedCurl {
            restricted: Some(ids.to_vec()),
            pending: None,
            rows: Arc::clone(&self.rows),
            transpose: Arc::clone(&self.transpose),
            volumes: support
                .geometry()
                .cells()
                .iter()
                .map(|c| c.volume)
                .collect(),
            diagonal,
            screen_scales: self.scales.clone(),
            periodic: None,
            method,
            require_true_residual: self.require_true_residual,
        })
    }
}

impl ScreenedCurl {
    /// Retained row and transpose entries, remote transpose entries and
    /// distinct remote sources. Include structural zeros in all counts.
    pub(in super::super) fn opening_inventory(&self, owners: &[usize], rank: usize) -> [usize; 4] {
        let mut peers = std::collections::BTreeSet::new();
        let mut remote = 0;
        for &(i, _) in self.transpose.iter().flatten() {
            if owners[i] != rank {
                remote += 1;
                peers.insert(owners[i]);
            }
        }
        let (_, rows, columns) = self.storage();
        [rows, columns, remote, peers.len()]
    }
}

#[cfg(test)]
mod tests {
    use super::super::tests::shuffled_geometry;
    use super::*;

    #[test]
    fn retained_projection_preserves_the_cut_but_never_crosses_epochs() -> Result<()> {
        let support = Arc::new(shuffled_geometry(4));
        let next = shuffled_geometry(4);
        let full = SharedFaceCurl3::from_validated(support.geometry())?;
        let method = InductionCorrection3::Screened;
        let reference = ScreenedCurl::new(&full, method)?;
        let ids = [1, 3, 5, 6, 8];
        let saved = Retained::select(&reference, &support, &ids)?;
        let a = saved.open(&support, &ids, method)?;
        let retry = saved.open(&support, &ids, method)?;
        assert!(Arc::ptr_eq(&a.rows, &retry.rows));
        assert!(Arc::ptr_eq(&a.transpose, &retry.transpose));
        for i in 0..reference.rows.len() {
            if ids.contains(&i) {
                assert_eq!(a.rows[i], reference.rows[i]);
                assert_eq!(a.transpose[i], reference.transpose[i]);
                assert_eq!(
                    a.diagonal[i].map(f64::to_bits),
                    reference.diagonal[i].map(f64::to_bits)
                );
            } else {
                assert!(a.rows[i].is_empty() && a.transpose[i].is_empty());
                assert_eq!(a.diagonal[i], [0.; 3]);
            }
        }
        assert!(saved.open(&next, &ids, method).is_err());
        assert!(saved.open(&support, &[1, 3, 5, 6, 9], method).is_err());
        assert!(
            saved
                .open(&support, &ids, InductionCorrection3::MeshScaledResidual)
                .is_err()
        );
        assert!(Retained::select(&reference, &support, &[1, 1]).is_err());
        assert!(Retained::select(&reference, &support, &[64]).is_err());
        assert!(Retained::select(&a, &support, &ids).is_err());
        let idle = Retained::select(&reference, &support, &[])?.open(&support, &[], method)?;
        assert_eq!(idle.storage(), (true, 0, 0));
        Ok(())
    }
}
