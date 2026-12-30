//! Small controls for the additional short-range dark clock.

use cosmology::FlatLambdaCdm;
use galaxy_ism::wind::Wind;
use galaxy_sim::{
    cosmic::{Accuracy, CosmicError, Dark, GAMMA, StarConfig, Universe},
    gas::{Gas, Motion, Primitive, TRACERS},
    magnetic::carried::Carried,
    voronoi::Domain,
};

const START: f64 = 0.25;
const END: f64 = 0.251;

fn mixed() -> Universe {
    let backdrop = FlatLambdaCdm::new(1., 1., 3. / (8. * std::f64::consts::PI)).unwrap();
    let lattice =
        |i: usize, delta: f64| [i % 4, i / 4 % 4, i / 16].map(|j| (j as f64 + delta) / 4.);
    let sites = (0..64).map(|i| lattice(i, 0.25)).collect();
    let gas = Gas::new(Domain::cube(1., true), GAMMA, Motion::Flow, sites, |_| {
        Primitive {
            density: 0.16,
            pressure: 0.0004,
            velocity: [0.; 3],
            tracers: [0.; TRACERS],
        }
    })
    .unwrap();
    let dark = (0..64)
        .map(|i| {
            let mut position = lattice(i, 0.75);
            if i < 2 {
                position[0] = 0.3 + i as f64 * 0.05;
            }
            Dark {
                mass: 0.84 / 64.,
                position,
                velocity: [0.; 3],
            }
        })
        .collect();
    let accuracy = Accuracy {
        mesh: 32,
        softening: 0.01,
        opening: 0.,
        longest: 0.02,
        fall: 0.01,
        courant: 0.3,
        gas_steps: 4,
        cool: 0.,
    };
    Universe::new(backdrop, accuracy, START, gas, dark).unwrap()
}

fn same(a: &Universe, b: &Universe) {
    assert_eq!((a.a, a.steps, a.repeated), (b.a, b.steps, b.repeated));
    assert_eq!(a.dark, b.dark);
    assert_eq!(a.gas.sites, b.gas.sites);
    assert_eq!(a.gas.cells, b.gas.cells);
    assert_eq!(a.pull(), b.pull());
    assert_eq!(a.released, b.released);
    assert_eq!(a.energy(), b.energy());
    assert_eq!(a.carried(), b.carried());
}

#[test]
fn bin_zero_is_a_shared_step() {
    let (mut shared, mut blocks) = (mixed(), mixed());
    shared.step(END).unwrap();
    let report = blocks.step_dark_blocks(END, 1., 0).unwrap();
    assert_eq!(report.particles_per_bin, [64]);
    assert_eq!(report.pair_kicks_per_bin, [0]);
    assert_eq!(report.finest_intervals, 1);
    same(&shared, &blocks);
}

#[test]
fn rejection_leaves_the_synchronized_state_untouched() {
    let (mut trial, before) = (mixed(), mixed());
    for (end, eta, maximum) in [(START, 1., 0), (END, f64::NAN, 4), (END, 1., 17)] {
        assert!(trial.step_dark_blocks(end, eta, maximum).is_err());
    }
    let failure = trial.step_dark_blocks(END, 1e-8, 0).unwrap_err();
    assert!(matches!(failure, CosmicError::Gravity(_)), "{failure}");
    assert!(failure.to_string().contains("requires a finer bin"));
    trial.lightest = 0.001;
    assert!(trial.step_dark_blocks(END, 1., 0).is_err());
    trial.lightest = 0.;
    same(&trial, &before);
    trial
        .enable_stars(StarConfig {
            h: 0.678,
            target_mass: 1e-6,
            seed: [17; 32],
            wind: Some(Wind::new(0.25, 2.).unwrap()),
        })
        .unwrap();
    assert!(trial.step_dark_blocks(END, 1., 0).is_err());
    same(&trial, &before);
}

#[test]
fn fine_pairs_move_and_synchronize() {
    let (mut shared, mut blocks) = (mixed(), mixed());
    shared.step(END).unwrap();
    let report = blocks.step_dark_blocks(END, 1e-5, 8).unwrap();
    assert_eq!(report.particles_per_bin.iter().sum::<usize>(), 64);
    assert!(report.particles_per_bin.iter().filter(|&&n| n > 0).count() >= 2);
    assert!(report.pair_kicks_per_bin.iter().skip(1).any(|&n| n > 0));
    assert_eq!(report.mesh_evaluations, 1);
    assert_eq!(blocks.a, END);
    assert_ne!(blocks.dark[0], shared.dark[0]);
    assert_ne!(blocks.gas.cells, shared.gas.cells);
    let (momentum, size) = blocks.momentum();
    assert!(momentum.into_iter().all(|p| p.abs() < 1e-10 * size));
    println!("{report:?}, total momentum {momentum:?}, absolute sum {size:e}");
}

fn magnetized() -> Universe {
    let mut run = mixed();
    let field = Carried::uniform(&run.gas, [0., 0., 1e-4])
        .unwrap()
        .damped(&run.gas)
        .unwrap();
    run.carry(field).unwrap();
    run
}

#[test]
fn magnetic_bin_zero_matches_the_shared_solver() {
    let (mut shared, mut blocks) = (magnetized(), magnetized());
    shared.step(END).unwrap();
    let report = blocks.step_dark_blocks(END, 1., 0).unwrap();
    assert_eq!(report.particles_per_bin, [64]);
    assert_eq!(report.finest_intervals, 1);
    same(&shared, &blocks);
    assert!(blocks.carried().unwrap().grown > 0.);
}

#[test]
fn a_magnetic_step_subcycles_only_the_dark_pairs() {
    let (mut shared, mut blocks) = (magnetized(), magnetized());
    shared.step(END).unwrap();
    let report = blocks.step_dark_blocks(END, 1e-5, 8).unwrap();
    assert_eq!(blocks.a, END);
    assert_eq!(blocks.steps, 1);
    assert!(report.particles_per_bin.iter().filter(|&&n| n > 0).count() >= 2);
    assert!(report.pair_kicks_per_bin.iter().skip(1).any(|&n| n > 0));
    assert_ne!(shared.dark[0], blocks.dark[0]);
    // The field and moving mesh use the same opening pull. The corrected
    // dark positions affect the closing gas kick and the next step.
    assert_eq!(shared.gas.sites, blocks.gas.sites);
    assert_eq!(shared.carried(), blocks.carried());
    assert_ne!(shared.gas.cells, blocks.gas.cells);
    let (momentum, size) = blocks.momentum();
    assert!(momentum.into_iter().all(|p| p.abs() < 1e-10 * size));
    println!("{report:?}, total momentum {momentum:?}, absolute sum {size:e}");
}

#[test]
fn magnetic_rejections_leave_the_box_unchanged() {
    let (mut trial, before) = (magnetized(), magnetized());
    assert!(trial.step_dark_blocks(END, 1e-8, 0).is_err());
    let stars = StarConfig {
        h: 0.678,
        target_mass: 1e-6,
        seed: [17; 32],
        wind: None,
    };
    assert!(trial.enable_stars(stars).is_err());
    assert!(trial.sources().is_none());
    trial.lightest = 0.001;
    assert!(trial.step(END).is_err());
    trial.lightest = 0.;
    same(&trial, &before);
    assert_eq!(trial.gas.cool, before.gas.cool);
    let mut stellar = mixed();
    stellar.enable_stars(stars).unwrap();
    let field = Carried::uniform(&stellar.gas, [0., 0., 1e-4]).unwrap();
    assert!(stellar.carry(field).is_err());
    assert!(stellar.carried().is_none());
    assert!(stellar.sources().is_some());
}
