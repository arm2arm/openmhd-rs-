//! Frame-zero engineering controls. No evolution or magnetic initialisation.

use galaxy_sim::{
    gas::{Conserved, Gas, GasError, Motion},
    models::{GradedError, Matter, assemble, assemble_graded},
    system::{Body, Kind},
    vector::{add, dot, norm, scale, sub},
    voronoi::{Domain, MeshError, WALL},
};
use std::collections::BTreeSet;

const WIDTH: f64 = 32.0;
const THIN: f64 = 1e-9;
const HEAT: f64 = 2.1e4;

fn disc() -> Matter {
    let bodies = [Kind::Dark, Kind::Bulge, Kind::Disk].map(|kind| Body {
        id: 41,
        kind,
        mass: 2.0,
        position: [-2.0, 0.5, 1.0],
        velocity: [0.0, -3.0, 7.0],
        metals: if kind == Kind::Dark { 0.0 } else { 0.02 },
        born: 0.0,
    });
    let gas = (0..25)
        .map(|i| {
            let x = 0.6 * f64::from(i % 5 - 2);
            let y = 0.6 * f64::from(i / 5 - 2);
            let z = 0.012 * f64::from(i * 7 % 11 - 5);
            (
                [x + z, y - z, z],
                [-y, x, 0.0],
                5e-6 * (1.0 + x / 10.0),
                216.0,
            )
        })
        .collect();
    Matter {
        bodies: bodies.into(),
        gas,
        metals: 0.01,
        around: vec![[0.0, 0.0, 2.0]],
    }
}

#[test]
fn old_and_graded_assembly_preserve_the_supplied_matter() {
    let input = disc();
    let n = input.gas.len();
    let (old, old_bodies) = assemble(vec![input.clone()], WIDTH, THIN, HEAT).unwrap();
    let (gas, bodies) = assemble_graded(input.clone(), WIDTH, THIN, HEAT).unwrap();
    assert_eq!(old.len(), n + input.around.len() + 14_usize.pow(3));
    let middle = [WIDTH / 2.0; 3];
    assert_eq!(old.sites[n], add(middle, input.around[0]));
    assert_eq!(bodies, old_bodies);
    for (i, body) in input.bodies.into_iter().enumerate() {
        assert_eq!(
            bodies[i],
            Body {
                id: i as u64,
                position: add(middle, body.position),
                ..body
            }
        );
    }
    assert_eq!(&gas.sites[..n], &old.sites[..n]);
    assert_eq!(&gas.cells[..n], &old.cells[..n]);
    for (i, &(p, v, mass, u)) in input.gas.iter().enumerate() {
        assert_eq!(gas.sites[i], add(middle, p));
        assert_eq!(
            gas.cells[i],
            Conserved {
                mass,
                momentum: scale(mass, v),
                energy: mass * (u + 0.5 * dot(v, v)),
                tracers: [mass * input.metals, 0.0, 0.0, 0.0],
            }
        );
    }
    assert_eq!(gas.domain, Domain::cube(WIDTH, false));
    assert_eq!(gas.gamma, 5.0 / 3.0);
    assert_eq!(gas.motion, Motion::Flow);
    assert!((1..1_000_000).contains(&(gas.len() - n)));
    for i in n..gas.len() {
        assert!(gas.domain.contains(gas.sites[i]));
        let mass = THIN * gas.mesh.shapes[i].volume;
        assert!(mass > 0.0);
        assert_eq!(
            gas.cells[i],
            Conserved {
                mass,
                energy: mass * HEAT,
                ..Conserved::default()
            }
        );
        let [x, y, z] = sub(gas.sites[i], middle);
        if x.hypot(y) <= 9.0 {
            assert!(z.abs() >= 0.16);
        }
    }
    let volume: f64 = gas.mesh.shapes.iter().map(|s| s.volume).sum();
    assert!((volume / WIDTH.powi(3) - 1.0).abs() < 1e-12);
}

#[test]
fn ignored_around_and_thread_count_do_not_change_the_mesh() {
    let build = |threads, input| {
        rayon::ThreadPoolBuilder::new()
            .num_threads(threads)
            .build()
            .unwrap()
            .install(|| assemble_graded(input, WIDTH, THIN, HEAT).unwrap())
    };
    let (a, first) = build(1, disc());
    let mut other = disc();
    other.around = vec![[f64::NAN; 3], [WIDTH; 3], other.gas[0].0];
    let (b, second) = build(2, other);
    assert_eq!(first, second);
    assert_eq!(a.sites, b.sites);
    assert_eq!(a.cells, b.cells);
    assert_eq!(a.mesh.shapes, b.mesh.shapes);
    assert_eq!(a.mesh.faces, b.mesh.faces);
}

#[test]
fn revised_disc_obeys_the_continuous_separation_rule() {
    let mut revised = disc();
    for (p, _, _, _) in &mut revised.gas {
        *p = [1.5 * p[0], 1.5 * p[1], 0.5 * p[2]];
    }
    let fixed: Vec<_> = revised
        .gas
        .iter()
        .map(|site| add(site.0, [WIDTH / 2.0; 3]))
        .collect();
    let (gas, _) = assemble_graded(revised, WIDTH, THIN, HEAT).unwrap();
    assert_eq!(&gas.sites[..fixed.len()], fixed.as_slice());
    // Independent all-pairs check, with no search tree, proposal cubes or bins.
    let cap = WIDTH / 16.0;
    let anchors: Vec<_> = fixed
        .iter()
        .map(|&x| {
            let mut d: Vec<_> = fixed.iter().map(|&y| norm(sub(y, x))).collect();
            d.sort_by(f64::total_cmp);
            (0.55 * d[12]).min(cap)
        })
        .collect();
    let mut seen = Vec::new();
    for &p in &gas.sites[fixed.len()..] {
        let mut pitch = cap;
        let mut nearest = f64::INFINITY;
        for (&q, &anchor) in fixed.iter().zip(&anchors) {
            let d = norm(sub(p, q));
            pitch = pitch.min(anchor + 0.18 * d);
            nearest = nearest.min(d);
        }
        assert!(nearest >= 1.15 * pitch);
        assert!(p.iter().all(|&x| x.min(WIDTH - x) >= 0.3 * pitch));
        for &(other, size) in &seen {
            assert!(norm(sub(p, other)) >= 0.5 * (size + pitch));
        }
        seen.push((p, pitch));
    }
    assert!(!seen.is_empty());
}

fn neighbours(gas: &Gas, i: usize) -> impl Iterator<Item = usize> + '_ {
    gas.mesh.faces_of(i).iter().filter_map(move |&f| {
        let face = gas.mesh.faces[f as usize];
        (face.right != WALL).then_some(if face.left as usize == i {
            face.right as usize
        } else {
            face.left as usize
        })
    })
}

#[test]
fn complete_first_support_on_the_small_disc() {
    let (gas, _) = assemble_graded(disc(), WIDTH, THIN, HEAT).unwrap();
    for i in 0..gas.len() {
        // Count every owner before applying the O1 gate, even for zero field.
        let mut both = BTreeSet::from([i]);
        for j in neighbours(&gas, i) {
            both.insert(j);
            both.extend(neighbours(&gas, j));
        }
        let h = gas.mesh.shapes[i].volume.cbrt();
        both.retain(|&j| norm(sub(gas.center(j), gas.center(i))) <= 4.0 * h);
        assert!(both.len() <= 256, "owner {i} has {} entries", both.len());
    }
}

#[test]
fn reject_invalid_or_unrepresentable_starts() {
    let error = |input, width, thin, heat| {
        assemble_graded(input, width, thin, heat)
            .err()
            .expect("expected rejection")
    };
    for (width, thin, heat) in [
        (0.0, THIN, HEAT),
        (WIDTH, f64::NAN, HEAT),
        (WIDTH, THIN, -1.0),
    ] {
        assert!(matches!(
            error(disc(), width, thin, heat),
            GradedError::InvalidInput(_)
        ));
    }
    let mut small = disc();
    small.gas.truncate(12);
    assert!(matches!(
        error(small, WIDTH, THIN, HEAT),
        GradedError::InvalidInput(_)
    ));
    let mut outside = disc();
    outside.gas[0].0 = [WIDTH; 3];
    assert_eq!(
        error(outside, WIDTH, THIN, HEAT),
        GradedError::Gas(GasError::Mesh(MeshError::Outside(0)))
    );
    let mut repeated = disc();
    repeated.gas[1].0 = repeated.gas[0].0;
    assert_eq!(
        error(repeated, WIDTH, THIN, HEAT),
        GradedError::Gas(GasError::Mesh(MeshError::Coincident(0)))
    );
    let mut fine = disc();
    for site in &mut fine.gas {
        site.0 = scale(1e-6, site.0);
    }
    assert!(matches!(
        error(fine, WIDTH, THIN, HEAT),
        GradedError::TooFine(_)
    ));
}
