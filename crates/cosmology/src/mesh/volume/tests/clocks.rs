use super::*;

// An independent source-by-source sum. No grouping or trailing-zero
// arithmetic. Exercise an empty intermediate bin and both species.
#[test]
fn reciprocal_kicks_match_each_pair_and_integrate_the_static_field() {
    let g = geometry(2, 0.12, [1.92, -0.23, 0.04]);
    let mesh = ParticleMesh::new(5, 2.).unwrap();
    let v = mesh.volume_cic_at(&g, [0.07, 0.01, -0.3], 200_000).unwrap();
    let mass: Vec<_> = g
        .cells()
        .iter()
        .enumerate()
        .map(|(i, c)| c.volume * (1. + i as f64 / 19.))
        .collect();
    let particles = dm();
    let gas = [0, 3, 1, 1, 3, 0, 1, 3];
    let dark = [1, 3, 0];
    let bins = VolumeKickBins::new(&g, &gas, &particles, &dark).unwrap();
    let levels: Vec<_> = gas.into_iter().chain(dark).collect();
    let weights: Vec<_> = mass
        .iter()
        .copied()
        .chain(particles.iter().map(ComovingParticle::mass))
        .collect();
    let rows = |f: VolumeForces| f.gas.into_iter().chain(f.particles).collect::<Vec<_>>();
    let basis: Vec<_> = (0..weights.len())
        .map(|i| {
            let mut sources = vec![0.; weights.len()];
            sources[i] = weights[i];
            rows(
                v.gather(
                    &sources[..mass.len()],
                    &particles,
                    sources[mass.len()..].iter().copied(),
                    0.7,
                )
                .unwrap(),
            )
        })
        .collect();
    let mut total = vec![[0.; 3]; weights.len()];
    for tick in 0..=8 {
        let kick = v
            .block_kick(&g, &mass, &particles, 0.7, &bins, tick)
            .unwrap();
        assert_eq!(kick.solves, if tick % 4 == 0 { 3 } else { 2 });
        let mut impulse = [0.; 3];
        for (i, a) in rows(kick.weighted).into_iter().enumerate() {
            let mut reference = [0.; 3];
            for (j, matrix) in basis.iter().enumerate() {
                let stride = 8 / (1u32 << levels[i].max(levels[j]));
                if tick % stride == 0 {
                    for (value, component) in reference.iter_mut().zip(matrix[i]) {
                        *value += f64::from(stride) * component;
                    }
                }
            }
            for k in 0..3 {
                assert!((reference[k] - a[k]).abs() < 2e-13);
                impulse[k] += weights[i] * a[k];
                total[i][k] += a[k] * if tick == 0 || tick == 8 { 0.5 } else { 1. };
            }
        }
        assert!(impulse.iter().all(|x| x.abs() < 2e-13));
    }
    for (a, b) in total
        .iter()
        .zip(rows(v.forces(&g, &mass, &particles, 0.7).unwrap()))
    {
        for k in 0..3 {
            assert!((a[k] / 8. - b[k]).abs() < 2e-14);
        }
    }
}

#[test]
fn shared_gravity_is_exact_and_stale_schedules_are_rejected() {
    let g = geometry(2, 0.08, [0.; 3]);
    let mesh = ParticleMesh::new(4, 2.).unwrap();
    let v = mesh.volume_cic(&g, 200_000).unwrap();
    let mut p = dm();
    let m = [0.6; 8];
    let expected = v.forces(&g, &m, &p, 1.).unwrap();
    for level in [0, 2] {
        let b = VolumeKickBins::new(&g, &[level; 8], &p, &[level; 3]).unwrap();
        for i in 0..=b.intervals() {
            let k = v.block_kick(&g, &m, &p, 1., &b, i).unwrap();
            assert_eq!(k.solves, 1);
            assert_eq!(k.weighted, expected);
        }
    }
    assert!(VolumeKickBins::new(&g, &[0; 7], &p, &[0; 3]).is_err());
    assert!(VolumeKickBins::new(&g, &[0; 8], &p, &[0; 2]).is_err());
    assert!(VolumeKickBins::new(&g, &[0; 8], &p, &[17; 3]).is_err());
    assert!(VolumeKickBins::new(&g, &[0; 8], &[p[0], p[0]], &[0; 2]).is_err());
    let b = VolumeKickBins::new(&g, &[0; 8], &p, &[1; 3]).unwrap();
    assert!(v.block_kick(&g, &m, &p, 1., &b, 3).is_err());
    assert!(v.block_kick(&g, &[0.; 8], &p, 1., &b, 1).is_err());
    let (domain, mut sites) = fixture(2, 0.08, [0.; 3]);
    sites[7].id = SampleKey3::from_words(2, 7, Image3::ZERO).owner;
    let new = HalfSpaceOracle3::build(domain, &sites).unwrap();
    let w = mesh.volume_cic(&new, 200_000).unwrap();
    assert!(w.block_kick(&new, &m, &p, 1., &b, 0).is_err());
    assert!(v.block_kick(&new, &m, &p, 1., &b, 0).is_err());
    p.swap(0, 1);
    assert!(v.block_kick(&g, &m, &p, 1., &b, 1).is_err());
}

// Retain all source-by-target forces for this tiny oracle. The held
// algorithm never sees these tables. Vary masses and the gas polyhedra
// independently of the clock. In particular a cached acceleration would
// break reciprocity here even for constant particle positions.
#[test]
fn held_forces_match_each_pair_and_its_trapezoid_on_changing_volumes() {
    let mesh = ParticleMesh::new(5, 2.).unwrap();
    let g = geometry(2, 0.12, [1.92, -0.23, 0.04]);
    let dm = dm();
    let gas = [0, 3, 1, 1, 3, 0, 1, 3];
    let dark = [1, 3, 0];
    let bins = VolumeKickBins::new(&g, &gas, &dm, &dark).unwrap();
    let mut held = bins.held_kicks();
    let levels: Vec<_> = gas.into_iter().chain(dark).collect();
    let n = levels.len();
    let mut samples = Vec::new();
    let mut integrated = vec![[0.; 3]; n];
    let mut control = vec![[0.; 3]; n];
    let rows = |f: VolumeForces| f.gas.into_iter().chain(f.particles).collect::<Vec<_>>();
    for step in 0..=8usize {
        let t = step as f64;
        let g = geometry(2, 0.12, [1.92 + t / 27., -0.23, 0.04]);
        let v = mesh.volume_cic(&g, 200_000).unwrap();
        let m: Vec<_> = g
            .cells()
            .iter()
            .enumerate()
            .map(|(i, c)| c.volume * (1. + (i as f64 + t * t) / 43.))
            .collect();
        let weights: Vec<_> = m
            .iter()
            .copied()
            .chain(dm.iter().map(ComovingParticle::mass))
            .collect();
        let mut table = vec![];
        for (j, mass) in weights.iter().enumerate() {
            let mut mask = vec![0.; n];
            mask[j] = *mass;
            let source = v
                .gather(&mask[..8], &dm, mask[8..].iter().copied(), 0.7)
                .unwrap();
            let forces: Vec<_> = rows(source)
                .into_iter()
                .zip(&weights)
                .map(|(v, m)| v.map(|a| a * m))
                .collect();
            table.push(forces);
        }
        samples.push(table);
        let tick = step as u32;
        let kick = held.evaluate(&v, &g, &m, &dm, 0.7, tick).unwrap();
        let original = v.block_kick(&g, &m, &dm, 0.7, &bins, tick).unwrap();
        assert_eq!(kick.solves, original.solves);
        let mut net = [0.; 3];
        let factor = if step == 0 || step == 8 { 0.5 } else { 1. };
        for (i, (a, b)) in rows(kick.weighted)
            .into_iter()
            .zip(rows(original.weighted))
            .enumerate()
        {
            let mut expected = [0.; 3];
            for (j, &level) in levels.iter().enumerate() {
                let stride = 8 / (1usize << levels[i].max(level));
                let left = step / stride * stride;
                for (k, x) in expected.iter_mut().enumerate() {
                    let now = samples[left][j][i][k];
                    // Sum the individual opening and closing half impulses.
                    let close = if step == left && step > 0 {
                        let prev = samples[left - stride][j][i][k];
                        (stride as f64) * (now + prev) - ((2 * stride - 1) as f64) * prev
                    } else {
                        now
                    };
                    *x += if step == 8 {
                        close
                    } else {
                        0.5 * (now + close)
                    };
                }
            }
            for k in 0..3 {
                let force = weights[i] * a[k];
                assert!((force - expected[k]).abs() < 3e-13);
                net[k] += force;
                integrated[i][k] += factor * force;
                control[i][k] += factor * weights[i] * b[k];
            }
        }
        assert!(net.iter().all(|x| x.abs() < 4e-13));
    }
    for (x, y) in integrated.iter().flatten().zip(control.iter().flatten()) {
        assert!((x - y).abs() < 2e-12);
    }
}

#[test]
fn held_history_guards_order_law_and_inputs_before_publication() {
    let mesh = ParticleMesh::new(4, 2.).unwrap();
    let g = geometry(2, 0.08, [0.; 3]);
    let v = mesh.volume_cic(&g, 200_000).unwrap();
    let shifted = mesh.volume_cic_at(&g, [0.25, 0., 0.], 200_000).unwrap();
    let p = dm();
    let m = [0.6; 8];
    let bins = VolumeKickBins::new(&g, &[0; 8], &p, &[0, 2, 1]).unwrap();
    let mut kicks = bins.held_kicks();
    let mut clean = bins.held_kicks();
    for tick in 0..=4 {
        assert!(kicks.evaluate(&v, &g, &m, &p, 1., tick + 1).is_err());
        assert!(kicks.evaluate(&v, &g, &[0.; 8], &p, 1., tick).is_err());
        assert!(kicks.evaluate(&v, &g, &m, &p[..2], 1., tick).is_err());
        if tick > 0 {
            assert!(kicks.evaluate(&v, &g, &m, &p, 1., tick - 1).is_err());
            assert!(kicks.evaluate(&shifted, &g, &m, &p, 1., tick).is_err());
            assert!(kicks.evaluate(&v, &g, &m, &p, 2., tick).is_err());
        }
        assert_eq!(
            kicks.evaluate(&v, &g, &m, &p, 1., tick).unwrap(),
            clean.evaluate(&v, &g, &m, &p, 1., tick).unwrap()
        );
    }
    assert!(kicks.evaluate(&v, &g, &m, &p, 1., 5).is_err());
    let single = VolumeKickBins::new(&g, &[0; 8], &[], &[]).unwrap();
    let mut plain = single.held_kicks();
    for tick in 0..=1 {
        assert_eq!(
            plain.evaluate(&v, &g, &m, &[], 1., tick).unwrap().weighted,
            v.forces(&g, &m, &[], 1.).unwrap()
        );
    }
}
