//! Gas divided among processes against the same gas in one process.

use galaxy_sim::{
    gas::{Gas, Motion, Primitive, TRACERS, bounds},
    vector::{Vec3, dot, sub},
    voronoi::{Domain, Shear},
};
use mhd_parallel::peers::local;

/// Cells of very different sizes in no order.
fn sites(count: usize, domain: Domain) -> Vec<Vec3> {
    let mut state = 11_u64;
    let mut next = || {
        state = state
            .wrapping_mul(6364136223846793005)
            .wrapping_add(1442695040888963407);
        (state >> 33) as f64 / (1_u64 << 31) as f64
    };
    let mut place = |k: usize| -> Vec3 {
        let x: Vec3 = std::array::from_fn(|_| next());
        // Every second one is in a dense clump.
        let part = if k % 2 == 0 { 1.0 } else { 0.1 };
        std::array::from_fn(|axis| domain.width[axis] * (0.3 + part * (x[axis] - 0.3)))
    };
    (0..count).map(&mut place).collect()
}

/// 10 x 10 columns of cells about six times as wide as thick, a little out of place.
fn layers(count: usize, domain: Domain) -> Vec<Vec3> {
    let noise = sites(count, domain);
    let place = |(i, noise): (usize, &Vec3)| {
        let at = |k: usize, n: usize, axis: usize| {
            let moved = 0.2 * (noise[axis] / domain.width[axis] - 0.5);
            domain.width[axis] * (k as f64 + 0.5 + moved) / n as f64
        };
        let high = count / 100;
        [
            at(i % 10, 10, 0),
            at(i / 10 % 10, 10, 1),
            at(i / 100, high, 2),
        ]
    };
    noise.iter().enumerate().map(place).collect()
}

/// A blast into cold gas that moves fast, at the side of the clump.
fn blast(domain: Domain) -> impl Fn(Vec3) -> Primitive + Sync + Clone {
    move |x: Vec3| {
        let away = sub(x, domain.width.map(|width| 0.35 * width));
        let inside = dot(away, away).sqrt() < 0.1 * domain.width[0];
        Primitive {
            density: if inside { 1.0 } else { 0.1 + x[1] },
            velocity: [2.0, -x[0], 0.5 * x[2]],
            pressure: if inside { 10.0 } else { 0.01 },
            tracers: [0.1; TRACERS],
        }
    }
}

fn compare(domain: Domain, motion: Motion, floor: [f64; 2], faint: f64) {
    let count = 6000;
    let begin = || {
        let sites = match motion {
            Motion::Collapsing | Motion::Angled => layers(count, domain),
            _ => sites(count, domain),
        };
        let mut gas = Gas::new(domain, 5.0 / 3.0, motion, sites, blast(domain));
        let gas = gas.as_mut().unwrap();
        gas.floor = floor;
        if faint > 0.0 {
            gas.trust_entropy(faint);
        }
        std::mem::replace(
            gas,
            Gas::new(
                domain,
                1.4,
                motion,
                vec![domain.width.map(|w| 0.5 * w)],
                blast(domain),
            )
            .unwrap(),
        )
    };
    let evolve = |gas: &mut Gas| {
        let mut errors = Vec::new();
        for step in 0..8 {
            gas.refresh();
            let prepared = gas.prepare();
            // Steps that are too long for some of the cells, and one for all.
            let part = if step == 3 { 40.0 } else { 0.3 };
            match gas.step(&prepared, part * prepared.courant) {
                Ok(moved) => {
                    let lags = moved.lags[gas.own()].to_vec();
                    errors.push((prepared.courant, None, lags));
                }
                Err(error) => errors.push((prepared.courant, Some(error), Vec::new())),
            }
        }
        errors
    };
    let mut alone = begin();
    let wanted = evolve(&mut alone);
    let failed = wanted.iter().filter(|step| step.1.is_some()).count();
    println!("{failed} steps refused, {:.3e} added", alone.added);
    assert!((1..4).contains(&failed), "{failed} steps refused");
    for size in [2, 5, 9] {
        local::run(size, |rank| {
            let start = begin();
            let bounds = bounds(count, size);
            let cells = bounds[rank]..bounds[rank + 1];
            // Much too small guesses only cost time.
            let volume = |shape: &galaxy_sim::voronoi::Shape| 0.01 * shape.volume;
            let volumes: Vec<_> = start.mesh.shapes[cells.clone()]
                .iter()
                .map(volume)
                .collect();
            let own = (
                start.sites[cells.clone()].to_vec(),
                start.cells[cells.clone()].to_vec(),
            );
            let gas = Gas::divided(domain, 5.0 / 3.0, motion, count, own, &volumes);
            let mut gas = gas.unwrap();
            (gas.floor, gas.faint) = (start.floor, start.faint);
            let found = evolve(&mut gas);
            for (step, (found, wanted)) in found.iter().zip(&wanted).enumerate() {
                assert_eq!(found.0, wanted.0, "time step {step}");
                assert_eq!(found.1, wanted.1, "refusal {step}");
                if found.1.is_none() {
                    assert!(found.2 == wanted.2[cells.clone()], "lags {step}");
                }
            }
            assert_eq!(gas.added, alone.added);
            for cell in gas.own() {
                let name = gas.name(cell);
                assert_eq!(gas.sites[cell], alone.sites[name]);
                assert_eq!(gas.cells[cell], alone.cells[name]);
                assert_eq!(gas.mesh.shapes[cell], alone.mesh.shapes[name]);
                let faces = |gas: &Gas, cell: usize| -> Vec<_> {
                    let faces = gas.mesh.faces_of(cell).iter();
                    let faces = faces.map(|&f| gas.mesh.faces[f as usize]);
                    faces
                        .map(|f| (f.area, f.normal, f.from_left, f.offset, f.boost))
                        .collect()
                };
                assert_eq!(faces(&gas, cell), faces(&alone, name));
            }
        });
    }
}

#[test]
fn a_periodic_box() {
    compare(Domain::cube(1.0, true), Motion::Flow, [0.0; 2], 0.0);
}

#[test]
fn walls_and_a_floor() {
    compare(Domain::cube(1.0, false), Motion::Flow, [0.02, 0.01], 0.0);
}

#[test]
fn cells_at_rest_and_entropy() {
    compare(Domain::cube(1.0, true), Motion::Fixed, [0.0; 2], 0.1);
}

#[test]
fn flat_cells() {
    for motion in [Motion::Collapsing, Motion::Angled] {
        compare(Domain::cube(1.0, true), motion, [0.0; 2], 0.1);
    }
}

#[test]
fn a_shearing_box() {
    let mut domain = Domain::cube(1.0, true).with_width([1.0, 1.5, 0.75]);
    domain.shear = Shear {
        rate: 1.0,
        moved: 0.2,
    };
    domain.periodic[2] = false;
    compare(domain, Motion::Flow, [0.0; 2], 0.1);
}

/// Gas that is whole on every process, divided for some steps and joined again.
#[test]
fn a_whole_gas_divides_and_unites() {
    for periodic in [true, false] {
        let domain = Domain::cube(1.0, periodic);
        let begin = || {
            let sites = sites(5000, domain);
            Gas::new(domain, 5.0 / 3.0, Motion::Flow, sites, blast(domain)).unwrap()
        };
        let evolve = |gas: &mut Gas| {
            for _ in 0..3 {
                gas.refresh();
                let prepared = gas.prepare();
                gas.step(&prepared, 0.2 * prepared.courant).unwrap();
            }
        };
        let mut alone = begin();
        evolve(&mut alone);
        for size in [2, 7] {
            local::run(size, |_| {
                let mut gas = begin().divide().unwrap();
                assert!(gas.own().len() < 5000);
                evolve(&mut gas);
                let gas = gas.unite().unwrap();
                assert!(gas.part().is_none());
                assert!(gas.sites == alone.sites && gas.cells == alone.cells);
                assert!(gas.mesh.shapes == alone.mesh.shapes);
                assert!(gas.mesh.faces == alone.mesh.faces);
                for cell in 0..gas.len() {
                    assert_eq!(gas.mesh.faces_of(cell), alone.mesh.faces_of(cell));
                }
            });
        }
    }
}
