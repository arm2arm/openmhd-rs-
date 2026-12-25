//! Initial galaxies: masses, rotation and equilibrium of the parts.

use galaxy_sim::{
    models::{Counts, Galaxy, assemble, parabola},
    system::{GRAVITY, Kind},
    vector::{dot, norm, sub},
};

#[test]
fn the_parts_of_a_galaxy_have_the_right_masses_and_sizes() {
    let galaxy = Galaxy::default();
    let counts = Counts {
        halo: 20_000,
        bulge: 5_000,
        disk: 10_000,
        gas: 2_000,
    };
    let matter = galaxy.sample(counts, 1);
    let half = |kind: Kind| {
        let mut radii: Vec<f64> = matter
            .bodies
            .iter()
            .filter(|body| body.kind == kind)
            .map(|body| {
                let x = body.position;
                if kind == Kind::Disk {
                    x[0].hypot(x[1])
                } else {
                    norm(x)
                }
            })
            .collect();
        radii.sort_by(f64::total_cmp);
        radii[radii.len() / 2]
    };
    // Half-mass radii: Hernquist inside an edge, and 1.678 scale lengths.
    let ball = |size: f64, edge: f64| {
        let root = (0.5_f64).sqrt() * edge / (edge + size);
        size * root / (1.0 - root)
    };
    assert!((half(Kind::Dark) / ball(30.0, 200.0) - 1.0).abs() < 0.02);
    assert!((half(Kind::Bulge) / ball(0.6, 24.0) - 1.0).abs() < 0.03);
    assert!((half(Kind::Disk) / (1.678 * 3.0) - 1.0).abs() < 0.02);

    // Virial theorem of the halo in the spherical part of the gravity.
    let (mut kinetic, mut virial) = (0.0, 0.0);
    for body in matter.bodies.iter().filter(|body| body.kind == Kind::Dark) {
        let r = norm(body.position);
        let disk = 4.0 * (1.0 - (1.0 + r / 3.0) * (-r / 3.0).exp());
        let inside = 100.0 * (r / (r + 30.0)).powi(2) + (r / (r + 0.6)).powi(2) + disk;
        kinetic += dot(body.velocity, body.velocity);
        virial += GRAVITY * inside / r;
    }
    println!("halo: twice kinetic over virial {:.3}", kinetic / virial);
    assert!((kinetic / virial - 1.0).abs() < 0.03);

    // The disk at 8 kpc turns at about 220 km/s.
    let speed = galaxy.circular(8.0).sqrt();
    println!("circular speed at 8 kpc: {speed:.1} km/s");
    assert!((200.0..240.0).contains(&speed));

    let bodies: f64 = matter.bodies.iter().map(|body| body.mass).sum();
    let (gas, _) = assemble(vec![matter], 500.0, 1e-9, 2e4).unwrap();
    let total = gas.total();
    println!(
        "gas mass {:.4}, bodies {bodies:.2}, cells {}",
        total.mass,
        gas.len()
    );
    assert!((0.8..0.95).contains(&total.mass));
}

#[test]
fn a_parabolic_orbit_has_no_energy_and_the_right_spin() {
    let [(xa, va), (xb, vb)] = parabola([3.0, 1.0], 100.0, 8.0);
    let (apart, moving) = (sub(xb, xa), sub(vb, va));
    let energy = 0.5 * dot(moving, moving) - GRAVITY * 4.0 / norm(apart);
    assert!(energy.abs() < 1e-9 * GRAVITY);
    let spin = apart[0] * moving[1] - apart[1] * moving[0];
    assert!((spin * spin / (2.0 * GRAVITY * 4.0 * 8.0) - 1.0).abs() < 1e-12);
    assert!((3.0 * xa[0] + xb[0]).abs() < 1e-12 && (3.0 * va[0] + vb[0]).abs() < 1e-12);
}

#[test]
fn a_heavy_disk_forms_its_bar_sooner() {
    // Fujii et al. (2018): 0.146 exp(1.38 / share) Gyr.
    let time = |galaxy: Galaxy| 0.146 * (1.38 / galaxy.disk_share()).exp();
    let [usual, barred] = [Galaxy::default(), Galaxy::barred()].map(time);
    println!("time until the bar: {usual:.2} and {barred:.2} Gyr");
    assert!(usual > 2.5 && barred < 1.2);
}
