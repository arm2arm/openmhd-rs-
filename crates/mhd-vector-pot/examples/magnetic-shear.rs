//! Run one case from benchmarks/discs/magnetic-shear/PROTOCOL.md.
//! CASE N THREADS [STOP_STEP INPUT_OR_DASH OUTPUT_OR_DASH]
use mhd_io::{Decoder, Encoder, seal, unseal, write_atomic};
use mhd_vector_pot::{
    moving3::OrbitalShear3,
    shearing::{Config, Initial, ShearingBox},
};
use moving_mesh::parallel::{peers, with_threads};
use std::f64::consts::TAU;

const EPS: f64 = 1e-5;
const V: f64 = 0.2;
const FORMAT: u64 = 0x5348_4558_0000_0001;

fn start(name: &str, n: usize) -> Result<ShearingBox, String> {
    let mean = match name {
        "winding" => [0.125, 0.25, 0.05],
        "epicycle" | "alfven" => [0., 0.25, 0.],
        "entropy" | "three" => [0.; 3],
        _ => return Err("unknown magnetic shear case".into()),
    };
    let config = Config {
        cells: [n, n, if name == "three" { n } else { 1 }],
        lengths: [1.; 3],
        orbit: OrbitalShear3 {
            rate: 1.,
            shear: 1.5,
        },
        gamma: 5. / 3.,
        mean,
        vertical_speed: 0.,
    };
    ShearingBox::new(config, |[_, y, z]| {
        let mut q = Initial {
            density: 1.,
            pressure: 0.1,
            peculiar: [0.; 3],
            potential: [0.; 3],
            phi: 0.,
        };
        if name == "entropy" || name == "epicycle" {
            q.peculiar[0] = V;
        }
        match name {
            "entropy" => q.density += 0.1 * (TAU * y).cos(),
            "alfven" => {
                q.peculiar[2] = EPS * (TAU * y).cos();
                q.potential[0] = -EPS / TAU * (TAU * y).sin();
            }
            "three" => q.potential[2] = EPS / TAU * (TAU * (y + z)).sin(),
            _ => {}
        }
        q
    })
}

fn errors(sim: &ShearingBox, name: &str) -> Result<[f64; 2], String> {
    let t = sim.snapshot().time;
    let (sin, cos) = t.sin_cos();
    let mut result = [0.0_f64; 2];
    let primitive = sim.primitives()?;
    let count = primitive.len() as f64;
    for (i, q) in primitive.into_iter().enumerate() {
        let [x, y, z] = sim.mesh().position(i);
        let phase = y + 1.5 * t * x;
        let [u, v, w] = q.velocity;
        let [bx, by, bz] = q.magnetic;
        let v = v + 1.5 * x;
        let error = match name {
            "winding" => {
                let max = [
                    u,
                    v,
                    w,
                    q.density - 1.,
                    q.pressure - 0.1,
                    bx - 0.125,
                    by - (0.25 - 1.5 * t * 0.125),
                    bz - 0.05,
                ]
                .into_iter()
                .map(f64::abs)
                .fold(0., f64::max);
                let work = 0.5 * ((0.25 - 1.5 * t * 0.125).powi(2) - 0.25_f64.powi(2));
                result[0] = result[0].max(max);
                result[1] = (sim.snapshot().exchange.seam[4] - work).abs();
                continue;
            }
            "epicycle" => {
                result[0] = result[0].max((u - V * cos).abs());
                result[1] = result[1].max((v + V * sin / 2.).abs());
                continue;
            }
            "entropy" => {
                let travel = V * (1.5 * t * sin + 2. * (cos - 1.));
                [(q.density - 1.) / 0.1 - (TAU * (phase - travel)).cos(), 0.]
            }
            "alfven" => {
                let wave = (TAU * (phase + 0.25 * t)).cos();
                [bz / EPS - wave, w / EPS - wave]
            }
            "three" => {
                let wave = (TAU * (phase + z)).cos();
                [bx / EPS - wave, by / EPS + 1.5 * t * wave]
            }
            _ => return Err("invalid wave".into()),
        };
        for j in 0..2 {
            result[j] += error[j].abs() / count;
        }
    }
    Ok(result)
}

fn resume(input: &str, name: &str, n: usize) -> Result<(usize, ShearingBox), String> {
    if input == "-" {
        return Ok((0, start(name, n)?));
    }
    let bytes = std::fs::read(input).map_err(|e| e.to_string())?;
    let mut r = Decoder::new(unseal(&bytes, FORMAT)?);
    if r.string()? != name || r.usize()? != n {
        return Err("different magnetic shear problem".into());
    }
    let step = r.usize()?;
    let sim = ShearingBox::restart(r.bytes()?)?;
    r.finish()?;
    if sim.snapshot().config.cells != [n, n, if name == "three" { n } else { 1 }]
        || (sim.snapshot().time - step as f64 / (12 * n) as f64).abs() > 1e-10
    {
        return Err("inconsistent magnetic shear checkpoint".into());
    }
    Ok((step, sim))
}

pub fn run(args: &[String]) -> Result<(), String> {
    let usage = "magnetic-shear winding|epicycle|entropy|alfven|three N THREADS [STOP_STEP INPUT_OR_DASH OUTPUT_OR_DASH]";
    if !matches!(args.len(), 3 | 6) {
        return Err(usage.into());
    }
    let name = args[0].as_str();
    let n: usize = args[1].parse().map_err(|_| usage)?;
    let threads: usize = args[2].parse().map_err(|_| usage)?;
    if !(4..=1024).contains(&n) {
        return Err(usage.into());
    }
    let steps = 12 * n;
    let (stop, input, output) = if args.len() == 6 {
        (
            args[3].parse().map_err(|_| usage)?,
            args[4].as_str(),
            args[5].as_str(),
        )
    } else {
        (steps, "-", "-")
    };
    let root = peers::current().is_none_or(|p| p.rank() == 0);
    with_threads(threads, || {
        let (begin, mut sim) = resume(input, name, n)?;
        if begin >= stop || stop > steps {
            return Err(usage.into());
        }
        for _ in begin..stop {
            sim.step(1. / steps as f64)?;
        }
        let d = sim.diagnostics()?;
        let expected = sim.snapshot().config.mean_at(sim.snapshot().time);
        let mean = (0..3)
            .map(|k| (d.mean[k] - expected[k]).abs())
            .fold(0., f64::max);
        let [one, two] = errors(&sim, name)?;
        let bytes = sim.checkpoint()?;
        let digest = mhd_io::digest(&[&bytes]);
        if !peers::alike(&digest.map(f64::from)) {
            return Err("rank states differ".into());
        }
        if root {
            if output != "-" {
                let mut record = Encoder::new();
                record.string(name);
                record.usize(n);
                record.usize(stop);
                record.bytes(&bytes);
                write_atomic(output.as_ref(), &seal(FORMAT, &record.finish()))?;
            }
            let [mass, px, py, pz, energy] = d.budget;
            let centred = d.centred / n as f64;
            let face = d.face / n as f64;
            let rho = d.minimum_density;
            let pressure = d.minimum_pressure;
            let work = sim.snapshot().exchange.seam[4];
            let hash: String = digest.iter().map(|b| format!("{b:02x}")).collect();
            println!(
                "END {name} {n} {stop} {one:.12e} {two:.12e} {rho:.12e} {pressure:.12e} {mass:.12e} {px:.12e} {py:.12e} {pz:.12e} {energy:.12e} {mean:.12e} {centred:.12e} {face:.12e} {work:.12e} {hash}"
            );
        }
        Ok(())
    })?
}

fn main() -> Result<(), String> {
    run(&std::env::args().skip(1).collect::<Vec<_>>())
}
