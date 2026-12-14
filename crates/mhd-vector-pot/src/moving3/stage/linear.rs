//! Cell-centred linear and face-centred transport fits for one moving stage.
//! Only the owner computes induction. Gas reconstruction can be delegated
//! independently, so it also needs both endpoints of each assigned solve.
use super::*;

pub(in super::super) struct LinearFits {
    rows: Vec<CellFits>,
    slots: Option<Vec<usize>>,
}

impl LinearFits {
    pub(in super::super) fn build(
        mesh: &OperatorMesh3,
        local: Option<(&[usize], &[usize])>,
    ) -> Result<Self> {
        let n = mesh.cells().len();
        let Some((owned, endpoints)) = local else {
            let rows = parallel::map(n, |i| CellFits::build(mesh, i))
                .into_iter()
                .collect::<Result<_>>()?;
            return Ok(Self { rows, slots: None });
        };
        // Deduplicate work, never repeated samples from different images.
        let mut slots = vec![usize::MAX; n];
        let mut selected = Vec::new();
        for list in [owned, endpoints] {
            if list.last().is_some_and(|&i| i >= n) || list.windows(2).any(|p| p[0] >= p[1]) {
                return Err("invalid moving linear fit owners".into());
            }
            for &i in list {
                if slots[i] == usize::MAX {
                    slots[i] = selected.len();
                    selected.push(i);
                }
            }
        }
        let rows = parallel::map(selected.len(), |k| CellFits::build(mesh, selected[k]))
            .into_iter()
            .collect::<Result<_>>()?;
        Ok(Self {
            rows,
            slots: Some(slots),
        })
    }

    pub(in super::super) fn fit(&self, i: usize) -> Result<&CellFits> {
        let slot = match &self.slots {
            Some(slots) => *slots.get(i).ok_or("linear fit outside moving mesh")?,
            None => i,
        };
        self.rows
            .get(slot)
            .ok_or_else(|| "missing moving linear fit".into())
    }

    pub(in super::super) fn full(&self) -> Result<&[CellFits]> {
        if self.slots.is_some() {
            return Err("full reconstruction requires complete linear fits".into());
        }
        Ok(&self.rows)
    }

    pub(in super::super) fn len(&self) -> usize {
        self.rows.len()
    }

    pub(in super::super) fn restricted(&self) -> bool {
        self.slots.is_some()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::BTreeSet;

    fn periodic(sites: &[Generator3]) -> Result<OperatorMesh3> {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let g = HalfSpaceOracle3::build_supported_periodic(domain, sites)?;
        Ok(OperatorMesh3::from_validated(g.geometry())?)
    }

    #[test]
    fn union_preserves_both_fits_and_the_complete_halo() -> Result<()> {
        let sites = crate::moving3::tests::cubic_jitter_sites();
        let mesh = periodic(&sites)?;
        let full = LinearFits::build(&mesh, None)?;
        assert_eq!(full.full()?.len(), sites.len());
        let local = LinearFits::build(&mesh, Some((&[2, 4], &[0, 4, 6])))?;
        assert_eq!(local.len(), 4);
        assert!(local.full().is_err());
        for i in 0..sites.len() {
            let dense = full.fit(i)?;
            let halo = mesh
                .incidences(i)
                .iter()
                .map(|&(j, forward)| side(&mesh, i, j, forward).0)
                .collect::<BTreeSet<_>>();
            assert_eq!(dense.linear.rings, 1);
            assert_eq!(halo, dense.linear.owners.iter().copied().collect());
            if ![0, 2, 4, 6].contains(&i) {
                assert!(local.fit(i).is_err());
                continue;
            }
            let selected = local.fit(i)?;
            assert_eq!(dense.samples, selected.samples);
            assert_eq!(dense.linear.owners, selected.linear.owners);
            assert_eq!(
                dense.linear.fit.coefficients(),
                selected.linear.fit.coefficients()
            );
            assert_eq!(dense.faces.coefficients(), selected.faces.coefficients());
        }
        Ok(())
    }

    #[test]
    fn empty_rank_and_repeated_periodic_images() -> Result<()> {
        let sites = (0..8)
            .map(|i| Generator3 {
                id: SampleKey3::from_words(9, i, Image3::ZERO).owner,
                position: [i % 2, (i / 2) % 2, i / 4].map(|j| (j as f64 + 0.5) / 2.),
                winding: Image3::ZERO,
            })
            .collect::<Vec<_>>();
        let mesh = periodic(&sites)?;
        let empty = LinearFits::build(&mesh, Some((&[], &[])))?;
        assert_eq!(empty.len(), 0);
        assert!(empty.fit(0).is_err());
        assert!(empty.full().is_err());
        let producer = LinearFits::build(&mesh, Some((&[], &[0])))?;
        let linear = &producer.fit(0)?.linear;
        assert_eq!(linear.owners.len(), 6);
        assert_eq!(linear.owners.iter().collect::<BTreeSet<_>>().len(), 3);
        assert!(producer.fit(1).is_err());
        assert!(producer.fit(sites.len()).is_err());
        assert!(LinearFits::build(&mesh, Some((&[1, 0], &[]))).is_err());
        assert!(LinearFits::build(&mesh, Some((&[], &[2, 2]))).is_err());
        assert!(LinearFits::build(&mesh, Some((&[], &[sites.len()]))).is_err());
        Ok(())
    }
}
