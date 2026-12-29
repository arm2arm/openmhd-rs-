//! Signed dust covariance under drag, with two distinct streams separated
//! in x. See benchmarks/discs/dust-flux/lanes/PROTOCOL.md.
//! Run in a fresh directory as disc-lanes reversal|positive|null 61|122.

use galaxy_sim::{
    disc::{DiscBox, Limits, Orbit, Physics},
    dust::{Dust, Stopping},
    gas::{Gas, Motion, Primitive, TRACERS},
};
use mhd_parallel::peers;
use sha2::{Digest, Sha256};
use std::{
    env, fs,
    io::{self, Write},
    path::Path,
};

// Use the production observer verbatim. Its disc CLI parser is unused here.
#[path = "disc/dust_flux.rs"]
#[allow(dead_code)]
mod dust_flux;

const HEIGHT: f64 = 6.;
const WIDTH: f64 = 24. / 61.;
const ROW: f64 = 0.1;
const EPSILON: f64 = 1e-7;
const B: f64 = 0.2;
const W: f64 = -0.04;
const USAGE: &str = "disc-lanes reversal|positive|null 61|122";

#[derive(Clone, Copy)]
struct Case {
    n: usize,
    delta: f64,
    u: f64,
}

impl Case {
    fn parse(name: &str, resolution: &str) -> Result<Self, &'static str> {
        let n = match resolution {
            "61" => 61,
            "122" => 122,
            _ => return Err(USAGE),
        };
        let (delta, u) = match name {
            "reversal" => (0.0045, 0.2),
            "positive" => (-0.0045, 0.2),
            "null" => (0., 0.),
            _ => return Err(USAGE),
        };
        Ok(Self { n, delta, u })
    }

    fn side(self) -> usize {
        self.n / 61 * 4
    }

    fn start(self) -> Result<DiscBox, Box<dyn std::error::Error>> {
        let orbit = Orbit {
            rate: 1.,
            shear: 0.,
        };
        let limits = Limits {
            courant: 0.3,
            longest: 0.05,
            fall: 0.05,
        };
        let domain = orbit.domain([WIDTH, WIDTH, HEIGHT], true);
        let side = self.side();
        let h = HEIGHT / self.n as f64;
        let sites = (0..side * side * self.n)
            .map(|i| [i % side, i / side % side, i / (side * side)].map(|j| (j as f64 + 0.5) * h))
            .collect();
        let gas = Gas::new(domain, 5. / 3., Motion::Fixed, sites, |_| Primitive {
            density: 1.,
            pressure: 1.,
            velocity: [0.; 3],
            tracers: [0.; TRACERS],
        })?;
        let dust = Dust::new(&gas, Stopping::Constant(0.25), |[x, _, height]| {
            let sign = if x < WIDTH / 2. { -1. } else { 1. };
            let z = height - HEIGHT / 2.;
            (
                EPSILON * (1. + B * z + sign * self.delta),
                [0., 0., W + sign * self.u],
            )
        });
        Ok(DiscBox::from_fluids(
            orbit,
            limits,
            Physics::NONE,
            gas,
            Some(dust),
        )?)
    }
}

#[derive(Clone, Copy, Default)]
struct Lane {
    count: usize,
    // V, M, D, V w, D w. Use momentum directly for the last column.
    moments: [f64; 5],
}

// Group by native plane and half box independently of the observer's
// approximate vertical overlap. The next sort may change storage order.
fn inventory(case: Case, disc: &DiscBox) -> Result<Vec<[Lane; 2]>, &'static str> {
    let gas = &disc.gas;
    let dust = &disc.dust.as_ref().ok_or("missing grains")?.cells;
    let side = case.side();
    if dust.len() != side * side * case.n || gas.len() != dust.len() {
        return Err("wrong cell count");
    }
    let h = HEIGHT / case.n as f64;
    let mut planes = vec![[Lane::default(); 2]; case.n];
    let mut seen = vec![false; gas.len()];
    for (i, d) in dust.iter().enumerate() {
        let pos = gas.center(i);
        let index = pos.map(|x| (x / h).floor() as usize);
        let [x, y, z] = index;
        let v = gas.mesh.shapes[i].volume;
        if x >= side
            || y >= side
            || z >= case.n
            || !pos
                .iter()
                .zip(index)
                .all(|(&p, j)| (p / h - (j as f64 + 0.5)).abs() < 1e-10)
            || std::mem::replace(&mut seen[(z * side + y) * side + x], true)
            || !v.is_finite()
            || (v / h.powi(3) - 1.).abs() >= 1e-10
        {
            return Err("not a fixed cubic mesh");
        }
        let state = gas.primitive(i);
        if ![d.mass, state.pressure, state.density]
            .into_iter()
            .all(|a| a > 0. && a.is_finite())
            || !state
                .velocity
                .into_iter()
                .chain(d.velocity())
                .all(f64::is_finite)
        {
            return Err("invalid fluid state");
        }
        let lane = &mut planes[z][usize::from(x >= side / 2)];
        lane.count += 1;
        let values = [
            v,
            gas.cells[i].mass,
            d.mass,
            v * d.velocity()[2],
            d.momentum[2],
        ];
        for (sum, value) in lane.moments.iter_mut().zip(values) {
            *sum += value;
        }
    }
    Ok(planes)
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<_> = env::args().skip(1).collect();
    let [name, resolution] = args.as_slice() else {
        return Err(USAGE.into());
    };
    let case = Case::parse(name, resolution)?;
    let folder = Path::new("profiles");
    fs::create_dir(folder)?;
    let binary = Sha256::digest(fs::read(env::current_exe()?)?);
    let mut out = io::BufWriter::new(io::stdout().lock());
    writeln!(out, "LANES_V1 {name} {} {binary:x}", case.n)?;
    let mut disc = case.start()?;
    for j in 0..=4 {
        let end = j as f64 * ROW;
        let mut largest = 0.0_f64;
        while disc.time < end {
            let before = disc.time;
            disc.step(end)?;
            if !(disc.time > before && disc.time <= end) {
                return Err("invalid time increment".into());
            }
            largest = largest.max(disc.time - before);
        }
        let planes = inventory(case, &disc)?;
        dust_flux::record(&disc, folder, j)?;
        writeln!(
            out,
            "FRAME {j} {:.17e} {} {} {largest:.17e}",
            disc.time, disc.steps, disc.repeated
        )?;
        for (plane, pair) in planes.iter().enumerate() {
            for (s, lane) in [-1, 1].into_iter().zip(pair) {
                write!(out, "LANE {plane} {s} {}", lane.count)?;
                for value in lane.moments {
                    write!(out, " {value:.17e}")?;
                }
                writeln!(out)?;
            }
        }
        out.write_all(&fs::read(folder.join(format!("dust-{j:08}.tsv")))?)?;
    }
    writeln!(out, "COMPLETE 4")?;
    out.flush()?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn registered_cases_only() {
        for name in ["positive", "reversal", "null"] {
            for (n, side) in [("61", 4), ("122", 8)] {
                assert_eq!(Case::parse(name, n).unwrap().side(), side);
            }
        }
        for (name, n) in [
            ("null", "0"),
            ("positive", "061"),
            ("reversal", "64"),
            ("negative", "61"),
        ] {
            assert!(Case::parse(name, n).is_err());
        }
    }

    #[test]
    fn equal_area_contrast_and_drift() {
        for (name, delta, u) in [
            ("reversal", 0.0045, 0.2),
            ("positive", -0.0045, 0.2),
            ("null", 0., 0.),
        ] {
            let case = Case::parse(name, "61").unwrap();
            let disc = case.start().unwrap();
            let dust = disc.dust.as_ref().unwrap();
            assert_eq!(dust.diffusion, 0.);
            assert_eq!(dust.stopping, Stopping::Constant(0.25));
            assert_eq!(disc.physics, Physics::NONE);
            for (j, lanes) in inventory(case, &disc).unwrap().iter().enumerate() {
                let z = (j as f64 - 30.) * 6. / 61.;
                for (s, lane) in [-1., 1.].into_iter().zip(lanes) {
                    let [v, m, d, vw, dw] = lane.moments;
                    assert_eq!(lane.count, 8);
                    assert!((v / (WIDTH * WIDTH * 3. / 61.) - 1.).abs() < 1e-11);
                    assert!((m / v - 1.).abs() < 1e-12);
                    assert!((d / m / EPSILON - (1. + 0.2 * z + s * delta)).abs() < 1e-12);
                    assert!((vw / v - (-0.04 + s * u)).abs() < 1e-12);
                    assert!((dw / d - vw / v).abs() < 1e-12);
                }
            }
        }
    }

    #[test]
    fn plane_inventory_rejects_damage() {
        let case = Case::parse("reversal", "61").unwrap();
        let mut disc = case.start().unwrap();
        let saved = disc.gas.sites[0];
        disc.gas.sites[0] = disc.gas.sites[1];
        assert!(inventory(case, &disc).is_err());
        disc.gas.sites[0] = saved;
        disc.dust.as_mut().unwrap().cells[0].mass = 0.;
        assert!(inventory(case, &disc).is_err());
        disc.dust.as_mut().unwrap().cells.pop();
        assert!(inventory(case, &disc).is_err());
    }
}
