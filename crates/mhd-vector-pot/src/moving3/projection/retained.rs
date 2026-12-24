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
        if epoch.magnetic.synchronized_rows().is_some() && epoch.fits.restricted() {
            return Self::from_owned(&epoch.screen, &epoch.support, ids);
        }
        Self::select(&epoch.screen, &epoch.support, ids)
    }

    // A restricted intermediate solve cannot become a synchronized
    // parent. Only the closing path above can transfer these arrays.
    fn from_owned(
        screen: &ScreenedCurl,
        support: &Arc<SupportedGeometry3>,
        ids: &[usize],
    ) -> Result<Self> {
        let n = support.geometry().cells().len();
        if screen.restricted.as_deref() != Some(ids)
            || screen.pending.is_some()
            || screen.uses_fourier()
            || screen.rows.len() != n
            || screen.transpose.len() != n
            || screen.diagonal.len() != n
            || ids.last().is_some_and(|&i| i >= n)
            || ids.windows(2).any(|p| p[0] >= p[1])
        {
            return Err("unmatched closing projection owners".into());
        }
        let mut selected = ids.iter().copied().peekable();
        for i in 0..n {
            if selected.next_if_eq(&i).is_none()
                && (!screen.rows[i].is_empty()
                    || !screen.transpose[i].is_empty()
                    || screen.diagonal[i] != [0.; 3])
            {
                return Err("foreign entry in closing projection".into());
            }
        }
        Ok(Self {
            support: Arc::clone(support),
            ids: ids.to_vec(),
            rows: Arc::clone(&screen.rows),
            transpose: Arc::clone(&screen.transpose),
            diagonal: ids.iter().map(|&i| screen.diagonal[i]).collect(),
            scales: screen.screen_scales.clone(),
            method: screen.method,
            require_true_residual: screen.require_true_residual,
        })
    }

    /// Audit the coefficients actually handed to the next mixed opening.
    /// Include structural zeros, source order and exact binary64 bits.
    pub(in super::super) fn fingerprint(&self) -> [u8; 32] {
        let mut hash = mhd_io::digest(&[b"lloyd-projection-cut-v1"]);
        for (&i, diag) in self.ids.iter().zip(&self.diagonal) {
            let mut row = mhd_io::Encoder::new();
            row.usize(i);
            row.floats(diag);
            if let Some(scales) = &self.scales {
                row.float(scales[i]);
            }
            for side in [&self.rows[i], &self.transpose[i]] {
                row.usize(side.len());
                for (j, g) in side {
                    row.usize(*j);
                    row.floats(g);
                }
            }
            hash = mhd_io::digest(&[&hash, &row.finish()]);
        }
        hash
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
            divided: None,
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
            one_pass: Arc::default(),
            team: Arc::default(),
        })
    }
}

impl ScreenedCurl {
    /// The closing clock has no projected midpoint. Check the same global
    /// diagonal bound here that the partitioned solve checks on other ticks.
    pub(in super::super) fn check_closing_cut(
        &self,
        layout: &dyn stage::routing::Transport,
        owners: &[usize],
    ) -> Result<()> {
        let rank = layout.local_rank();
        let valid = self.pending.is_none()
            && !self.uses_fourier()
            && self.diagonal.len() == owners.len()
            && self.restricted.as_ref().is_some_and(|ids| {
                ids.iter()
                    .copied()
                    .eq((0..owners.len()).filter(|&i| owners[i] == rank))
            });
        layout.agree_bytes(&[u8::from(valid)])?;
        if !valid {
            return Err("unmatched closing projection cut".into());
        }
        distributed::check_scale(layout, &self.diagonal)
    }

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
    fn closing_projection_matches_dense_rows_transposes_and_idle_cuts() -> Result<()> {
        let cube = shuffled_geometry(4);
        let irregular = HalfSpaceOracle3::build_supported_periodic(
            cube.geometry().domain(),
            &crate::moving3::tests::cubic_jitter_sites(),
        )?;
        for (geometry, method) in [
            (cube, InductionCorrection3::Screened),
            (irregular, InductionCorrection3::MeshScaledResidual),
        ] {
            let support = Arc::new(geometry);
            let full = SharedFaceCurl3::from_validated(support.geometry())?;
            let n = full.mesh().cells().len();
            let reference = ScreenedCurl::new(&full, method)?;
            let mut retained = [0; 2];
            for rank in 0..4 {
                let ids = (0..n).filter(|&i| i % 3 == rank).collect::<Vec<_>>();
                let local = ScreenedCurl::assemble(&full, method, Some(&ids))?;
                let expected = Retained::select(&reference, &support, &ids)?;
                let saved = Retained::from_owned(&local, &support, &ids)?;
                assert_eq!(saved.fingerprint(), expected.fingerprint());
                assert!(Arc::ptr_eq(&saved.rows, &local.rows));
                assert!(Arc::ptr_eq(&saved.transpose, &local.transpose));
                let (_, rows, columns) = saved.open(&support, &ids, method)?.storage();
                retained[0] += rows;
                retained[1] += columns;
                assert!(Retained::from_owned(&reference, &support, &ids).is_err());
                if !ids.is_empty() {
                    assert!(Retained::from_owned(&local, &support, &ids[1..]).is_err());
                } else {
                    assert_eq!([rows, columns], [0, 0]);
                }
            }
            let (_, rows, columns) = reference.storage();
            assert_eq!(retained, [rows, columns]);
        }
        Ok(())
    }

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
