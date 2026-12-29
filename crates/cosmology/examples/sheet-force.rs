//! Plane-symmetric C2 diagnostic. Rebuild a plane-symmetric 3D catalogue from the
//! recorded plane means and compare with a continuous transverse layer.
//! The kernel below integrates the cubic spline analytically. It shares
//! no force code, quadrature or FFT with the main solver.
use cosmology::{ComovingParticle as Point, EntityId, Multipole, ParticleId, ParticleMesh};
use std::f64::consts::PI;
use std::io::{self, Read};

pub mod coupled;
#[path = "sheet_force/infall.rs"]
mod infall;
#[path = "sheet_force/material/mod.rs"]
mod material;
#[path = "sheet_force/volumes.rs"]
mod volumes;

type Result<T> = std::result::Result<T, Box<dyn std::error::Error>>;
const MEAN: f64 = 3. / (8. * PI);
const FB: f64 = 0.16;

/// Integral from zero to t of q^power dM(q), with the spline supported
/// on [0,1]. Power -1 occurs in the projection of a uniform shell.
fn moment(t: f64, power: i32) -> f64 {
    let c = t.min(0.5);
    let mut total = 0.;
    let inner = [32., 0., -192., 192.];
    let outer = [64., -192., 192., -64.];
    for (i, (&a, b)) in inner.iter().zip(outer).enumerate() {
        let n = 3 + power + i as i32;
        total += (a * c.powi(n) + b * (t.powi(n) - c.powi(n))) / f64::from(n);
    }
    total
}

struct Layer {
    radius: f64,
    width: f64,
    mean_primitive: f64,
}

impl Layer {
    fn new(eps: f64, n: usize) -> Self {
        let mut layer = Self {
            radius: 2.8 * eps,
            width: 1. / n as f64,
            mean_primitive: 0.,
        };
        // Choose a zero-mean first primitive so its integral is periodic.
        // Use the positive endpoint of the unwrapped integral. At +1/2
        // nearest-image wrapping would instead evaluate the negative end.
        layer.mean_primitive = 2. * layer.inside(0.5)[2];
        layer
    }

    /// The projected CDF relative to the midpoint, minus the uniform
    /// background, followed by its first and second spatial primitives.
    /// The unscaled primitive of order 2 is defined up to a linear term.
    fn primitives(&self, x: f64) -> [f64; 3] {
        self.inside(x - x.round())
    }

    fn inside(&self, x: f64) -> [f64; 3] {
        let r = self.radius;
        let t = x.abs() / r;
        let u = t.min(1.);
        let mass = moment(u, 0);
        let m1 = moment(u, 1);
        let m2 = moment(u, 2);
        let tail = moment(1., -1) - moment(u, -1);
        let f = 0.5 * (mass + t * tail);
        let a = 0.5 * t * mass - 0.25 * m1 + t * t * tail / 4.;
        let b = 0.25 * (t * t * mass - t * m1) + (m2 + t.powi(3) * tail) / 12.;
        [
            x.signum() * f - x,
            r * a - 0.5 * x * x,
            x.signum() * r * r * b - x.powi(3) / 6. - self.mean_primitive * x,
        ]
    }

    /// d is target minus source. Each finite layer adds a top-hat
    /// average to the same translationally invariant pair kernel.
    fn force(&self, d: f64, layers: usize) -> f64 {
        let h = self.width;
        let value = match layers {
            0 => self.primitives(d)[0],
            1 => (self.primitives(d + h / 2.)[1] - self.primitives(d - h / 2.)[1]) / h,
            2 => {
                (self.primitives(d + h)[2] - 2. * self.primitives(d)[2] + self.primitives(d - h)[2])
                    / (h * h)
            }
            _ => unreachable!(),
        };
        -4. * PI * value
    }

    fn evaluate(&self, x: &[f64], mass: &[f64], average_gas: bool) -> Vec<f64> {
        let n = x.len() / 2;
        let layer = |i| usize::from(average_gas && i < n);
        x.iter()
            .enumerate()
            .map(|(i, &a)| {
                x.iter()
                    .enumerate()
                    .map(|(j, &b)| mass[j] * self.force(a - b, layer(i) + layer(j)))
                    .sum()
            })
            .collect()
    }
}

struct Catalogue {
    n: usize,
    eps: f64,
    x: Vec<f64>,
    mass: Vec<f64>,
}

fn read_record(text: &str) -> Result<Catalogue> {
    let mut words = text.split_whitespace();
    let n: usize = words.next().ok_or("missing n")?.parse()?;
    let eps: f64 = words.next().ok_or("missing softening")?.parse()?;
    let data = words
        .map(str::parse::<f64>)
        .collect::<std::result::Result<Vec<_>, _>>()?;
    if !matches!(n, 8 | 16)
        || ![1. / 8., 1. / 16., 1. / 32.].contains(&eps)
        || data.len() != 2 * n
        || data.iter().any(|u| !u.is_finite())
        || data[..n].iter().any(|u| *u <= 0.)
    {
        return Err("unsupported force replay".into());
    }
    let h = 1. / n as f64;
    let mut x = Vec::new();
    let mut mass = Vec::new();
    for (i, &rho) in data[..n].iter().enumerate() {
        x.push((i as f64 + 0.5) * h);
        mass.push(rho * h);
    }
    x.extend(data[n..].iter().map(|u| u.rem_euclid(1.)));
    mass.resize(2 * n, (1. - FB) * MEAN * h);
    if (mass.iter().sum::<f64>() - MEAN).abs() > 1e-12 {
        return Err("mass inventory".into());
    }
    Ok(Catalogue { n, eps, x, mass })
}

fn main() -> Result<()> {
    // One record per line: side, epsilon, n gas densities and n unwrapped DM positions.
    let args = std::env::args().skip(1).collect::<Vec<_>>();
    if let [flag, rest @ ..] = args.as_slice() {
        match flag.as_str() {
            "material" => return material::run(rest),
            "precursor" => return material::precursor(rest),
            "stream" => return material::stream(rest),
            "relaxed" => return material::relaxed(rest),
            "refine" => return material::refine(rest),
            "paired" => return material::paired::run(rest),
            "strain-mix" => return material::mixed(rest),
            "strain" => return material::strained(rest),
            "collision" => return material::collision::run(rest, material::collision::Law::Local),
            "strain-collision" => {
                return material::collision::run(rest, material::collision::Law::Strain);
            }
            "strain-velocity-collision" => {
                return material::collision::run(rest, material::collision::Law::StrainVelocity);
            }
            _ => {}
        }
    }
    if args.first().is_some_and(|flag| flag == "--infall") {
        return mhd_parallel::run_cli(&args[1..], infall::run).map_err(|e| e.to_string().into());
    }
    let mut text = String::new();
    io::stdin().read_to_string(&mut text)?;
    match args.as_slice() {
        [flag] if flag == "--volumes" => return volumes::write(&text),
        [] => (),
        _ => {
            return Err(
                "expected no arguments, --volumes, --infall, material N CLOCK or precursor N CLOCK END"
                    .into(),
            );
        }
    }
    let Catalogue { n, eps, x, mass } = read_record(&text)?;
    let h = 1. / n as f64;
    let mut points = Vec::with_capacity(2 * n.pow(3));
    for component in 0..2 {
        let shift = if component == 0 { 0.5 } else { 0. };
        for id in 0..n.pow(3) {
            let i = component * n + id % n;
            let position = [
                x[i],
                ((id / n % n) as f64 + shift) * h,
                ((id / n / n) as f64 + shift) * h,
            ];
            points.push(Point::from_canonical_momentum(
                ParticleId::new(EntityId::new(1 + component as u64, id as u64)),
                mass[i] * h * h,
                position,
                [0.; 3],
            )?);
        }
    }
    let mesh =
        ParticleMesh::gaussian_split_tsc(64, 1., eps)?.with_octree(0., Multipole::Quadrupole)?;
    let long = mesh.tree_long(&points, 1.)?;
    let short = mesh.tree_short(&points, 1.)?;
    let energy = mesh.mesh_energy(&points, 1.)?;
    if short.accepted_groups != 0 {
        return Err("unexpected tree aggregation".into());
    }
    let model = Layer::new(eps, n);
    let plane = model.evaluate(&x, &mass, false);
    let slab = model.evaluate(&x, &mass, true);
    println!(
        "{} {:.17e} {:.17e}",
        short.covered_pairs,
        energy.pairs(),
        short.energy
    );
    for i in 0..2 * n {
        let mut g = 0.;
        let mut phi = 0.;
        let mut transverse = 0_f64;
        for j in (i / n * n.pow(3) + i % n..(i / n + 1) * n.pow(3)).step_by(n) {
            g += long[j][0] + short.acceleration[j][0];
            phi += energy.potential[j] + short.potential[j];
            for k in 1..3 {
                transverse = transverse.max((long[j][k] + short.acceleration[j][k]).abs());
            }
        }
        println!(
            "{:.17e} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e}",
            mass[i],
            g * h * h,
            phi * h * h,
            plane[i],
            slab[i],
            transverse
        );
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn spline_mass_and_sheet_jump() {
        assert!((moment(1., 0) - 1.).abs() < 1e-13);
        assert!((moment(1., -1) - 2.8).abs() < 1e-13);
        for n in [8, 16] {
            let layer = Layer::new(1. / 32., n);
            for k in 0..=2 {
                assert!(layer.force(0., k).abs() < 1e-12);
                assert!((layer.force(0.25, k) + PI).abs() < 1e-12);
                for d in [0.01, 0.074, 0.129, 0.438, 0.5, 0.853] {
                    assert!((layer.force(d, k) + layer.force(-d, k)).abs() < 1e-12);
                    assert!((layer.force(d, k) - layer.force(d + 1., k)).abs() < 1e-11);
                }
            }
        }
    }

    #[test]
    fn slab_integrals_match_direct_averaging_across_joins_and_seam() {
        let m = 1024;
        for eps in [1. / 8., 1. / 16., 1. / 32.] {
            let layer = Layer::new(eps, 8);
            for edge in [-0.5, 0.5] {
                assert!(layer.inside(edge)[2].abs() < 1e-14);
                let delta = 1e-7;
                let slope = (layer.primitives(edge + delta)[2] - layer.primitives(edge - delta)[2])
                    / (2. * delta);
                assert!((slope - (layer.inside(edge)[1] - layer.mean_primitive)).abs() < 1e-8);
            }
            for d in [0.015, 0.044, 0.083, 0.11, 0.35, 0.495] {
                for k in [1, 2] {
                    let direct = (0..m)
                        .map(|i| {
                            layer
                                .force(d + layer.width * ((i as f64 + 0.5) / m as f64 - 0.5), k - 1)
                        })
                        .sum::<f64>()
                        / m as f64;
                    assert!(
                        (layer.force(d, k) - direct).abs() < 3e-6,
                        "eps={eps} offset={d} averages={k} exact={} reference={direct}",
                        layer.force(d, k)
                    );
                }
            }
        }
    }

    #[test]
    fn unequal_masses_keep_reciprocal_impulses() {
        let layer = Layer::new(1. / 16., 8);
        let x = [0.99, 0.2, 0.55, 0.01, 0.72, 0.53];
        let m = [0.04, 0.07, 0.05, 0.2, 0.26, 0.38];
        for finite in [false, true] {
            let force = layer.evaluate(&x, &m, finite);
            assert!(force.iter().zip(m).map(|(g, w)| g * w).sum::<f64>().abs() < 1e-13);
        }
    }
}
