//! Public radiation histories only. The gas lattice tests source wiring.
use cosmology::FlatLambdaCdm;
use galaxy_ism::{closure::neutral_energy, photo::UvTable};
use galaxy_sim::{
    cosmic::{Accuracy, Background, Before, Dark, GAMMA, StarConfig, Universe},
    gas::{Gas, Motion, Primitive},
    voronoi::Domain,
};

const CONFIG: StarConfig = StarConfig {
    h: 0.678,
    target_mass: 0.1,
    seed: [17; 32],
    wind: None,
};

fn sample(uv: &Background, a: f64) -> [f64; 6] {
    let r = uv.rates_at(a).unwrap();
    let [x, y, z] = r.ionization;
    let [u, v, w] = r.heating;
    [x, y, z, u, v, w]
}

#[test]
fn knots_midpoints_and_pre_history() {
    let uv = Background::synthetic(0.05).unwrap();
    assert_eq!(sample(&uv, 1. / 64.), [0.; 6]);
    assert_eq!(sample(&uv, 0.1), [0.; 6]);
    let base = [1e-13, 6e-14, 2e-15, 4e-25, 5e-25, 4e-26];
    for (q, factor) in [
        (0., 0.1),
        (0.125, 0.1_f64.sqrt()),
        (0.25, 1.),
        (0.375, 2.),
        (0.5, 4.),
        (0.625, 2.),
        (0.75, 1.),
        (0.875, 1e-5_f64.sqrt()),
    ] {
        for (rate, b) in sample(&uv, libm::exp10(q).recip()).into_iter().zip(base) {
            assert!((rate / (b * factor) - 1.).abs() < 5e-14);
        }
    }
}

#[test]
fn bounded_clock_visits_every_knot() {
    for dex in [0.05, 0.025] {
        let uv = Background::synthetic(dex).unwrap();
        let mut a = 1. / 64.;
        let mut visits = vec![];
        while a < 1. {
            let b = uv.limit(a, 1.).unwrap();
            assert!(a < b && b <= 1. && visits.len() < 1000);
            if a >= 0.1 {
                assert!((b / a).log10() <= 0.005 + 5e-14);
                // The first illuminated step has a finite limiting value on its right.
                let r = sample(&uv, if a == 0.1 { a.next_up() } else { a });
                for (x, y) in sample(&uv, b).into_iter().zip(r) {
                    assert!((x / y).log10().abs() <= dex + 1e-12);
                }
            }
            visits.push(b);
            a = b;
        }
        for q in [1., 0.75, 0.5, 0.25, 0.] {
            assert!(visits.contains(&libm::exp10(q).recip()));
        }
    }
}

#[test]
fn malformed_inputs_are_rejected() {
    for policy in [Before::Dark, Before::Reject] {
        for member in [vec![], vec![b'0'; 15_210], vec![0; 15_211]] {
            assert!(Background::fg20(&member, policy, 0.05).is_err());
        }
    }
    for bytes in [
        b"0 1 1 1 1 1 1\n1 1 1 1 1 1 0".as_slice(),
        b"0 1 1 1 1 1 1\n0 1 1 1 1 1 1",
        b"0 1 1 1 1 1 1\n1 1 1 NaN 1 1 1",
    ] {
        assert!(UvTable::synthetic(bytes, 2, 1.).is_err());
    }
    let uv = Background::synthetic(0.05).unwrap();
    assert_ne!(
        uv.identity(),
        Background::synthetic(0.025).unwrap().identity()
    );
    assert_eq!(Background::zero().identity(), [0; 32]);
    assert!(Background::zero().receipt().is_none());
    for x in [0., -1., f64::NAN, f64::INFINITY, 1.1] {
        assert!(Background::synthetic(x).is_err());
        assert!(uv.rates_at(x).is_err());
        assert!(uv.limit(x, 1.).is_err());
        assert!(uv.limit(0.2, x).is_err());
    }
    assert!(uv.limit(0.2, 0.2).is_err());
    assert!(uv.limit(0.2, 0.1).is_err());
}

fn lattice(a: f64) -> Universe {
    let bg = FlatLambdaCdm::new(100., 0.3, 43.018_708_368_144_7).unwrap();
    let rho = bg.mean_density_today();
    let xyz = |i: usize, delta: f64| [i % 4, i / 4 % 4, i / 16].map(|j| (j as f64 + delta) / 4.);
    let gas = Gas::new(
        Domain::cube(1.0, true),
        GAMMA,
        Motion::Flow,
        (0..64).map(|i| xyz(i, 0.25)).collect(),
        |_| Primitive {
            density: 0.16 * rho,
            velocity: [0.; 3],
            pressure: (GAMMA - 1.) * 0.16 * rho * a.powi(2) * neutral_energy(2000.) / 1e6,
            tracers: [0.; 4],
        },
    )
    .unwrap();
    let dark = (0..64)
        .map(|i| Dark {
            position: xyz(i, 0.75),
            velocity: [0.; 3],
            mass: 0.84 * rho / 64.,
        })
        .collect();
    let accuracy = Accuracy {
        mesh: 32,
        softening: 0.01,
        opening: 0.3,
        longest: 0.02,
        fall: 0.01,
        courant: 0.3,
        gas_steps: 4,
        cool: 100.,
    };
    Universe::new(bg, accuracy, a, gas, dark).unwrap()
}

#[test]
fn onset_stops_particle_clock_before_heat() {
    let mut uv = lattice(0.09999);
    let mut zero = lattice(0.09999);
    uv.enable_stars_with_radiation(CONFIG, Background::synthetic(0.005).unwrap())
        .unwrap();
    zero.enable_stars(CONFIG).unwrap();
    uv.step_particle_blocks(0.102, 0.001, 8).unwrap();
    zero.step_particle_blocks(0.1, 0.001, 8).unwrap();
    assert_eq!(uv.a, 0.1);
    assert_eq!(uv.sources().unwrap().total, zero.sources().unwrap().total);
    assert_eq!(uv.gas.cells, zero.gas.cells);
    let bound = uv.sources().unwrap().radiation().limit(0.1, 0.102).unwrap();
    uv.step_particle_blocks(0.102, 0.001, 8).unwrap();
    assert!(uv.a > 0.1 && uv.a <= bound);
}

#[test]
fn thermal_response_and_serial_restart() {
    let mut zero = lattice(0.2);
    let mut lit = lattice(0.2);
    let uv = Background::synthetic(0.05).unwrap();
    zero.enable_stars(CONFIG).unwrap();
    lit.enable_stars_with_radiation(CONFIG, uv.clone()).unwrap();
    assert_eq!(
        zero.sources().unwrap().threshold(),
        lit.sources().unwrap().threshold()
    );
    for run in [&mut zero, &mut lit] {
        run.step(0.20001).unwrap();
        assert_eq!(run.a, 0.20001);
    }
    let budget = lit.sources().unwrap().total;
    assert!(budget.heated > zero.sources().unwrap().total.heated);
    assert_eq!(budget.formed, 0.);
    let legacy = zero.stellar_checkpoint().unwrap();
    let bytes = lit.stellar_checkpoint().unwrap();
    assert_eq!(legacy[..8], Universe::STELLAR_MAGIC);
    assert_eq!(bytes[..8], Universe::RADIATION_MAGIC);
    assert_eq!(bytes[8..40], uv.identity());
    let (bg, ac) = (lit.background, lit.accuracy);
    let restore = |data: &[u8], history| {
        Universe::from_source_checkpoint_with_radiation(data, bg, ac, CONFIG, None, history)
    };
    assert!(Universe::from_stellar_checkpoint(&bytes, bg, ac, CONFIG).is_err());
    assert!(restore(&bytes, Background::synthetic(0.025).unwrap()).is_err());
    assert!(restore(&legacy, uv.clone()).is_err());
    let old = restore(&legacy, Background::zero()).unwrap();
    assert_eq!(old.stellar_checkpoint().unwrap(), legacy);
    let mut next = restore(&bytes, uv).unwrap();
    for run in [&mut lit, &mut next] {
        run.step(0.20002).unwrap();
    }
    assert_eq!(
        lit.stellar_checkpoint().unwrap(),
        next.stellar_checkpoint().unwrap()
    );
}
