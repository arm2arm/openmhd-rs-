//! Cold gas that falls onto a plane, much faster than sound. The cells become a
//! hundred times wider than thick. Smooth flow first, then two shocks that move out.
//! See benchmarks/cosmology/gas-box/collapse.

use galaxy_sim::{
    gas::{Conserved, Gas, Motion, OWED, Primitive, TRACERS},
    vector::Vec3,
    voronoi::Domain,
};
use std::f64::consts::TAU;

const GAMMA: f64 = 5.0 / 3.0;
/// Heat per mass at t = 1.5 from reference.py there, a solution in one dimension
/// that shares no code with this one.
const HEAT: f64 = 3.596e-3;

/// Speed of the gas at label q. The first shells would meet at t = 1.
fn speed(q: f64) -> f64 {
    -(TAU * q).sin() / TAU
}

#[derive(Clone, Copy, Debug)]
struct Start {
    /// Layers, and cells along both sides of a layer. All cells begin as cubes.
    layers: usize,
    wide: usize,
    /// Part of the spacing by which the sites are out of place. An almost perfect
    /// lattice is the hardest case, because many cells collapse at once.
    noise: f64,
    seed: u64,
    /// Place of the first layer in units of the spacing. The plane is at 0.
    first: f64,
    /// Speed of sound at the mean density.
    sound: f64,
}

const LATTICE: Start = Start {
    layers: 32,
    wide: 4,
    noise: 1e-6,
    seed: 5,
    first: 0.25,
    sound: 1e-3,
};

struct End {
    heat: f64,
    /// Most heat per mass in a cell at any time.
    most: f64,
    steps: usize,
    refused: usize,
}

/// From t = 0.1 to 1.5, unless a step fails or too many are needed.
fn collapse(start: Start, motion: Motion) -> Result<End, String> {
    let Start { layers, wide, .. } = start;
    let (count, begin, end) = (layers * wide * wide, 0.1, 1.5);
    let side = wide as f64 / layers as f64;
    let domain = Domain::cube(1.0, true).with_width([1.0, side, side]);
    let mut state = start.seed;
    let mut place = |i: usize, first: f64| {
        state = state
            .wrapping_mul(6364136223846793005)
            .wrapping_add(1442695040888963407);
        let random = (state >> 33) as f64 / (1_u64 << 31) as f64 - 0.5;
        (i as f64 + first + start.noise * random) / layers as f64
    };
    let sites: Vec<Vec3> = (0..count)
        .map(|i| {
            let q = place(i % layers, start.first);
            let (y, z) = (i / layers % wide, i / (layers * wide));
            domain.wrap([q + begin * speed(q), place(y, 0.5), place(z, 0.5)])
        })
        .collect();
    let nothing = |_| Primitive {
        density: 1.0,
        velocity: [0.0; 3],
        pressure: 1.0,
        tracers: [0.0; TRACERS],
    };
    let mut gas = Gas::new(domain, GAMMA, motion, sites, nothing).unwrap();
    let mass = 1.0 / count as f64;
    for (i, cell) in gas.cells.iter_mut().enumerate() {
        let q = ((i % layers) as f64 + start.first) / layers as f64;
        let density = 1.0 / (1.0 - begin * (TAU * q).cos());
        let heat = start.sound.powi(2) / (GAMMA * (GAMMA - 1.0)) * density.powf(GAMMA - 1.0);
        *cell = Conserved {
            mass,
            momentum: [mass * speed(q), 0.0, 0.0],
            energy: mass * (heat + 0.5 * speed(q).powi(2)),
            tracers: [0.0; TRACERS],
        };
    }
    gas.trust_entropy(0.1);
    let energy = |gas: &Gas| gas.total().energy + gas.total().tracers[OWED];
    let before = energy(&gas);
    let (mut t, mut part, mut most) = (begin, 1.0, 0.0_f64);
    let (mut steps, mut refused) = (0, 0);
    while t < end {
        let prepared = gas.prepare();
        let dt = (0.3 * part * prepared.courant).min(0.02).min(end - t);
        if let Err(error) = gas.step(&prepared, dt) {
            (refused, part) = (refused + 1, 0.5 * part);
            if part < 1e-6 {
                return Err(format!("{error} at t = {t:.3} after {steps} steps"));
            }
            continue;
        }
        (t, part, steps) = (t + dt, 1.0, steps + 1);
        let hottest = gas.cells.iter().map(|q| q.thermal() / q.mass);
        most = hottest.fold(most, f64::max);
        if steps > 20 * layers {
            return Err(format!("{steps} steps and {refused} refused at t = {t:.3}"));
        }
    }
    let lost = energy(&gas) / before - 1.0;
    assert!(lost.abs() < 1e-11, "energy {lost:.1e}");
    let heat = gas.cells.iter().map(|q| q.thermal()).sum();
    Ok(End {
        heat,
        most,
        steps,
        refused,
    })
}

fn check(start: Start, motion: Motion, limit: f64) {
    let end = collapse(start, motion).unwrap();
    let End { steps, refused, .. } = end;
    let error = end.heat / HEAT - 1.0;
    println!("{motion:?}: heat {error:+.1e}, {steps} steps, {refused} refused");
    assert!(error.abs() < limit, "heat {error:+.1e}");
    assert!(refused * 5 < steps, "{refused} of {steps} steps refused");
}

#[test]
fn cold_gas_falls_onto_a_plane() {
    for motion in [Motion::Collapsing, Motion::Angled, Motion::Stacked] {
        check(LATTICE, motion, 0.08);
    }
}

#[test]
#[cfg_attr(debug_assertions, ignore = "takes a minute: run with --release")]
fn more_layers_give_a_better_heat() {
    let layers = 128;
    for motion in [Motion::Collapsing, Motion::Angled, Motion::Stacked] {
        check(Start { layers, ..LATTICE }, motion, 0.02);
    }
}

/// Prints the table in the README there.
#[test]
#[ignore = "a survey without limits: run with --release"]
fn survey() {
    let case = |layers, noise, sound, first, seed, wide| Start {
        layers,
        wide,
        noise,
        seed,
        first,
        sound,
    };
    let cases = [
        case(32, 1e-6, 1e-3, 0.25, 5, 4),
        case(32, 1e-6, 1e-3, 0.25, 7, 8),
        case(32, 1e-6, 1e-3, 0.5, 5, 4),
        case(32, 1e-6, 1e-4, 0.25, 5, 4),
        case(32, 1e-4, 1e-3, 0.4, 5, 4),
        case(32, 1e-3, 1e-3, 0.25, 5, 4),
        case(32, 1e-2, 1e-3, 0.25, 5, 4),
        case(32, 1e-1, 1e-3, 0.25, 5, 4),
        case(32, 3e-1, 1e-3, 0.5, 5, 4),
        case(64, 1e-6, 1e-3, 0.25, 5, 4),
        case(64, 1e-6, 1e-4, 0.5, 5, 4),
        case(64, 1e-5, 1e-3, 0.4, 5, 4),
        case(64, 1e-2, 1e-3, 0.25, 5, 4),
        case(128, 1e-6, 1e-3, 0.25, 5, 4),
        case(128, 1e-6, 1e-3, 0.5, 9, 4),
        case(128, 1e-3, 1e-3, 0.25, 5, 4),
    ];
    // The largest kinetic energy per mass at the start.
    let fastest = 0.5 / TAU.powi(2);
    println!("layers wide noise sound first | motion: heat error, hottest, steps, refused");
    for start in cases {
        for motion in [
            Motion::Flow,
            Motion::Collapsing,
            Motion::Angled,
            Motion::Stacked,
        ] {
            let end = match collapse(start, motion) {
                Ok(end) => format!(
                    "{:+.1}% {:.1} {} {}",
                    100.0 * (end.heat / HEAT - 1.0),
                    end.most / fastest,
                    end.steps,
                    end.refused
                ),
                Err(error) => error,
            };
            let Start { layers, wide, .. } = start;
            let (noise, sound, first) = (start.noise, start.sound, start.first);
            println!("{layers} {wide} {noise:.0e} {sound:.0e} {first} | {motion:?}: {end}");
        }
    }
}
