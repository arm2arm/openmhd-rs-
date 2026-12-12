use cosmology::{
    ComovingParticle, ComovingSystem, EntityId, FlatLambdaCdm, ParticleId, ParticleMesh, Vec3,
};
use std::f64::consts::TAU;

fn id(index: usize) -> ParticleId {
    ParticleId::new(EntityId::new(1, index as u64))
}

fn clock_fixture() -> (FlatLambdaCdm, Vec<ComovingParticle>) {
    let background = FlatLambdaCdm::new(1.0, 0.3, 1.0).unwrap();
    let mass = background.mean_density_today();
    let particles = [
        (0.25, [0.997, 0.5, 0.5], [0.06, 0.02, 0.]),
        (0.25, [0.009, 0.5, 0.5], [-0.06, -0.02, 0.]),
        (0.25, [0.455, 0.5, 0.5], [0.0; 3]),
        (0.25, [0.540, 0.5, 0.5], [0.0; 3]),
    ]
    .into_iter()
    .enumerate()
    .map(|(i, (weight, x, velocity))| particle(i, mass * weight, x, velocity, 1.0))
    .collect();
    (background, particles)
}

fn clock_mesh() -> ParticleMesh {
    ParticleMesh::gaussian_split_tsc(32, 1.0, 0.01).unwrap()
}

#[test]
fn single_block_bin_matches_synchronized_gaussian_split_step() {
    let (background, particles) = clock_fixture();
    let mut uniform = ComovingSystem::new(background, clock_mesh(), 1., particles.clone()).unwrap();
    let mut block = ComovingSystem::new(background, clock_mesh(), 1., particles).unwrap();
    let report = block.block_step_to(1.0001, 1., 0).unwrap();
    uniform.step_to(1.0001).unwrap();
    assert_eq!(report.particles_per_bin, [4]);
    assert_eq!(report.pair_kicks_per_bin, [4]);
    assert_eq!(report.finest_intervals, 1);
    for (a, b) in block.particles().iter().zip(uniform.particles()) {
        assert_eq!(a.id(), b.id());
        assert_eq!(a.mass(), b.mass());
        for (x, y) in a.position().into_iter().zip(b.position()) {
            assert!((x - y).abs() <= 2e-15, "{x} versus {y}");
        }
        for (x, y) in a
            .canonical_momentum()
            .into_iter()
            .zip(b.canonical_momentum())
        {
            assert!((x - y).abs() <= 2e-14, "{x} versus {y}");
        }
    }
}

#[test]
fn block_clocks_refine_close_periodic_pair_and_conserve_momentum() {
    let (background, particles) = clock_fixture();
    let total_momentum = |particles: &[ComovingParticle]| -> Vec3 {
        std::array::from_fn(|axis| {
            particles
                .iter()
                .map(|p| p.mass() * p.canonical_momentum()[axis])
                .sum()
        })
    };
    let initial_momentum = total_momentum(&particles);
    let mut block = ComovingSystem::new(background, clock_mesh(), 1., particles.clone()).unwrap();
    let mut coarse = ComovingSystem::new(background, clock_mesh(), 1., particles.clone()).unwrap();
    let mut fine = ComovingSystem::new(background, clock_mesh(), 1., particles).unwrap();
    let end = 1.004_f64;
    let report = block.block_step_to(end, 0.001, 12).unwrap();
    coarse.step_to(end).unwrap();
    for tick in 1..=64 {
        let a = if tick == 64 {
            end
        } else {
            end.powf(f64::from(tick) / 64.)
        };
        fine.step_to(a).unwrap();
    }
    assert_eq!(block.scale_factor(), end);
    assert_eq!(report.particles_per_bin.iter().sum::<usize>(), 4);
    assert!(
        report
            .particles_per_bin
            .iter()
            .filter(|&&count| count > 0)
            .count()
            >= 2
    );
    assert_eq!(report.particles_per_bin.last(), Some(&2));
    assert_eq!(
        report.pair_kicks_per_bin.last(),
        Some(&(2 * u64::from(report.finest_intervals)))
    );
    assert!(report.pair_kicks_per_bin.iter().sum::<u64>() < 4 * u64::from(report.finest_intervals));
    assert_eq!(report.mesh_evaluations, 2);
    for (a, b) in total_momentum(block.particles())
        .into_iter()
        .zip(initial_momentum)
    {
        assert!((a - b).abs() <= 2e-14);
    }
    let error = |system: &ComovingSystem| {
        system
            .particles()
            .iter()
            .zip(fine.particles())
            .flat_map(|(a, b)| {
                a.canonical_momentum()
                    .into_iter()
                    .zip(b.canonical_momentum())
            })
            .map(|(a, b)| (a - b).abs())
            .fold(0., f64::max)
    };
    eprintln!(
        "mixed bins {:?}, pair kicks {:?}, momentum errors {:.5e} and {:.5e}",
        report.particles_per_bin,
        report.pair_kicks_per_bin,
        error(&block),
        error(&coarse)
    );
    assert!(error(&block) < 0.25 * error(&coarse));
}

#[test]
fn block_step_failure_and_restart_keep_synchronized_state() {
    let (background, particles) = clock_fixture();
    let mut system = ComovingSystem::new(background, clock_mesh(), 1., particles.clone()).unwrap();
    let forces = system.forces().to_vec();
    assert!(system.block_step_to(1.004, 0.001, 0).is_err());
    assert!(system.block_step_to(1.004, f64::NAN, 8).is_err());
    assert_eq!(system.scale_factor(), 1.);
    assert_eq!(system.particles(), particles);
    assert_eq!(system.forces(), forces);
    let ordinary_pm = ParticleMesh::new(16, 1.).unwrap();
    let mut unsupported = ComovingSystem::new(background, ordinary_pm, 1., particles).unwrap();
    assert!(unsupported.block_step_to(1.002, 0.001, 8).is_err());
    assert_eq!(unsupported.scale_factor(), 1.);
    system.block_step_to(1.002, 0.001, 8).unwrap();
    let mut restored =
        ComovingSystem::new(background, clock_mesh(), 1.002, system.particles().to_vec()).unwrap();
    let reused = system.block_step_to(1.005, 0.001, 8).unwrap();
    let refreshed = restored.block_step_to(1.005, 0.001, 8).unwrap();
    assert_eq!(reused.mesh_evaluations, 1);
    assert_eq!(refreshed.mesh_evaluations, 2);
    assert_eq!(reused.particles_per_bin, refreshed.particles_per_bin);
    assert_eq!(reused.pair_kicks_per_bin, refreshed.pair_kicks_per_bin);
    assert_eq!(system.particles(), restored.particles());
    assert_eq!(system.forces(), restored.forces());

    // A shared-clock drift between adaptive steps must discard the index
    // along with the mesh-force cache.
    system.step_to(1.007).unwrap();
    let mut restored =
        ComovingSystem::new(background, clock_mesh(), 1.007, system.particles().to_vec()).unwrap();
    let resumed = system.block_step_to(1.009, 0.001, 8).unwrap();
    let refreshed = restored.block_step_to(1.009, 0.001, 8).unwrap();
    assert_eq!(resumed, refreshed);
    assert_eq!(system.particles(), restored.particles());
    assert_eq!(system.forces(), restored.forces());
}

fn particle(index: usize, mass: f64, position: Vec3, velocity: Vec3, a: f64) -> ComovingParticle {
    ComovingParticle::from_peculiar_velocity(id(index), mass, position, velocity, a).unwrap()
}

fn lattice(side: usize, offset: f64) -> impl Iterator<Item = (usize, Vec3)> {
    (0..side.pow(3)).map(move |i| {
        let index = [i % side, i / side % side, i / (side * side)];
        (i, index.map(|j| (j as f64 + offset) / side as f64))
    })
}

#[test]
fn flat_background_and_eds_time_factors_match_analytic_values() {
    let flat = FlatLambdaCdm::new(2.0, 0.3, 0.7).unwrap();
    assert_eq!(flat.hubble(1.0).unwrap(), 2.0);
    assert!((flat.hubble(0.5).unwrap() / 2.0 - 3.1_f64.sqrt()).abs() < 4e-16);
    let eds = FlatLambdaCdm::new(1.5, 1.0, 1.0).unwrap();
    let (a, b) = (0.25_f64, 1.0_f64);
    let mid = (a * b).sqrt();
    let (kick_before, drift, kick_after) = eds.step_factors(a, b).unwrap();
    let reference = [
        2.0 / 1.5 * (mid.sqrt() - a.sqrt()),
        2.0 / 1.5 * (a.sqrt().recip() - b.sqrt().recip()),
        2.0 / 1.5 * (b.sqrt() - mid.sqrt()),
    ];
    for (measured, exact) in [kick_before, drift, kick_after].into_iter().zip(reference) {
        assert!(
            (measured / exact - 1.0).abs() < 4e-15,
            "{measured} versus {exact}"
        );
    }
    assert!(FlatLambdaCdm::new(1.0, 1.01, 1.0).is_err());
    assert!(eds.step_factors(a, a).is_err());
}

#[test]
fn uniform_density_free_streams_with_periodic_wrapping() {
    let cosmology = FlatLambdaCdm::new(1.0, 1.0, 1.0).unwrap();
    let a = 0.25;
    let b = 0.5_f64;
    let velocity = [1.2, -0.5, 0.25];
    let side = 8_usize;
    let mass = cosmology.mean_density_today() / side.pow(3) as f64;
    let particles = lattice(side, 0.0)
        .map(|(i, x)| particle(i, mass, x, velocity, a))
        .collect();
    let mut system = ComovingSystem::new(
        cosmology,
        ParticleMesh::new(side, 1.0).unwrap(),
        a,
        particles,
    )
    .unwrap();
    for g in system.forces() {
        assert_eq!(*g, [0.0; 3]);
    }
    system.step_to(b).unwrap();
    let drift = 2.0 * (a.sqrt().recip() - b.sqrt().recip());
    for (p, (_, initial)) in system.particles().iter().zip(lattice(side, 0.0)) {
        for axis in 0..3 {
            let expected = (initial[axis] + drift * a * velocity[axis]).rem_euclid(1.0);
            assert!((p.position()[axis] - expected).abs() < 2e-14);
            assert!((p.canonical_momentum()[axis] - a * velocity[axis]).abs() < 2e-14);
        }
    }
    assert!(system.forces().iter().flatten().all(|g| g.abs() < 2e-14));
}

fn check_force_mode(mode: [i32; 3], nyquist: Option<usize>) {
    let side = 8_usize;
    let length = 2.0;
    let mean_density = 0.75;
    let gravitational_constant = 0.6;
    let density_amplitude = 0.2;
    let k = mode.map(|m| TAU * f64::from(m) / length);
    let k2: f64 = k.iter().map(|m| m * m).sum();
    let mean_mass = mean_density * (length / side as f64).powi(3);
    let theta = |x: Vec3| {
        k.iter()
            .zip(x)
            .map(|(m, coordinate)| m * coordinate)
            .sum::<f64>()
            + 0.37
    };
    let particles: Vec<_> = lattice(side, 0.0)
        .map(|(i, x)| {
            let position = x.map(|p| length * p);
            particle(
                i,
                mean_mass * (1.0 + density_amplitude * theta(position).cos()),
                position,
                [0.0; 3],
                1.0,
            )
        })
        .collect();
    let forces = ParticleMesh::new(side, length)
        .unwrap()
        .forces(&particles, gravitational_constant)
        .unwrap();
    let scale = 2.0 * TAU * gravitational_constant * mean_density * density_amplitude / k2;
    for (g, p) in forces.iter().zip(&particles) {
        for (axis, acceleration) in g.iter().enumerate() {
            let expected = if Some(axis) == nyquist {
                0.0
            } else {
                -scale * k[axis] * theta(p.position()).sin()
            };
            assert!(
                (acceleration - expected).abs() < 2e-13,
                "{p:?} axis {axis} {acceleration} versus {expected}"
            );
        }
    }
}

#[test]
fn periodic_poisson_matches_oblique_fourier_force() {
    check_force_mode([1, 2, -1], None);
}

#[test]
fn nyquist_component_has_a_real_spectral_gradient_on_other_axes() {
    check_force_mode([4, 1, 0], Some(0));
}

#[test]
fn matched_assignment_and_gather_have_zero_internal_net_force() {
    let particles = [
        particle(0, 0.3, [0.99, 0.2, 0.1], [0.0; 3], 1.0),
        particle(1, 0.4, [0.01, 0.17, 0.19], [0.0; 3], 1.0),
        particle(2, 0.7, [1.5, -0.025, 0.81], [0.0; 3], 1.0),
    ];
    let mesh = ParticleMesh::new(9, 1.0).unwrap();
    let forces = mesh.forces(&particles, 1.0).unwrap();
    for axis in 0..3 {
        let net = forces
            .iter()
            .zip(particles)
            .map(|(g, p)| g[axis] * p.mass())
            .sum::<f64>();
        assert!(net.abs() < 2e-13, "axis {axis} net force {net}");
    }
    let self_force = mesh.forces(&particles[..1], 1.0).unwrap()[0];
    assert!(self_force.into_iter().all(|g| g.abs() < 2e-13));
}

#[test]
fn parallel_force_gather_preserves_each_particle_component() {
    let particles = [
        particle(0, 0.3, [0.99, 0.2, 0.1], [0.0; 3], 1.0),
        particle(1, 0.4, [0.01, 0.17, 0.19], [0.0; 3], 1.0),
        particle(2, 0.7, [0.42, 0.51, 0.81], [0.0; 3], 1.0),
    ];
    for mesh in [
        ParticleMesh::new(32, 1.0).unwrap(),
        ParticleMesh::gaussian_split(32, 1.0, 0.01).unwrap(),
        ParticleMesh::gaussian_split_tsc(32, 1.0, 0.01).unwrap(),
    ] {
        let serial = mesh.forces(&particles, 1.0).unwrap();
        let parallel = mhd_parallel::with_threads(2, || mesh.forces(&particles, 1.0))
            .unwrap()
            .unwrap();
        assert_eq!(
            serial
                .into_iter()
                .map(|g| g.map(f64::to_bits))
                .collect::<Vec<_>>(),
            parallel
                .into_iter()
                .map(|g| g.map(f64::to_bits))
                .collect::<Vec<_>>()
        );
    }
}

#[test]
fn gaussian_split_resolves_a_softened_pair_across_the_periodic_seam() {
    let spline_radius = 1.0 / 64.0;
    let separation = 1.0 / 256.0;
    // At u = 1/4 the normalized enclosed spline mass is 263/1920.
    // The box image and mean-density contributions are O(separation).
    let unit_force = (263.0 / 1920.0) / (separation * separation);
    let particles = [
        particle(0, 0.25, [1.0 - separation / 2.0, 0.25, 0.5], [0.0; 3], 1.0),
        particle(1, 0.75, [separation / 2.0, 0.25, 0.5], [0.0; 3], 1.0),
    ];
    // Both the two-bucket and three-bucket periodic neighbourhoods are used.
    for side in [25, 40] {
        for mesh in [
            ParticleMesh::gaussian_split(side, 1.0, spline_radius / 2.8).unwrap(),
            ParticleMesh::gaussian_split_tsc(side, 1.0, spline_radius / 2.8).unwrap(),
        ] {
            let forces = mesh.forces(&particles, 1.0).unwrap();
            assert!((forces[0][0] / (0.75 * unit_force) - 1.0).abs() < 5e-5);
            assert!((forces[1][0] / (-0.25 * unit_force) - 1.0).abs() < 5e-5);
            for axis in 0..3 {
                assert!((0.25 * forces[0][axis] + 0.75 * forces[1][axis]).abs() < 1e-11);
            }
        }
    }
}

#[test]
fn gaussian_split_preserves_zero_force_on_coincident_and_uniform_particles() {
    let same_position = [0.993, 0.15, 0.41];
    let coincident = [
        particle(0, 0.3, same_position, [0.0; 3], 1.0),
        particle(1, 0.7, same_position, [0.0; 3], 1.0),
    ];
    let uniform: Vec<_> = lattice(4, 0.375)
        .map(|(i, x)| particle(i, 1.0 / 64.0, x, [0.0; 3], 1.0))
        .collect();
    for mesh in [
        ParticleMesh::gaussian_split(32, 1.0, 0.01).unwrap(),
        ParticleMesh::gaussian_split_tsc(32, 1.0, 0.01).unwrap(),
    ] {
        for particles in [&coincident[..], &uniform] {
            let force = mesh.forces(particles, 1.0).unwrap();
            assert!(force.into_iter().flatten().all(|g| g.abs() < 1e-11));
        }
    }
    assert!(ParticleMesh::gaussian_split(24, 1.0, 0.01).is_err());
    assert!(ParticleMesh::gaussian_split(32, 1.0, 0.0).is_err());
}

// Independent linear displacement equation in ln(a). The second component
// is dD/dln(a). response=1 is the continuum, and a staggered CIC mode has
// response=sin(kh)/(kh) in the small displacement limit used below.
fn linear_growth(omega_m: f64, response: f64, end: f64) -> [f64; 2] {
    let early = 0.001_f64;
    let lambda = ((1.0 + 24.0 * response).sqrt() - 1.0) / 4.0;
    let start = early.ln();
    let steps = 4096;
    let h = (end.ln() - start) / f64::from(steps);
    let mut state = [1.0, lambda];
    let derive = |time: f64, [d, velocity]: [f64; 2]| {
        let matter = omega_m / (omega_m + (1.0 - omega_m) * (3.0 * time).exp());
        [
            velocity,
            1.5 * matter * response * d - (2.0 - 1.5 * matter) * velocity,
        ]
    };
    let stage = |y: [f64; 2], k: [f64; 2], dt: f64| std::array::from_fn(|i| y[i] + dt * k[i]);
    for i in 0..steps {
        let time = start + f64::from(i) * h;
        let k1 = derive(time, state);
        let k2 = derive(time + h / 2.0, stage(state, k1, h / 2.0));
        let k3 = derive(time + h / 2.0, stage(state, k2, h / 2.0));
        let k4 = derive(time + h, stage(state, k3, h));
        for j in 0..2 {
            state[j] += h / 6.0 * (k1[j] + 2.0 * (k2[j] + k3[j]) + k4[j]);
        }
    }
    state
}

fn growth_error(side: usize, steps: u32, response: f64) -> f64 {
    let a_start = 0.2_f64;
    let a_end = 0.6_f64;
    let omega_m = 0.3;
    let amplitude = 1e-5;
    let background = FlatLambdaCdm::new(1.0, omega_m, 1.0).unwrap();
    let mass = background.mean_density_today() / side.pow(3) as f64;
    let initial = linear_growth(omega_m, response, a_start);
    let expected = linear_growth(omega_m, response, a_end)[0] / initial[0];
    let particles = lattice(side, 0.5)
        .map(|(i, mut x)| {
            let displacement = -amplitude / TAU * (TAU * x[0]).sin();
            let growing_velocity = a_start
                * background.hubble(a_start).unwrap()
                * (initial[1] / initial[0])
                * displacement;
            x[0] += displacement;
            particle(i, mass, x, [growing_velocity, 0.0, 0.0], a_start)
        })
        .collect();
    let mut system = ComovingSystem::new(
        background,
        ParticleMesh::new(side, 1.0).unwrap(),
        a_start,
        particles,
    )
    .unwrap();
    for step in 1..=steps {
        let a = if step == steps {
            a_end
        } else {
            a_start * (a_end / a_start).powf(f64::from(step) / f64::from(steps))
        };
        system.step_to(a).unwrap();
    }
    let sine_projection: f64 = system
        .particles()
        .iter()
        .zip(lattice(side, 0.5))
        .map(|(p, (_, x))| (p.position()[0] - x[0]) * (TAU * x[0]).sin())
        .sum();
    let actual = -2.0 * TAU * sine_projection / (side.pow(3) as f64 * amplitude);
    ((actual - expected) / expected).abs()
}

#[test]
fn mesh_refinement_recovers_flat_lambda_cdm_linear_growth() {
    let coarse = growth_error(8, 48, 1.0);
    let refined = growth_error(16, 48, 1.0);
    eprintln!("continuum growth relative errors at 8 and 16 cells {coarse:.6e} {refined:.6e}");
    assert!(refined < 0.45 * coarse && refined < 0.03);
}

#[test]
fn timestep_refinement_converges_to_fixed_mesh_linear_growth() {
    let wave_spacing = TAU / 8.0;
    let response = wave_spacing.sin() / wave_spacing;
    let errors = [4, 8, 16].map(|steps| growth_error(8, steps, response));
    eprintln!("fixed-mesh growth relative errors at 4, 8 and 16 steps {errors:?}");
    assert!(errors.windows(2).all(|pair| pair[0] > 3.0 * pair[1]));
    assert!(errors[2] < 0.003);
}

#[test]
fn global_acceleration_step_uses_physical_time_and_the_cached_force() {
    let background = FlatLambdaCdm::new(1.0, 0.3, 1.0).unwrap();
    let (a, ceiling, softening, eta) = (0.5_f64, 0.55_f64, 0.01_f64, 0.0025_f64);
    let mass = 0.5 * background.mean_density_today();
    let particles = vec![
        particle(0, mass, [0.494, 0.5, 0.5], [0.0; 3], a),
        particle(1, mass, [0.506, 0.5, 0.5], [0.0; 3], a),
    ];
    let system = ComovingSystem::new(
        background,
        ParticleMesh::gaussian_split_tsc(32, 1.0, softening).unwrap(),
        a,
        particles.clone(),
    )
    .unwrap();
    let cached = system.forces().to_vec();
    let observed = cached
        .iter()
        .map(|&g| g.into_iter().map(|x| x * x).sum::<f64>().sqrt())
        .fold(0.0, f64::max);
    let (next, g_max) = system.acceleration_limited_epoch(ceiling, eta).unwrap();
    let physical_acceleration = observed / a.powi(2);
    let dt = (2.0 * eta * a * softening / physical_acceleration).sqrt();
    let expected = background.hubble(ceiling).unwrap() * dt;
    assert!(a < next && next < ceiling);
    assert!((g_max / observed - 1.0).abs() < 4.0 * f64::EPSILON);
    assert!((next.ln() - a.ln() - expected).abs() < 2e-15);
    assert_eq!(
        system
            .acceleration_limited_epoch(ceiling, 1e6)
            .unwrap()
            .0
            .to_bits(),
        ceiling.to_bits()
    );
    assert!(system.acceleration_limited_epoch(a, eta).is_err());
    assert!(
        system
            .acceleration_limited_epoch(ceiling, f64::NAN)
            .is_err()
    );
    assert_eq!(system.scale_factor(), a);
    assert_eq!(system.forces(), cached);

    let unsoftened =
        ComovingSystem::new(background, ParticleMesh::new(8, 1.0).unwrap(), a, particles).unwrap();
    assert!(unsoftened.acceleration_limited_epoch(ceiling, eta).is_err());
}

#[test]
fn invalid_mass_and_nonadvancing_steps_are_rejected_atomically() {
    let background = FlatLambdaCdm::new(1.0, 0.3, 1.0).unwrap();
    let mass = background.mean_density_today();
    let input = |m| vec![particle(0, m, [0.49, 0.5, 0.51], [0.0; 3], 0.25)];
    assert!(
        ComovingSystem::new(
            background,
            ParticleMesh::new(8, 1.0).unwrap(),
            0.25,
            input(0.99 * mass)
        )
        .is_err()
    );
    let mut system = ComovingSystem::new(
        background,
        ParticleMesh::new(8, 1.0).unwrap(),
        0.25,
        input(mass),
    )
    .unwrap();
    let before = system.particles().to_vec();
    let forces = system.forces().to_vec();
    assert!(system.step_to(0.24).is_err());
    assert_eq!(system.particles(), before);
    assert_eq!(system.forces(), forces);
    assert_eq!(system.scale_factor(), 0.25);
}

#[test]
fn treepm_mixed_clocks_match_the_direct_split_and_restart() {
    let (background, particles) = clock_fixture();
    let tree = || {
        clock_mesh()
            .with_octree(0.3, cosmology::Multipole::Quadrupole)
            .unwrap()
    };
    let mut baseline =
        ComovingSystem::new(background, clock_mesh(), 1., particles.clone()).unwrap();
    let mut tested = ComovingSystem::new(background, tree(), 1., particles.clone()).unwrap();
    assert!(tested.block_step_to(1.004, 0.001, 0).is_err());
    assert_eq!(tested.particles(), particles);
    for a in [1.002, 1.005] {
        let expected = baseline.block_step_to(a, 0.001, 12).unwrap();
        let actual = tested.block_step_to(a, 0.001, 12).unwrap();
        assert_eq!(actual.particles_per_bin, expected.particles_per_bin);
        assert_eq!(actual.pair_kicks_per_bin, expected.pair_kicks_per_bin);
        assert!(actual.particles_per_bin.iter().filter(|&&n| n > 0).count() >= 2);
        for (p, q) in tested.particles().iter().zip(baseline.particles()) {
            for (x, y) in p
                .position()
                .into_iter()
                .chain(p.canonical_momentum())
                .zip(q.position().into_iter().chain(q.canonical_momentum()))
            {
                assert!((x - y).abs() < 2e-13);
            }
        }
    }
    let mut restored = ComovingSystem::new(
        background,
        tree(),
        tested.scale_factor(),
        tested.particles().to_vec(),
    )
    .unwrap();
    restored.block_step_to(1.009, 0.001, 12).unwrap();
    tested.block_step_to(1.009, 0.001, 12).unwrap();
    assert_eq!(restored.particles(), tested.particles());
    assert_eq!(restored.forces(), tested.forces());
}
