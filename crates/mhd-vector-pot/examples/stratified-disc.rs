//! See benchmarks/discs/stratified-magnetic for definitions and tolerances.
use mhd_core::dot;
use mhd_io::{Decoder, Encoder, seal, unseal, write_atomic};
use mhd_vector_pot::{
    moving3::OrbitalShear3,
    shearing::{Config, Disc, Gravity, Initial, ShearingBox},
};
use moving_mesh::parallel::{peers, with_threads};
use std::f64::consts::{PI, TAU};

const FORMAT: u64 = 0x5354524154440001;
const K: f64 = PI / 6.;
const A: f64 = 0.1;
const LAMBDA: f64 = K * K * (1. + 27. * A) / (1. + 3. * A);
const EPS: f64 = 1e-5;
const G: f64 = 0.05;
const HEADER: &str = "time steps rho_min p_min pressure height error vz ux uy bx by transverse centred face face_rms flux mass px py pz total gravity_balance wall heat seam orbit gravity shear background potential";

fn mode(z: f64) -> [f64; 3] {
    let (u, v) = (K * z).sin_cos();
    let r = 3. - 4. * u * u;
    let rho = K * K * (1. + 9. * A * r) / (LAMBDA * (1. + A * r));
    [
        rho,
        u + A * (3. * K * z).sin(),
        K * (v + 3. * A * (3. * K * z).cos()),
    ]
}

// Pressure in the finite column. For the self-force integrate
// 4πG ρ Σ from z to the top as 2πG [Σ(top)² − Σ(z)²].
fn pressure(z: f64) -> f64 {
    let integral = |b: f64, moment: bool| {
        let dz = b / 512.;
        let f = |x: f64| mode(x)[0] * if moment { x } else { 1. };
        let mut v = f(0.) + f(b);
        for i in 1..512 {
            v += (if i % 2 == 0 { 2. } else { 4. }) * f(i as f64 * dz);
        }
        v * dz / 3.
    };
    mode(3.)[0] + integral(3., true) - integral(z.abs(), true)
        + TAU * G * (integral(3., false).powi(2) - integral(z.abs(), false).powi(2))
}

#[derive(Clone, Copy)]
struct Case<'a> {
    name: &'a str,
    n: usize,
}

impl Case<'_> {
    fn channel(self) -> bool {
        matches!(self.name, "channel" | "half")
    }
    fn disturbed(self) -> bool {
        matches!(
            self.name,
            "cooled" | "adiabatic" | "cooled-half" | "adiabatic-half"
        )
    }
    fn vertical(self) -> f64 {
        if self.channel() {
            (15. / (16. * LAMBDA)).sqrt()
        } else if self.name == "toroidal" {
            0.
        } else {
            0.1
        }
    }
    fn density(self, z: f64) -> f64 {
        match self.name {
            "gaussian" | "toroidal" => (-0.5 * z * z).exp(),
            "channel" | "half" => mode(z)[0],
            _ => z.cosh().powi(-2),
        }
    }
    fn start(self) -> Result<ShearingBox, String> {
        let m = if self.disturbed() { self.n / 3 } else { 4 };
        let c = Config {
            cells: [m, m, self.n],
            lengths: [2., 2., 6.],
            orbit: OrbitalShear3 {
                rate: 1.,
                shear: 1.5,
            },
            gamma: 5. / 3.,
            mean: [0., 0., self.vertical()],
            vertical_speed: 0.,
        };
        let (g, nu) = match self.name {
            "gaussian" | "toroidal" => (0., 1.),
            "slab" => (1. / TAU, 0.),
            _ => (G, 1.),
        };
        let disc = Disc {
            gravity: Gravity::Stratified { g, nu },
            beta: matches!(self.name, "cooled" | "cooled-half").then_some(10.),
            regularize: true,
        };
        ShearingBox::new_disc(c, disc, |[x, y, height]| {
            let z = height - 3.;
            let rho = self.density(z);
            let mut s = Initial {
                density: rho,
                pressure: rho,
                peculiar: [0.; 3],
                potential: [0.; 3],
                phi: 0.,
            };
            if self.channel() {
                let v = EPS * mode(z)[1];
                let a = -self.vertical() * v / 0.75;
                s.peculiar = [v, v, 0.];
                s.potential = [a, a, 0.];
                s.pressure = pressure(z);
            } else if self.name == "toroidal" {
                s.potential[0] = -0.3 * (K * height).cos() / K;
                s.pressure -= 0.5 * (0.3 * (K * height).sin()).powi(2);
            } else if self.disturbed() {
                let (u, v) = (PI * (x + y)).sin_cos();
                let (w, b) = (K * height).sin_cos();
                s.density *= 1. + 0.01 * v * w * w;
                s.pressure = TAU * G * rho + (2. * z.cosh()).ln() - z * z.tanh();
                s.peculiar = [0.01 * u * b, 0.01 * (PI * (x - y)).cos(), 0.005 * v * w];
                s.potential[1] = 0.002 * u * b;
            }
            s
        })
    }

    fn measure(self, s: &ShearingBox, steps: usize) -> Result<(), String> {
        let d = s.diagnostics()?;
        let snap = s.snapshot();
        let e = snap.exchange;
        let [nx, ny, nz] = snap.config.cells;
        let mut sums = [0.; 15];
        for (i, p) in s.primitives()?.into_iter().enumerate() {
            let [x, _, height] = s.mesh().position(i);
            let z = height - 3.;
            let rho = self.density(z);
            let [_, f, df] = mode(z);
            let [u, v, w] = p.velocity;
            let [bx, by, _] = p.magnetic;
            let values = [
                p.density,
                p.pressure,
                p.density * z * z,
                rho,
                (p.density - rho).abs(),
                p.density * w * w,
                rho * f * f,
                df * df,
                rho * f * u,
                rho * f * (v + 1.5 * x),
                bx * df,
                by * df,
                0.5 * (bx * bx + by * by),
                dot(p.magnetic, p.magnetic),
                (by - 0.3 * (K * height).sin()).abs(),
            ];
            for (sum, a) in sums.iter_mut().zip(values) {
                *sum += a;
            }
        }
        let [
            mass,
            p,
            z2,
            rho,
            err,
            w2,
            ff,
            dd,
            u,
            v,
            bx,
            by,
            transverse,
            b2,
            by_err,
        ] = sums;
        let cells = (nx * ny * nz) as f64;
        let h = (6. / nz as f64).min(2. / nx as f64);
        let mut row = vec![
            d.minimum_density,
            d.minimum_pressure,
            p / cells,
            (z2 / mass).sqrt(),
            err / rho,
            (w2 / mass).sqrt(),
            u / ff,
            v / ff,
            bx / dd,
            by / dd,
            transverse / cells,
            d.centred * h,
            d.face * h,
            d.face_rms * h / (b2 / cells).sqrt(),
            (d.mean[2] - self.vertical()).abs(),
        ];
        row.extend(d.budget);
        row.extend([
            d.gravity_balance,
            e.wall,
            e.cooled,
            e.seam[4],
            e.orbit[4],
            e.gravity[4],
            e.shear_work,
            e.background_work,
            d.potential_energy,
            by_err / cells,
        ]);
        if !row.iter().all(|v| v.is_finite()) {
            return Err("nonfinite stratified measurement".into());
        }
        let record: Vec<_> = row.into_iter().map(|x| format!("{x:.12e}")).collect();
        println!("ROW {:.2} {steps} {}", snap.time, record.join(" "));
        Ok(())
    }

    fn evolve(self, end: usize, input: &str, output: &str) -> Result<(), String> {
        let root = peers::current().is_none_or(|p| p.rank() == 0);
        let half = matches!(self.name, "half" | "cooled-half" | "adiabatic-half");
        let block = self.n * 5 / 2 * if half { 2 } else { 1 };
        let (mut s, start) = if input == "-" {
            (self.start()?, 0)
        } else {
            let bytes = std::fs::read(input).map_err(|e| e.to_string())?;
            let mut r = Decoder::new(unseal(&bytes, FORMAT)?);
            if r.string()? != self.name || r.usize()? != self.n {
                return Err("different layer case".into());
            }
            let tick = r.usize()?;
            let sim = ShearingBox::restart(r.bytes()?)?;
            r.finish()?;
            if sim.snapshot().time != tick as f64 / 4. {
                return Err("inconsistent time".into());
            }
            (sim, tick)
        };
        if start >= end {
            return Err("invalid final tick".into());
        }
        if root {
            println!("RUN {} {} {start} {end}", self.name, self.n);
            println!("COLUMNS {HEADER} by_error");
            self.measure(&s, start * block)?;
        }
        for tick in start + 1..=end {
            for j in 1..=block {
                let target = (tick - 1) as f64 * 0.25 + 0.25 * j as f64 / block as f64;
                s.step(target - s.snapshot().time)
                    .map_err(|e| format!("tick {tick} step {j}: {e}"))?;
            }
            if root {
                self.measure(&s, tick * block)?;
            }
        }
        let data = s.checkpoint()?;
        let hash = mhd_io::digest(&[&data]);
        if !peers::alike(&hash.map(f64::from)) {
            return Err("stratified states differ".into());
        }
        if root {
            let code: String = hash.iter().map(|b| format!("{b:02x}")).collect();
            println!("STATE {end} {} {code}", end * block);
            if output != "-" {
                let mut w = Encoder::new();
                w.string(self.name);
                w.usize(self.n);
                w.usize(end);
                w.bytes(&data);
                write_atomic(output.as_ref(), &seal(FORMAT, &w.finish()))?;
            }
            println!("COMPLETE {end} {}", end * block);
        }
        Ok(())
    }
}

pub fn run(args: &[String]) -> Result<(), String> {
    let help = "stratified-disc gaussian|slab|toroidal|channel|half|cooled|adiabatic|cooled-half|adiabatic-half N THREADS QUARTER_TICKS [INPUT OUTPUT]";
    if !matches!(args.len(), 4 | 6)
        || !matches!(
            args[0].as_str(),
            "gaussian"
                | "slab"
                | "toroidal"
                | "channel"
                | "half"
                | "cooled"
                | "adiabatic"
                | "cooled-half"
                | "adiabatic-half"
        )
    {
        return Err(help.into());
    }
    let number = |i: usize| args[i].parse::<usize>().map_err(|_| help.to_string());
    let case = Case {
        name: &args[0],
        n: number(1)?,
    };
    let workers = number(2)?;
    let end = number(3)?;
    let grid = matches!(case.n, 24 | 48 | 96) || (case.disturbed() && matches!(case.n, 72 | 144));
    if !grid || workers == 0 || !(1..=8).contains(&end) {
        return Err(help.into());
    }
    let path = |i| args.get(i).map_or("-", String::as_str);
    with_threads(workers, || case.evolve(end, path(4), path(5)))?
}

fn main() -> Result<(), String> {
    run(&std::env::args().skip(1).collect::<Vec<_>>())
}
