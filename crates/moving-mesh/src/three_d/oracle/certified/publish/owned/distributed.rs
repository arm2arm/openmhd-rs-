//! Exercise the real discovery, pairing, block exchange and moment delivery
//! with three independent rank threads. An empty cell rank still produces fluxes.
use super::*;
use crate::three_d::test_ranks::Rank;

#[test]
fn owner_cell_moments_follow_repartition_and_leave_idle_rank_empty() -> Wire<()> {
    let (mut domain, sites) = super::super::super::tests::fixture();
    domain.width = [1.25, 1.5, 1.];
    let start = mesh(HalfSpaceOracle3::build_supported_periodic(domain, &sites))?;
    let path = GeneratorPath3::new(start.geometry());
    let v: BTreeMap<_, _> = sites
        .iter()
        .enumerate()
        .map(|(i, g)| (g.id, [2.73 + i as f64 * 0.0013, -1.915, 0.892]))
        .collect();
    let run = |layout: Rank| -> Wire<()> {
        for shift in 0..3 {
            let owners: Vec<_> = (0..8).map(|i| (usize::from(i >= 3) + shift) % 3).collect();
            let local = owners.iter().filter(|&&r| r == layout.id).count();
            let flux = |g: &ValidatedGeometry3, emit: &mut dyn FnMut(usize)| {
                for j in 0..g.faces().len() {
                    emit(j % 3);
                }
                Ok(())
            };
            let (full, clip, old) = HalfSpaceOracle3::build_streamed_owner_drift_periodic(
                &path, &v, 1., &owners, &layout, None, &flux,
            )?;
            let (cut, checked, new) = HalfSpaceOracle3::build_local_moment_drift_periodic(
                &path, &v, 1., &owners, &layout, None, &flux,
            )?;
            let (a, b) = (full.geometry(), cut.geometry());
            assert_eq!(clip, checked);
            assert_eq!(old.flux_moments, new.flux_moments);
            assert_eq!(old.incidence_storage, new.incidence_storage);
            assert_eq!(old.owner_cell_moments, None);
            assert_eq!(a.cells().len(), owners.len());
            assert_eq!(b.cells().len(), owners.len());
            assert_eq!(format!("{:?}", a.quality()), format!("{:?}", b.quality()));
            assert_eq!(format!("{:?}", a.faces()), format!("{:?}", b.faces()));
            let mut avoided = [0; 2];
            for ((x, y), &r) in a.cells().iter().zip(b.cells()).zip(&owners) {
                let moment = mesh(x.central_second_moment())?;
                let mut encoded = Encoder::new();
                incident::write_tensor(&mut encoded, &moment);
                avoided[usize::from(r != layout.id)] += encoded.finish().len();
                assert!(same_cell(x, y));
                if r == layout.id {
                    assert_eq!(
                        moment.map(|row| row.map(f64::to_bits)),
                        mesh(y.central_second_moment())?.map(|row| row.map(f64::to_bits))
                    );
                    assert!(y.checked_incidences().is_ok());
                } else {
                    assert!(y.central_second_moment().is_err());
                    assert!(y.checked_incidences().is_err());
                }
            }
            assert_eq!(new.owner_cell_moments, Some([local, avoided[0]]));
            assert_eq!(new.published_bytes + avoided[0], old.published_bytes);
            assert_eq!(new.imported_bytes + avoided[1], old.imported_bytes);
        }
        Ok(())
    };
    std::thread::scope(|s| {
        let tasks: Vec<_> = Rank::network(3)
            .into_iter()
            .map(|r| s.spawn(move || run(r)))
            .collect();
        for job in tasks {
            job.join().unwrap()?;
        }
        Ok(())
    })
}
