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
