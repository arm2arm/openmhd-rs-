//! Small, deterministic controls for benchmarks/discs/magnetic-shear.
use mhd_vector_pot::{
    moving3::OrbitalShear3,
    shearing::{Config, Initial, ShearingBox, boost},
};
use moving_mesh::parallel::{peers, with_threads};
use std::f64::consts::TAU;

fn config() -> Config {
    Config {
        cells: [6, 6, 1],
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
fn rest() -> Initial {
    Initial {
        density: 1.,
        pressure: 0.1,
        peculiar: [0.; 3],
        potential: [0.; 3],
        phi: 0.,
    }
}

fn tiny(error: f64) {
    assert!(error.abs() < 2e-12, "{error}");
}

#[test]
fn images_roundtrip_at_fractional_and_integer_wraps() {
    let mut c = config();
    c.lengths = [3., 2., 1.];
    for time in [-7.25, 0., 0.15, 4. / 9., 4.5, 17.] {
        let mesh = c.mesh(time).unwrap();
        let base = [-1.25, 0.82, 0.5];
        for copies in [-3, -1, 1, 2] {
            let (image, w) = mesh.image(base, copies);
            tiny(w + copies as f64 * 4.5);
            tiny(image[1] - base[1] - w * time);
            tiny(mesh.auxiliary(image[0])[1] - mesh.auxiliary(base[0])[1] - w);
            let (back, undo) = mesh.image(image, -copies);
            for k in 0..3 {
                tiny(back[k] - base[k]);
            }
            let q = [2., 0.1, 0.2, 0.3, 1.];
            let after = boost(boost(q, [0., w, 0.]), [0., undo, 0.]);
            for k in 0..5 {
                tiny(q[k] - after[k]);
            }
        }
    }
}

#[test]
fn winding_and_work_across_two_realignments() {
    let mut sim = ShearingBox::new(config(), |_| rest()).unwrap();
    let mut early = sim.checkpoint().unwrap();
    for i in 1..=108 {
        sim.step(1. / 72.).unwrap();
        if i == 47 {
            early = sim.checkpoint().unwrap();
        }
        let d = sim.diagnostics().unwrap();
        let mean = config().mean_at(sim.snapshot().time);
        for (now, expected) in d.mean.into_iter().zip(mean) {
            tiny(now - expected);
        }
        tiny(d.centred);
        tiny(d.face);
        tiny(d.minimum_pressure - 0.1);
        for b in d.budget {
            tiny(b);
        }
        tiny(sim.snapshot().exchange.seam[4] - 0.5 * (mean[1].powi(2) - 0.25_f64.powi(2)));
    }
    let mut restarted = ShearingBox::restart(&early).unwrap();
    for _ in 47..108 {
        restarted.step(1. / 72.).unwrap();
    }
    assert_eq!(sim.checkpoint().unwrap(), restarted.checkpoint().unwrap());
    early[75] ^= 1;
    assert!(ShearingBox::restart(&early).is_err());
    assert!(ShearingBox::restart(&early[..60]).is_err());
}

fn wave(c: Config, offset: f64) -> ShearingBox {
    ShearingBox::new(c, |[_, y, z]| {
        let phase = TAU * (y + z);
        Initial {
            potential: [0., offset, 1e-4 * phase.sin()],
            phi: 3e-5 * phase.cos(),
            ..rest()
        }
    })
    .unwrap()
}

#[test]
fn gauge_vertical_translation_and_cleaning_follow_the_same_images() {
    let mut c = config();
    c.cells[2] = 4;
    let mut base = wave(c, 0.);
    let mut changed = wave(
        Config {
            vertical_speed: 0.375,
            ..c
        },
        0.125,
    );
    let initial = base.snapshot().state[0].phi;
    for _ in 0..55 {
        base.step(1. / 72.).unwrap();
        changed.step(1. / 72.).unwrap();
    }
    assert_ne!(base.snapshot().state[0].phi, initial);
    for (a, b) in base
        .primitives()
        .unwrap()
        .iter()
        .zip(changed.primitives().unwrap())
    {
        tiny(a.pressure - b.pressure);
        tiny(a.density - b.density);
        for k in 0..3 {
            tiny(a.magnetic[k] - b.magnetic[k]);
            tiny(a.velocity[k] - b.velocity[k] + if k == 2 { 0.375 } else { 0. });
        }
    }
    for (a, b) in base.snapshot().state.iter().zip(&changed.snapshot().state) {
        tiny(a.phi - b.phi);
        tiny(b.potential[0] - a.potential[0] - 1.5 * base.snapshot().time * 0.125);
        tiny(b.potential[1] - a.potential[1] - 0.125);
    }
}

#[test]
fn zero_shear_has_no_work_and_invalid_steps_are_atomic() {
    let mut c = config();
    c.orbit.rate = 0.;
    let mut sim = wave(c, 0.);
    for _ in 0..8 {
        sim.step(1. / 72.).unwrap();
    }
    assert_eq!(sim.snapshot().exchange, Default::default());
    let accepted = sim.checkpoint().unwrap();
    for dt in [-1., 0., 1., f64::NAN] {
        assert!(sim.step(dt).is_err());
        assert_eq!(accepted, sim.checkpoint().unwrap());
    }
    c.lengths[0] = 0.5;
    assert!(c.mesh(0.).is_err());
    c.cells = [usize::MAX, 4, 4];
    assert!(c.mesh(0.).is_err());
}

#[test]
fn changing_rank_and_worker_layout_at_the_seam_is_bitwise() {
    let mut sim = wave(config(), 0.);
    for _ in 0..47 {
        sim.step(1. / 72.).unwrap();
    }
    let parent = sim.checkpoint().unwrap();
    for _ in 0..6 {
        sim.step(1. / 72.).unwrap();
    }
    let expected = sim.checkpoint().unwrap();
    for data in peers::local::run(3, |_| {
        with_threads(2, || {
            let mut sim = ShearingBox::restart(&parent).unwrap();
            for _ in 0..6 {
                sim.step(1. / 72.).unwrap();
            }
            sim.checkpoint().unwrap()
        })
        .unwrap()
    }) {
        assert_eq!(data, expected);
    }
}
