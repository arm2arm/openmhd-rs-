//! Engineering controls for the isolated laboratory-frame half problem.
//! These do not replace the independently reviewed 263-row B-WALL campaign.
use mhd_core::wall::{Branch, Error, Incident, Limits, Owner, Patch, Stage, solve};
use mhd_core::{Primitive, cross, dot};

fn incident(a: f64) -> Incident {
    Incident {
        gas: Primitive {
            density: 1.0,
            pressure: 1.0,
            velocity: [a, 0.3, -0.4],
            magnetic: [0.0, 0.2, 0.3],
        },
        gamma: 5.0 / 3.0,
        mu0: 1.0,
        owner: Owner {
            cell_id: (1 << 64) + 42,
            epochs: [5, 8, 13],
            patch: Patch::Xp,
        },
        wall: [0.0; 3],
        face: [1.0, 0.2, 0.7],
        origin: [0.625, 0.25, 0.5625],
        area: 1.0,
        time: 0.0,
        dt_weight: 1.0 / 32.0,
    }
}

fn near(x: f64, expected: f64, scale: f64) {
    assert!(
        (x - expected).abs() <= 1e-12 * scale,
        "{x:?} versus {expected:?}"
    );
}

#[test]
fn contact_keeps_thermal_and_magnetic_pressure_distinct() {
    let q = incident(0.0);
    let s = solve(q, q.owner, Limits::default()).unwrap();
    assert_eq!(s.branch, Branch::Contact);
    assert_eq!(s.waves, [0.0, 0.0]);
    assert_eq!(s.star.pressure, 1.0);
    assert_eq!(s.star.magnetic, q.gas.magnetic);
    near(s.traction, 213.0 / 200.0, 1.0);
    near(s.normal_emf, 0.17, 1.0);
    assert_eq!(s.wall_flux.induction, [0.0; 3]);
    // Exact integer comparison at the common denominator 2^55.
    let denom = 1_u128 << 55;
    let scaled = |x: f64| (x * denom as f64) as u128;
    assert!((1.0..2.0).contains(&s.cfl));
    let threshold = 5 * denom.pow(2) + 3 * (scaled(0.2).pow(2) + scaled(0.3).pow(2));
    assert!(3 * scaled(s.cfl).pow(2) >= threshold);
    assert!(3 * scaled(s.cfl.next_down()).pow(2) < threshold);
    assert_eq!(s.root.bisections, 0);
}

#[test]
fn exact_fast_speed_is_not_padded_at_contact() {
    let mut q = incident(0.0);
    q.gas.magnetic = [0.0; 3];
    q.gas.pressure = 3.0;
    q.gas.density = 5.0;
    let s = solve(q, q.owner, Limits::default()).unwrap();
    assert_eq!(s.cfl, 1.0);
}

#[test]
fn positive_fan_even_when_mirror_traction_is_negative() {
    let q = incident(-1.0);
    assert!(213.0 / 200.0 - (539.0_f64 / 300.0).sqrt() < 0.0);
    let s = solve(q, q.owner, Limits::default()).unwrap();
    assert_eq!(s.branch, Branch::Fan);
    let x = 539.0_f64 / 300.0;
    let y = (x.powf(1.5) - 0.065).powf(2.0 / 3.0);
    let t = (y - 5.0 / 3.0) / 0.13;
    near(s.traction, t.powi(5) + 0.065 * t.powi(6), 1.0);
    assert!(s.traction > 0.0 && s.waves[0] < s.waves[1] && s.waves[1] < 0.0);
    assert!(s.cfl >= 1.0 + x.sqrt());
}

#[test]
fn gas_only_fan_does_not_divide_by_field_strength() {
    let mut q = incident(-(5.0_f64 / 3.0).sqrt());
    q.gas.magnetic = [0.0; 3];
    let s = solve(q, q.owner, Limits::default()).unwrap();
    near(s.star.density, 8.0 / 27.0, 1.0);
    near(s.star.pressure, 32.0 / 243.0, 1.0);
    assert_eq!(s.traction, s.star.pressure);
    assert!(s.root.bracket[0] <= 2.0 / 3.0 && s.root.bracket[1] >= 2.0 / 3.0);
}

#[test]
fn shock_compression_and_energy_jump() {
    let a = (1091.0_f64 / 800.0).sqrt();
    let q = incident(a);
    let s = solve(q, q.owner, Limits::default()).unwrap();
    assert_eq!(s.branch, Branch::Shock);
    near(s.star.density, 2.0, 1.0);
    near(s.star.pressure, 1413.0 / 400.0, 1.0);
    near(s.traction, 1517.0 / 400.0, 1.0);
    near(s.waves[0], -a, a);
    let r = s.star.density;
    let m = 0.5 * dot(s.star.magnetic, s.star.magnetic);
    near(
        (1.5 * s.star.pressure + m) / r - 1.565,
        0.5 * (s.traction + 1.065) * (1.0 - 1.0 / r),
        1.065,
    );
    assert!(s.star.pressure > r.powf(5.0 / 3.0));
}

#[test]
fn strong_shock_keeps_the_transformed_bracket() {
    let mut q = incident(f64::from_bits(0x4061_c04c_eaea_c52d));
    q.gas.magnetic = [0.0, 200.0_f64.sqrt(), 0.0];
    let s = solve(q, q.owner, Limits::default()).unwrap();
    let root = s.root;
    assert!(root.point > 29.0 && s.star.density > 3.9 && s.star.density < 4.0);
    assert!(root.pressure[1] - root.pressure[0] <= 101e-12);
    assert!(root.velocity_error_bound <= q.gas.velocity[0] * 1e-12);
    let exponent = i32::from(root.expansions) - i32::from(root.bisections);
    assert_eq!(root.bracket[1] - root.bracket[0], 2.0_f64.powi(exponent));
    assert!(s.cfl >= -s.waves[0]);
}

fn check_weak_shock(a: f64) {
    let mut q = incident(a);
    q.gas.velocity = [a, 0.0, 0.0];
    q.gas.magnetic = [0.0; 3];
    let s = solve(q, q.owner, Limits::default()).unwrap();
    // Gas Hugoniot gives 3 |s|^2 + 2 a |s| - a^2 - 5 = 0.
    let exact = ((15.0 + 4.0 * a * a).sqrt() - a) / 3.0;
    assert_eq!(s.branch, Branch::Shock);
    near(-s.waves[0], exact, exact);
    assert_eq!(s.waves[0], s.waves[1]);
    assert!(s.cfl >= exact);
}

#[test]
fn weak_shock_speed_near_contact() {
    check_weak_shock(2.0_f64.powi(-43));
}

#[test]
fn small_compression_has_the_gas_hugoniot_speed() {
    check_weak_shock(2.0_f64.powi(-22));
}

#[test]
fn weak_shock_speed_at_two_to_minus_fifty() {
    check_weak_shock(2.0_f64.powi(-50));
}

#[test]
fn large_wall_boost_cannot_drop_a_resolved_relative_velocity() {
    let mut q = incident(0.0);
    q.gas.velocity = [0.0, 1.0, 0.0];
    q.wall = [0.0, 2.0_f64.powi(55), 0.0];
    q.gas.magnetic = [0.0, 0.0, 1.0];
    assert_eq!(
        solve(q, q.owner, Limits::default()).unwrap_err(),
        Error::RelativeVelocityUnresolved
    );
}

#[test]
fn lab_emf_retains_a_small_slip_component() {
    let mut q = incident(0.0);
    q.gas.velocity = [0.0, 2.0_f64.powi(-45), 0.0];
    q.wall = [0.0, 1024.0, 0.0];
    q.gas.magnetic = [0.0, 0.0, 1.0];
    let s = solve(q, q.owner, Limits::default()).unwrap();
    assert_eq!(s.emf, [q.gas.velocity[1], 0.0, 0.0]);
    assert_eq!(s.normal_emf, -1024.0);
}

#[test]
fn translating_wall_transforms_work_once_and_balances_support() {
    let mut q = incident(0.0);
    q.owner.patch = Patch::Ym;
    q.wall = [2.0, -1.0, 0.5];
    q.gas.velocity = [2.3, -1.0, 0.1];
    q.gas.magnetic = [0.2, 0.0, 0.3];
    q.area = 1.5;
    let s = solve(q, q.owner, Limits::default()).unwrap();
    assert_eq!(s.wall_flux.energy, 0.0);
    assert_eq!(s.lab_flux.energy, s.traction);
    assert_eq!(s.lab_flux.mass, 0.0);
    assert_eq!(s.lab_flux.metal, 0.0);
    assert_eq!(s.lab_flux.cold, 0.0);
    assert_eq!(s.lab_flux.induction, [0.0; 3]);
    assert_eq!(s.lab_flux.momentum, [0.0, -s.traction, 0.0]);
    assert_eq!(s.gas.work, -s.lab_flux.energy * q.area * q.dt_weight);
    assert_eq!(s.gas.work, -s.support.work);
    assert_eq!(s.gas.impulse, s.support.impulse.map(|x| -x));
    assert_eq!(s.gas.torque, s.support.torque.map(|x| -x));
    let arm = std::array::from_fn(|i| q.face[i] - q.origin[i]);
    assert_eq!(s.gas.torque, cross(arm, s.gas.impulse));
    near(s.normal_emf, 0.17, 1.0);
    for (x, y) in s.emf.into_iter().zip(cross(q.gas.velocity, q.gas.magnetic)) {
        near(x, y, 1.0);
    }
}

#[test]
fn vacuum_without_a_positive_state_has_no_flux() {
    let q = incident(-5.0);
    assert!(matches!(
        solve(q, q.owner, Limits::default()),
        Err(Error::VacuumEncounter(_))
    ));
}

#[test]
fn unresolved_vacuum_edge_has_no_pressure_floor() {
    let mut q = incident(-3.0 * (5.0_f64 / 3.0).sqrt());
    q.gas.magnetic = [0.0; 3];
    assert!(matches!(
        solve(q, q.owner, Limits::default()),
        Err(Error::VacuumThresholdUnresolved(_))
    ));
}

#[test]
fn stale_geometry_has_no_exchange() {
    let q = incident(0.0);
    let mut owner = q.owner;
    owner.epochs[0] += 1;
    assert_eq!(
        solve(q, owner, Limits::default()).unwrap_err(),
        Error::GeometryEpochMismatch
    );
}

#[test]
fn incident_normal_field_is_rejected_before_projection() {
    let mut q = incident(0.0);
    q.gas.magnetic[0] = 0.125;
    assert_eq!(
        solve(q, q.owner, Limits::default()).unwrap_err(),
        Error::NormalField
    );
}

#[test]
fn bracket_overflow_is_typed() {
    let q = incident(f64::MAX);
    assert!(matches!(
        solve(q, q.owner, Limits::default()),
        Err(Error::PressureUnresolved {
            stage: Stage::ShockBracket,
            bisections: 0,
            ..
        })
    ));
}

#[test]
fn exhausted_bisections_return_no_trial() {
    let q = incident((1091.0_f64 / 800.0).sqrt());
    let limits = Limits {
        bisections: 0,
        ..Limits::default()
    };
    assert_eq!(
        solve(q, q.owner, limits).unwrap_err(),
        Error::PressureUnresolved {
            stage: Stage::ShockBisection,
            expansions: 0,
            bisections: 0,
        }
    );
}
