//! Run the full fivefold sample separately, before constructing a mesh.
use galaxy_sim::{
    models::{Counts, Galaxy, GradedError, Matter, layered_barred_disc},
    system::{Body, GRAVITY, Kind},
    vector::{Vec3, dot},
};
use sha2::{Digest, Sha256};
use std::f64::consts::TAU;

#[test]
fn invalid_start_does_not_change_any_population() {
    let source = Galaxy::barred().sample(
        Counts {
            halo: 2,
            bulge: 0,
            disk: 0,
            gas: 4,
        },
        2,
    );
    for k in 0..4 {
        let mut input = source.clone();
        match k {
            0 => input.gas.clear(),
            1 => input.metals = 0.02,
            2 => input.gas[3].2 *= 2.0,
            _ => input.gas[3].3 = 0.0,
        }
        let old = input.clone();
        assert!(matches!(
            layered_barred_disc(&mut input),
            Err(GradedError::InvalidInput(_))
        ));
        assert_eq!(input.gas, old.gas);
        assert_eq!(input.bodies, old.bodies);
        assert_eq!(input.around, old.around);
        assert_eq!(input.metals, old.metals);
    }
}

fn body_digest(bodies: &[Body]) -> String {
    let mut sha = Sha256::new();
    for b in bodies {
        sha.update(b.id.to_le_bytes());
        sha.update([b.kind as u8]);
        for x in [b.mass]
            .into_iter()
            .chain(b.position)
            .chain(b.velocity)
            .chain([b.metals, b.born])
        {
            sha.update(x.to_le_bytes());
        }
    }
    format!("{:x}", sha.finalize())
}

#[derive(Default)]
struct Sum {
    total: f64,
    lost: f64,
}

impl Sum {
    fn add(&mut self, value: f64) {
        let y = value - self.lost;
        let s = self.total + y;
        self.lost = (s - self.total) - y;
        self.total = s;
    }
}

struct Reference {
    xy: [f64; 2],
    mass: f64,
    step: f64,
    cap: f64,
    core: bool,
}

// Predict the first quadrant independently of the sampler. Select the square
// centres with integer arithmetic. Set the sum of annular widths from the
// outer quantile, obtained by solving the survival probability in kpc.
fn predictions() -> Vec<Reference> {
    let survival = |r: f64| (1.0 + r / 3.0) * (-r / 3.0).exp();
    let mut columns = Vec::new();
    let mut sum = Sum::default();
    for i in (1_i32..188).step_by(2) {
        for j in (1_i32..188).step_by(2) {
            let square = i * i + j * j;
            if square < 188 * 188 {
                let w = (-f64::from(square).sqrt() / 60.0).exp();
                sum.add(w);
                columns.push(Reference {
                    xy: [f64::from(i) / 20.0, f64::from(j) / 20.0],
                    mass: w,
                    step: 0.005,
                    cap: 0.1,
                    core: true,
                });
            }
        }
    }
    for column in &mut columns {
        column.mass *= 0.5 * (1.0 - survival(9.4)) / (0.995 * 4.0 * sum.total);
    }
    let (mut a, mut b) = (20.0, 25.0);
    for _ in 0..60 {
        let r = 0.5 * (a + b);
        if survival(r) > 0.005 {
            a = r;
        } else {
            b = r;
        }
    }
    let norm: f64 = (0..28).map(|k| 1.1_f64.powi(k)).sum();
    let mut dr = (0.5 * (a + b) - 9.4) / norm;
    let mut lo = 9.4;
    let mut dz = 0.005_f64;
    for _ in 0..28 {
        let r = lo + dr / 2.0;
        let octant = (TAU * r / dr / 8.0 + 0.5).floor() as usize;
        let count = (8 * octant) as f64;
        let mass = 0.5 * (survival(lo) - survival(lo + dr)) / (0.995 * count);
        dz *= 1.35;
        for i in 0..octant {
            let theta = (i as f64 + 0.5) * TAU / count;
            let x = r * theta.cos();
            let y = r * theta.sin();
            for xy in [[x, y], [y, x]] {
                columns.push(Reference {
                    xy,
                    mass,
                    step: dz.min(0.6 * dr),
                    cap: dr,
                    core: false,
                });
            }
        }
        lo += dr;
        dr *= 1.1;
    }
    assert!((survival(lo) - 0.005).abs() < 1e-14);
    columns
}

// Form the nominal vertical bin edges first, cut the list by centre,
// then integrate the sech^2 profile by its primitive.
fn layers(column: &Reference, r: f64) -> Vec<(f64, f64)> {
    let height = (2.0 * 9.0 * 144.0 * (r / 3.0).exp() / (GRAVITY * 5.5)).clamp(0.02, 0.9);
    let top = (0.5 * 399.0_f64.ln() * height).max(0.14);
    let flat = if column.core {
        28
    } else {
        (0.14 / column.step).ceil() as i32
    };
    let mut lo = 0.0;
    let mut bins = Vec::new();
    for i in 1..=128 {
        let width = (column.step * 1.25_f64.powi((i - flat).max(0))).min(column.cap);
        let z = lo + width / 2.0;
        if z >= top {
            break;
        }
        bins.push((z, lo));
        lo += width;
    }
    assert!(!bins.is_empty() && bins.len() < 128);
    let cdf = |z: f64| (z / height).tanh() / (top / height).tanh();
    let mut hi = top;
    for (_, value) in bins.iter_mut().rev() {
        let lo = *value;
        *value = 0.5 * column.mass * (cdf(hi) - cdf(lo));
        hi = lo;
    }
    bins
}

fn check_quadrature(input: &Matter) {
    let columns = predictions();
    let galaxy = Galaxy::barred();
    let mut offset = 0;
    let mut core = 0;
    let mut fine = 0;
    let mut extended = 0;
    let mut extra = Sum::default();
    for column in &columns {
        let [x, y] = column.xy;
        let r = x.hypot(y);
        let speed = (galaxy.circular(r) - 48.0 * r).sqrt();
        let bins = layers(column, r);
        if column.core {
            assert!(bins.len() >= 28 && r < 9.4);
            core += 4;
            let h = (2592.0 * (r / 3.0).exp() / (GRAVITY * 5.5)).clamp(0.02, 0.9);
            let q = (0.14 / h).tanh();
            if q > 0.995 {
                extended += 4;
                extra.add(4.0 * column.mass * (q - 0.995) / q);
            }
        } else {
            assert!(r > 9.4 && r < 22.4);
        }
        let mut sum = Sum::default();
        for (k, (z, expected)) in bins.into_iter().enumerate() {
            let group = &input.gas[offset..offset + 8];
            for (j, &(p, v, m, u)) in group.iter().enumerate() {
                let sign = |mask: usize| if (j & mask) == 0 { 1.0 } else { -1.0 };
                let target = [x * sign(1), y * sign(1) * sign(2), z * sign(1) * sign(4)];
                assert!(
                    p.into_iter()
                        .zip(target)
                        .all(|(a, b)| (a - b).abs() < 2e-12)
                );
                if column.core && k < 28 {
                    assert_eq!(p[2].abs(), (k as f64 + 0.5) * 0.005);
                    fine += 1;
                }
                assert!(m > 0.0 && (m - expected).abs() < 2e-12 * column.mass);
                assert!((m - expected).abs() < 2e-9 * expected);
                assert_eq!(u, 216.0);
                assert_eq!(v[2], 0.0);
                assert!((v[0].hypot(v[1]) - speed).abs() < 1e-9);
                assert!(dot(p, v).abs() < 1e-10);
                assert!(p[0] * v[1] > p[1] * v[0]);
                sum.add(m);
            }
            offset += 8;
        }
        assert!((sum.total / (4.0 * column.mass) - 1.0).abs() < 2e-12);
    }
    assert_eq!(input.gas.len(), offset);
    assert_eq!(fine, 56 * core);
    assert!(offset <= 3_000_000);
    assert!(extended > 0 && extended < core);
    assert!(extra.total > 0.0 && extra.total < 0.0025);
    println!(
        "columns={} core_columns={core} extended_columns={extended} extended_mass={:.17e} fine_sites={fine} disc_sites={offset}",
        4 * columns.len(),
        extra.total
    );
}

fn check_budgets(input: &Matter) {
    let mut sha = Sha256::new();
    let (mut mass, mut heat, mut kinetic, mut spin) = (
        Sum::default(),
        Sum::default(),
        Sum::default(),
        Sum::default(),
    );
    let mut momentum: Vec3 = [0.0; 3];
    let (pairs, remainder) = input.gas.as_chunks::<2>();
    assert!(remainder.is_empty());
    for pair in pairs {
        let (p, v, m, u) = pair[0];
        assert_eq!(pair[1], (p.map(|x| -x), v.map(|x| -x), m, u));
        for &(p, v, m, u) in pair {
            for x in p.into_iter().chain(v).chain([m, u]) {
                sha.update(x.to_le_bytes());
            }
            mass.add(m);
            heat.add(m * u);
            kinetic.add(0.5 * m * dot(v, v));
            spin.add(m * (p[0] * v[1] - p[1] * v[0]));
            for k in 0..3 {
                momentum[k] += m * v[k];
            }
        }
    }
    let metals = mass.total * input.metals;
    assert!((mass.total - 0.5).abs() < 1e-12);
    assert!((heat.total - 108.0).abs() < 2e-10);
    assert!((metals - 0.005).abs() < 1e-14);
    assert_eq!(momentum, [0.0; 3]);
    assert!(spin.total > 0.0 && kinetic.total > 0.0);
    println!(
        "gas_sha256={:x} mass={:.17e} metals={metals:.17e} momentum={momentum:?} heat={:.17e} kinetic={:.17e} Lz={:.17e}",
        sha.finalize(),
        mass.total,
        heat.total,
        kinetic.total,
        spin.total
    );
}

#[test]
#[ignore = "separate fivefold frame-zero workflow before any Voronoi build"]
fn whole_sample_preflight() {
    let counts = Counts {
        halo: 750_000,
        bulge: 125_000,
        disk: 400_000,
        gas: 100_000,
    };
    let mut input = Galaxy::barred().sample(counts, 2);
    assert_eq!(input.gas.len(), 100_000);
    assert_eq!(input.bodies.len(), 1_275_000);
    for (kind, n) in [
        (Kind::Dark, counts.halo),
        (Kind::Bulge, counts.bulge),
        (Kind::Disk, counts.disk),
    ] {
        assert_eq!(input.bodies.iter().filter(|b| b.kind == kind).count(), n);
    }
    let before = body_digest(&input.bodies);
    let loose: Vec<_> = input.around.iter().map(|p| p.map(f64::to_bits)).collect();
    let metals = input.metals.to_bits();
    let (mut original_mass, mut original_heat, mut kinetic, mut spin) = (
        Sum::default(),
        Sum::default(),
        Sum::default(),
        Sum::default(),
    );
    for &(p, v, m, u) in &input.gas {
        original_mass.add(m);
        original_heat.add(m * u);
        kinetic.add(0.5 * m * dot(v, v));
        spin.add(m * (p[0] * v[1] - p[1] * v[0]));
    }
    assert!((original_mass.total - 0.5).abs() < 1e-12);
    assert!((original_heat.total - 108.0).abs() < 2e-10);
    assert!(spin.total > 0.0);
    println!(
        "original_kinetic={:.17e} original_Lz={:.17e}",
        kinetic.total, spin.total
    );
    layered_barred_disc(&mut input).unwrap();
    assert_eq!(before, body_digest(&input.bodies));
    assert!(input.around.iter().map(|p| p.map(f64::to_bits)).eq(loose));
    assert_eq!(input.metals.to_bits(), metals);
    println!("bodies={} bodies_sha256={before}", input.bodies.len());
    check_quadrature(&input);
    check_budgets(&input);
}
