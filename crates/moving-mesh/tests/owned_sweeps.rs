//! Frozen geometric comparisons in benchmarks/m3/owned-sweeps/PLAN.md.
//! The complete geometry and gathered histories exist only in this test.
use mhd_parallel::peers;
use moving_mesh::three_d::{
    owned_fixture::two_rank_sites,
    sweeps::{OwnedSweeps3, SharedSweeps3},
    *,
};
use std::collections::{BTreeMap, BTreeSet};

type Bits = ([bool; 2], [u64; 3]);

fn history(ledger: &OwnedSweeps3) -> BTreeMap<FaceKey3, Bits> {
    ledger
        .faces
        .iter()
        .map(|(&key, f)| {
            let s = f.sweep;
            (
                key,
                (
                    f.endpoints.map(|j| j.is_some()),
                    [s.raw, s.weight, s.correction].map(f64::to_bits),
                ),
            )
        })
        .collect()
}

fn step(a: &OwnedGeometry3, b: &OwnedGeometry3, v: &[Vec3]) -> [OwnedSweeps3; 2] {
    let p = peers::current().unwrap();
    [
        OwnedSweeps3::euler(a, b, v, 1., p.clone()).unwrap(),
        OwnedSweeps3::heun(a, b, v, 1., p).unwrap(),
    ]
}

fn compare(
    start: &[Generator3],
    velocity: &[Vec3],
    parts: &[[OwnedSweeps3; 2]],
    churn: bool,
) -> Vec<Generator3> {
    let domain = two_rank_sites(0).0;
    let build = |sites: &[Generator3]| {
        HalfSpaceOracle3::build_supported_indexed_periodic(domain, sites).unwrap()
    };
    let a = build(start);
    let g = a.geometry();
    let speeds: BTreeMap<_, _> = start
        .iter()
        .zip(velocity)
        .map(|(s, &v)| (s.id, v))
        .collect();
    let end = generator_endpoints3(g, &speeds, 1.).unwrap();
    let b = build(&end);
    let h = b.geometry();
    let old = prescribed_motion_rates3(g, &speeds, [0.; 3]).unwrap();
    let new = prescribed_motion_rates3(h, &speeds, [0.; 3]).unwrap();
    let volume = |geometry: &ValidatedGeometry3, id| {
        geometry.cells()[geometry.cell_by_id(id).unwrap().index() as usize].volume
    };
    for (stage, rates) in [None, Some(&new)].into_iter().enumerate() {
        let reference = SharedSweeps3::for_step(g, &old, h, rates, 1.).unwrap();
        let mut producers = BTreeSet::new();
        let mut seen = BTreeMap::new();
        let mut sum = BTreeMap::<_, f64>::new();
        let mut total = 0.;
        let mut magnitude = 0.;
        let mut bytes = [0; 2];
        let mut changes = [0; 2];
        for (r, part) in parts.iter().enumerate() {
            let ledger = &part[stage];
            let stats = ledger.stats;
            println!("SWEEP stage={stage} rank={r} {stats:?}");
            assert_eq!(stats.rows, 256);
            assert!(stats.ghosts > 0 && stats.rows + stats.ghosts < 512);
            assert!(stats.graph_bytes > 0 && stats.entries > 0 && stats.residual.is_finite());
            assert!(stats.peak_vector_bytes > 0 && stats.peak_message_bytes > 0);
            assert!(ledger.max_corrected_relative_defect <= 1e-12);
            bytes[0] += stats.sent_bytes;
            bytes[1] += stats.received_bytes;
            let ids: BTreeSet<_> = two_rank_sites(r).1.iter().map(|s| s.id).collect();
            let expected = reference.faces().keys().filter(
                |k| matches!(k,FaceKey3::Interior{lo,hi,..} if ids.contains(lo)||ids.contains(hi)),
            );
            assert!(expected.eq(ledger.faces.keys()));
            for (key, bits) in history(ledger) {
                if let Some(prior) = seen.insert(key, bits) {
                    assert_eq!(bits, prior);
                }
            }
            for (&key, f) in &ledger.faces {
                let FaceKey3::Interior { lo, hi, .. } = key else {
                    unreachable!()
                };
                assert_eq!(f.producer, ids.contains(&lo));
                if !f.producer {
                    continue;
                }
                assert!(producers.insert(key));
                for (i, geo) in [g, h].into_iter().enumerate() {
                    let present = geo.faces().iter().any(|face| face.key == key);
                    assert_eq!(f.endpoints[i].is_some(), present);
                    changes[i] += usize::from(!present);
                }
                let s = f.sweep;
                let other = reference.faces()[&key];
                assert_eq!(s.raw.to_bits(), other.raw.to_bits());
                assert_eq!(s.weight.to_bits(), other.weight.to_bits());
                let scale = [g, h]
                    .into_iter()
                    .flat_map(|geo| [lo, hi].map(|id| volume(geo, id)))
                    .fold(0., f64::max);
                assert!((s.correction - other.correction).abs() <= 1e-12 * scale);
                for (id, sign) in [(lo, 1.), (hi, -1.)] {
                    let dv = sign * (s.raw + s.correction);
                    *sum.entry(id).or_insert(0.) += dv;
                    total += dv;
                    magnitude += dv.abs();
                }
            }
        }
        assert_eq!(bytes[0], bytes[1]);
        assert!(bytes[0] > 0 && producers.iter().eq(reference.faces().keys()));
        assert_eq!(total, 0.);
        assert_eq!(changes.iter().any(|&v| v > 0), churn);
        let mut compatibility = 0.;
        for c in g.cells() {
            let id = c.generator.id;
            let (va, vb) = (c.volume, volume(h, id));
            compatibility += vb - va;
            // Pure remap of constant rho, momentum and energy densities.
            // mu0=1, gamma=5/3, p=1, v=(1,2,-1), B=(0,0,1).
            for density in [1., 1., 2., -1., 5., 0.5] {
                let updated = density * va + density * sum[&id];
                assert!((updated - density * vb).abs() <= 1e-12 * va.max(vb) * density.abs());
            }
        }
        assert!(compatibility.abs() <= 128. * f64::EPSILON * (2. + magnitude));
    }
    end
}

#[test]
fn stationary_and_rigid_wrap() {
    for v in [[0.; 3], [0., 0., 0.125]] {
        let parts = peers::local::run(2, |rank| {
            let (domain, sites) = two_rank_sites(rank);
            let p = peers::current().unwrap();
            let a = OwnedGeometry3::build(domain, 1, &sites, p.clone()).unwrap();
            let speeds = vec![v; sites.len()];
            let b = a.drift(2, &speeds, 1., p).unwrap();
            step(&a, &b, &speeds)
        });
        let sites: Vec<_> = (0..2).flat_map(|r| two_rank_sites(r).1).collect();
        compare(&sites, &vec![v; 512], &parts, false);
    }
}

#[test]
fn deform_discard_replay_and_retire() {
    let speed = |s: &Generator3| {
        let [x, _, z] = s.position;
        [
            if z < 0.5 { 1. / 512. } else { -1. / 512. },
            0.,
            0.125 + if x < 0.5 { 1. / 1024. } else { 0. },
        ]
    };
    let parts = peers::local::run(2, |rank| {
        let (domain, sites) = two_rank_sites(rank);
        let p = peers::current().unwrap();
        let a = OwnedGeometry3::build(domain, 1, &sites, p.clone()).unwrap();
        let speeds: Vec<_> = sites.iter().map(speed).collect();
        let trial = a.drift(2, &speeds, 1., p.clone()).unwrap();
        let discarded = step(&a, &trial, &speeds).each_ref().map(history);
        drop(trial);
        let b = a.drift(3, &speeds, 1., p.clone()).unwrap();
        let bad = if rank == 0 { &speeds[1..] } else { &speeds[..] };
        let rejected = OwnedSweeps3::heun(&a, &b, bad, 1., p.clone()).is_err();
        let forward = step(&a, &b, &speeds);
        let back: Vec<_> = speeds.iter().map(|v| v.map(|u| -u)).collect();
        let c = b.drift(4, &back, 1., p).unwrap();
        let reverse = step(&b, &c, &back);
        assert!(rejected);
        assert_eq!(discarded, forward.each_ref().map(history));
        (forward, reverse)
    });
    let (forward, back): (Vec<_>, Vec<_>) = parts.into_iter().unzip();
    let sites: Vec<_> = (0..2).flat_map(|r| two_rank_sites(r).1).collect();
    let speeds: Vec<_> = sites.iter().map(speed).collect();
    let moved = compare(&sites, &speeds, &forward, true);
    let reverse: Vec<_> = speeds.iter().map(|v| v.map(|u| -u)).collect();
    assert_eq!(compare(&moved, &reverse, &back, true), sites);
}
