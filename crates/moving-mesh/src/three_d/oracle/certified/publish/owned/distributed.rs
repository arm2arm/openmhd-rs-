//! Exercise the real discovery, pairing, block exchange and moment delivery
//! with three independent rank threads. An empty cell rank still produces fluxes.
use super::*;
use crate::three_d::test_ranks::Rank;

struct DamagedExport<'a>(&'a Rank, u8);

impl mhd_parallel::layout::Exchange for DamagedExport<'_> {
    fn rank_count(&self) -> std::num::NonZeroUsize {
        mhd_parallel::layout::Layout::ranks(self.0)
    }

    fn agree_bytes(&self, bytes: &[u8]) -> Wire<()> {
        mhd_parallel::layout::Layout::agree(self.0, bytes)
    }

    fn exchange(
        &self,
        owners: &[usize],
        compute: &(dyn Fn(usize) -> Wire<Vec<u8>> + Send + Sync),
    ) -> Wire<Vec<Vec<u8>>> {
        let mut packets = mhd_parallel::layout::Layout::packets(self.0, owners, compute)?;
        // Change just the idle receiver. Correct ranks must not publish
        // their independently successful candidates before its rejection.
        if self.0.id == 2 {
            let p = &mut packets[0];
            match self.1 {
                0 => p[16] ^= 1,                // wrong generation
                1 => p.copy_within(48..56, 96), // repeated face
                2 => p.truncate(p.len() - 48),  // missing face
                3 => p[56] ^= 1,                // finite area change
                4 => {
                    packets.pop();
                }
                _ => unreachable!(),
            }
        }
        Ok(packets)
    }
}

#[test]
fn routed_metrics_preserve_ordered_closure_and_exact_export() -> Wire<()> {
    exercise_routes(false, false)
}

#[test]
fn distributed_surfaces_reject_partial_publication_and_rebuild_exactly() -> Wire<()> {
    exercise_routes(true, false)
}

#[test]
fn compact_publication_preserves_dense_flux_and_idle_routes() -> Wire<()> {
    exercise_routes(true, true)
}

fn exercise_routes(distributed: bool, compact: bool) -> Wire<()> {
    use crate::three_d::operator_mesh::OperatorMesh3;
    use std::sync::Arc;
    let (mut domain, sites) = super::super::super::tests::fixture();
    domain.width = [1.25, 1.5, 1.];
    let start = mesh(HalfSpaceOracle3::build_supported_periodic(domain, &sites))?;
    let path = GeneratorPath3::new(start.geometry());
    let v = sites
        .iter()
        .enumerate()
        .map(|(i, g)| (g.id, [2.73 + i as f64 * 0.0013, -1.915, 0.892]))
        .collect();
    let run = |layout: Rank| -> Wire<()> {
        // Rank zero retains every fan. Rank one has only an assigned flux
        // and its transport neighbours. Rank two only verifies closure.
        let flux = |g: &ValidatedGeometry3, emit: &mut dyn FnMut(usize)| {
            for j in 0..g.face_count() {
                emit(usize::from(j == 0));
            }
            Ok(())
        };
        let (mut cut, cost, audit) = HalfSpaceOracle3::build_local_moment_drift_periodic(
            &path, &v, 1., &[0; 8], &layout, None, &flux,
        )?;
        let expected = cut.geometry().faces().to_vec();
        let n = expected.len();
        let assigned: Vec<_> = (0..n)
            .filter(|&j| usize::from(j == 0) == layout.id)
            .collect();
        assert!(cut.route_owner_faces(&[n]).is_err());
        assert!(cut.route_owner_faces(&[0, 0]).is_err());
        if layout.id == 1 {
            assert!(cut.route_owner_faces(&[]).is_err());
        }
        if layout.id == 2 {
            let old = cut.geometry.faces[0].normal[0];
            cut.geometry.faces[0].normal[0] = f64::from_bits(old.to_bits() ^ 1);
            assert!(cut.route_owner_faces(&[]).is_err());
            cut.geometry.faces[0].normal[0] = old;
        }
        assert_eq!(
            format!("{expected:?}"),
            format!("{:?}", cut.geometry().faces())
        );
        if distributed {
            if layout.id == 2 {
                let j = expected
                    .iter()
                    .position(|f| Some(f.left) != f.right)
                    .unwrap();
                cut.geometry.faces[j].area *= 2.;
                assert!(cut.distribute_owner_faces(&assigned).is_err());
                cut.geometry.faces[j].area = expected[j].area;
            }
            if compact {
                let (staged, actual, report) =
                    HalfSpaceOracle3::build_compact_owner_drift_periodic(
                        &path, &v, 1., &[0; 8], &layout, None, &flux, true,
                    )?;
                assert_eq!(cost, actual);
                assert_eq!(audit.flux_moments, report.flux_moments);
                assert_eq!(audit.publication_storage, None);
                let [patch, extra, entries, projection, _, assigned_slots] =
                    report.publication_storage.unwrap();
                assert!(patch >= report.incident_faces);
                assert_eq!((extra, entries, projection), (0, n, 0));
                assert_eq!(report.deferred_publication.is_some(), layout.id != 0);
                if let Some([all, kept, headers, slots, tile, hash, extra]) =
                    report.deferred_publication
                {
                    assert_eq!(kept, all);
                    assert!(kept >= report.imported_bytes && headers >= size_of::<Vec<u8>>());
                    assert_eq!(slots, sites.len() * size_of::<usize>());
                    assert!(tile > 0 && hash > 0 && extra > 0);
                }
                assert_eq!(assigned_slots, patch.max(report.flux_moments.unwrap()[0]));
                cut = staged;
                assert_eq!(cut.geometry.surface_routing()[8], 0);
                assert!(cut.distribute_owner_faces(&[n]).is_err());
                assert!(cut.distribute_owner_faces(&[0, 0]).is_err());
                if layout.id == 1 {
                    assert!(cut.distribute_owner_faces(&[]).is_err());
                }
                let inspection = cut.geometry.clone();
                assert_eq!(format!("{expected:?}"), format!("{:?}", inspection.faces()));
                assert_eq!(cut.geometry.surface_routing()[8], 0);
            }
            mesh(cut.distribute_owner_faces(&assigned))?;
            assert_eq!(
                cut.geometry.surface_storage()[1],
                cut.geometry.surface_routing()[2]
            );
        } else {
            mesh(cut.route_owner_faces(&assigned))?;
        }
        let support = Arc::new(cut);
        let g = support.geometry();
        let [count, _, full, traces, _, remote, _, _, cached] = g.surface_routing();
        assert_eq!(cached, 0);
        assert_eq!(full + traces + remote, n);
        assert_eq!(count, if layout.id == 0 { 0 } else { n });
        if layout.id == 1 {
            assert!(full == 1 && traces > 0 && remote > 0);
        }
        if layout.id == 2 {
            assert_eq!(remote, n);
        }
        let mut keep = vec![false; sites.len()];
        for (j, f) in expected.iter().enumerate() {
            assert_eq!(g.face_key_at(j), f.key);
            assert_eq!(g.face_ordinal(f.key), Some(j));
            let e = g.face_endpoints_at(j);
            assert_eq!(
                (e.left as u32, e.right.map(|k| k as u32), e.right_image),
                (f.left, f.right, f.right_wrapped_image)
            );
            assert_eq!(g.local_face(j).is_ok(), f.covariance().is_ok());
            if g.local_face(j).is_ok() {
                keep[e.left] = true;
                keep[e.right.unwrap()] = true;
            }
        }
        assert!(g.face(mesh(start.geometry().face_ref(0))?).is_err());
        let read = |i, out: &mut Vec<_>| {
            for (j, f) in expected.iter().enumerate() {
                if f.left as usize == i {
                    out.push((j, true));
                }
                if f.right == Some(i as u32) {
                    out.push((j, false));
                }
            }
            Ok(())
        };
        let op = OperatorMesh3::from_supported_rings(&support, &keep, read)
            .map_err(|e| e.to_string())?;
        assert_eq!(op.face_count(), n);
        if layout.id == 2 {
            assert!(OperatorMesh3::from_supported_rings(&support, &[true; 8], read).is_err());
            assert!(
                OperatorMesh3::from_supported_rings(&support, &keep, |i, out| {
                    read(i, out)?;
                    if i == 0 {
                        out.pop();
                    }
                    Ok(())
                })
                .is_err()
            );
        }
        assert_eq!(g.surface_routing()[8], 0);
        if distributed {
            let key = [42; 32];
            if layout.id != 0 {
                assert_eq!(g.surface_routing()[6], 0);
                let mut invalid = g.clone();
                invalid.cells[0].generator.position[0] = f64::NAN;
                assert!(invalid.try_faces().is_err());
                assert_eq!(invalid.surface_routing()[8], 0);
                let replay = g.clone();
                assert_eq!(format!("{expected:?}"), format!("{:?}", replay.faces()));
                assert_eq!(replay.surface_routing()[8], n);
            }
            for mode in 0..5 {
                let broken = DamagedExport(&layout, mode);
                assert!(
                    g.collect_owner_faces(&broken, layout.id, &[0; 8], &key)
                        .is_err()
                );
                assert_eq!(g.surface_routing()[8], 0);
            }
            let stale = [u8::from(layout.id == 1); 32];
            assert!(
                g.collect_owner_faces(&layout, layout.id, &[0; 8], &stale)
                    .is_err()
            );
            assert_eq!(g.surface_routing()[8], 0);
            g.collect_owner_faces(&layout, layout.id, &[0; 8], &key)?;
            assert_eq!(g.surface_routing()[8], count);
        }
        assert_eq!(format!("{expected:?}"), format!("{:?}", g.faces()));
        assert_eq!(g.surface_routing()[8], count);
        assert!(std::ptr::eq(g.faces(), g.faces()));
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

#[test]
fn single_tile_replay_matches_forced_eager_tiles_and_dense_promotion() -> Wire<()> {
    let (domain, sites) = super::super::super::tests::fixture();
    let start = mesh(HalfSpaceOracle3::build_supported_periodic(domain, &sites))?;
    let path = GeneratorPath3::new(start.geometry());
    let velocities = sites.iter().map(|g| (g.id, [0.; 3])).collect();
    let motion = Drift {
        path: &path,
        velocities: &velocities,
        dt: 0.25,
    };
    let owners = [0, 1, 0, 1, 0, 1, 0, 1];
    let run = |layout: Rank| -> Wire<()> {
        let cut = SupportCut {
            owners: &owners,
            rank: layout.id,
        };
        let epoch = [22; 32];
        let cloud = mesh(IndexedPeriodicFaces3::new(domain, &sites))?;
        let work = cloud.clipping(true);
        let pair = || {
            work.paired(&epoch, &owners, layout.id, &layout, None, true)?
                .ok_or_else(|| String::from("unexpected retry"))
        };
        let (mut eager, cost, before) = pair()?.publish::<LOCAL_MOMENTS, 3>(
            &motion,
            cut,
            &layout,
            None,
            work.length,
            ((8, false), true),
        )?;
        let (mut next, checked, after) = pair()?.publish::<LOCAL_MOMENTS, 8>(
            &motion,
            cut,
            &layout,
            None,
            work.length,
            ((8, false), true),
        )?;
        let n = eager.geometry.face_count();
        assert_eq!(cost, checked);
        assert_eq!(before.deferred_publication, None);
        assert_eq!(
            before.publication_storage.unwrap()[3],
            n - before.incident_faces
        );
        assert_eq!(after.publication_storage.unwrap()[3], 0);
        assert_eq!(
            after.deferred_publication.is_some(),
            n > after.incident_faces
        );
        if let Some([all, kept, ..]) = after.deferred_publication {
            assert_eq!(all > kept, layout.id != 2);
        }
        let jobs = |g: &ValidatedGeometry3, emit: &mut dyn FnMut(usize)| {
            for _ in 0..g.face_count() {
                emit(2);
            }
            Ok(())
        };
        let deliver = |support: &mut SupportedGeometry3| {
            flux::complete(
                &mut support.geometry,
                cut,
                flux::Assignment::Compact(&jobs),
                epoch,
                &layout,
                None,
            )
        };
        assert_eq!(deliver(&mut eager)?, deliver(&mut next)?);
        let assigned: Vec<_> = (0..n).filter(|_| layout.id == 2).collect();
        mesh(eager.distribute_owner_faces(&assigned))?;
        mesh(next.distribute_owner_faces(&assigned))?;
        assert_eq!(
            eager.geometry.surface_routing(),
            next.geometry.surface_routing()
        );
        if layout.id == 2 {
            assert_eq!(next.geometry.surface_routing()[0], 0);
        }
        assert_eq!(
            format!("{:?}", eager.geometry.faces()),
            format!("{:?}", next.geometry.faces())
        );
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
                for j in 0..g.face_count() {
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
            let (mut staged, actual, stats) = HalfSpaceOracle3::build_compact_owner_drift_periodic(
                &path, &v, 1., &owners, &layout, None, &flux, false,
            )?;
            let assigned: Vec<_> = (0..full.geometry.face_count())
                .filter(|j| j % 3 == layout.id)
                .collect();
            assert_eq!(actual, clip);
            assert_eq!(stats.flux_moments, old.flux_moments);
            assert_eq!(staged.geometry.surface_routing()[8], 0);
            mesh(staged.distribute_owner_faces(&assigned))?;
            staged
                .geometry
                .collect_owner_faces(&layout, layout.id, &owners, &[shift as u8; 32])?;
            assert_eq!(
                format!("{:?}", full.geometry.faces()),
                format!("{:?}", staged.geometry.faces())
            );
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
