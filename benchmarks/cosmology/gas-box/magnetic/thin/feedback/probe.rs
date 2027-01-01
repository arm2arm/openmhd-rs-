//! Stage alongside the serial cosmic-box.rs. Output is a plain text table.
#[allow(dead_code)]
#[path = "cosmic-box.rs"]
mod driver;
use galaxy_sim::{
    gas::{Gas, Motion, Primitive, TRACERS},
    magnetic::carried::Carried,
    voronoi::Domain,
};
use std::{error::Error, fs, path::Path};

type V = [f64; 3];
type Result<T> = std::result::Result<T, Box<dyn Error>>;
fn sq(v: V) -> f64 {
    v.iter().map(|x| x * x).sum()
}
fn delta(x: V, y: V) -> V {
    std::array::from_fn(|j| x[j] - y[j])
}
fn rms(gas: &Gas, f: impl Fn(usize) -> V) -> f64 {
    let sum = |vol: bool| {
        gas.mesh
            .shapes
            .iter()
            .enumerate()
            .map(|(i, s)| s.volume * if vol { 1. } else { sq(f(i)) })
            .sum::<f64>()
    };
    (sum(false) / sum(true)).sqrt()
}
fn load(path: &Path) -> Result<(Gas, Carried)> {
    let (_, gas, _) = driver::load(path, Motion::Angled)?;
    let a = Carried::from_bytes(&fs::read(path.with_extension("field"))?, &fs::read(path)?)?;
    assert_eq!(gas.len(), 32usize.pow(3));
    Ok((gas, a))
}
fn replay(path: &Path) -> Result<()> {
    let (gas, old) = load(path)?;
    let mut wide = Carried::uniform(&gas, old.mean)?;
    wide.potential.clone_from(&old.potential);
    let unit = old.mean[2];
    let (bw, miss) = wide.field(&gas);
    for (fit, (b, m)) in [
        ("wide", (bw.clone(), miss)),
        ("near", wide.with_local_curl()?.field(&gas)),
    ] {
        let peak = |values: &[f64]| {
            (0..values.len())
                .max_by(|&i, &j| values[i].total_cmp(&values[j]))
                .unwrap()
        };
        let p: Vec<_> = b.iter().copied().map(sq).collect();
        let q: Vec<_> = p
            .iter()
            .enumerate()
            .map(|(i, s)| 0.5 * s / gas.primitive(i).pressure)
            .collect();
        let (i, j) = (peak(&p), peak(&q));
        let mean = gas.total().mass / 50_f64.powi(3);
        let rho = |k| gas.primitive(k).density / mean;
        println!(
            "{} {fit} {:.8e} {:.8e} {:.8e} {:.8e} {i} {:.6} {:.8e} {j} {:.6} {m}",
            path.display(),
            rms(&gas, |k| old.potential[k]) / unit,
            rms(&gas, |k| b[k]) / unit,
            rms(&gas, |k| delta(b[k], bw[k])) / unit,
            p[i].sqrt() / unit,
            rho(i),
            q[j],
            rho(j)
        );
    }
    Ok(())
}

fn boost(
    case: &str,
    mut gas: Gas,
    mut a: Carried,
    speed: f64,
    dt: f64,
    n: usize,
    unit: f64,
) -> Result<()> {
    for cell in &mut gas.cells {
        let heat = cell.thermal();
        cell.momentum = [speed * cell.mass, 0., 0.];
        cell.energy = heat + 0.5 * cell.mass * speed * speed;
    }
    let (start, miss) = a.field(&gas);
    assert_eq!(miss, 0);
    let first = a.potential.clone();
    let a0 = rms(&gas, |i| first[i]);
    for step in 0..=n {
        if [0, 1, 16, 32, 64, 96].contains(&step) {
            let (b, m) = a.field(&gas);
            assert_eq!(m, 0);
            let gain = rms(&gas, |i| a.potential[i]) / a0;
            let inc = rms(&gas, |i| delta(a.potential[i], first[i])) / a0;
            let cross = gain * gain - 1. - inc * inc;
            println!(
                "{case} {} {speed} {step} {:.8e} {gain:.8e} {inc:.8e} {cross:.8e} {:.8e} {:.8e} {}",
                a.local_curl(),
                a0 / unit,
                rms(&gas, |i| b[i]) / unit,
                rms(&gas, |i| delta(b[i], start[i])) / unit,
                a.linear
            );
        }
        if step == n {
            break;
        }
        let before = a.before(&gas)?;
        // Rigid translation preserves every relative centroid, face offset and volume.
        for x in &mut gas.sites {
            x[0] += speed * dt;
            *x = gas.domain.wrap(*x);
        }
        a.advance(&before, &gas, dt)?;
    }
    Ok(())
}

fn synthetic() -> Result<Gas> {
    let mut state = 11u64;
    let mut random = || {
        state = state
            .wrapping_mul(6364136223846793005)
            .wrapping_add(1442695040888963407);
        (state >> 11) as f64 / (1u64 << 53) as f64
    };
    let sites = (0..12usize.pow(3))
        .map(|i| {
            [i % 12, i / 12 % 12, i / 144].map(|k| (k as f64 + 0.5 + 0.4 * (random() - 0.5)) / 12.)
        })
        .collect();
    Ok(Gas::new(
        Domain::cube(1., true),
        5. / 3.,
        Motion::Flow,
        sites,
        |_| Primitive {
            density: 1.,
            pressure: 1.,
            velocity: [0.; 3],
            tracers: [0.; TRACERS],
        },
    )?)
}

fn main() -> Result<()> {
    println!("path fit A_rms B_rms diff_from_wide peak i density pressure_ratio j density omitted");
    for name in std::env::args_os().skip(1) {
        replay(Path::new(&name))?;
    }
    println!("case local speed step A0 gain delta_A/A0 cross/A0^2 B_rms delta_B_rms linear");
    for near in [false, true] {
        for speed in [0., 1.] {
            for (axis, name) in ["parallel", "transverse"].into_iter().enumerate() {
                let gas = synthetic()?;
                let k = 6. * std::f64::consts::PI;
                let a = Carried::new(&gas, |x| {
                    let mut v = [0.; 3];
                    v[axis] = (k * x[0]).sin() / k;
                    v
                });
                let a = if near { a.with_local_curl()? } else { a };
                boost(name, gas, a, speed, 0.4 / 12., 96, 1.)?;
            }
            let (gas, old) = load(Path::new("native32/a-0.1250.bin"))?;
            let dt = 0.4
                * gas
                    .mesh
                    .shapes
                    .iter()
                    .map(|s| s.volume.cbrt())
                    .fold(f64::INFINITY, f64::min);
            let mut a = Carried::uniform(&gas, old.mean)?;
            a.potential = old.potential;
            let a = if near { a.with_local_curl()? } else { a };
            boost("archive", gas, a, speed, dt, 32, old.mean[2])?;
        }
    }
    Ok(())
}
