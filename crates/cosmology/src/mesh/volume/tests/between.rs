use super::*;

const LIMIT: usize = 200_000_000;
const NODES: usize = 250_000;
const GRAVITY: f64 = 1.3;
const M: [f64; 8] = [0.031, 0.061, 0.039, 0.041, 0.073, 0.035, 0.01, 0.033];

fn mesh() -> ParticleMesh {
    ParticleMesh::gaussian_split(28, 2., 0.015).unwrap()
}

fn sample<'a>(
    g: &'a ValidatedGeometry3,
    m: &'a [f64],
    p: &'a [ComovingParticle],
) -> VolumeSnapshot<'a> {
    VolumeSnapshot {
        geometry: g,
        masses: m,
        particles: p,
    }
}

fn value(pm: &ParticleMesh, s: VolumeSnapshot<'_>) -> VolumeTreePm {
    pm.treepm_volume_long(s.geometry, NODES)
        .unwrap()
        .treepm_reference(s.geometry, s.masses, s.particles, GRAVITY, 0, LIMIT)
        .unwrap()
}

fn near(x: f64, y: f64) {
    assert!((x - y).abs() < 1e-11, "{x} vs {y}");
}

#[test]
fn same_geometry_recovers_the_actual_endpoint_potential() {
    let pm = mesh();
    let g = geometry(2, 0., [0.83, 0.29, -0.53]);
    let p = dm();
    let a = sample(&g, &M, &p);
    let at = value(&pm, a);
    let mix = pm
        .treepm_between_volumes([a, a], GRAVITY, 0, NODES, LIMIT)
        .unwrap();
    let point = pm.mesh_energy(&p, GRAVITY).unwrap().pairs() + at.short_points;
    let cross = p
        .iter()
        .zip(&at.particle_potential)
        .map(|(d, phi)| d.mass() * phi)
        .sum::<f64>()
        - 2. * point;
    assert!(cross.abs() > 1e-9);
    for t in 0..2 {
        near(mix.point_pm[t] + at.short_points, point);
        near(mix.cross[t], cross);
        for (x, y) in mix.gas[t].iter().zip(&at.gas_potential) {
            near(*x, *y);
        }
    }
}

#[test]
fn reversal_reciprocity_and_binding_with_deforming_polyhedra() {
    let pm = mesh();
    let old = geometry(2, 0., [0.49, -0.51, 0.08]);
    let new = geometry(2, 0.008, [0.52, -0.49, 0.03]);
    let mut m = M;
    m.swap(0, 4);
    let p = dm();
    let mut q = p.clone();
    q[0] = ComovingParticle::from_canonical_momentum(
        p[0].id(),
        p[0].mass(),
        [0.06, 0.49, -0.18],
        [0.; 3],
    )
    .unwrap();
    let a = sample(&old, &M, &p);
    let b = sample(&new, &m, &q);
    let mix = pm
        .treepm_between_volumes([a, b], GRAVITY, 0, NODES, LIMIT)
        .unwrap();
    let rev = pm
        .treepm_between_volumes([b, a], GRAVITY, 0, NODES, mix.evaluations)
        .unwrap();
    assert_eq!(rev.evaluations, mix.evaluations);
    for t in 0..2 {
        near(mix.cross[t], rev.cross[1 - t]);
        for (x, y) in mix.gas[t].iter().zip(&rev.gas[1 - t]) {
            near(*x, *y);
        }
    }
    let at = [value(&pm, a), value(&pm, b)];
    let endpoint = |t: usize| {
        let s = [a, b][t];
        let h = mix.point_pm[t] + at[t].short_points;
        let c = s
            .particles
            .iter()
            .zip(&at[t].particle_potential)
            .map(|(d, phi)| d.mass() * phi)
            .sum::<f64>()
            - 2. * h;
        let received = s
            .masses
            .iter()
            .zip(&mix.gas[t])
            .map(|(x, y)| x * y)
            .sum::<f64>();
        let gas = s
            .masses
            .iter()
            .zip(&at[t].gas_potential)
            .map(|(x, y)| x * y)
            .sum::<f64>();
        (
            received - mix.cross[t],
            0.5 * (gas + received) + h + 0.5 * (c - mix.cross[t]),
        )
    };
    let (u, x) = endpoint(0);
    let (v, y) = endpoint(1);
    near(u, v);
    near(y - x, at[1].energy() - at[0].energy());
    assert!((at[1].energy() - at[0].energy()).abs() > 1e-8);
    assert_eq!(
        pm.treepm_between_volumes([a, b], GRAVITY, 0, NODES, mix.evaluations - 1),
        Err(Error::Allocation)
    );
}

#[test]
fn invalid_budget_or_carriers_reject_before_integration() {
    let pm = mesh();
    let g = geometry(2, 0., [0.; 3]);
    let p = dm();
    let mut q = p.clone();
    q.swap(0, 1);
    let a = sample(&g, &M, &p);
    for b in [
        sample(&g, &M, &q),
        sample(&g, &M[..7], &p),
        sample(&g, &M, &p[..2]),
    ] {
        assert!(
            pm.treepm_between_volumes([a, b], GRAVITY, 0, NODES, LIMIT)
                .is_err()
        );
    }
    for (n, work) in [(0, LIMIT), (NODES, 0), (NODES, 1_000)] {
        assert_eq!(
            pm.treepm_between_volumes([a, a], GRAVITY, 0, n, work),
            Err(Error::Allocation)
        );
    }
    assert!(
        pm.treepm_between_volumes([a, a], f64::NAN, 0, NODES, LIMIT)
            .is_err()
    );
}
