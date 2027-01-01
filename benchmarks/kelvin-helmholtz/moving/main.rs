//! Exercise the unmodified galaxy-sim modules, including crate-private edits.
include!(concat!(env!("OUT_DIR"), "/modules.rs"));
mod digits;
use gas::{Gas, Motion, Primitive, TRACERS};
use std::{f64::consts::TAU, time::Instant};
use voronoi::Domain;

fn initial([x, y, _]: [f64; 3]) -> Primitive {
    let d = 0.25 - (y - 0.5).abs();
    let a = 0.5 * (-d.abs() / 0.025).exp();
    let f = if d < 0. { a } else { 1. - a };
    Primitive {
        density: 1. + f,
        velocity: [0.5 - f, 0.01 * (2. * TAU * x).sin(), 0.],
        pressure: 2.5,
        tracers: [0.; TRACERS],
    }
}

fn sample(g: &Gas, time: f64, steps: usize, edits: [usize; 2], elapsed: f64) {
    let h = g.domain.width[2];
    let (mut rho, mut p, mut peak) = (f64::INFINITY, f64::INFINITY, 0_f64);
    let (mut vz, mut dz) = (0_f64, 0_f64);
    let (mut vol, mut sine, mut cosine, mut weight) = (0., 0., 0., 0.);
    for i in 0..g.len() {
        let q = g.primitive(i);
        let [x, y, _] = g.domain.wrap(g.center(i));
        let v = g.mesh.shapes[i].volume;
        let w = v * (-2. * TAU * ((y - 0.5).abs() - 0.25).abs()).exp();
        let (s, c) = (2. * TAU * x).sin_cos();
        assert!(q.density > 0. && q.pressure > 0. && v > 0.);
        vol += v;
        weight += w;
        sine += w * q.velocity[1] * s;
        cosine += w * q.velocity[1] * c;
        peak = peak.max(0.5 * q.density * q.velocity[1].powi(2));
        rho = rho.min(q.density);
        p = p.min(q.pressure);
        vz = vz.max(q.velocity[2].abs());
        dz = dz.max((g.sites[i][2] / h - 0.5).abs());
    }
    let mode = 2. * sine.hypot(cosine) / weight;
    let err = (vol / g.domain.volume() - 1.).abs();
    let sum = g.total();
    let (m, e) = (sum.mass / h, sum.energy / h);
    let [x, y, z] = sum.momentum.map(|v| v / h);
    let [splits, merges] = edits;
    println!(
        "{time:.9},{steps},{m},{x},{y},{z},{e},{rho},{p},{mode},{peak},{err},{vz},{dz},{},{},{splits},{merges},{elapsed:.4}",
        g.added,
        g.len()
    );
}

fn main() {
    let start = Instant::now();
    let args: Vec<_> = std::env::args().skip(1).collect();
    let ny: usize = args[0].parse().unwrap();
    let movie = args.len() > 1;
    let adaptive = movie && args[2] == "adapt";
    let nx = if movie {
        assert!(ny.is_multiple_of(9));
        ny / 9 * 16
    } else {
        ny
    };
    let h = 1. / ny as f64;
    let depth = if movie {
        2.0_f64.powf(-(ny as f64).log2().round())
    } else {
        h
    };
    let domain = Domain::cube(1., true).with_width([nx as f64 * h, 1., depth]);
    let sites = (0..nx * ny)
        .map(|i| {
            [
                ((i % nx) as f64 + 0.5) * h,
                ((i / nx) as f64 + 0.5) * h,
                0.5 * depth,
            ]
        })
        .collect();
    let mut g = if movie {
        Gas::new(
            domain,
            5. / 3.,
            Motion::Flow,
            sites,
            digits::read(&args[1], nx, ny),
        )
    } else {
        Gas::new(domain, 5. / 3., Motion::Flow, sites, initial)
    }
    .unwrap();
    let mut edits = [0; 2];
    let (mut steps, mut time) = (0, 0.);
    println!(
        "time,steps,mass,px,py,pz,energy,min_rho,min_p,mode,peak_ky,vol_err,vz,dz,added,cells,splits,merges,seconds"
    );
    let outputs = if movie { 540 } else { 75 };
    for i in 0..=outputs {
        let target = i as f64 / if movie { 675. } else { 50. };
        while time < target {
            let mut prep = g.prepare();
            for v in &mut prep.velocities {
                v[2] = 0.;
            }
            let dt = (0.3 * prep.courant).min(target - time);
            assert!(dt > 0.);
            g.step(&prep, dt).unwrap();
            steps += 1;
            time += dt;
        }
        if adaptive && i > 0 && i % 10 == 0 {
            let changes = digits::edit(&mut g, h * h * depth, i / 10);
            for k in 0..2 {
                edits[k] += changes[k];
            }
        }
        if movie && (adaptive || i % 135 == 0) {
            digits::write(&g, i);
        }
        sample(&g, time, steps, edits, start.elapsed().as_secs_f64());
    }
}
