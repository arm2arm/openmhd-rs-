//! Registered shearing-box experiments. See benchmarks/discs/magnetic-disc.
//! CASE N SEED THREADS END_TIME [INPUT_OR_DASH OUTPUT_OR_DASH]
use mhd_core::{dot, magnitude};
use mhd_io::{Decoder, Encoder, seal, unseal, write_atomic};
use mhd_vector_pot::{
    moving3::OrbitalShear3,
    shearing::{Config, Disc, Gravity, Initial, ShearingBox},
};
use moving_mesh::parallel::{peers, with_threads};
use std::f64::consts::TAU;

const FORMAT: u64 = 0x4d52494449534302;
const FIELD: f64 = 0.9682458365518543 / TAU; // sqrt(15/16) / (2 pi)
const HEADER: &str = "time steps rho_min p_min pressure energy maxwell reynolds y_fraction bx by ux uy field_max magnetic phi_rms centred face face_rms mass px py pz total mean_error net_gravity gravity_balance potential gravity_work background shear cooled seam orbit";

#[derive(Clone, Copy)]
struct Case<'a> {
    name: &'a str,
    n: usize,
    seed: usize,
}

impl Case<'_> {
    fn nonlinear(&self) -> bool {
        matches!(self.name, "turbulent" | "hydro")
    }
    fn start(self) -> Result<ShearingBox, String> {
        let n = self.n;
        let nonlinear = self.nonlinear();
        let m = if nonlinear { 2 * n } else { n / 2 };
        let l = if nonlinear { 2. } else { 1. };
        let hydro = self.name == "hydro";
        let c = Config {
            cells: [m, m, n],
            lengths: [l, l, 1.],
            orbit: OrbitalShear3 {
                rate: 1.,
                shear: 1.5,
            },
            gamma: 5. / 3.,
            mean: [0., 0., if hydro { 0. } else { FIELD }],
            vertical_speed: if self.name == "boost" { 0.25 } else { 0. },
        };
        let disc = Disc {
            gravity: Gravity::Periodic(0.05),
            beta: Some(10.),
            regularize: true,
        };
        // Fixed physical modes on both grids. The seed changes phases only.
        let mut state = self.seed as u64;
        let phase: [f64; 12] = std::array::from_fn(|_| {
            state = state
                .wrapping_mul(6364136223846793005)
                .wrapping_add(1442695040888963407);
            TAU * ((state >> 11) as f64) / (1u64 << 53) as f64
        });
        ShearingBox::new_disc(c, disc, |[x, y, z]| {
            let stable = self.name == "stable";
            let amplitude = if nonlinear { 0.01 } else { 1e-5 };
            let u = amplitude * (TAU * z).sin();
            let mut peculiar = if stable {
                [amplitude * (2. * TAU * z).sin(), 0., 0.]
            } else {
                [u, u, 0.]
            };
            if nonlinear {
                let modes = [
                    x / l + y / l + z,
                    x / l - 2. * y / l - z,
                    2. * x / l + y / l - 2. * z,
                    y / l + 2. * z,
                ];
                for k in 0..3 {
                    for j in 0..4 {
                        peculiar[k] += 0.005 * (TAU * modes[j] + phase[k * 4 + j]).cos();
                    }
                }
            }
            // Bx = -d_z A_y, By = d_z A_x, with the opposite signs on
            // the two field amplitudes of the fastest growing eigenvector.
            let a = if hydro || stable {
                0.
            } else {
                -FIELD * u / 0.75
            };
            Initial {
                density: 1.,
                pressure: 1.,
                peculiar,
                potential: [a, a, 0.],
                phi: 0.,
            }
        })
    }

    fn resume(self, path: &str) -> Result<(usize, usize, ShearingBox), String> {
        if path == "-" {
            return Ok((0, 0, self.start()?));
        }
        let data = std::fs::read(path).map_err(|e| e.to_string())?;
        let mut r = Decoder::new(unseal(&data, FORMAT)?);
        if r.string()? != self.name || r.usize()? != self.n || r.usize()? != self.seed {
            return Err("different magnetic disc case".into());
        }
        let tick = r.usize()?;
        let steps = r.usize()?;
        let sim = ShearingBox::restart(r.bytes()?)?;
        r.finish()?;
        if sim.snapshot().time != tick as f64 * 0.25 {
            return Err("wrong disc checkpoint time".into());
        }
        Ok((tick, steps, sim))
    }

    fn measure(self, s: &ShearingBox, steps: usize) -> Result<(), String> {
        let d = s.diagnostics()?;
        let snap = s.snapshot();
        let ex = snap.exchange;
        let c = snap.config;
        let mean = c.mean_at(snap.time);
        let [nx, ny, nz] = c.cells;
        let n = (nx * ny * nz) as f64;
        let gas = s.primitives()?;
        let mut along = vec![[0.; 3]; nx * nz];
        let mut sums = [0.; 10];
        let mut max_b = 0.0_f64;
        for (i, p) in gas.iter().enumerate() {
            let [x, _, _] = s.mesh().position(i);
            let z = ((i / (nx * ny)) as f64 + 0.5) / nz as f64;
            let (sin, cos) = (TAU * z * if self.name == "stable" { 2. } else { 1. }).sin_cos();
            let [u, v, _] = p.velocity;
            let v = v + 1.5 * x;
            let b = p.magnetic;
            let delta = std::array::from_fn(|k| b[k] - mean[k]);
            let col = &mut along[(i / nx / ny) * nx + i % nx];
            for j in 0..3 {
                col[j] += delta[j] / ny as f64;
            }
            let entries = [
                p.pressure,
                0.5 * dot(delta, delta),
                -b[0] * b[1],
                p.density * u * v,
                2. * b[0] * cos,
                2. * b[1] * cos,
                2. * u * sin,
                2. * v * sin,
                0.5 * dot(b, b),
                snap.state[i].phi.powi(2),
            ];
            for (sum, val) in sums.iter_mut().zip(entries) {
                *sum += val;
            }
            max_b = max_b.max(magnitude(b));
        }
        let [p, e, m, r, bx, by, ux, uy, mag, phi] = sums.map(|x| x / n);
        let planar = along.iter().map(|&v| 0.5 * dot(v, v)).sum::<f64>() / (nx * nz) as f64;
        let fraction = if e > 0. { (e - planar).max(0.) / e } else { 0. };
        let [mass, px, py, pz, total] = d.budget;
        let mean_error = (0..3)
            .map(|k| (d.mean[k] - mean[k]).abs())
            .fold(0., f64::max);
        let h = 1. / nz as f64;
        let face_rms = if mag > 0. {
            h * d.face_rms / (2. * mag).sqrt()
        } else {
            0.
        };
        let net = ex.gravity[1..4].iter().map(|x| x.abs()).fold(0., f64::max);
        let vals = [
            d.minimum_density,
            d.minimum_pressure,
            p,
            e,
            m,
            r,
            fraction,
            bx,
            by,
            ux,
            uy,
            max_b,
            mag,
            phi.sqrt(),
            d.centred * h,
            d.face * h,
            face_rms,
            mass,
            px,
            py,
            pz,
            total,
            mean_error,
            net,
            d.gravity_balance,
            d.potential_energy,
            ex.gravity[4],
            ex.background_work,
            ex.shear_work,
            ex.cooled,
            ex.seam[4],
            ex.orbit[4],
        ];
        if !vals.iter().all(|x| x.is_finite()) {
            return Err("nonfinite magnetic disc measurement".into());
        }
        let row: Vec<_> = vals.into_iter().map(|v| format!("{v:.12e}")).collect();
        println!("ROW {:.2} {steps} {}", snap.time, row.join(" "));
        Ok(())
    }

    fn save(
        self,
        path: &str,
        tick: usize,
        steps: usize,
        s: &ShearingBox,
        root: bool,
    ) -> Result<(), String> {
        let data = s.checkpoint()?;
        let hash = mhd_io::digest(&[&data]);
        if !peers::alike(&hash.map(f64::from)) {
            return Err("magnetic disc states differ".into());
        }
        if root {
            let code: String = hash.iter().map(|b| format!("{b:02x}")).collect();
            println!("STATE {tick} {steps} {code}");
            if path != "-" {
                let mut w = Encoder::new();
                w.string(self.name);
                for value in [self.n, self.seed, tick, steps] {
                    w.usize(value);
                }
                w.bytes(&data);
                write_atomic(path.as_ref(), &seal(FORMAT, &w.finish()))?;
            }
        }
        Ok(())
    }

    fn evolve(self, end: usize, input: &str, output: &str) -> Result<(), String> {
        let root = peers::current().is_none_or(|p| p.rank() == 0);
        let (start, mut steps, mut s) = self.resume(input)?;
        if start >= 4 * end {
            return Err("checkpoint already at or past end".into());
        }
        if root {
            println!("RUN {} {} {} {start} {end}", self.name, self.n, self.seed);
            println!("COLUMNS {HEADER}");
            self.measure(&s, steps)?;
        }
        let max_dt = (if self.name == "half" {
            0.025
        } else if self.nonlinear() {
            0.08
        } else {
            0.05
        }) / self.n as f64;
        for tick in start + 1..=4 * end {
            // Resume at the same proposal as the uninterrupted trajectory.
            let mut dt = max_dt;
            let target = tick as f64 * 0.25;
            while s.snapshot().time < target {
                let remaining = target - s.snapshot().time;
                let step = if remaining <= dt * (1. + 1e-9) {
                    remaining
                } else {
                    dt
                };
                match s.step(step) {
                    Ok(()) => {
                        steps += 1;
                        dt = (dt * 1.015).min(max_dt);
                    }
                    Err(msg) if msg.starts_with("step exceeds") && step > max_dt * 1e-5 => {
                        dt = 0.75 * step;
                    }
                    Err(msg) => {
                        return Err(format!(
                            "step {steps}, t={} dt={step}: {msg}",
                            s.snapshot().time
                        ));
                    }
                }
            }
            if root {
                self.measure(&s, steps)?;
            }
            if tick == 4 * end || (output != "-" && tick % 8 == 0) {
                self.save(output, tick, steps, &s, root)?;
            }
        }
        if root {
            println!("COMPLETE {end} {steps}");
        }
        Ok(())
    }
}

pub fn run(args: &[String]) -> Result<(), String> {
    let help =
        "magnetic-disc channel|half|boost|stable|turbulent|hydro N SEED THREADS END [INPUT OUTPUT]";
    if !matches!(args.len(), 5 | 7)
        || !matches!(
            args[0].as_str(),
            "channel" | "half" | "boost" | "stable" | "turbulent" | "hydro"
        )
    {
        return Err(help.into());
    }
    let number = |i: usize| args[i].parse::<usize>().map_err(|_| help.to_string());
    let case = Case {
        name: &args[0],
        n: number(1)?,
        seed: number(2)?,
    };
    let threads = number(3)?;
    let end = number(4)?;
    if !(8..=128).contains(&case.n)
        || !case.n.is_multiple_of(2)
        || !(1..=1000).contains(&end)
        || threads == 0
    {
        return Err(help.into());
    }
    let file = |i| args.get(i).map_or("-", String::as_str);
    with_threads(threads, || case.evolve(end, file(5), file(6)))?
}

fn main() -> Result<(), String> {
    run(&std::env::args().skip(1).collect::<Vec<_>>())
}
