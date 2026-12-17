//! Predicted A and phi for a mixed tick on an unchanged incidence graph.
//! Build the same subscriptions on every rank from the parent stencil keys.
//! Never depend on a rank having the current fit for a remote cell.
use super::*;

/// Derive all receiver lists from the canonical graph, including on idle ranks.
pub(super) fn expand(op: &SharedFaceCurl3, previous: &[Vec<usize>]) -> Result<Vec<Vec<usize>>> {
    let mesh = op.mesh();
    if mesh.cells().len() != previous.len() {
        return Err("unmatched potential and gas catalogues".into());
    }
    let mut next = previous.to_vec();
    for f in mesh.face_endpoints() {
        let r = f.right.ok_or("incomplete periodic potential face")?;
        next[f.left].extend_from_slice(&previous[r]);
        next[r].extend_from_slice(&previous[f.left]);
    }
    for ranks in &mut next {
        ranks.sort_unstable();
        ranks.dedup();
    }
    Ok(next)
}

/// A physical curl and its geometric derivative use endpoint fits.
/// Include the centre, even when absent from its own fit, and each
/// gas shadow's own potential and cleaning scalar.
pub(super) fn samples(
    op: &SharedFaceCurl3,
    gas: &HaloPlan,
    targets: &[Vec<usize>],
) -> Result<HaloPlan> {
    let needs = targets.iter().enumerate().flat_map(|(i, ranks)| {
        let samples = std::iter::once(i).chain(op.routing_owners(i));
        samples
            .flat_map(move |j| ranks.iter().map(move |&rank| (j, rank)))
            .chain(gas.receivers(i).iter().map(move |&rank| (i, rank)))
    });
    Ok(HaloPlan::new(gas.owners().to_vec(), needs)?)
}

pub(super) fn subscriptions(op: &SharedFaceCurl3, gas: &HaloPlan) -> Result<HaloPlan> {
    let cells: Vec<_> = gas.owners().iter().map(|&r| vec![r]).collect();
    let donors = expand(op, &cells)?;
    if op.owner_slopes() {
        return samples(op, gas, &donors);
    }
    let slopes = expand(op, &donors)?;
    samples(op, gas, &slopes)
}

impl CellMap {
    pub(super) fn predict_potential(
        &self,
        layout: &dyn Transport,
        op: &SharedFaceCurl3,
        gas: &HaloPlan,
        tick: u32,
        cells: &[CellState3],
        stencil: &mut Stencil,
    ) -> Result<std::time::Duration> {
        let start = std::time::Instant::now();
        let plan = subscriptions(op, gas)?;
        let elapsed = start.elapsed();
        let rows = layout.predict_potential(&plan, &|i| {
            let s = self.slot[i].ok_or("potential requested from non-owner")?;
            let c = cells[s];
            let [x, y, z] = c.potential;
            Ok([i as f64, f64::from(tick), x, y, z, c.phi])
        })?;
        let unpack = (|| -> Result<()> {
            let n = self.owner.len();
            let rank = layout.local_rank();
            let mut slots = vec![usize::MAX; n];
            let mut a = Vec::with_capacity(rows.len());
            let mut phi = Vec::with_capacity(rows.len());
            let mut packet = rows.into_iter();
            for (i, slot) in slots.iter_mut().enumerate() {
                if !plan.wanted(i, rank) {
                    continue;
                }
                let (key, row) = packet.next().ok_or("missing potential prediction")?;
                if key != i
                    || row[0] != i as f64
                    || row[1] != f64::from(tick)
                    || !row.iter().all(|v| v.is_finite())
                {
                    return Err("invalid moving potential predictor".into());
                }
                *slot = a.len();
                a.push([row[2], row[3], row[4]]);
                phi.push([row[5]]);
            }
            if packet.next().is_some()
                || op.targets() != Some(self.global.as_slice())
                || stencil.gas.iter().any(|&i| slots[i] >= a.len())
            {
                return Err("wrong moving potential coverage".into());
            }
            // Verify every indexed limiter and slope access before any
            // rank enters the next collective, including on empty ranks.
            for i in 0..n {
                if op.needs_slope(i) {
                    let fit = op.fit(i)?;
                    if slots[i] >= a.len() || fit.owners.iter().any(|&j| slots[j] >= a.len()) {
                        return Err("missing potential fit sample".into());
                    }
                }
            }
            stencil.potential_slots = Some(slots);
            stencil.a = a;
            stencil.phi = phi;
            Ok(())
        })();
        agreed(layout, unpack)?;
        Ok(elapsed)
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    use moving_mesh::three_d::{Boundary3, Domain3, Generator3, Image3, fit::SampleKey3};

    #[test]
    fn corner_halo_matches_dense_curl_and_omits_distant_samples() -> Result<()> {
        // Permute the IDs so that no geometric neighbourhood is an ID range.
        let sites = (0..512)
            .map(|i| {
                let j = (73 * i) % 512;
                Generator3 {
                    id: SampleKey3::from_words(9, i, Image3::ZERO).owner,
                    position: [j % 8, j / 8 % 8, j / 64].map(|x| (x as f64 + 0.5) / 8.),
                    winding: Image3::ZERO,
                }
            })
            .collect::<Vec<_>>();
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let product = HalfSpaceOracle3::try_supported_product(domain, &sites)?.unwrap();
        let geometry = product.geometry();
        let full = SharedFaceCurl3::from_validated(geometry)?;
        let cut = SharedFaceCurl3::for_cells(
            full.mesh().clone(),
            geometry,
            &full,
            &[0],
            &[9],
            None,
            false,
        )?;
        let n = sites.len();
        let mut owners = vec![1; n];
        owners[0] = 0;
        let gas = HaloPlan::new(owners, [(27, 2), (27, 2), (9, 0)])?;
        let plan = subscriptions(&cut, &gas)?;
        plan.validate(4)?;
        let selected = |rank| (0..n).filter(|&i| plan.wanted(i, rank)).collect::<Vec<_>>();
        assert_eq!(selected(2), [27]);
        assert!(selected(3).is_empty());
        let local = selected(0);
        assert!(local.len() < n && local.contains(&9));
        inputs::check_corner(&cut, &gas, &local)?;
        let input: Vec<_> = sites
            .iter()
            .map(|s| s.position.map(|x| (x * 3.1).cos()))
            .collect();
        let rows: Vec<_> = local.iter().map(|&i| input[i]).collect();
        let mut slots = vec![usize::MAX; n];
        for (k, &i) in local.iter().enumerate() {
            slots[i] = k;
        }
        for i in 0..n {
            if cut.needs_slope(i) {
                assert!(slots[i] < rows.len());
                assert!(cut.fit(i)?.owners.iter().all(|&j| slots[j] < rows.len()));
            }
        }
        assert_eq!(
            cut.partial_field(&[0], &slots, &rows)?,
            [full.apply(&input)?[0]]
        );
        slots[cut.routing_owners(0).next().unwrap()] = usize::MAX;
        assert!(cut.partial_field(&[0], &slots, &rows).is_err());
        Ok(())
    }
}
