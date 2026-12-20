use super::*;
use crate::mesh::Complex64;
use std::f64::consts::PI;

fn check(a: f64, b: f64) {
    assert!((a - b).abs() < 2e-11, "{a} vs {b}");
}

// Explicit physical-space particle phases and a sum over all signed
// modes. Neither packed transforms nor the solver's point stencils enter.
fn sample(x: Vec3, k: Vec3, n: usize) -> Complex64 {
    let h = 2. / n as f64;
    let grid = |offset: f64| {
        let mut row = Complex64::new(1., 0.);
        for d in 0..3 {
            let r = x[d] / h - offset;
            let f = r - r.floor();
            let phase = |i: f64| Complex64::from_polar(1., k[d] * h * (r.floor() + offset + i));
            row *= (1. - f) * phase(0.) + f * phase(1.);
        }
        row
    };
    (grid(0.) + grid(0.5)) * 0.5
}

#[test]
fn packed_force_potential_and_diagonal_match_signed_sum() {
    let origin = [0.076, -0.83, 0.22];
    let g = geometry(2, 0.068, [0.25, 0.38, 0.51]);
    let dm = dm();
    let m = [0.31, 0.61, 0.39, 0.41, 0.73, 0.35, 0.1, 0.33];
    let mass: Vec<_> = m
        .iter()
        .copied()
        .chain(dm.iter().map(ComovingParticle::mass))
        .collect();
    for (n, limit) in [(4, 1), (5, 2), (6, 2), (7, 3), (8, 1)] {
        let pm = ParticleMesh::new(n, 2.).unwrap();
        let map = pm
            .volume_cic_at(&g, origin, 100_000)
            .unwrap()
            .with_interlaced_band(limit)
            .unwrap();
        assert!(map.interlaces_particles());
        let force = map.forces(&g, &m, &dm, 1.3).unwrap();
        let layout = mhd_parallel::layout::LocalLayout(NonZeroUsize::MIN);
        let (slab, work) = map.distributed_forces(&layout, &g, &m, &dm, 1.3).unwrap();
        assert_eq!(work.sources, m.len() + dm.len());
        assert_eq!(slab, force);
        let energy = map.energy(&g, &m, &dm, 1.3).unwrap();
        let (binding, cost) = map.distributed_binding(&layout, &g, &m, &dm, 1.3).unwrap();
        assert_eq!(binding.deposited.to_bits(), energy.deposited.to_bits());
        assert_eq!(
            binding.particle_diagonal.to_bits(),
            energy.particle_diagonal.to_bits()
        );
        assert_eq!(cost.fft_lines, 6 * n * n);
        assert_eq!(cost.sampled_nodes, n.min(5).pow(3));
        let mut truth = vec![[0.; 4]; mass.len()];
        let (mut full, mut diagonal) = (0., 0.);
        let l = limit as i32;
        for i in -l..=l {
            for j in -l..=l {
                for q in -l..=l {
                    if [i, j, q] == [0; 3] {
                        continue;
                    }
                    let k = [i, j, q].map(|x| x as f64 * PI);
                    let k2 = k.iter().map(|x| x * x).sum::<f64>();
                    let mut kernel = -4. * PI * 1.3 / 8. / k2;
                    for wave in k {
                        let t = wave / n as f64;
                        if t != 0. {
                            kernel *= (t / t.sin()).powi(4);
                        }
                    }
                    let mut rows: Vec<Complex64> = map
                        .rows()
                        .iter()
                        .map(|row| {
                            row.iter()
                                .map(|&(i, w)| {
                                    let a = [i % n, i / n % n, i / n / n];
                                    let angle = (0..3)
                                        .map(|d| 2. * a[d] as f64 * k[d] / n as f64)
                                        .sum::<f64>();
                                    Complex64::from_polar(w, angle)
                                })
                                .sum()
                        })
                        .collect();
                    rows.extend(dm.iter().map(|p| {
                        sample(std::array::from_fn(|d| p.position()[d] - origin[d]), k, n)
                    }));
                    let rho: Complex64 = rows.iter().zip(&mass).map(|(r, m)| r.conj() * m).sum();
                    full += 0.5 * kernel * rho.norm_sqr();
                    for (t, (r, value)) in rows.into_iter().zip(&mut truth).enumerate() {
                        let psi = kernel * rho * r;
                        for d in 0..3 {
                            value[d] += k[d] * psi.im;
                        }
                        value[3] += psi.re;
                        if t >= m.len() {
                            let self_value = kernel * r.norm_sqr() * mass[t];
                            diagonal += 0.5 * mass[t] * self_value;
                            value[3] -= self_value;
                        }
                    }
                }
            }
        }
        check(energy.deposited, full);
        check(energy.particle_diagonal, diagonal);
        let a = force.gas.iter().chain(&force.particles);
        let phi = energy
            .gas_potential
            .iter()
            .chain(&energy.particle_potential);
        for ((f, p), t) in a.zip(phi).zip(truth) {
            for d in 0..3 {
                check(f[d], t[d]);
            }
            check(*p, t[3]);
        }
        let parts = map.interactions(&g, &m, &dm, 1.3).unwrap();
        check(
            parts.gas_self + parts.gas_particle + parts.particle_pairs,
            full - diagonal,
        );
        let plain = map.with_band(limit, CicWindow::Compensated).unwrap();
        assert!(!plain.interlaces_particles());
    }
}

#[test]
fn slab_history_preserves_partial_masks_and_retry_order() {
    use mhd_parallel::layout::LocalLayout;
    let g = geometry(2, 0.04, [0.; 3]);
    let dark = dm();
    let pm = ParticleMesh::new(5, 2.).unwrap();
    let weights = pm
        .volume_cic(&g, 100_000)
        .unwrap()
        .with_interlaced_band(2)
        .unwrap();
    let other = pm.volume_cic(&g, 100_000).unwrap();
    let layout = LocalLayout(NonZeroUsize::MIN);
    for (gas_bins, dm_bins) in [
        ([0, 0, 0, 0, 0, 0, 0, 0], [1, 2, 1]),
        ([2; 8], [2; 3]),
        ([0, 1, 2, 1, 2, 0, 1, 1], [2, 0, 1]),
    ] {
        let bins = VolumeKickBins::new(&g, &gas_bins, &dark, &dm_bins).unwrap();
        let mut serial = bins.held_kicks();
        let mut trial = bins.slab_kicks(&layout);
        assert_eq!(trial.retained_rows(), 0);
        for tick in 0..=bins.intervals() {
            let mut m = [0.125; 8];
            m[2] += f64::from(tick) * 0.01;
            m[7] -= f64::from(tick) * 0.01;
            let old = trial.retained_rows();
            assert!(
                trial
                    .evaluate(&weights, &g, &m, &dark, 1., tick + 1)
                    .is_err()
            );
            assert!(
                trial
                    .evaluate(&weights, &g, &[0.; 8], &dark, 1., tick)
                    .is_err()
            );
            if tick > 0 {
                assert!(trial.evaluate(&other, &g, &m, &dark, 1., tick).is_err());
            }
            assert_eq!(trial.retained_rows(), old);
            let want = serial.evaluate(&weights, &g, &m, &dark, 1., tick).unwrap();
            let got = trial.evaluate(&weights, &g, &m, &dark, 1., tick).unwrap();
            assert_eq!(got, want);
            if gas_bins == [2; 8] {
                assert_eq!(got.solves, 1);
                assert_eq!(trial.retained_rows(), 0);
            } else {
                assert_eq!(got.solves, if tick % 2 == 0 { 3 } else { 2 });
                assert_eq!(trial.retained_rows(), 22);
            }
        }
        assert!(
            trial
                .evaluate(&weights, &g, &[0.125; 8], &dark, 1., 5)
                .is_err()
        );
    }
}

#[test]
fn held_pairs_are_reciprocal_and_cannot_change_lattice() {
    let g = geometry(2, 0.04, [0.; 3]);
    let dm = dm();
    let pm = ParticleMesh::new(8, 2.).unwrap();
    let base = || pm.volume_cic(&g, 100_000).unwrap();
    assert!(base().with_interlaced_band(4).is_err());
    let a = base().with_interlaced_band(3).unwrap();
    let b = base().with_band(3, CicWindow::Compensated).unwrap();
    let bins = VolumeKickBins::new(&g, &[1, 2, 0, 1, 1, 0, 1, 2], &dm, &[2, 0, 1]).unwrap();
    let mut trial = bins.held_kicks();
    let mut control = bins.held_kicks();
    for tick in 0..=bins.intervals() {
        let mut m = [0.125; 8];
        m[0] += 0.01 * f64::from(tick);
        m[1] -= 0.01 * f64::from(tick);
        if tick > 0 {
            assert!(trial.evaluate(&b, &g, &m, &dm, 1., tick).is_err());
        }
        let v = trial.evaluate(&a, &g, &m, &dm, 1., tick).unwrap();
        assert_eq!(v, control.evaluate(&a, &g, &m, &dm, 1., tick).unwrap());
        for d in 0..3 {
            let moment = v
                .weighted
                .gas
                .iter()
                .chain(&v.weighted.particles)
                .zip(m.into_iter().chain(dm.iter().map(ComovingParticle::mass)))
                .map(|(f, w)| f[d] * w)
                .sum();
            check(moment, 0.);
        }
    }
}
