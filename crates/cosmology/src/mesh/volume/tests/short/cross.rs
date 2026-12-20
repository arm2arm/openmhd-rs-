use super::*;

const CAP: usize = 100_000_000;
const TOL: f64 = 2e-9;

fn whole() -> f64 {
    -8. * G * PI / 6. * moment(2)
}

fn close(x: f64, y: f64) {
    assert!((x - y).abs() < TOL, "{x} vs {y}");
}

fn balance(v: &ShortCross, masses: &[f64], p: &[ComovingParticle]) {
    let a = &v.acceleration;
    assert_eq!((a.gas.len(), a.particles.len()), (masses.len(), p.len()));
    assert_eq!(
        (v.gas_potential.len(), v.particle_potential.len()),
        (masses.len(), p.len())
    );
    let m = p.iter().map(ComovingParticle::mass);
    check(
        v.energy,
        masses
            .iter()
            .zip(&v.gas_potential)
            .map(|(x, y)| x * y)
            .sum(),
    );
    check(
        v.energy,
        m.clone()
            .zip(&v.particle_potential)
            .map(|(x, y)| x * y)
            .sum(),
    );
    for k in 0..3 {
        let total: f64 = a
            .gas
            .iter()
            .chain(&a.particles)
            .zip(masses.iter().copied().chain(m.clone()))
            .map(|(a, m)| m * a[k])
            .sum();
        check(total, 0.);
    }
}

// Sum over the tangential cells to recover a hemisphere, quarter sphere
// and octant even though the support reaches past individual cell faces.
#[test]
fn shell_force_at_face_edge_and_corner() {
    let pm = mesh();
    let g = geometry(2, 0., [0.; 3]);
    let map = pm.treepm_volume_long(&g, LIMIT).unwrap();
    let octant = G * PI / 4. * moment(1);
    for axes in 1..=3 {
        let p = [point(0, 1., from_fn(|k| if k < axes { 0. } else { 0.5 }))];
        for level in 0..=1 {
            let v = map.short_cross(&g, &[1.; 8], &p, G, level, CAP).unwrap();
            balance(&v, &[1.; 8], &p);
            let mut max_error = 0_f64;
            for region in 0..1usize << axes {
                let mut sum = [0.; 3];
                for (cell, row) in g.cells().iter().zip(&v.acceleration.gas) {
                    if (0..axes)
                        .all(|k| (cell.generator.position[k] > 1.) == (region & (1 << k) != 0))
                    {
                        for k in 0..3 {
                            sum[k] += row[k];
                        }
                    }
                }
                for (k, a) in sum.into_iter().enumerate() {
                    let sign = if k >= axes {
                        0.
                    } else if region & (1 << k) == 0 {
                        -1.
                    } else {
                        1.
                    };
                    let want = sign * (8 >> axes) as f64 * octant;
                    max_error = max_error.max((a - want).abs());
                }
            }
            let error = (v.energy - whole()).abs();
            eprintln!(
                "CONTACT {axes} {level} {} {max_error:.16e} {error:.16e}",
                v.evaluations
            );
            assert!(max_error < TOL && error < TOL);
            for &a in &v.acceleration.particles[0] {
                close(a, 0.);
            }
            close(v.particle_potential[0], whole());
        }
    }
}

#[test]
fn periodic_images_and_uniform_irregular_partition() {
    let pm = mesh();
    for g in [
        geometry(1, 0., [0.; 3]),
        geometry(2, 0.043, [0.25, -0.5, -1.25]),
    ] {
        let map = pm.treepm_volume_long(&g, LIMIT).unwrap();
        let m: Vec<_> = g.cells().iter().map(|c| c.volume).collect();
        let p = [
            point(0, 0.1, [1.; 3]),
            point(1, 0.2, [0., 1., 1.]),
            point(2, 0.3, [0., 0., 1.]),
            point(3, 0.4, [0.; 3]),
            point(4, 0.5, [2.; 3]),
        ];
        let v = map.short_cross(&g, &m, &p, G, 0, CAP).unwrap();
        balance(&v, &m, &p);
        let mut max_error = 0_f64;
        for (&phi, row) in v.particle_potential.iter().zip(&v.acceleration.particles) {
            max_error = max_error.max((phi - whole()).abs());
            for &a in row {
                max_error = max_error.max(a.abs());
            }
        }
        eprintln!("UNIFORM {} {} {max_error:.16e}", m.len(), v.evaluations);
        assert!(max_error < TOL);
    }
}

fn asymmetric(shift: Vec3, level: u32) -> ShortCross {
    let pm = mesh();
    let g = geometry(2, 0.043, shift);
    let map = pm.treepm_volume_long(&g, LIMIT).unwrap();
    let p = [
        point(0, 0.3, from_fn(|k| shift[k] + [1.99, 0.45, 0.07][k])),
        point(1, 0.2, from_fn(|k| shift[k] + [0.2, 0.35, 0.1][k])),
    ];
    let v = map.short_cross(&g, &MASS, &p, G, level, CAP).unwrap();
    balance(&v, &MASS, &p);
    v
}

#[test]
fn asymmetric_translation_and_panel_refinement() {
    let base = asymmetric([0.; 3], 0);
    let moved = asymmetric([2.25, -0.5, -1.25], 0);
    let fine = asymmetric([0.; 3], 1);
    let values = |v: &ShortCross| {
        let a = &v.acceleration;
        a.gas
            .iter()
            .chain(&a.particles)
            .flatten()
            .chain(&v.gas_potential)
            .chain(&v.particle_potential)
            .chain([&v.energy])
            .copied()
            .collect::<Vec<_>>()
    };
    for (name, v) in [("shift", moved), ("fine", fine)] {
        let delta = values(&base)
            .iter()
            .zip(values(&v))
            .map(|(x, y)| (x - y).abs())
            .fold(0., f64::max);
        eprintln!(
            "ASYMMETRIC {name} {} {} {delta:.16e}",
            base.evaluations, v.evaluations
        );
        assert!(delta < TOL);
    }
}

#[test]
fn fixed_shape_mass_and_position_derivatives() {
    let pm = mesh();
    let g = geometry(2, 0.043, [0.; 3]);
    let map = pm.treepm_volume_long(&g, LIMIT).unwrap();
    let sample = |axis: usize, step: f64| {
        let mut m = MASS;
        let mut x = [1.99, 0.45, 0.07];
        let mut mass = 0.3;
        match axis {
            0..=2 => x[axis] += step,
            3 => m[3] += step,
            _ => mass += step,
        }
        map.short_cross(&g, &m, &[point(0, mass, x)], G, 0, CAP)
            .unwrap()
    };
    let v = sample(0, 0.);
    let h = 1e-6;
    let mut max_error = 0_f64;
    for i in 0..5 {
        let want = match i {
            0..=2 => -0.3 * v.acceleration.particles[0][i],
            3 => v.gas_potential[3],
            _ => v.particle_potential[0],
        };
        let derivative = (sample(i, h).energy - sample(i, -h).energy) / (2. * h);
        assert!(derivative.is_finite() && want.abs() > 1e-12);
        max_error = max_error.max((derivative - want).abs());
    }
    eprintln!("DERIVATIVES {max_error:.16e}");
    assert!(max_error < 2e-7);
}

#[test]
fn budget_overflow_and_exact_retry() {
    let pm = mesh();
    let g = geometry(1, 0., [0.; 3]);
    let other = geometry(1, 0., [0.25; 3]);
    let map = pm.treepm_volume_long(&g, LIMIT).unwrap();
    let p = point(0, 0.3, [0.; 3]);
    let run = |cap| map.short_cross(&g, &[1.], &[p], G, 0, cap);
    let clean = run(CAP).unwrap();
    let count = clean.evaluations;
    assert!(count > 2);
    assert_eq!(run(count - 1), Err(Error::Allocation));
    assert_eq!(run(1), Err(Error::Allocation));
    assert_eq!(
        map.short_cross(&g, &[1.], &[p], G, u32::MAX, CAP),
        Err(Error::Allocation)
    );
    let plain = ParticleMesh::new(4, 2.).unwrap();
    let wrong = plain.volume_cic(&g, LIMIT).unwrap();
    assert!(wrong.short_cross(&g, &[1.], &[p], G, 0, CAP).is_err());
    assert!(map.short_cross(&other, &[1.], &[p], G, 0, CAP).is_err());
    assert!(map.short_cross(&g, &[0.], &[p], G, 0, CAP).is_err());
    assert!(map.short_cross(&g, &[1.], &[p], f64::NAN, 0, CAP).is_err());
    assert_eq!(
        map.short_cross(&g, &[1.], &[p, p], G, 0, CAP),
        Err(Error::DuplicateParticle(p.id()))
    );
    assert!(matches!(
        map.short_cross(&g, &[1e200], &[point(0, 1e200, [1.; 3])], G, 0, CAP),
        Err(Error::Nonrepresentable(_))
    ));
    assert_eq!(run(count).unwrap(), clean);
    let empty = map.short_cross(&g, &[1.], &[], G, 0, 1).unwrap();
    assert_eq!(empty.energy, 0.);
    assert_eq!(empty.evaluations, 0);
    assert_eq!(empty.gas_potential, [0.]);
    assert_eq!(empty.acceleration.gas, [[0.; 3]]);
    assert!(empty.particle_potential.is_empty() && empty.acceleration.particles.is_empty());
    eprintln!("BUDGET {count}");
}
