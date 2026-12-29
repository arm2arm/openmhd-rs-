use super::*;
use crate::mesh::volume::integrate::Bounds;

fn masses(g: &ValidatedGeometry3) -> Vec<f64> {
    g.cells()
        .iter()
        .enumerate()
        .map(|(i, c)| c.volume * (1. + 0.1 * (i as f64).cos()))
        .collect()
}

fn same_bits(actual: &VolumeForces, expected: &VolumeForces) {
    for (a, b) in [
        (&actual.gas, &expected.gas),
        (&actual.particles, &expected.particles),
    ] {
        assert_eq!(a.len(), b.len());
        for (&x, &y) in a.iter().flatten().zip(b.iter().flatten()) {
            assert_eq!(x.to_bits(), y.to_bits());
        }
    }
}

#[test]
fn stream_matches_cached_across_origins_and_threads() {
    let g = geometry(2, 0.072, [0.4, -0.1, 0.02]);
    let m = masses(&g);
    let p = dm();
    for (n, origin) in [(7, [0.; 3]), (8, [2.1875, -0.8125, -4.13])] {
        let pm = ParticleMesh::new(n, 2.).unwrap();
        let cached = pm.volume_cic_at(&g, origin, usize::MAX).unwrap();
        let expected = cached.forces(&g, &m, &p, 1.2).unwrap();
        let offset = pm.grid_offset(origin).unwrap();
        let peak = (0..m.len())
            .map(|i| Bounds::new(&g, i, pm.cell_width, offset).unwrap().count)
            .max()
            .unwrap();
        let solve = || {
            pm.stream_volume_forces(&g, origin, &m, &p, 1.2, 2 * peak)
                .unwrap()
        };
        let (serial, work) = solve();
        let (parallel, again) = mhd_parallel::with_threads(3, solve).unwrap();
        same_bits(&serial, &expected);
        same_bits(&parallel, &expected);
        assert_eq!(work, again);
        assert!(work.batches_per_pass > 1 && work.peak_batch_nodes <= 2 * peak);
        assert_eq!(work.largest_row_nodes, peak);
        assert_eq!(work.nodes_per_pass, cached.node_bound());
        assert_eq!(
            work.entries_per_pass,
            cached.rows().iter().map(Vec::len).sum::<usize>()
        );
        assert!(work.peak_batch_entries <= work.peak_batch_nodes);
    }
}

#[test]
fn stream_rebuilds_after_geometry_changes() {
    let pm = ParticleMesh::new(5, 2.).unwrap();
    let (domain, mut sites) = fixture(2, 0.08, [0.14, 0.17, 0.21]);
    let old = HalfSpaceOracle3::build(domain, &sites).unwrap();
    sites[0].position[0] += 0.03125;
    let changed = HalfSpaceOracle3::build(domain, &sites).unwrap();
    let refined = geometry(3, 0.034, [0.23, 0.12, 0.02]);
    let stale = pm.volume_cic(&old, usize::MAX).unwrap();
    assert!(stale.forces(&changed, &masses(&changed), &[], 1.).is_err());
    let mut previous = None;
    for g in [&old, &changed, &refined] {
        let m = masses(g);
        let cached = pm.volume_cic(g, usize::MAX).unwrap();
        let expected = cached.forces(g, &m, &[], 1.).unwrap();
        let (actual, work) = pm
            .stream_volume_forces(g, [0.; 3], &m, &[], 1., cached.node_bound() - 1)
            .unwrap();
        same_bits(&actual, &expected);
        assert!(actual.particles.is_empty());
        assert_ne!(previous.as_ref(), Some(&actual));
        assert!(work.batches_per_pass > 1);
        previous = Some(actual);
    }
}

#[test]
fn stream_budget_is_a_per_batch_bound() {
    // The displaced grid avoids vertex ties. Each unit gas cube spans
    // two full mesh widths and touches four distinct CIC hats per axis.
    let g = geometry(2, 0., [0.; 3]);
    let pm = ParticleMesh::new(4, 2.).unwrap();
    let origin = [0.125; 3];
    let m = masses(&g);
    let p = dm();
    let cached = pm.volume_cic_at(&g, origin, 512).unwrap();
    let expected = cached.forces(&g, &m, &p, 1.).unwrap();
    let solve = |budget| pm.stream_volume_forces(&g, origin, &m, &p, 1., budget);
    for budget in [0, 63] {
        assert_eq!(solve(budget), Err(Error::Allocation));
    }
    assert!(pm.volume_cic_at(&g, origin, 511).is_err());
    for (budget, rows) in [
        (64, 1),
        (127, 1),
        (128, 2),
        (192, 3),
        (511, 7),
        (512, 8),
        (usize::MAX, 8),
    ] {
        let (f, work) = solve(budget).unwrap();
        same_bits(&f, &expected);
        assert_eq!(
            work,
            VolumeStreamWork {
                batches_per_pass: 8_usize.div_ceil(rows),
                peak_batch_nodes: 64 * rows,
                nodes_per_pass: 512,
                largest_row_nodes: 64,
                entries_per_pass: 512,
                peak_batch_entries: 64 * rows,
            }
        );
    }
    // A single cell also tests coalescing of distinct periodic images.
    let one = geometry(1, 0., [0.; 3]);
    let (f, work) = pm
        .stream_volume_forces(&one, origin, &[1.], &p, 1., 216)
        .unwrap();
    assert_eq!(work.nodes_per_pass, 216);
    assert_eq!(work.entries_per_pass, 64);
    same_bits(
        &f,
        &pm.volume_cic_at(&one, origin, 216)
            .unwrap()
            .forces(&one, &[1.], &p, 1.)
            .unwrap(),
    );
}

#[test]
fn stream_rejects_bad_inputs_and_recovers() {
    let g = geometry(2, 0., [0.; 3]);
    let m = masses(&g);
    let pm = ParticleMesh::new(4, 2.).unwrap();
    let ordinary = || {
        pm.stream_volume_forces(&g, [0.; 3], &m, &[], 1., 1024)
            .unwrap()
    };
    let prior = ordinary();
    for other in [
        ParticleMesh::planar(4, 2.).unwrap(),
        ParticleMesh::new(4, 1.).unwrap(),
        ParticleMesh::gaussian_split(32, 2., 0.01).unwrap(),
        ParticleMesh::gaussian_split_tsc(32, 2., 0.01).unwrap(),
    ] {
        assert!(
            other
                .stream_volume_forces(&g, [0.; 3], &m, &[], 1., 1024)
                .is_err()
        );
    }
    let solve = |origin, mass: &[f64], gravity| {
        pm.stream_volume_forces(&g, origin, mass, &[], gravity, 1024)
    };
    assert!(solve([0.; 3], &m[1..], 1.).is_err());
    for x in [0., -1., f64::NAN, f64::INFINITY] {
        let mut bad = m.clone();
        bad[7] = x;
        assert!(solve([0.; 3], &bad, 1.).is_err());
        assert!(solve([0.; 3], &m, x).is_err());
    }
    for x in [f64::NAN, f64::INFINITY, f64::MAX] {
        assert!(solve([x; 3], &m, 1.).is_err());
    }
    assert!(solve([0.; 3], &[f64::MAX; 8], 1.).is_err());
    assert_eq!(ordinary(), prior);
}
