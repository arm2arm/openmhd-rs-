//! Static isolated cloud projection before G-COLLAPSE. This is a geometry
//! control with exact cubic Voronoi cells, no hydrodynamic trajectory.
use std::f64::consts::PI;

type Vec3 = [f64; 3];
const CORE: f64 = 0.05;
const EDGE: f64 = 0.875;
const AMBIENT: f64 = 1e-6;
const RADII: [f64; 6] = [0.125, 0.25, 0.5, 0.75, 1.0, 1.25];
const DIRECTIONS: [Vec3; 2] = [[1., 0., 0.], [2. / 7., 3. / 7., 6. / 7.]];
// Nodes and weights on [-1,1].
const GAUSS: [(f64, f64); 4] = [
    (-0.8611363115940526, 0.34785484513745385),
    (-0.33998104358485626, 0.6521451548625461),
    (0.33998104358485626, 0.6521451548625461),
    (0.8611363115940526, 0.34785484513745385),
];

fn shape(r: f64) -> f64 {
    let t = ((1. - r) / (1. - EDGE)).clamp(0., 1.);
    t.powi(3) * (10. - 15. * t + 6. * t * t) / r.hypot(CORE)
}

fn normalization() -> f64 {
    // Radial volume integral, independent of the 3D sampling resolution.
    let mut sum = 0.;
    let h = 1. / 256.;
    for i in 0..256 {
        for (x, weight) in GAUSS {
            let r = (f64::from(i) + 0.5 + 0.5 * x) * h;
            sum += weight * r * r * shape(r);
        }
    }
    1. / (2. * PI * h * sum)
}

fn norm2([x, y, z]: Vec3) -> f64 {
    x * x + y * y + z * z
}

fn cloud_mass([x, y, z]: Vec3, h: f64, amplitude: f64) -> f64 {
    let mut sum = 0.;
    for (a, wa) in GAUSS {
        for (b, wb) in GAUSS {
            for (c, wc) in GAUSS {
                let r = norm2([x + h * a / 2., y + h * b / 2., z + h * c / 2.]).sqrt();
                sum += wa * wb * wc * shape(r);
            }
        }
    }
    amplitude * (h / 2.).powi(3) * sum
}

// Fraction of a positive-octant cube inside a sphere. Sample only cut cubes.
fn overlap(center: Vec3, h: f64, radius: f64) -> f64 {
    let r2 = radius * radius;
    if norm2(center.map(|x| x + h / 2.)) <= r2 {
        return 1.;
    }
    if norm2(center.map(|x| x - h / 2.)) >= r2 {
        return 0.;
    }
    const SAMPLES: u32 = 12;
    let offset = |i| h * ((f64::from(i) + 0.5) / f64::from(SAMPLES) - 0.5);
    let mut hits = 0;
    for i in 0..SAMPLES {
        for j in 0..SAMPLES {
            for k in 0..SAMPLES {
                let point = [
                    center[0] + offset(i),
                    center[1] + offset(j),
                    center[2] + offset(k),
                ];
                hits += u32::from(norm2(point) <= r2);
            }
        }
    }
    f64::from(hits) / f64::from(SAMPLES.pow(3))
}

#[derive(Default, Clone, Copy)]
struct Probe {
    cloud: Vec3,
    ambient: Vec3,
}

impl Probe {
    fn add(&mut self, offset: Vec3, eps: f64, mass: f64, ambient: f64) {
        let q = norm2(offset) + eps * eps;
        let inv = 1. / (q * q.sqrt());
        for (i, dx) in offset.into_iter().enumerate() {
            self.cloud[i] += mass * inv * dx;
            self.ambient[i] += ambient * inv * dx;
        }
    }
}

fn measure(n: u32, eps: f64) {
    let h = 1. / f64::from(n);
    let amplitude = normalization();
    let mut total = 0.;
    let mut enclosed = [0.; RADII.len()];
    let mut sources = [0.; RADII.len()];
    let mut probes = [[Probe::default(); DIRECTIONS.len()]; RADII.len()];
    let ambient = AMBIENT * h.powi(3);
    for i in 0..2 * n {
        for j in 0..2 * n {
            for k in 0..2 * n {
                let center = [i, j, k].map(|a| h * (f64::from(a) + 0.5));
                let mass = if norm2(center.map(|x| x - h / 2.)) < 1. {
                    cloud_mass(center, h, amplitude)
                } else {
                    0.
                };
                total += 8. * mass;
                for (b, r) in RADII.into_iter().enumerate() {
                    if mass > 0. {
                        enclosed[b] += 8. * mass * overlap(center, h, r);
                        if norm2(center) <= r * r {
                            sources[b] += 8. * mass;
                        }
                    }
                    // Every point in the box contributes to gravity, including
                    // cells containing only ambient gas. No periodic images.
                    for (d, direction) in DIRECTIONS.into_iter().enumerate() {
                        let observer = direction.map(|x| r * x);
                        for octant in 0..8 {
                            let delta = std::array::from_fn(|axis| {
                                let coord = if octant & (1 << axis) == 0 {
                                    center[axis]
                                } else {
                                    -center[axis]
                                };
                                coord - observer[axis]
                            });
                            probes[b][d].add(delta, eps, mass, ambient);
                        }
                    }
                }
            }
        }
    }
    println!(
        "sphere {n} {eps} {amplitude:.17e} {total:.17e} {:.17e}",
        ambient * f64::from(4 * n).powi(3)
    );
    for (b, r) in RADII.into_iter().enumerate() {
        println!("mass {r} {:.17e} {:.17e}", enclosed[b], sources[b]);
        for (d, probe) in probes[b].into_iter().enumerate() {
            let [x, y, z] = probe.cloud;
            let [a, b, c] = probe.ambient;
            println!("force {r} {d} {x:.17e} {y:.17e} {z:.17e} {a:.17e} {b:.17e} {c:.17e}");
        }
    }
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut args = std::env::args().skip(1);
    let n: u32 = args.next().ok_or("missing cells per radius")?.parse()?;
    let eps: f64 = args.next().ok_or("missing softening")?.parse()?;
    if ![16, 32, 64].contains(&n) || ![0.1, 0.05, 0.025].contains(&eps) || args.next().is_some() {
        return Err("expected N = 16,32,64 and epsilon = 0.1,0.05,0.025".into());
    }
    measure(n, eps);
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn mass_cuts_and_symmetry() {
        let h = 1. / 16.;
        let c = [0.5 * h; 3];
        let amplitude = normalization();
        let m = cloud_mass(c, h, amplitude);
        assert!(m > 0. && m < amplitude * h.powi(3) / CORE);
        assert!((cloud_mass(c.map(|x| -x), h, amplitude) - m).abs() < 1e-15);
        assert_eq!(cloud_mass([1.5; 3], h, amplitude), 0.);
        assert_eq!(overlap(c, h, 2. * h), 1.);
        assert_eq!(overlap([1.; 3], h, 1.), 0.);
        assert!((overlap(c, h, h) - PI / 6.).abs() < 0.01);
    }

    #[test]
    fn kernel_is_attractive_and_keeps_background_separate() {
        let mut p = Probe::default();
        p.add([-3., 0., 0.], 4., 5., 1.);
        assert_eq!(p.cloud, [-0.12, 0., 0.]);
        assert_eq!(p.ambient, [-0.024, 0., 0.]);
        p.add([3., 0., 0.], 4., 5., 1.);
        assert_eq!(p.cloud, [0.; 3]);
        assert_eq!(p.ambient, [0.; 3]);
    }

    #[test]
    fn edge_is_smooth_and_cell_integrals_add() {
        assert_eq!(shape(0.), 1. / CORE);
        assert!(shape(1. - 1e-6) < 1e-13);
        assert_eq!(shape(1.), 0.);
        let h = 1. / 64.;
        let c = [0.5, 0.25, 0.125];
        let mut refined = 0.;
        for i in 0..8 {
            let child =
                std::array::from_fn(|k| c[k] + if i & (1 << k) == 0 { h / 4. } else { -h / 4. });
            refined += cloud_mass(child, h / 2., 1.);
        }
        assert!((cloud_mass(c, h, 1.) - refined).abs() < 1e-15);
    }
}
