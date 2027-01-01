//! A magnetic field in an expanding box, against solutions of ordinary equations.
//! See `benchmarks/cosmology/gas-box/magnetic/PROTOCOL.md`.

use cosmology::FlatLambdaCdm;
use galaxy_sim::{
    cosmic::{Accuracy, Dark, GAMMA, Universe},
    gas::{Conserved, Gas, Motion, Primitive, TRACERS},
    magnetic::carried::Carried,
    vector::Vec3,
    voronoi::Domain,
};
use std::f64::consts::TAU;

const BOX: Domain = Domain::cube(1.0, true);
/// Part of the gas in all matter.
const PART: f64 = 0.16;
/// Then the mean density is 1 and H = 1 / a^1.5.
const GRAVITY: f64 = 3.0 / (4.0 * TAU);

fn select(field: Carried, local: bool) -> Carried {
    if local {
        field.with_local_curl().unwrap()
    } else {
        field
    }
}

/// A wave along x: displacement, velocity along x and y as functions of q.
struct Wave<'a> {
    cells: usize,
    first: f64,
    sound: f64,
    softening: f64,
    shift: &'a dyn Fn(f64) -> f64,
    speed: &'a dyn Fn(f64) -> [f64; 2],
}

impl Wave<'_> {
    fn start(&self) -> Universe {
        let (n, count) = (self.cells, self.cells.pow(3));
        let lattice = |i: usize, offset: f64| {
            [i % n, i / n % n, i / (n * n)].map(|k| (k as f64 + offset) / n as f64)
        };
        let moved = |q: Vec3| BOX.wrap([q[0] + (self.shift)(q[0]), q[1], q[2]]);
        let sites = (0..count).map(|i| moved(lattice(i, 0.25))).collect();
        let mut gas = Gas::new(BOX, GAMMA, Motion::Angled, sites, |_| Primitive {
            density: 1.0,
            velocity: [0.0; 3],
            pressure: 1.0,
            tracers: [0.0; TRACERS],
        })
        .unwrap();
        let mass = PART / count as f64;
        for i in 0..count {
            let [vx, vy] = (self.speed)(lattice(i, 0.25)[0]);
            let density = mass / gas.mesh.shapes[i].volume / PART;
            let heat = self.sound.powi(2) / (GAMMA * (GAMMA - 1.0)) * density.powf(GAMMA - 1.0);
            gas.cells[i] = Conserved {
                mass,
                momentum: [mass * vx, mass * vy, 0.0],
                energy: mass * (heat + 0.5 * (vx * vx + vy * vy)),
                tracers: [0.0; TRACERS],
            };
        }
        let dark = (0..count).map(|i| {
            let q = lattice(i, 0.75);
            Dark {
                mass: (1.0 - PART) / count as f64,
                position: moved(q),
                velocity: [(self.speed)(q[0])[0], 0.0, 0.0],
            }
        });
        let accuracy = Accuracy {
            mesh: (2 * n).max(32),
            softening: self.softening,
            opening: 0.3,
            longest: 0.02,
            fall: 0.01,
            courant: 0.3,
            gas_steps: 4,
            cool: 2e-4,
        };
        let background = FlatLambdaCdm::new(1.0, 1.0, GRAVITY).unwrap();
        Universe::new(background, accuracy, self.first, gas, dark.collect()).unwrap()
    }
}

/// Thermal, owed, kinetic and magnetic energy, without what gravity and the expansion gave.
fn balance(u: &Universe) -> f64 {
    let (e, field) = (u.energy(), u.carried().unwrap());
    let magnetic: f64 = field.heat.as_ref().unwrap().energy.iter().sum();
    e.thermal + e.owed + e.kinetic + magnetic - field.grown + u.released_now().unwrap()
}

/// Solves y' = slope(a, y) with da/ds = a^1.5 from `first` to `end`.
fn solve<const N: usize>(
    [first, end]: [f64; 2],
    mut y: [f64; N],
    slope: impl Fn(f64, [f64; N]) -> [f64; N],
) -> [f64; N] {
    let steps = 2000;
    let h = (end / first).ln() / f64::from(steps);
    let rate = |log: f64, y| {
        let a = log.exp();
        slope(a, y).map(|x| x / a.sqrt())
    };
    let at = |y: [f64; N], k: [f64; N], f: f64| std::array::from_fn(|i| y[i] + f * k[i]);
    for step in 0..steps {
        let log = first.ln() + f64::from(step) * h;
        let k1 = rate(log, y);
        let k2 = rate(log + 0.5 * h, at(y, k1, 0.5 * h));
        let k3 = rate(log + 0.5 * h, at(y, k2, 0.5 * h));
        let k4 = rate(log + h, at(y, k3, h));
        y = std::array::from_fn(|i| y[i] + h / 6.0 * (k1[i] + 2.0 * (k2[i] + k3[i]) + k4[i]));
    }
    y
}

/// Mean of 2 f(x) times a wave along x, by the weights w.
fn part(points: impl Iterator<Item = (f64, f64, f64)>, wave: fn(f64) -> f64) -> f64 {
    let (sum, all) = points.fold((0.0, 0.0), |(sum, all), (w, x, f)| {
        (sum + w * f * wave(TAU * x), all + w)
    });
    2.0 * sum / all
}

/// In uniform gas the comoving field stays, so B falls as 1/a² and its energy as 1/a⁴. The heat
/// of the gas falls as 1/a².
#[test]
fn a_field_in_uniform_gas_only_expands() {
    for local in [false, true] {
        expansion(local);
    }
}

fn expansion(local: bool) {
    let mut universe = Wave {
        cells: 12,
        first: 0.1,
        sound: 0.05,
        softening: 0.1,
        shift: &|_| 0.0,
        speed: &|_| [0.0; 2],
    }
    .start();
    let gas = &universe.gas;
    let start = Carried::new(gas, |[x, y, _]| {
        [0.0, 1e-9 * (TAU * x).sin(), 1e-9 * (TAU * y).cos()]
    });
    let start = start.with_mean(gas, [1e-8, 0.0, 2e-8]).unwrap();
    // The comoving potential and uniform field, and the physical energies of field and gas for
    // each comoving volume. The curl is not compared cell by cell: on a lattice, rounding decides
    // which cells touch at a corner, and with them the fit of the potential changes.
    let measure = |u: &Universe| {
        let field = u.carried().unwrap();
        let unit = 1.0 / u.a.sqrt();
        let mut all = field.potential.clone();
        all.push(field.mean);
        let all: Vec<Vec3> = all.iter().map(|b| b.map(|x| x * unit)).collect();
        let energies = [field.summary(&u.gas, [0.0; 3]).energy, u.energy().thermal];
        (all, energies.map(|e| e / u.a.powi(2)))
    };
    universe.carry(select(start, local)).unwrap();
    let (before, old) = measure(&universe);
    while universe.a < 0.2 {
        universe.step(0.2).unwrap();
    }
    let (after, new) = measure(&universe);
    let pairs = before.iter().flatten().zip(after.iter().flatten());
    let change = pairs.map(|(x, y)| (x - y).abs() / 1e-9).fold(0.0, f64::max);
    // A comoving volume grows as a³: energies of 1/a⁴ and 1/a² there go as 1/a and a, here over a³.
    let [magnetic, thermal] = [new[0] / old[0] * 2.0, new[1] / old[1] * 4.0];
    println!("uniform: potential changes by {change:.1e}, energies {magnetic} {thermal}");
    assert!(change < 1e-3 && (magnetic - 1.0).abs() < 0.01 && (thermal - 1.0).abs() < 1e-6);
}

/// Mean error of B along the layers over the compressed field, just before the first shells
/// meet at a = 1.
fn frozen(cells: usize, end: f64, local: bool) -> f64 {
    let shift = |q: f64| -0.1 / TAU * (TAU * q).sin();
    let mut universe = Wave {
        cells,
        first: 0.1,
        sound: 1e-3,
        softening: 0.04 / cells as f64,
        shift: &shift,
        speed: &|q| [0.1_f64.sqrt() * shift(q), 0.0],
    }
    .start();
    let field = Carried::uniform(&universe.gas, [0.0, 1e-6, 0.0]).unwrap();
    // The potential of the field that is compressed already.
    let mean = field.mean;
    let first = Carried::new(&universe.gas, |[x, _, _]| {
        // x(q) - q for the lattice that is at x now.
        let mut q = x;
        for _ in 0..50 {
            q = x - shift(q);
        }
        [0.0, 0.0, mean[1] * (x - q)]
    });
    let first = first.with_mean(&universe.gas, mean).unwrap();
    universe.carry(select(first, local)).unwrap();
    while universe.a < end {
        universe.step(end).unwrap();
    }
    let field = universe.carried().unwrap();
    let grown = (end / 0.1).sqrt();
    assert!((field.mean[1] / (1e-6 * grown) - 1.0).abs() < 1e-12);
    let gas = &universe.gas;
    let (b, failed) = field.field(gas);
    assert_eq!(failed, 0);
    let (mut error, mut volume) = (0.0, 0.0);
    for (i, b) in b.iter().enumerate() {
        let v = gas.mesh.shapes[i].volume;
        let wanted = 1e-6 * grown * gas.cells[i].mass / v / PART;
        error += v * (b[1] - wanted).abs() + v * b[0].hypot(b[2]);
        volume += v * wanted;
    }
    let sum = field.summary(gas, [0.0; 3]);
    println!(
        "frozen: {cells} cells to a = {end}: error {:.2e}, peak {:.2}, divergence {:.1e} {:.1e}, {} steps",
        error / volume,
        sum.peak / (1e-6 * grown),
        sum.divergence[0],
        sum.divergence[1],
        universe.steps
    );
    error / volume
}

#[test]
#[cfg_attr(debug_assertions, ignore = "takes a minute: run with --release")]
fn a_field_is_frozen_into_collapsing_gas() {
    for local in [false, true] {
        let [coarse, fine] = [16, 32].map(|cells| frozen(cells, 0.6, local));
        assert!(fine < 0.02 && fine < 0.4 * coarse);
    }
}

/// Sound and gravity act along x, and the field is along y.
#[test]
fn compression_works_against_the_field() {
    for local in [false, true] {
        compression(local);
    }
}

fn compression(local: bool) {
    let (first, end, size) = (0.1_f64, 0.2_f64, 0.01);
    let sound = 0.5 * (1.5 * first).sqrt() / TAU;
    let shift = |q: f64| -size / TAU * (TAU * q).sin();
    // a B² over the density is three times the squared speed of sound at the start.
    let alfven = 3.0 * sound * sound / first;
    let run = |field: bool| {
        let mut universe = Wave {
            cells: 16,
            first,
            sound,
            softening: 0.04 / 16.0,
            shift: &shift,
            speed: &|q| [first.sqrt() * shift(q), 0.0],
        }
        .start();
        if field {
            let mean = [0.0, (first * alfven * PART).sqrt(), 0.0];
            let start = Carried::new(&universe.gas, |[x, _, _]| [0.0, 0.0, mean[1] * shift(x)]);
            let start = start.with_mean(&universe.gas, mean).unwrap();
            let mut start = select(start, local).damped(&universe.gas).unwrap();
            start.careful = false;
            universe.carry(start).unwrap();
        }
        let measure = |u: &Universe| {
            let gas = (0..u.gas.len()).map(|i| (u.gas.cells[i].mass, u.gas.center(i)[0], 1.0));
            let dark = u.dark.iter().map(|p| (p.mass, p.position[0], 1.0));
            [part(gas, f64::cos), part(dark, f64::cos)]
        };
        let [gas, dark] = measure(&universe);
        let before = field.then(|| balance(&universe));
        while universe.a < end {
            universe.step(end).unwrap();
            // The field follows the cells to their new places.
            if universe.steps % 8 == 0 {
                universe.sort().unwrap();
            }
        }
        let alfven = if field { alfven } else { 0.0 };
        let wanted = solve(
            [first, end],
            [gas, first.sqrt() * gas, dark, first.sqrt() * dark],
            |a, y| {
                let pull = 1.5 * a * (PART * y[0] + (1.0 - PART) * y[2]);
                let push = TAU.powi(2) * (sound.powi(2) + a * alfven);
                [y[1], pull - push * y[0], y[3], pull]
            },
        );
        if let Some(before) = before {
            let e = universe.energy();
            let field = universe.carried().unwrap();
            let open = (balance(&universe) - before) / (e.thermal + e.kinetic);
            println!(
                "energy open {open:.1e}, grown {:.2e} of {:.2e}",
                field.grown, e.thermal
            );
            assert!(open.abs() < 1e-4, "{open}");
        }
        let now = measure(&universe);
        println!(
            "field {field}: gas {gas:.5} -> {:.5}, wanted {:.5}, dark {:.5}, wanted {:.5}, {} steps",
            now[0], wanted[0], now[1], wanted[2], universe.steps
        );
        (now[0], wanted[0])
    };
    let (without, _) = run(false);
    let (with, wanted) = run(true);
    // The field must make a difference well above the error.
    assert!((with - without).abs() > 10.0 * (with - wanted).abs());
    assert!((with - wanted).abs() < 2e-4, "{with} {wanted}");
}

/// Errors of speed and field of a wave along the field, with motion along y.
fn alfven(cells: usize, local: bool) -> [f64; 2] {
    let (first, end) = (0.1_f64, 0.2_f64);
    let sound = 0.2;
    // It should turn by about one radian: k b ∫ √a ds with da/ds = a^1.5 is k b ln(end/first).
    let b = 1.5 / (TAU * (end / first).ln());
    let size = 0.01 * b;
    let mut universe = Wave {
        cells,
        first,
        sound,
        // Gas that moves sideways must not feel single particles of the lattice.
        softening: 0.1,
        shift: &|_| 0.0,
        speed: &|q| [0.0, size * (TAU * q).cos()],
    }
    .start();
    let mean = [(first * PART).sqrt() * b, 0.0, 0.0];
    let field = Carried::uniform(&universe.gas, mean).unwrap();
    universe
        .carry(select(field, local).damped(&universe.gas).unwrap())
        .unwrap();
    let before = balance(&universe);
    while universe.a < end {
        universe.step(end).unwrap();
    }
    // u = y₀ cos(kx) and B = -y₁ sin(kx), comoving and over √ρ: du/ds = a b ∂B, dB/ds = b ∂u.
    let wanted = solve([first, end], [size, 0.0], |a, y| {
        [-a * b * TAU * y[1], b * TAU * y[0]]
    });
    let gas = &universe.gas;
    let (field, failed) = universe.carried().unwrap().field(gas);
    assert_eq!(failed, 0);
    let cells = || (0..gas.len()).map(|i| (gas.cells[i].mass, gas.center(i)[0]));
    let speed = cells().enumerate();
    let speed = speed.map(|(i, (m, x))| (m, x, gas.cells[i].velocity()[1]));
    let scale = -1.0 / (end * PART).sqrt();
    let across = cells().enumerate();
    let across = across.map(|(i, (m, x))| (m, x, scale * field[i][1]));
    let found = [part(speed, f64::cos), part(across, f64::sin)];
    let e = universe.energy();
    let open = (balance(&universe) - before) / (e.thermal + e.kinetic);
    println!(
        "alfven: {:.4} {:.4}, wanted {:.4} {:.4} of the first speed, energy open {open:.1e}, {} steps",
        found[0] / size,
        found[1] / size,
        wanted[0] / size,
        wanted[1] / size,
        universe.steps
    );
    assert!(open.abs() < 1e-4, "{open}");
    // Over the largest possible value of each.
    [
        (found[0] - wanted[0]).abs() / size,
        (found[1] - wanted[1]).abs() * end.sqrt() / size,
    ]
}

/// A wave along the field, with motion along y.
#[test]
#[cfg_attr(debug_assertions, ignore = "takes a minute: run with --release")]
fn an_alfven_wave_feels_the_expansion() {
    for local in [false, true] {
        let [coarse, fine] = [16, 32].map(|cells| alfven(cells, local));
        println!("alfven: local={local} errors {coarse:.3?} {fine:.3?}");
        for k in 0..2 {
            assert!(fine[k] < 0.02 && fine[k] < 0.4 * coarse[k]);
        }
    }
}

/// A stored field comes back whole, and only for its own state.
#[test]
fn a_uniform_field_survives_in_a_file() {
    let universe = Wave {
        cells: 8,
        first: 0.1,
        sound: 0.1,
        softening: 0.1,
        shift: &|_| 0.0,
        speed: &|_| [0.0; 2],
    }
    .start();
    let gas = &universe.gas;
    let potential = |[x, _, z]: Vec3| [0.0, (TAU * x).sin(), (TAU * z).cos()];
    let start = || Carried::new(gas, potential).with_mean(gas, [0.1, 0.0, -0.3]);
    let mut kinds = [
        start(),
        start(),
        start().and_then(|field| field.damped(gas)),
    ];
    let [_, Ok(pushing), Ok(damped)] = &mut kinds else {
        panic!("a field was refused");
    };
    (pushing.force, pushing.work, pushing.growth) = (true, 0.5, 0.25);
    (damped.grown, damped.linear, damped.careful) = (1.5, 7, false);
    for field in kinds.into_iter().flatten() {
        let bytes = field.to_bytes(b"state");
        assert_eq!(&bytes[..8], b"carryA06");
        assert!(Carried::from_bytes(&bytes, b"state") == Ok(field));
        assert!(Carried::from_bytes(&bytes, b"other").is_err());
    }
    let local = start()
        .unwrap()
        .with_local_curl()
        .unwrap()
        .damped(gas)
        .unwrap();
    let bytes = local.to_bytes(b"state");
    assert_eq!(&bytes[..8], b"carryA07");
    assert!(Carried::from_bytes(&bytes, b"other").is_err());
    assert_eq!(Carried::from_bytes(&bytes, b"state"), Ok(local));
    // Walls and a uniform field do not go together.
    let closed = Gas::restore(
        Domain::cube(1.0, false),
        GAMMA,
        Motion::Angled,
        gas.sites.clone(),
        gas.cells.clone(),
    );
    assert!(Carried::uniform(&closed.unwrap(), [1.0, 0.0, 0.0]).is_err());
}
