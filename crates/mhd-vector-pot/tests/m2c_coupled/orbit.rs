use super::*;
use mhd_core::{Vec3, dot};

const ORBIT: OrbitalShear3 = OrbitalShear3 {
    rate: 1.25,
    shear: 1.5,
};

fn vertical(mean: Vec3) -> PeriodicMhd3 {
    let sites = sites();
    let still = sites.iter().map(|g| (g.id, [0.; 3])).collect();
    let model = Model3 {
        mean_field: mean,
        reference_velocity: [0.; 3],
        ..model()
    };
    PeriodicMhd3::new(domain(), &sites, still, model, |c| {
        let phase = std::f64::consts::TAU * c.generator.position[2];
        let velocity = [0.2 * phase.sin(), -0.1 * phase.cos(), 0.05];
        let energy = 1.5 * 2. + 0.5 * dot(velocity, velocity);
        Ok(CellState3 {
            conserved: [1., velocity[0], velocity[1], velocity[2], energy].map(|q| q * c.volume),
            potential: [0.01 * phase.cos(), 0.02 * phase.sin(), 0.],
            phi: 0.,
        })
    })
    .unwrap()
}

#[test]
fn orbital_velocity_is_an_exact_epicycle() {
    let start = [0.3, -0.2, 0.7];
    let epicycle = ORBIT.rate * (2. * (2. - ORBIT.shear)).sqrt();
    let turn = std::f64::consts::TAU / epicycle;
    for (x, y) in start.into_iter().zip(ORBIT.velocity(start, turn)) {
        assert!((x - y).abs() < 1e-15);
    }
    let halves = ORBIT.velocity(ORBIT.velocity(start, 0.2), 0.3);
    for (x, y) in halves.into_iter().zip(ORBIT.velocity(start, 0.5)) {
        assert!((x - y).abs() < 1e-15);
    }
    let h = 1e-6;
    let (after, before) = (ORBIT.velocity(start, h), ORBIT.velocity(start, -h));
    let slope: Vec3 = std::array::from_fn(|k| (after[k] - before[k]) / (2. * h));
    assert!((slope[0] - 2. * ORBIT.rate * start[1]).abs() < 1e-9);
    assert!((slope[1] - (ORBIT.shear - 2.) * ORBIT.rate * start[0]).abs() < 1e-9);
    assert_eq!(slope[2], 0.);
}

#[test]
fn orbital_source_shears_the_field_and_keeps_mass_and_pressure() {
    let mut sim = vertical([0., 0.1, 0.5]);
    let (gas, cells) = (sim.primitives().to_vec(), sim.cells().to_vec());
    let step = 0.125;
    sim.orbit_synchronized_mhd(ORBIT, step).unwrap();
    assert_eq!(sim.time(), 0.);
    let mut sheared = 0_f64;
    for ((old, new), (was, is)) in gas
        .iter()
        .zip(sim.primitives())
        .zip(cells.iter().zip(sim.cells()))
    {
        assert_eq!(was.conserved[0].to_bits(), is.conserved[0].to_bits());
        assert!((new.pressure - old.pressure).abs() < 1e-14);
        for (x, y) in ORBIT.velocity(old.velocity, step).iter().zip(new.velocity) {
            assert!((x - y).abs() < 1e-15);
        }
        let turned = -ORBIT.shear * ORBIT.rate * step * old.magnetic[0];
        assert!((new.magnetic[0] - old.magnetic[0]).abs() < 1e-15);
        assert!((new.magnetic[1] - old.magnetic[1] - turned).abs() < 1e-14);
        // Uneven spacing gives the discrete curl a small vertical part.
        assert!((new.magnetic[2] - old.magnetic[2]).abs() < 2e-4);
        sheared = sheared.max(turned.abs());
    }
    assert!(sheared > 0.005);
    // The next interval must accept the changed totals.
    sim.step(1. / 256.).unwrap();
}

#[test]
fn orbital_source_rejects_a_mean_radial_field_without_change() {
    let mut sim = vertical([0.1, 0., 0.5]);
    let before = sim.checkpoint_bytes(b"orbit").unwrap();
    assert!(sim.orbit_synchronized_mhd(ORBIT, 0.1).is_err());
    assert_eq!(before, sim.checkpoint_bytes(b"orbit").unwrap());
    let mut sim = vertical([0., 0., 0.5]);
    for (orbit, step) in [
        (ORBIT, 0.),
        (ORBIT, f64::NAN),
        (OrbitalShear3 { shear: 2., ..ORBIT }, 0.1),
    ] {
        assert!(sim.orbit_synchronized_mhd(orbit, step).is_err());
    }
}
