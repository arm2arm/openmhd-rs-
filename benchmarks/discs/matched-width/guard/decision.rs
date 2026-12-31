//! Same-state decision probe for the two sheet guard builds.
use mhd_vector_pot::{
    moving3::OrbitalShear3,
    shearing::{Config, Disc, Gravity, Initial, ShearingBox},
};

fn main() -> Result<(), String> {
    let unconditional = match std::env::args().nth(1).as_deref() {
        Some("conditional") => false,
        Some("unconditional") => true,
        _ => return Err("specify the expected guard".into()),
    };
    let config = Config {
        cells: [8, 8, 1],
        lengths: [8., 8., 1.],
        orbit: OrbitalShear3 {
            rate: 0.,
            shear: 0.,
        },
        gamma: 2.,
        mean: [0.; 3],
        vertical_speed: 0.,
    };
    let disc = Disc {
        gravity: Gravity::Sheet(0.2),
        beta: None,
        regularize: true,
    };
    for (phi, dt) in [(0., 0.0625), (0., 0.125), (0.001, 0.125)] {
        let mut sim = ShearingBox::new_disc(config, disc, |_| Initial {
            density: 2.,
            pressure: 1.,
            peculiar: [0.; 3],
            potential: [0.; 3],
            phi,
        })?;
        let initial = sim.checkpoint()?;
        let result = sim.step_trace_contact_with_limits(dt, &mut [None; 3]);
        println!("phi={phi} dt={dt} {result:?}");
        if dt > 0.15 / std::f64::consts::PI.sqrt() && (unconditional || phi != 0.) {
            assert_eq!(result.unwrap_err(), "step exceeds shearing cleaning bound");
            assert_eq!(sim.checkpoint()?, initial);
        } else {
            result?;
            assert_eq!(sim.snapshot().time, dt);
        }
    }
    Ok(())
}
