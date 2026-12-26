//! Independent controls registered in benchmarks/discs/magnetic-disc/PROTOCOL.md.
use mhd_vector_pot::{
    moving3::OrbitalShear3,
    shearing::{Config, Disc, Gravity, Initial, ShearingBox},
};
use moving_mesh::parallel::{peers, with_threads};
use std::f64::consts::{PI, TAU};
const G: f64 = 0.05;

fn config(nz: usize) -> Config {
    Config {
        cells: [8, 8, nz],
        lengths: [1.; 3],
        orbit: OrbitalShear3 {
            rate: 1.,
            shear: 1.5,
        },
        gamma: 5. / 3.,
        mean: [0.125, 0.25, 0.05],
        vertical_speed: 0.,
    }
}
fn physics(nz: usize) -> Disc {
    Disc {
        gravity: if nz == 1 {
            Gravity::Sheet(G)
        } else {
            Gravity::Periodic(G)
        },
        beta: Some(2.),
        regularize: true,
    }
}
fn rest() -> Initial {
    Initial {
        density: 1.,
        pressure: 0.6,
        peculiar: [0.; 3],
        potential: [0.; 3],
        phi: 0.,
    }
}
fn small(x: f64, limit: f64) {
    assert!(x.abs() <= limit, "{x} vs {limit}");
}

#[test]
fn oblique_sheet_and_volume_match_the_physical_wavevector() {
    for nz in [1, 7] {
        let c = config(nz);
        let law = physics(nz).gravity;
        let n = c.cells.iter().product();
        let initial = c.mesh(0.).unwrap();
        let m: Vec<_> = (0..n)
            .map(|i| {
                let [x, y, z] = initial.position(i);
                initial.volume() * (1. + 0.1 * (TAU * (x + y + if nz == 1 { 0. } else { z })).cos())
            })
            .collect();
        for t in [-0.28, 0., 0.17, 2. / 3., 1.] {
            let mesh = c.mesh(t).unwrap();
            let field = mesh.gravity(law, &m).unwrap();
            let k = [TAU * (1. + 1.5 * t), TAU, if nz == 1 { 0. } else { TAU }];
            let k2 = k.iter().map(|x| x * x).sum::<f64>();
            let amp = if nz == 1 {
                -2. * PI * G * 0.1 / k2.sqrt()
            } else {
                -4. * PI * G * 0.1 / k2
            };
            let mut net = [0.; 3];
            let mut error = 0.0_f64;
            for (i, &mass) in m.iter().enumerate() {
                let p = mesh.position(i);
                let angle = (0..3).map(|d| k[d] * p[d]).sum::<f64>();
                error = error.max((field.potential[i] - amp * angle.cos()).abs());
                for d in 0..3 {
                    error = error.max((field.acceleration[i][d] - amp * k[d] * angle.sin()).abs());
                    net[d] += mass * field.acceleration[i][d];
                }
            }
            small(error, 2e-12);
            for f in net {
                small(f, 2e-12);
            }
            let energy = |time| c.mesh(time).unwrap().gravity(law, &m).unwrap().energy;
            let defect = (energy(t + 1e-5) - energy(t - 1e-5)) / 2e-5 - field.shear_power;
            small(defect, 1e-8);
            println!("FORCE {nz} {t} {error:.12e} {defect:.12e}");
            let uniform = mesh.gravity(law, &vec![1. / n as f64; n]).unwrap();
            for a in uniform.acceleration.iter().flatten() {
                small(*a, 2e-12);
            }
            let mut point = vec![0.; n];
            point[n / 3] = 1.;
            for a in mesh.gravity(law, &point).unwrap().acceleration[n / 3] {
                small(a, 2e-12);
            }
        }
    }
}

#[test]
fn cooling_removes_only_heat_in_a_winding_field() {
    for nz in [1, 4] {
        let c = config(nz);
        let mut sim = ShearingBox::new_disc(c, physics(nz), |_| rest()).unwrap();
        for _ in 0..128 {
            sim.step(1. / 128.).unwrap();
        }
        let p = 0.6 * (-0.5_f64).exp();
        let diagnostics = sim.diagnostics().unwrap();
        let ex = sim.snapshot().exchange;
        for q in sim.primitives().unwrap() {
            small(q.pressure - p, 1e-11);
        }
        small(ex.cooled - (0.6 - p) / (c.gamma - 1.), 1e-11);
        small(ex.seam[4] + 0.029296875, 1e-11);
        for x in diagnostics.budget {
            small(x, 1e-11);
        }
        println!(
            "COOL {nz} {:.12e} {:.12e} {:.12e}",
            diagnostics.minimum_pressure, ex.cooled, ex.seam[4]
        );
    }
}

#[test]
fn cooling_history_preserves_small_losses_after_large_ones() {
    let mut c = config(16);
    c.cells = [16; 3];
    c.mean = [0.; 3];
    c.orbit.shear = 0.;
    let beta = 1. / 2048.;
    let dt = beta / 16.;
    let mut sim = ShearingBox::new_disc(
        c,
        Disc {
            beta: Some(beta),
            ..Disc::default()
        },
        |_| Initial {
            pressure: 512.,
            ..rest()
        },
    )
    .unwrap();
    // Independent analytic integral, plus the old accumulation order on
    // the same two half steps. The uniform fluid has zero intercell work.
    let mut naive = 0.;
    let mut thermal = sim.snapshot().state[0].conserved[4];
    let fraction = -(-dt / (2. * beta)).exp_m1();
    for _ in 0..128 {
        sim.step(dt).unwrap();
        for _ in 0..2 {
            let loss =
                fraction * sim.mesh().volume() * (thermal / sim.mesh().volume() * (c.gamma - 1.))
                    / (c.gamma - 1.);
            thermal -= loss;
            for _ in &sim.snapshot().state {
                naive += loss;
            }
        }
        assert!(
            sim.snapshot()
                .state
                .iter()
                .all(|s| s.conserved[4] == thermal)
        );
    }
    let exact = 512. / (c.gamma - 1.) * -(-128. * dt / beta).exp_m1();
    let error = sim.snapshot().exchange.cooled - exact;
    let budget = sim.diagnostics().unwrap().budget[4];
    println!(
        "HISTORY naive={:.12e} corrected={error:.12e} budget={budget:.12e}",
        naive - exact
    );
    small(error, 1e-11);
    small(budget, 1e-11);
}

fn perturbed(nz: usize, boost: f64) -> ShearingBox {
    let c = Config {
        vertical_speed: boost,
        ..config(nz)
    };
    ShearingBox::new_disc(c, physics(nz), |[x, _, _]| Initial {
        density: 1. + 0.1 * (TAU * x).cos(),
        potential: [0., 0.0001 * (TAU * x).sin(), 0.],
        ..rest()
    })
    .unwrap()
}

#[test]
fn moving_mass_work_and_heat_balance_in_both_geometries() {
    for nz in [1, 4] {
        let mut sim = perturbed(nz, 0.);
        let mut moving = perturbed(nz, 0.25);
        for _ in 0..16 {
            sim.step(1. / 512.).unwrap();
            moving.step(1. / 512.).unwrap();
        }
        let d = sim.diagnostics().unwrap();
        let ex = sim.snapshot().exchange;
        println!("SOURCES {nz} {:.12e} {:.12e}", ex.cooled, ex.gravity[4]);
        assert!(ex.cooled > 0. && ex.gravity[4] > 0.);
        small(d.gravity_balance, 1e-8);
        for a in d.budget {
            small(a, 1e-10);
        }
        for g in &ex.gravity[1..4] {
            small(*g, 2e-12);
        }
        let q = sim.primitives().unwrap();
        assert!(q[4].velocity[0] < 0. && q[3].velocity[0] > 0.);
        for (u, v) in q.iter().zip(moving.primitives().unwrap()) {
            small(u.pressure - v.pressure, 1e-11);
            small(u.density - v.density, 1e-11);
            for j in 0..3 {
                small(u.magnetic[j] - v.magnetic[j], 1e-11);
                small(
                    u.velocity[j] - v.velocity[j] + if j == 2 { 0.25 } else { 0. },
                    1e-11,
                );
            }
        }
        println!(
            "WORK {nz} {:.12e} {:.12e} {:.12e}",
            d.gravity_balance, ex.gravity[4], ex.cooled
        );
    }
}

#[test]
fn rollback_and_coupled_restart_across_layouts() {
    let mut sim = perturbed(4, 0.);
    for _ in 0..5 {
        sim.step(1. / 512.).unwrap();
    }
    let parent = sim.checkpoint().unwrap();
    assert!(sim.step(0.2).is_err());
    assert_eq!(sim.checkpoint().unwrap(), parent);
    for _ in 0..4 {
        sim.step(1. / 512.).unwrap();
    }
    let expected = sim.checkpoint().unwrap();
    for bytes in peers::local::run(2, |_| {
        with_threads(2, || {
            let mut sim = ShearingBox::restart(&parent).unwrap();
            for _ in 0..4 {
                sim.step(1. / 512.).unwrap();
            }
            sim.checkpoint().unwrap()
        })
        .unwrap()
    }) {
        assert!(bytes == expected);
    }
    let mut broken = parent;
    broken[95] ^= 1;
    assert!(ShearingBox::restart(&broken).is_err());
    for disc in [
        physics(1),
        Disc {
            beta: Some(0.),
            ..physics(4)
        },
        Disc {
            gravity: Gravity::Periodic(f64::NAN),
            ..physics(4)
        },
    ] {
        assert!(ShearingBox::new_disc(config(4), disc, |_| rest()).is_err());
    }
}

#[test]
fn pressure_jump_exchanges_energy_without_creating_heat() {
    // At a step the limited and unlimited traces may differ. Check the
    // direction, conservation and the pressure-balanced control directly.
    let mut c = config(1);
    c.orbit.shear = 0.;
    c.mean = [0.; 3];
    for contact in [false, true] {
        let mut sim = ShearingBox::new_disc(
            c,
            Disc {
                regularize: true,
                ..Disc::default()
            },
            |[x, _, _]| {
                let ratio = if x < 0. { 1. } else { 2. };
                Initial {
                    density: ratio,
                    pressure: if contact { 1. } else { ratio },
                    ..rest()
                }
            },
        )
        .unwrap();
        sim.step(1e-4).unwrap();
        let q = sim.primitives().unwrap();
        assert!(q[3].density > 1. && q[4].density < 2.);
        small(q.iter().map(|p| p.density).sum::<f64>() - 96., 1e-12);
        if contact {
            for cell in q {
                small(cell.pressure - 1., 1e-12);
            }
        } else {
            assert!(q[3].pressure > 1. && q[4].pressure < 2.);
        }
        let d = sim.diagnostics().unwrap();
        for r in d.budget {
            small(r, 1e-12);
        }
        println!("JUMP {contact} {:.12e}", d.budget[4]);
    }
}

#[test]
fn filter_periodic_modes_keep_axial_rates_and_separate_mixed_modes() {
    // An initially stationary fluid has zero ideal EMF at the first
    // derivative. Subtract the unfiltered evolution and extrapolate to
    // zero step to isolate the filter, including for a nonzero curl.
    let mut c = config(16);
    c.mean = [0.; 3];
    c.orbit.shear = 0.;
    let h = 1. / 16.;
    c.cells = [16; 3];
    for [mx, my, mz] in [
        [0., 0., 0.],
        [0., 0., 1.],
        [0., 0., 4.],
        [0., 0., 8.],
        [2., 1., 0.],
        [1., 2., 3.],
        [4., 0., 4.],
    ] {
        let symbol = |m: f64| 4. * (PI * m * h).sin().powi(2);
        let amplitude = |regularize, dt| {
            let disc = Disc {
                regularize,
                ..Disc::default()
            };
            let mut s = ShearingBox::new_disc(c, disc, |[x, y, z]| Initial {
                potential: [
                    0.,
                    0.,
                    1e-4 * (TAU
                        * (mx * (x + 0.5 - h / 2.) + my * (y - h / 2.) + mz * (z - h / 2.)))
                        .cos(),
                ],
                ..rest()
            })
            .unwrap();
            s.step(dt).unwrap();
            s.snapshot().state[0].potential[2] / 1e-4
        };
        let rate = |dt| (amplitude(false, dt) - amplitude(true, dt)) / dt;
        let measured = 2. * rate(1e-6) - rate(2e-6);
        let speed = (1.
            + 1e-8 * ((TAU * mx * h).sin().powi(2) + (TAU * my * h).sin().powi(2)) / h.powi(2))
        .sqrt();
        let expected = 0.01 * speed / h * ((symbol(mx) + symbol(my)).powi(2) + symbol(mz).powi(2));
        println!("FILTER {mx} {my} {mz} {measured:.12e} {expected:.12e}");
        small(measured - expected, 1e-6);
    }
}

#[test]
fn wall_filter_retains_the_residual_stencil_with_reflected_neighbours() {
    // A_z must be odd at both walls. The curl of this perturbation is
    // zero, so the sound speed is the same everywhere.
    let mut c = config(16);
    c.mean = [0.; 3];
    c.orbit.shear = 0.;
    let h = 1. / 16.;
    for mode in [1., 2., 8., 16.] {
        let phase = PI * mode * h;
        let amplitude = |regularize, dt| {
            let disc = Disc {
                gravity: Gravity::Stratified { g: 0., nu: 0. },
                regularize,
                ..Disc::default()
            };
            let mut s = ShearingBox::new_disc(c, disc, |[_, _, z]| Initial {
                potential: [0., 0., (PI * mode * z).sin()],
                ..rest()
            })
            .unwrap();
            s.step(dt).unwrap();
            s.snapshot().state[0].potential[2] / (phase / 2.).sin()
        };
        let rate = |dt| (amplitude(false, dt) - amplitude(true, dt)) / dt;
        let measured = 2. * rate(1e-5) - rate(2e-5);
        let expected = 0.01 / h * 16. * (phase / 2.).sin().powi(6);
        println!("WALL {mode} {measured:.12e} {expected:.12e}");
        small(measured - expected, 1e-6);
    }
}
