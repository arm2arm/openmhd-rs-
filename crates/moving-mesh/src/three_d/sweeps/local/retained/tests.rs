use super::{routes::Routes, *};
use crate::three_d::{Boundary3, Generator3, HalfSpaceOracle3, Image3, prescribed_motion_rates3};
use galaxy_types::{CellId, EntityId};
use std::collections::BTreeMap;
use std::num::NonZeroUsize;

type TestResult<T = ()> = Result<T, Box<dyn std::error::Error + Send + Sync>>;

struct Replay(usize);
impl Layout for Replay {
    fn rank(&self) -> usize {
        self.0
    }
    fn ranks(&self) -> NonZeroUsize {
        NonZeroUsize::new(3).unwrap()
    }
    fn packets<F>(&self, owners: &[usize], compute: F) -> Result<Vec<Vec<u8>>, String>
    where
        F: Fn(usize) -> Result<Vec<u8>, String> + Send + Sync,
    {
        (0..owners.len()).map(compute).collect()
    }
}

// Periodic product with repeated neighbours, non-simple vertices, signed
// winding and permanent IDs too large to represent in a floating point row.
fn sites() -> (Domain3, Vec<Generator3>) {
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary: Boundary3::Periodic,
    };
    let sites = (0..8u64)
        .map(|i| Generator3 {
            id: CellId::new(EntityId::new(u64::MAX - 5, (1 << 61) + i)),
            position: std::array::from_fn(|k| 0.25 + 0.5 * ((i >> k) & 1) as f64),
            winding: Image3([(i % 2) as i64, -1, 0]),
        })
        .collect();
    (domain, sites)
}

fn velocities(sites: &[Generator3]) -> BTreeMap<CellId, Vec3> {
    sites.iter().map(|g| (g.id, [0.125, -0.25, 0.5])).collect()
}

#[test]
fn retained_endpoint_rejects_another_epoch_or_incomplete_incidence() -> TestResult {
    let (domain, sites) = sites();
    let w = velocities(&sites);
    let all = HalfSpaceOracle3::build_supported_periodic(domain, &sites)?;
    let rates = prescribed_motion_rates3(all.geometry(), &w, [0.; 3])?;
    let other = HalfSpaceOracle3::build_supported_periodic(domain, &sites)?;
    let owners = [0; 8];
    assert!(RetainedSweep3::capture(&other, &rates, &owners, 0, true).is_err());
    let mut previous = RetainedSweep3::capture(&all, &rates, &owners, 0, true)?;
    let end = Endpoint::from_epoch(all.geometry(), &rates, &owners, 0)?;
    previous.previous(&all, &end, 0)?;
    assert!(previous.measure(0, 1).is_err());
    assert!(previous.previous(&all, &end, 1).is_err());
    previous.faces[0].identity[55] ^= 1;
    assert!(previous.previous(&all, &end, 0).is_err());
    previous.faces[0].identity[55] ^= 1;
    // Alter just a lifted image word, preserving the real cell and face IDs.
    *previous.faces[0].identity.last_mut().unwrap() ^= 1;
    assert!(previous.previous(&all, &end, 0).is_err());
    previous.faces.remove(0);
    assert!(previous.previous(&all, &end, 0).is_err());
    Ok(())
}

#[test]
fn new_subscribers_check_exact_lifted_vertices_and_reject_bad_routes() -> TestResult {
    let (domain, sites) = sites();
    let w = velocities(&sites);
    let all = HalfSpaceOracle3::build_supported_periodic(domain, &sites)?;
    let g = all.geometry();
    let rates = prescribed_motion_rates3(g, &w, [0.; 3])?;
    let first: Vec<_> = sites
        .iter()
        .map(|s| usize::from(s.position[0] >= 0.5))
        .collect();
    let second: Vec<_> = sites
        .iter()
        .map(|s| if s.position[1] >= 0.5 { 2 } else { 1 })
        .collect();
    let faces: Vec<_> = g
        .faces()
        .iter()
        .map(|f| [f.left as usize, f.right.unwrap() as usize])
        .collect();
    let build = |cut: &[usize], rank| -> TestResult<_> {
        Ok(HalfSpaceOracle3::build_incident_supported_periodic(
            domain,
            &sites,
            cut,
            &Replay(rank),
            None,
        )?
        .0)
    };
    let mut snapshots = Vec::new();
    for rank in 0..3 {
        let a = build(&first, rank)?;
        let r = prescribed_motion_rates3(a.geometry(), &w, [0.; 3])?;
        let snap = RetainedSweep3::capture(&a, &r, &first, rank, true)?;
        assert_eq!(
            snap.counts(),
            [
                first.iter().filter(|&&s| s == rank).count(),
                a.support_ordinals().unwrap().len()
            ]
        );
        assert!(a.periodic_vertex_supports(g.face_ref(0)?).is_err());
        snapshots.push(snap);
    }
    assert_eq!(snapshots[2].counts(), [0, 0]);
    // Change the cut twice without an intervening drift.
    for (old, next) in [(&first, &second), (&second, &first)] {
        let mut packets = Vec::new();
        let tag = snapshots[0].cut_tag(2, old, next);
        for (rank, snap) in snapshots.iter().enumerate() {
            assert_eq!(snap.cut_tag(2, old, next), tag);
            let plan = Routes::new(snap, 3, faces.iter().copied(), old, next)?;
            packets.push(plan.send(rank, &tag, |j| snap.pack(j))?);
        }
        let mut moved = Vec::new();
        for (rank, snap) in snapshots.iter().enumerate() {
            let plan = Routes::new(snap, 3, faces.iter().copied(), old, next)?;
            let rows = packets.iter().map(|r| r[rank].clone()).collect::<Vec<_>>();
            let received = plan.receive(rank, &tag, &rows)?;
            let changed = snap.transferred(&plan, next, tag, received.clone())?;
            let reference = RetainedSweep3::capture(&all, &rates, next, rank, true)?;
            assert_eq!(changed.cells, reference.cells);
            assert_eq!(changed.faces, reference.faces);
            let full = Endpoint::from_epoch(g, &rates, next, rank)?;
            changed.previous(&all, &full, rank)?;
            let after = build(next, rank)?;
            let new = prescribed_motion_rates3(after.geometry(), &w, [0.; 3])?;
            let sparse = Endpoint::from_epoch(after.geometry(), &new, next, rank)?;
            changed.previous(&after, &sparse, rank)?;
            if old == &first && rank == 2 {
                assert!(!rows[0].is_empty() && !rows[1].is_empty());
                assert!(
                    plan.receive(rank, &snap.cut_tag(3, old, next), &rows)
                        .is_err()
                );
                assert!(plan.receive(1, &tag, &rows).is_err());
                let mut bad = rows.clone();
                bad.swap(0, 1);
                assert!(plan.receive(rank, &tag, &bad).is_err());
                bad = rows;
                bad[0][70] ^= 1;
                assert!(plan.receive(rank, &tag, &bad).is_err());
                bad[0].clear();
                assert!(plan.receive(rank, &tag, &bad).is_err());
                let mut partial = received.clone();
                partial.remove(&(faces.len() + reference.cells[0].0));
                assert!(snap.transferred(&plan, next, tag, partial).is_err());
                let mut wrong = received;
                let id = reference.faces[0].ordinal;
                *wrong.get_mut(&id).unwrap().last_mut().unwrap() ^= 1;
                let changed = snap.transferred(&plan, next, tag, wrong)?;
                assert!(changed.previous(&after, &sparse, rank).is_err());
            }
            moved.push(changed);
        }
        snapshots = moved;
    }
    assert_eq!(snapshots[2].counts(), [0, 0]);
    Ok(())
}

#[test]
fn streamed_sweep_cut_rejects_idle_disagreement_before_moving_a_volume() -> TestResult {
    use crate::three_d::test_ranks::Rank;
    let (domain, sites) = sites();
    let w = velocities(&sites);
    let all = HalfSpaceOracle3::build_supported_periodic(domain, &sites)?;
    let g = all.geometry();
    let rates = prescribed_motion_rates3(g, &w, [0.; 3])?;
    let first: Vec<_> = sites
        .iter()
        .map(|s| usize::from(s.position[0] >= 0.5))
        .collect();
    let second: Vec<_> = sites
        .iter()
        .map(|s| if s.position[1] >= 0.5 { 2 } else { 1 })
        .collect();
    let pairs = || {
        g.faces()
            .iter()
            .map(|f| [f.left as usize, f.right.unwrap() as usize])
    };
    let run = |layout: Rank| -> TestResult {
        let rank = layout.rank();
        let mut sample = RetainedSweep3::capture(&all, &rates, &first, rank, true)?;
        let before = sample.generation;
        let check = |s: &RetainedSweep3, cut: &[usize]| -> TestResult {
            let expected = RetainedSweep3::capture(&all, &rates, cut, rank, true)?;
            assert_eq!(s.cells, expected.cells);
            assert_eq!(s.faces, expected.faces);
            Ok(())
        };
        // Rank two starts empty. Neither its old incidence list nor its
        // cell count can detect a forged off-rank endpoint by itself.
        for change in 0..3 {
            let damaged = pairs().enumerate().filter_map(|(j, mut pair)| {
                if rank == 2 && j == 0 {
                    match change {
                        0 => return None,
                        1 => pair[0] = first.len(),
                        _ => pair[0] = (pair[0] + 1) % first.len(),
                    }
                }
                Some(pair)
            });
            assert!(
                sample
                    .migrate_streamed(&layout, 2, damaged, &first, &second)
                    .is_err()
            );
            assert_eq!(sample.generation, before);
            check(&sample, &first)?;
        }
        let seen = std::cell::Cell::new(0);
        sample.migrate_streamed(
            &layout,
            2,
            pairs().inspect(|_| seen.set(seen.get() + 1)),
            &first,
            &second,
        )?;
        assert_eq!(seen.get(), g.faces().len());
        check(&sample, &second)?;
        sample.migrate_streamed(&layout, 2, pairs(), &second, &second)?;
        check(&sample, &second)?;
        sample.migrate_streamed(&layout, 2, pairs(), &second, &first)?;
        check(&sample, &first)
    };
    std::thread::scope(|scope| {
        let tasks: Vec<_> = Rank::network(3)
            .into_iter()
            .map(|rank| scope.spawn(move || run(rank)))
            .collect();
        for t in tasks {
            t.join().unwrap()?;
        }
        Ok(())
    })
}
