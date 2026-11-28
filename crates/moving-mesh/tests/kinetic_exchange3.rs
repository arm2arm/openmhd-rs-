#[path = "../examples/support/kinetic_exchange.rs"]
mod kinetic_exchange;
use galaxy_types::{CellId, EntityId};
use kinetic_exchange::{Exchange, Fields, mean_absolute_linear};
use moving_mesh::three_d::{
    Boundary3, Domain3, Generator3, GeometryError3, Image3,
    kinetic::{
        clock::DyadicClock3,
        contact::{KineticCellPath3, OwnerConstraint3, three_sides_exclude_face3},
    },
};

fn uniform() -> Fields {
    Fields {
        gamma: 2.,
        pressure: 2.,
        rho0: 3.,
        density_amplitudes: [0.; 3],
        potential_amplitude: 0.,
        flow: [1., 2., 0.],
        mean: [2., -1., 3.],
    }
}

#[test]
fn uniform_moving_face_returns_eight_oriented_ideal_mhd_fluxes() {
    let f = uniform();
    f.validate().unwrap();
    let rate = f.rates([0.1; 3], 0.25, [1., 0., 0.], 2., 0.25).unwrap();
    assert_eq!(rate, [2., 4.5, 14.5, 13., -12., 42.75, 3., -1.5, 4.5]);
    let back = f.rates([0.1; 3], 0.25, [-1., 0., 0.], 2., -0.25).unwrap();
    assert_eq!(back[0], rate[0]);
    for k in 1..9 {
        assert_eq!(back[k], -rate[k]);
    }
    let comoving = f.rates([0.; 3], 0., [1., 0., 0.], 1., 1.).unwrap();
    assert_eq!(comoving[1], 0.);
    assert_eq!(comoving[5], 9.);
    assert_eq!(&comoving[6..], [0.; 3]);
}

#[test]
fn translated_curl_keeps_its_sign_and_uses_the_physical_time() {
    let f = Fields {
        rho0: 1.,
        density_amplitudes: [0.1, 0.07, 0.03],
        potential_amplitude: 0.001,
        mean: [0.2, 0.1, -0.3],
        flow: [0.25, 0., 0.125],
        ..uniform()
    };
    let t = 0.25;
    let position = [0.25 + f.flow[0] * t, 0., 0.5 + f.flow[2] * t];
    let wn = f.flow[0] - 1.;
    let rate = f.rates(position, t, [1., 0., 0.], 1., wn).unwrap();
    assert!((rate[1] - 1.17).abs() < 1e-14);
    assert!((rate[6] - (0.2 + 0.002 * std::f64::consts::TAU)).abs() < 1e-14);
    assert!((rate[7] - 0.1).abs() < 1e-14 && (rate[8] + 0.3).abs() < 1e-14);
    assert!((f.rates(position, 0., [1., 0., 0.], 1., wn).unwrap()[6] - rate[6]).abs() > 1e-5);
}

#[test]
fn zero_crossing_exposures_split_before_time_integration() {
    assert_eq!(mean_absolute_linear(-1., 3.), 1.25);
    assert_eq!(mean_absolute_linear(-3., -1.), 2.);
    assert_eq!(mean_absolute_linear(3., -1.), 1.25);
    assert_eq!(mean_absolute_linear(-3., 1.), 1.25);
    assert_eq!(mean_absolute_linear(-0., 3.), 1.5);
    assert_eq!(mean_absolute_linear(0., 0.), 0.);
    let tiny = f64::from_bits(1);
    assert_eq!(mean_absolute_linear(tiny, tiny), tiny);
    assert_eq!(mean_absolute_linear(-tiny, 3. * tiny), tiny);
    assert_eq!(mean_absolute_linear(f64::MAX, f64::MAX), f64::MAX);
    assert_eq!(mean_absolute_linear(-f64::MAX, f64::MAX), 0.5 * f64::MAX);
    let mut a = [0.; 9];
    let mut b = a;
    a[0] = 1.;
    b[0] = 3.;
    a[1] = -1.;
    b[1] = 3.;
    let mut e = Exchange::default();
    e.advance(0.5, a, b).unwrap();
    assert_eq!((e.signed[0], e.absolute[0]), (1., 1.));
    assert_eq!((e.signed[1], e.absolute[1]), (0.5, 0.625));
    assert!(e.advance(0., a, b).is_err());
}

#[test]
fn exact_three_side_rejection_keeps_a_last_bit_positive_triangle() {
    let sides = [[5., 0., 0.], [-3., 4., 0.], [-3., -4., 0.]];
    let d = [0., 0., -5.];
    let z = 5.0_f64.to_bits();
    for (word, excluded) in [(z - 1, false), (z, true), (z + 1, true)] {
        let e = [0., 0., f64::from_bits(word)];
        assert_eq!(three_sides_exclude_face3(d, e, sides).unwrap(), excluded);
        assert_eq!(three_sides_exclude_face3(e, d, sides).unwrap(), excluded);
    }
    assert!(
        !three_sides_exclude_face3(d, [0., 0., 6.], [[5., 0., 0.], [3., 4., 0.], [3., -4., 0.]])
            .unwrap()
    );
    assert!(three_sides_exclude_face3(d, d, sides).is_err());
}

#[test]
fn certificate_cannot_be_used_with_a_different_macrostep_duration() {
    let cloud = [
        [1., 0., 0.],
        [-0.6, 0.8, 0.],
        [-0.6, -0.8, 0.],
        [0., 0., -1.],
        [-0.5, 0., 0.9375],
    ];
    let sites: Vec<_> = cloud
        .iter()
        .enumerate()
        .map(|(i, x)| Generator3 {
            id: CellId::new(EntityId::new(1, i as u64 + 1)),
            position: x.map(|v| 0.5 + v / 16.),
            winding: Image3::ZERO,
        })
        .collect();
    let mut w = vec![[0.; 3]; 5];
    w[4][0] = 1.5 / 16.;
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary: Boundary3::Bounded,
    };
    let k = |i: usize| OwnerConstraint3::Neighbour(sites[i].id, Image3::ZERO);
    let path = KineticCellPath3::new(domain, [0.; 3], &sites, &w, sites[3].id, 1., 256).unwrap();
    let rows = path.predicate_rows(1.).unwrap();
    let face = rows
        .transient_triangle(k(4), [k(0), k(1), k(2)], 48)
        .unwrap();
    let wrong = DyadicClock3::new(0., 0.5, 1.).unwrap();
    assert!(matches!(
        face.choose_clock_stage(wrong, |_| Ok(Some(()))),
        Err(GeometryError3::EpochMismatch)
    ));
    let c = DyadicClock3::new(0., 1., 1.).unwrap();
    let chosen = face
        .choose_clock_stage(c, |t| {
            let mut rounded = sites.clone();
            for (s, speed) in rounded.iter_mut().zip(&w) {
                for (x, v) in s.position.iter_mut().zip(speed) {
                    let dx = v * t.elapsed_arg;
                    *x += dx;
                }
            }
            let actual = KineticCellPath3::new(
                domain,
                [0.; 3],
                &rounded,
                &[[0.; 3]; 5],
                sites[3].id,
                1.,
                256,
            )?;
            Ok((actual.at(0, 0)?.contact(k(4))?.dimension() == Some(2)).then_some(()))
        })
        .unwrap()
        .chosen
        .unwrap()
        .0;
    assert!(chosen.tick > 0 && chosen.tick < c.ticks());
    assert_eq!(
        path.at(u64::from(chosen.tick), chosen.fraction_bits)
            .unwrap()
            .contact(k(4))
            .unwrap()
            .dimension(),
        Some(2)
    );
}

#[test]
fn invalid_analytic_state_and_degenerate_metric_are_rejected() {
    assert!(
        Fields {
            gamma: 1.,
            ..uniform()
        }
        .validate()
        .is_err()
    );
    assert!(
        Fields {
            pressure: -1.,
            ..uniform()
        }
        .validate()
        .is_err()
    );
    assert!(
        Fields {
            density_amplitudes: [1.; 3],
            ..uniform()
        }
        .validate()
        .is_err()
    );
    assert!(uniform().rates([0.; 3], 0., [2., 0., 0.], 1., 0.).is_err());
    assert!(uniform().rates([0.; 3], 0., [1., 0., 0.], 0., 0.).is_err());
    assert!(
        uniform()
            .rates([f64::NAN; 3], 0., [1., 0., 0.], 1., 0.)
            .is_err()
    );
}
