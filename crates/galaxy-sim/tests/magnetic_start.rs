//! Frame zero checks only. No galaxy evolution or wall method is implied.
use galaxy_sim::{
    gas::{Gas, Motion, Primitive},
    magnetic::{MU_0, Toroidal, tesla},
    system::{ENERGY, LENGTH, Settings, System},
    vector::{dot, norm, sub},
    voronoi::Domain,
};

#[test]
fn original_isotropic_jitter_matches_the_archived_five_pc_measurement() {
    let row = galaxy_sim::magnetic::resolution::patch::probe(5.0, true, false).unwrap();
    assert_eq!((row.total, row.count), (18432, 960));
    assert!((row.l1 - 3.156929506626434e-2).abs() < 1e-13);
    assert!((row.fit.energy / row.reference.energy - 9.876039469160455e-1).abs() < 1e-13);
    assert!((row.fit.divergence_l1[0] - 1.354756953976433e-2).abs() < 1e-13);
}

#[test]
fn owner_audit_counts_all_real_cells_even_on_zero_stencils() {
    use galaxy_sim::magnetic::resolution::support::survey;
    let mut s = cube();
    let (mut samples, _) = Toroidal::new(1.9, 1.8, 0.1).unwrap().sample(&s).unwrap();
    for p in &mut samples {
        p.a = [0.; 3];
    }
    let counts = survey(&s.gas, &samples).unwrap();
    assert_eq!(counts.len(), 64);
    for (i, row) in counts.iter().enumerate() {
        let a = s.gas.center(i);
        let expected = (0..64)
            .filter(|&j| sub(s.gas.center(j), a).iter().map(|x| x.abs()).sum::<f64>() < 2.5)
            .count();
        assert_eq!(row.count, expected);
        assert!(!row.active && !row.singular && !row.opposite && row.reach_h < 1.);
    }
    assert!(survey(&s.gas, &samples[1..]).is_err());
    s.gas.domain.periodic[1] = true;
    assert!(survey(&s.gas, &samples).is_err());
}

#[test]
fn local_radial_gauge_has_the_same_curl() {
    use galaxy_sim::magnetic::resolution::patch::radial;
    let seed = Toroidal::new(9., 0.125, 0.1).unwrap();
    for x in [
        [6.84, 0., 0.],
        [6.8, -0.5, 0.05],
        [3.7, 5., -0.068],
        [-4., 1., 0.079],
        [5., 5., 0.15],
        [2., -4., -0.14],
        [10., 3., 0.],
    ] {
        let diff = |i: usize| {
            let h = 1e-6;
            let mut l = x;
            let mut r = x;
            l[i] -= h;
            r[i] += h;
            sub(radial(seed, r), radial(seed, l)).map(|d| d / (2. * h))
        };
        let curl = [-diff(2)[1], diff(2)[0], diff(0)[1] - diff(1)[0]];
        assert!(
            norm(sub(curl, seed.at(x).1)) * tesla() / 1e-11 <= 1e-7,
            "{x:?} {curl:?}"
        );
    }
}

#[test]
fn quadratic_curl_on_irregular_points() {
    let points: Vec<_> = (0..64)
        .map(|k| {
            let [x, y, z] = [k % 4, k / 4 % 4, k / 16].map(|i| f64::from(i) - 1.5);
            let x = x + 0.07 * y * z;
            let y = y + 0.1 * z;
            (
                [x, y, z],
                [
                    y * z + 2. * y + 3. * z,
                    x * x + 4. * x - 2. * z,
                    x * y + x - 5. * y,
                ],
            )
        })
        .collect();
    let b = galaxy_sim::magnetic::resolution::interior_curl(&points, 1.3).unwrap();
    assert!(norm(sub(b, [-3., 2., 2.])) < 1e-10);
}

#[test]
fn a_planar_stencil_cannot_determine_the_curl() {
    let points: Vec<_> = (0..25)
        .map(|i| ([f64::from(i / 5), f64::from(i % 5), 0.], [1.; 3]))
        .collect();
    assert!(galaxy_sim::magnetic::resolution::interior_curl(&points, 1.).is_err());
}

#[test]
fn linear_divergence_interior() {
    let s = cube();
    let gas = &s.gas;
    let b: Vec<_> = (0..gas.len())
        .map(|i| {
            let [x, y, z] = gas.center(i);
            [2. * x + y, x - y + z, 4. * z - x]
        })
        .collect();
    let mut checked = 0;
    for i in 0..gas.len() {
        if gas.center(i).iter().all(|v| (1.0..3.0).contains(v)) {
            for d in galaxy_sim::magnetic::resolution::divergence(gas, &b, i) {
                assert!((d - 5.).abs() < 1e-10);
            }
            checked += 1;
        }
    }
    assert_eq!(checked, 8);
}

#[test]
fn peak_and_physical_energy() {
    let seed = Toroidal::new(9., 0.125, 0.1).unwrap();
    let r = 9.0 / 3.0_f64.powf(0.25);
    let b = seed.at([r, 0., 0.]).1;
    assert!(b[1] > 0. && b[0] == 0. && b[2] == 0.);
    assert!((norm(b) * tesla() / 1e-11 - 1.).abs() < 1e-12);
    let si = 1e-22 * LENGTH.powi(3) / (2. * MU_0);
    assert!((0.5 * dot(b, b) * ENERGY / si - 1.).abs() < 1e-12);
    for k in 0..=1000 {
        assert!(norm(seed.at([k as f64 * 0.01, 0., 0.]).1) <= norm(b) * (1. + 1e-12));
    }
}

#[test]
fn finite_difference_curl_and_compact_support() {
    let seed = Toroidal::new(9., 0.125, 0.1).unwrap();
    for x in [
        [1., 2., 0.0625],
        [-5., -1., -0.1],
        [7.6, 0.2, 0.],
        [0., 0., 0.],
        [8.95, 0., 0.],
    ] {
        let b = seed.at(x).1;
        let h = 1e-5;
        let d = |i: usize| {
            let mut l = x;
            let mut r = x;
            l[i] -= h;
            r[i] += h;
            (seed.at(r).0[2] - seed.at(l).0[2]) / (2. * h)
        };
        assert!(norm(sub([d(1), -d(0), 0.], b)) * tesla() / 1e-11 < 1e-7);
        assert!(dot(x, b).abs() * tesla() / 1e-11 < 1e-12);
        assert_eq!(b[2], 0.);
    }
    assert_eq!(seed.at([0.; 3]).1, [0.; 3]);
    for x in [
        [9., 0., 0.],
        [0., -9., 0.],
        [0., 0., 0.125],
        [0., 0., -0.7],
        [20., 0., 1.],
    ] {
        assert_eq!(seed.at(x), ([0.; 3], [0.; 3]));
    }
}

fn cube() -> System {
    let sites = (0..64)
        .map(|i| [i % 4, i / 4 % 4, i / 16].map(|x| f64::from(x) + 0.5))
        .collect();
    let gas = Gas::new(
        Domain::cube(4., false),
        5. / 3.,
        Motion::Flow,
        sites,
        |_| Primitive {
            density: 1.,
            velocity: [0.; 3],
            pressure: 1.,
            tracers: [0.; 4],
        },
    )
    .unwrap();
    let settings = Settings {
        gravity: 1e-15,
        softening: 0.1,
        opening: 0.5,
        lanes: 8,
        courant: 0.3,
        gas_steps: 4,
        fall: 0.025,
        longest_step: 1e-6,
        cell_mass: 0.,
        largest_volume: 100.,
    };
    System::new(settings, None, gas, Vec::new()).unwrap()
}

#[test]
fn real_cells_are_bound_by_identity_and_the_hydro_state_is_unchanged() {
    let mut system = cube();
    let before = system.to_bytes();
    let seed = Toroidal::new(1.9, 1.8, 0.1).unwrap();
    let (mut original, stats) = seed.sample(&system).unwrap();
    assert_eq!(before, system.to_bytes());
    assert_eq!(stats.ambient_pressure_ratio, stats.max_pressure_ratio);
    assert!(stats.energy > 0.);
    system.sort().unwrap();
    let (mut reordered, _) = seed.sample(&system).unwrap();
    original.sort_by_key(|s| s.id);
    reordered.sort_by_key(|s| s.id);
    assert_eq!(original, reordered);
}

#[test]
fn invalid_scales_geometry_epoch_and_cell_ids_are_rejected() {
    for bad in [0., -1., f64::NAN, f64::INFINITY] {
        assert!(Toroidal::new(bad, 1., 1.).is_err());
        assert!(Toroidal::new(1., bad, 1.).is_err());
        assert!(Toroidal::new(1., 1., bad).is_err());
    }
    let mut s = cube();
    let seed = Toroidal::new(1.9, 1.8, 0.1).unwrap();
    assert!(Toroidal::new(2., 1., 0.1).unwrap().sample(&s).is_err());
    assert!(Toroidal::new(0.1, 0.1, 0.1).unwrap().sample(&s).is_err());
    s.time = 0.1;
    assert!(seed.sample(&s).is_err());
    s.time = 0.;
    s.gas.domain.periodic[0] = true;
    assert!(seed.sample(&s).is_err());
    s.gas.domain.periodic[0] = false;
    s.names[1] = s.names[0];
    assert!(seed.sample(&s).is_err());
}
