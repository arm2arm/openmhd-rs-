use super::*;

fn masses(g: &ValidatedGeometry3) -> Vec<f64> {
    g.cells()
        .iter()
        .enumerate()
        .map(|(i, c)| c.volume * (1. + 0.1 * (i as f64).cos()))
        .collect()
}

fn diagnostic(
    v: &VolumeCic<'_>,
    g: &ValidatedGeometry3,
    m: &[f64],
    p: &[ComovingParticle],
) -> Vec<f64> {
    let f = v.forces(g, m, p, 1.).unwrap();
    let e = v.energy(g, m, p, 1.).unwrap();
    let mut out = v.gas_nodes(g, m).unwrap();
    for k in 0..3 {
        let gas: f64 = f.gas.iter().zip(m).map(|(a, b)| a[k] * b).sum();
        let dark: f64 = f
            .particles
            .iter()
            .zip(p)
            .map(|(a, b)| a[k] * b.mass())
            .sum();
        assert!((gas + dark).abs() < 1e-12);
    }
    out.extend(f.gas.into_iter().chain(f.particles).flatten());
    out.extend([e.deposited, e.particle_diagonal]);
    out.extend(e.gas_potential);
    out.extend(e.particle_potential);
    out
}

fn matches(a: &[f64], b: &[f64]) {
    assert_eq!(a.len(), b.len());
    assert!(a.iter().zip(b).all(|(x, y)| (x - y).abs() < TOL));
}

#[test]
fn moving_grid_matches_fixed_matter_in_the_opposite_chart() {
    let g = geometry(3, 0.034, [0.23, 0.12, 0.02]);
    let mesh = ParticleMesh::new(7, 2.).unwrap();
    let m = masses(&g);
    let s = [2.1875, -0.8125, -4.13];
    let h = relocate(&g, |_| s.map(|x| -x));
    let a = mesh.volume_cic_at(&g, s, CAP).unwrap();
    let b = mesh.volume_cic(&h, CAP).unwrap();
    let base = mesh.volume_cic(&g, CAP).unwrap();
    let data = diagnostic(&a, &g, &m, &dm());
    matches(
        &data,
        &diagnostic(&b, &h, &m, &moved_particles(s.map(|x| -x))),
    );
    assert!(difference(&data, &diagnostic(&base, &g, &m, &dm())) > 1e-4);
    matches(
        &diagnostic(&base, &g, &m, &dm()),
        &diagnostic(
            &mesh.volume_cic_at(&g, [0.; 3], CAP).unwrap(),
            &g,
            &m,
            &dm(),
        ),
    );
}

#[test]
fn shear_and_nonzero_fit_origin_remove_only_the_shared_grid_motion() {
    let g = geometry(3, 0.031, [0.24, 0.03, 0.11]);
    let mesh = ParticleMesh::new(8, 2.).unwrap();
    let start = [2.08, -0.21, 0.37];
    let end = [-0.19, 2.45, 0.17];
    let h = relocate(&g, |x| [0.065 * (TAU * x[1] / 2.).sin(), 0., 0.]);
    let a = relocate(&g, |_| start);
    let c = relocate(&h, |_| end);
    let balance = mode(&mesh);
    let initial = CicBalance::from_factors_at(&mesh, balance.factors().to_vec(), start).unwrap();
    let origin = CicOrigin::new(&a).unwrap();
    let m = masses(&h);
    let (b0, v0) = balance
        .transported(&CicOrigin::new(&g).unwrap(), &h, &m, CAP)
        .unwrap();
    let (b1, v1) = initial.transported_at(&origin, &c, &m, end, CAP).unwrap();
    assert_eq!(b1.grid_origin(), end);
    assert!(difference(b0.factors(), balance.factors()) > 1e-4);
    matches(b0.factors(), b1.factors());
    matches(
        &diagnostic(&v0, &h, &m, &dm()),
        &diagnostic(&v1, &c, &m, &moved_particles(end)),
    );
    let (wrong, _) = initial.transported(&origin, &c, &m, CAP).unwrap();
    assert!(difference(b1.factors(), wrong.factors()) > 1e-4);
}

#[test]
fn remap_and_unit_factors_preserve_the_instantaneous_grid() {
    let g = geometry(2, 0.08, [0.14, 0.17, 0.21]);
    let mesh = ParticleMesh::new(4, 2.).unwrap();
    let m = masses(&g);
    let b = CicBalance::new(&mesh, 64).unwrap();
    let grid = [-0.275, 0.31, 0.0625];
    let (unit, rows) = b
        .transported_at(&CicOrigin::new(&g).unwrap(), &g, &m, grid, CAP)
        .unwrap();
    assert_eq!(unit.grid_origin(), grid);
    assert_eq!(
        rows.rows(),
        mesh.volume_cic_at(&g, grid, CAP).unwrap().rows()
    );
    let imposed = CicBalance::from_factors_at(&mesh, mode(&mesh).factors().to_vec(), grid).unwrap();
    let target = imposed
        .assignment(&g, CAP)
        .unwrap()
        .gas_nodes(&g, &m)
        .unwrap();
    assert!(unit.remap(&g, &m, &target, CAP, 0).is_err());
    let (fit, report) = unit.remap(&g, &m, &target, CAP, 2048).unwrap();
    assert!(report.iterations > 0);
    assert_eq!(fit.grid_origin(), grid);
    matches(
        &target,
        &fit.assignment(&g, CAP).unwrap().gas_nodes(&g, &m).unwrap(),
    );
    assert_eq!(unit.factors(), b.factors());
}

#[test]
fn grid_offsets_and_storage_are_validated_even_for_unit_weights() {
    let g = geometry(2, 0.035, [0.2, 0.03, 0.05]);
    let mesh = ParticleMesh::new(4, 2.).unwrap();
    let b = CicBalance::new(&mesh, 64).unwrap();
    for x in [f64::NAN, f64::INFINITY, -f64::MAX, 1e16] {
        let grid = [0., x, 0.];
        assert!(mesh.volume_cic_at(&g, grid, CAP).is_err());
        assert!(CicBalance::from_factors_at(&mesh, b.factors().to_vec(), grid).is_err());
        assert!(
            b.transported_at(&CicOrigin::new(&g).unwrap(), &g, &masses(&g), grid, CAP)
                .is_err()
        );
    }
    let grid = [-0.3, 1.31, 0.75];
    let n = mesh.volume_cic_at(&g, grid, CAP).unwrap().node_bound();
    assert!(mesh.volume_cic_at(&g, grid, n - 1).is_err());
    assert!(mesh.volume_cic_at(&g, grid, n).is_ok());
}
