//! Exact owner/cut comparison frozen in benchmarks/m3/owned-geometry.
use mhd_parallel::peers::{self, Peers};
use moving_mesh::three_d::{owned_fixture::two_rank_sites, *};
use std::collections::BTreeSet;
use std::io::Write;
use std::sync::{Arc, Mutex};

fn all_sites() -> Vec<Generator3> {
    (0..2).flat_map(|r| two_rank_sites(r).1).collect()
}

fn compare(parts: &[OwnedGeometry3], sites: &[Generator3]) -> BTreeSet<FaceKey3> {
    let full =
        HalfSpaceOracle3::build_supported_indexed_periodic(parts[0].domain(), sites).unwrap();
    let g = full.geometry();
    let mut ids = BTreeSet::new();
    let mut producers = BTreeSet::new();
    let (mut sent, mut received) = (0, 0);
    for (r, part) in parts.iter().enumerate() {
        let s = part.stats();
        writeln!(
            std::io::stdout().lock(),
            "GEOMETRY ranks={} rank={r} generation={} {s:?}",
            parts.len(),
            part.generation()
        )
        .unwrap();
        assert_eq!(s.fallbacks, 0);
        assert!(s.peak_sites < sites.len() && s.peak_measures < sites.len());
        assert_eq!(s.owned + s.ghosts, part.cells().len());
        assert_eq!(s.owned, part.owned_cells().count());
        assert_eq!(s.produced_faces, part.produced_faces().count());
        sent += s.site_sent_bytes;
        received += s.site_received_bytes;
        let global = |i: u32| {
            g.cell_by_id(part.cells()[i as usize].generator.id)
                .unwrap()
                .index()
        };
        for (i, c) in part.cells().iter().enumerate() {
            let slot = part.slot(c.generator.id, Image3::ZERO).unwrap();
            assert_eq!(slot.index, i);
            let owner = part.owners()[i];
            let source = &parts[owner];
            let original = source.slot(c.generator.id, Image3::ZERO).unwrap();
            assert_eq!(source.owners()[original.index], owner);
            let reference = &g.cells()[global(i as u32) as usize];
            assert_eq!(c.generator, reference.generator);
            assert_eq!(c.volume.to_bits(), reference.volume.to_bits());
            assert_eq!(
                c.centroid_offset.map(f64::to_bits),
                reference.centroid_offset.map(f64::to_bits)
            );
            assert_eq!(
                c.central_second_moment()
                    .unwrap()
                    .map(|a| a.map(f64::to_bits)),
                reference
                    .central_second_moment()
                    .unwrap()
                    .map(|a| a.map(f64::to_bits))
            );
            assert_eq!(c.surface_area.to_bits(), reference.surface_area.to_bits());
            assert_eq!(
                c.bounding_radius.to_bits(),
                reference.bounding_radius.to_bits()
            );
            assert_eq!(
                c.minimum_generator_face_distance.to_bits(),
                reference.minimum_generator_face_distance.to_bits()
            );
            if owner != r {
                assert!(c.incidences.is_empty());
                continue;
            }
            assert!(ids.insert(c.generator.id));
            assert_eq!(c.incidences.len(), reference.incidences.len());
            for (a, b) in c.incidences.iter().zip(&reference.incidences) {
                assert_eq!(a.sign, b.sign);
                assert_eq!(a.neighbour, b.neighbour);
                assert_eq!(
                    a.chart_translation.map(f64::to_bits),
                    b.chart_translation.map(f64::to_bits)
                );
                let (id, image) = a.neighbour.unwrap();
                assert_eq!(
                    part.cell(part.slot(id, image).unwrap())
                        .unwrap()
                        .generator
                        .id,
                    id
                );
                assert_eq!(
                    part.faces()[a.face as usize].key,
                    g.faces()[b.face as usize].key
                );
            }
        }
        let mut previous = None;
        for (j, f) in part.faces().iter().enumerate() {
            assert!(previous.is_none_or(|key| key < f.key));
            previous = Some(f.key);
            let k = g
                .faces()
                .binary_search_by_key(&f.key, |face| face.key)
                .unwrap();
            let reference = &g.faces()[k];
            let mut mapped = f.clone();
            mapped.left = global(f.left);
            mapped.right = f.right.map(global);
            assert!(mapped.same_metrics(reference));
            assert_eq!(
                mapped
                    .polygon
                    .iter()
                    .map(|v| v.map(f64::to_bits))
                    .collect::<Vec<_>>(),
                reference
                    .polygon
                    .iter()
                    .map(|v| v.map(f64::to_bits))
                    .collect::<Vec<_>>()
            );
            let mut support = part.vertex_supports(j).unwrap().to_vec();
            for p in support.iter_mut().flatten() {
                p.neighbour = global(p.neighbour)
            }
            assert_eq!(
                support,
                full.vertex_supports(g.face_ref(k).unwrap()).unwrap()
            );
        }
        for f in part.produced_faces() {
            assert!(producers.insert(f.key))
        }
    }
    assert_eq!(sent, received);
    assert_eq!(ids.len(), sites.len());
    assert_eq!(producers, g.faces().iter().map(|f| f.key).collect());
    producers
}

fn build(sites: &[Generator3], bounds: &[usize]) -> Vec<OwnedGeometry3> {
    peers::local::run(bounds.len() - 1, |r| {
        let domain = two_rank_sites(0).0;
        OwnedGeometry3::build(
            domain,
            1,
            &sites[bounds[r]..bounds[r + 1]],
            peers::current().unwrap(),
        )
        .unwrap()
    })
}

#[test]
fn eight_way_contacts_seams_and_empty_partition() {
    let sites = all_sites();
    let parts = build(&sites, &[0, 192, 192, 512]);
    assert!(parts[1].cells().is_empty() && parts[1].faces().is_empty());
    assert_eq!(compare(&parts, &sites).len(), 3 * 512);
    for part in parts {
        for (_, c) in part.owned_cells() {
            assert_eq!(c.volume, 1. / 512.);
            assert_eq!(c.centroid_offset, [0.; 3]);
            assert_eq!(c.incidences.len(), 6);
        }
        for (i, f) in part.faces().iter().enumerate() {
            assert_eq!(f.area, 1. / 64.);
            assert!(
                part.vertex_supports(i)
                    .unwrap()
                    .iter()
                    .all(|v| v.len() == 7)
            );
        }
    }
}

#[test]
fn displaced_sites_expand_the_first_certificate() {
    let mut sites = all_sites();
    for (i, g) in sites.iter_mut().enumerate() {
        g.position[0] += if i % 2 == 0 { 1. / 64. } else { -1. / 64. };
        g.position[1] += ((i * 37 % 31) as f64 - 15.) / 16384.;
    }
    let parents = build(&all_sites(), &[0, 128, 256, 384, 512]);
    let parts = peers::local::run(4, |r| {
        let parent = &parents[r];
        let v: Vec<_> = parent
            .owned_cells()
            .zip(&sites[r * 128..(r + 1) * 128])
            .map(|((_, c), end)| std::array::from_fn(|k| end.position[k] - c.generator.position[k]))
            .collect();
        parent.drift(2, &v, 1., peers::current().unwrap()).unwrap()
    });
    assert!(parts.iter().all(|p| p.stats().rounds > 1));
    for (before, after) in parents.iter().zip(&parts) {
        assert!(after.stats().ghosts > before.stats().ghosts);
    }
    compare(&parts, &sites);
}

// Replay a sealed ghost message from the previous geometry, or drop it
// entirely. Leave the communication sequence unchanged on every peer.
struct Fault {
    inner: Arc<dyn Peers>,
    state: Mutex<(usize, Vec<f64>)>,
}
impl Peers for Fault {
    fn rank(&self) -> usize {
        self.inner.rank()
    }
    fn size(&self) -> usize {
        self.inner.size()
    }
    fn exchange(&self, out: Vec<Vec<f64>>, counts: &[usize]) -> Result<Vec<Vec<f64>>, String> {
        let mut incoming = self.inner.exchange(out, counts)?;
        if self.rank() == 0 && incoming[1].get(3).map(|v| v.to_bits()) == Some(0x5541) {
            let mut state = self.state.lock().unwrap();
            match state.0 {
                0 => state.1 = incoming[1].clone(),
                1 => incoming[1].clear(),
                2 => incoming[1].clone_from(&state.1),
                _ => (),
            }
            state.0 += 1;
        }
        Ok(incoming)
    }
}

#[test]
fn topology_change_lost_and_stale_packets_rollback_and_retry() {
    fn velocity(g: &Generator3) -> Vec3 {
        [
            if g.position[1] < 0.5 {
                1. / 512.
            } else {
                -1. / 512.
            },
            0.,
            1. / 8.,
        ]
    }
    let rows = peers::local::run(2, |rank| {
        let p: Arc<dyn Peers> = Arc::new(Fault {
            inner: peers::current().unwrap(),
            state: Mutex::default(),
        });
        let (domain, sites) = two_rank_sites(rank);
        let start = OwnedGeometry3::build(domain, 1, &sites, p.clone()).unwrap();
        let ghost = start
            .cells()
            .iter()
            .zip(start.owners())
            .find(|(_, owner)| **owner != rank)
            .unwrap()
            .0;
        let slot = start.slot(ghost.generator.id, Image3::ZERO).unwrap();
        let v: Vec<_> = sites.iter().map(velocity).collect();
        let mut errors = Vec::new();
        for generation in 2..4 {
            errors.push(start.drift(generation, &v, 1., p.clone()).err());
        }
        let trial = start.drift(4, &v, 1., p.clone()).unwrap();
        let discarded = trial.slot(sites[0].id, Image3::ZERO).unwrap();
        drop(trial);
        let next = start.drift(5, &v, 1., p.clone()).unwrap();
        let back: Vec<_> = v.iter().map(|x| x.map(|u| -u)).collect();
        let restored = next.drift(6, &back, 1., p).unwrap();
        assert!(errors.iter().all(Option::is_some));
        assert!(start.cell(slot).is_ok());
        assert!(matches!(
            next.cell(slot),
            Err(GeometryError3::EpochMismatch)
        ));
        assert!(matches!(
            next.cell(discarded),
            Err(GeometryError3::EpochMismatch)
        ));
        [start, next, restored]
    });
    let [mut start, mut next, mut restored] = std::array::from_fn(|_| Vec::new());
    for [a, b, c] in rows {
        start.push(a);
        next.push(b);
        restored.push(c);
    }
    let mut sites = all_sites();
    let before = compare(&start, &sites);
    let returned = compare(&restored, &sites);
    assert_eq!(returned, before);
    for g in &mut sites {
        let v = velocity(g);
        g.position[0] += v[0];
        g.position[2] += v[2];
        if g.position[2] >= 1. {
            g.position[2] -= 1.;
            g.winding.0[2] += 1;
        }
    }
    let after = compare(&next, &sites);
    // On a fixed cut, decide each birth and death on the producer alone.
    let changes = |old: &[OwnedGeometry3], new: &[OwnedGeometry3]| {
        let mut keys = BTreeSet::new();
        for (a, b) in old.iter().zip(new) {
            for f in b.produced_faces() {
                if a.faces().binary_search_by_key(&f.key, |f| f.key).is_err() {
                    assert!(keys.insert(f.key));
                }
            }
        }
        keys
    };
    let born = changes(&start, &next);
    let retired = changes(&restored, &next);
    assert!(!born.is_empty());
    assert_eq!(born, after.difference(&before).copied().collect());
    assert_eq!(retired, after.difference(&returned).copied().collect());
    assert_eq!(born, retired);
}

#[test]
fn full_halo_and_nonunique_ids_reject_collectively() {
    let sites = all_sites();
    for duplicate in [false, true] {
        let rejected = peers::local::run(2, |rank| {
            let mut local = if rank == 0 {
                sites[..1].to_vec()
            } else {
                sites[1..].to_vec()
            };
            if duplicate && rank == 1 {
                local[0].id = sites[0].id;
            }
            OwnedGeometry3::build(two_rank_sites(rank).0, 1, &local, peers::current().unwrap())
                .is_err()
        });
        assert_eq!(rejected, [true, true]);
    }
}

#[cfg(feature = "large-geometry-budget")]
#[path = "data/c02_owned.rs"]
mod c02;

#[cfg(feature = "large-geometry-budget")]
#[test]
#[ignore = "16 cubed C02 parity, release build"]
fn c02_jitter() {
    let mut reference = Vec::new();
    c02::reference(&mut reference).unwrap();
    let sites = c02::sites(0..c02::COUNT);
    for size in [2, 3] {
        let parts = peers::local::run(size, |_| {
            c02::verify(
                peers::current().unwrap(),
                &mut std::io::Cursor::new(&reference),
            )
            .unwrap()
        });
        compare(&parts, &sites);
    }
}
