use super::*;
use std::f64::consts::{PI, TAU};

#[test]
fn band_rejects_empty_or_nyquist_and_preserves_every_odd_mode() {
    let g = geometry(2, 0.12, [0.; 3]);
    let points = dm();
    let m = [0.1; 8];
    for n in [5, 6] {
        let pm = ParticleMesh::new(n, 2.).unwrap();
        let original = || pm.volume_cic(&g, 100_000).unwrap();
        for bad in [0, 3, usize::MAX] {
            assert!(original().with_band(bad, CicWindow::Raw).is_err());
        }
        let base = original();
        assert_eq!(base.band(), None);
        let all = original().with_band(2, CicWindow::Raw).unwrap();
        assert_eq!(base.rows(), all.rows());
        if n == 5 {
            assert_eq!(
                base.forces(&g, &m, &points, 1.),
                all.forces(&g, &m, &points, 1.)
            );
            assert_eq!(
                base.energy(&g, &m, &points, 1.),
                all.energy(&g, &m, &points, 1.)
            );
        }
    }
}

#[test]
fn resolved_sinusoid_uses_the_same_multiplier_in_force_and_energy() {
    // All particles sit on nodes. The imposed fundamental therefore
    // receives the full nominal correction, exposing its exact exponent.
    let g = geometry(1, 0., [0.; 3]);
    let n: usize = 6;
    let pm = ParticleMesh::new(n, 2.).unwrap();
    let amplitude = 0.23;
    let gravity = 1.7;
    let points: Vec<_> = (0..n.pow(3))
        .map(|i| {
            let x = [i % n, i / n % n, i / n / n].map(|j| 2. * j as f64 / n as f64);
            let a = PI * x[0];
            let m = 1. + amplitude * a.cos() + 0.13 * (2. * a).cos() + 0.17 * (3. * a).cos();
            ComovingParticle::from_canonical_momentum(
                ParticleId::new(EntityId::new(92, i as u64)),
                m / n.pow(3) as f64,
                x,
                [0.; 3],
            )
            .unwrap()
        })
        .collect();
    for window in [CicWindow::Raw, CicWindow::Compensated] {
        let map = pm
            .volume_cic(&g, 100_000)
            .unwrap()
            .with_band(1, window)
            .unwrap();
        let gain = match window {
            CicWindow::Raw => 1.,
            CicWindow::Compensated => (PI / 3.).powi(4),
        };
        let f = map.forces(&g, &[1.], &points, gravity).unwrap();
        let e = map.energy(&g, &[1.], &points, gravity).unwrap();
        let parts = map.interactions(&g, &[1.], &points, gravity).unwrap();
        for (i, a) in f.particles.iter().enumerate() {
            let phase = TAU * (i % n) as f64 / n as f64;
            let truth = -0.5 * gravity * gain * amplitude * phase.sin();
            assert!((a[0] - truth).abs() < 1e-12 && a[1].abs() + a[2].abs() < 1e-12);
            assert!((parts.from_particles.particles[i][0] - truth).abs() < 1e-12);
        }
        assert!((e.deposited + gravity * amplitude.powi(2) * gain / (8. * PI)).abs() < 1e-12);
        assert!(parts.gas_self.abs() + parts.gas_particle.abs() < 1e-12);
        assert!((parts.particle_pairs + e.particle_diagonal - e.deposited).abs() < 1e-12);
    }
}

#[test]
fn held_kicks_reject_band_changes_without_consuming_the_tick() {
    let g = geometry(2, 0.03, [0.; 3]);
    let points = dm();
    let m = [0.1; 8];
    let pm = ParticleMesh::new(6, 2.).unwrap();
    let original = || pm.volume_cic(&g, 100_000).unwrap();
    let band = |k, w| original().with_band(k, w).unwrap();
    let map = band(1, CicWindow::Compensated);
    let bins = VolumeKickBins::new(&g, &[0; 8], &points, &[0, 1, 2]).unwrap();
    let mut history = bins.held_kicks();
    history.evaluate(&map, &g, &m, &points, 1., 0).unwrap();
    for wrong in [
        original(),
        band(1, CicWindow::Raw),
        original().with_interlaced_band(1).unwrap(),
        band(2, CicWindow::Compensated),
    ] {
        assert!(history.evaluate(&wrong, &g, &m, &points, 1., 1).is_err());
    }
    let fresh = band(1, CicWindow::Compensated);
    for tick in 1..=bins.intervals() {
        history.evaluate(&fresh, &g, &m, &points, 1., tick).unwrap();
    }
}
