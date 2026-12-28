//! Matched adiabatic SPH and moving Voronoi gas in a static, cored halo.
//! See benchmarks/galaxy/isolated-sph-lloyd. Units are kpc, Myr and solar masses.
//! The grid argument counts initial sites, e.g. 80 or 160x200. The box stays square.
#[path = "isolated_disk/clocks.rs"]
mod clocks;
#[path = "isolated_disk/output.rs"]
mod output;
#[path = "isolated_disk/sph.rs"]
mod sph;

use galaxy_sim::{
    gas::{Conserved, Gas, Motion, Prepared},
    vector::{Vec3, dot, norm, scale, shift, sub},
    voronoi::{Domain, Mesh},
};
use std::io::Write;

const KM: f64 = 0.001022712165045695;
const V: f64 = 185. * KM;
const CORE: f64 = 2.2;
const GAMMA: f64 = 5. / 3.;
const HALF: f64 = 18.;
const ORIGIN: Vec3 = [HALF, HALF, 0.5];
const DOMAIN: Domain = Domain::cube(2. * HALF, false).with_width([2. * HALF, 2. * HALF, 1.]);
const MASS: f64 = 3.0e9;
const CADENCE: f64 = 1.5;
type Result<T> = std::result::Result<T, Box<dyn std::error::Error>>;

#[derive(Clone, Copy, Debug, Default)]
struct Parcel {
    x: Vec3,
    v: Vec3,
    m: f64,
    u: f64,
}

fn gravity(x: Vec3) -> Vec3 {
    let r = sub(x, ORIGIN);
    scale(-V * V / (dot(r, r) + CORE * CORE), r)
}

fn dimensions(grid: &str) -> Result<[usize; 2]> {
    let (cols, rows) = grid.split_once('x').unwrap_or((grid, grid));
    let shape = [cols.parse()?, rows.parse()?];
    if !shape.iter().all(|n| (24..=200).contains(n)) {
        return Err("expected 24 to 200 sites along each axis".into());
    }
    Ok(shape)
}

fn initial([cols, rows]: [usize; 2]) -> Vec<Parcel> {
    let dx = 2. * HALF / cols as f64;
    let dy = 2. * HALF / rows as f64;
    let mut group = Vec::with_capacity(cols * rows);
    for i in 0..cols * rows {
        let row = i / cols;
        let x = dx * ((i % cols) as f64 + 0.5 + if row % 2 == 0 { 0.20 } else { -0.20 }) - HALF;
        let y = dy * (row as f64 + 0.5) - HALF;
        let r = x.hypot(y);
        // Twist the triangular rows smoothly inside the disk, preserving area.
        let phi = y.atan2(x) + 0.4 * (1. - (r / 15.).powi(2)).max(0.).powi(2);
        let (s, c) = phi.sin_cos();
        let rr = r * r + CORE * CORE;
        let taper = 1. / (1. + ((r - 11.8) / 0.58).exp());
        let cold = (-rr.sqrt() / 3.6).exp() * taper;
        let wave = 0.58 * r * r / (r * r + 3.) * (2. * phi + 2.35 * (1. + r * r / 6.25).ln()).cos();
        let disk = cold * (1. + wave);
        // A very light, pressure-supported background extends to the walls.
        let halo = 4e-5 * (15f64.powi(2) + CORE * CORE) / rr;
        let a2 = (18. * KM).powi(2) / GAMMA;
        let density = disk + halo;
        let pressure = a2 * disk + 0.5 * V * V * halo;
        let vg2 = V * V * r * r / rr;
        let vp2 = a2 * r * (r / (3.6 * rr.sqrt()) + (1. - taper) / 0.58);
        let speed = ((vg2 - vp2).max(0.) * cold / (cold + halo)).sqrt();
        group.push(Parcel {
            x: [HALF + r * c, HALF + r * s, 0.5],
            v: [-speed * s, speed * c, 0.],
            m: density,
            u: pressure / ((GAMMA - 1.) * density),
        });
    }
    let factor = MASS / group.iter().map(|p| p.m).sum::<f64>();
    for p in &mut group {
        p.m *= factor;
    }
    group
}

fn gas_from(group: &[Parcel]) -> Result<Gas> {
    let sites = group.iter().map(|p| p.x).collect();
    let cells = group
        .iter()
        .map(|p| Conserved {
            mass: p.m,
            momentum: scale(p.m, p.v),
            energy: p.m * (p.u + 0.5 * dot(p.v, p.v)),
            ..Default::default()
        })
        .collect();
    Ok(Gas::restore(DOMAIN, GAMMA, Motion::Flow, sites, cells)?)
}

fn offset(mesh: &Mesh, gas: &Gas) -> f64 {
    (mesh
        .shapes
        .iter()
        .zip(&gas.cells)
        .map(|(s, q)| q.mass * dot(s.center, s.center) / s.volume)
        .sum::<f64>()
        / MASS)
        .sqrt()
}

#[derive(Default)]
struct Tracking {
    before: f64,
    after: f64,
    slip2: f64,
    max_slip: f64,
    change: f64,
    retries: usize,
}

// One simultaneous Lloyd pass on the fluid-predicted mesh. The finite-volume
// solver uses the corrected trajectory for BOTH face velocities and volumes.
fn mesh_step(gas: &mut Gas, dt: f64, cap: f64) -> Result<Tracking> {
    for (q, &x) in gas.cells.iter_mut().zip(&gas.sites) {
        q.kick(scale(0.5 * dt, gravity(x)));
    }
    let (prepared, mut t) = trajectory(gas, dt, cap)?;
    transport(gas, &prepared, dt, &mut t)?;
    for (q, &x) in gas.cells.iter_mut().zip(&gas.sites) {
        q.kick(scale(0.5 * dt, gravity(x)));
    }
    Ok(t)
}

fn trajectory(gas: &Gas, dt: f64, cap: f64) -> Result<(Prepared, Tracking)> {
    let mut prepared = gas.prepare();
    let mut trial = Vec::with_capacity(gas.len());
    for (p, state) in gas.sites.iter().zip(&prepared.states) {
        let mut x = shift(*p, dt, state.velocity);
        x[2] = 0.5;
        // Keep a site in the box even if the gas is hitting a reflecting wall.
        for component in &mut x[..2] {
            *component = component.clamp(1e-4, 2. * HALF - 1e-4);
        }
        trial.push(x);
    }
    let mesh = Mesh::new(&trial, DOMAIN)?;
    let mut t = Tracking {
        before: offset(&mesh, gas),
        ..Default::default()
    };
    for (i, w) in prepared.velocities.iter_mut().enumerate() {
        let mut delta = mesh.shapes[i].center;
        delta[2] = 0.;
        let limit = cap * gas.sound(i);
        let dv = scale((1. / dt).min(limit / norm(delta).max(1e-30)), delta);
        *w = shift(dv, 1. / dt, sub(trial[i], gas.sites[i]));
        w[2] = 0.;
        let slip = sub(*w, prepared.states[i].velocity);
        t.max_slip = t.max_slip.max(norm(slip));
        t.slip2 += gas.cells[i].mass * dot(slip, slip) / MASS;
    }
    Ok((prepared, t))
}

fn transport(gas: &mut Gas, prepared: &Prepared, dt: f64, t: &mut Tracking) -> Result<()> {
    let old: Vec<_> = gas.cells.iter().map(|p| p.mass).collect();
    gas.step(prepared, dt)?;
    t.after = (gas
        .mesh
        .shapes
        .iter()
        .zip(&old)
        .map(|(s, m)| m * dot(s.center, s.center) / s.volume)
        .sum::<f64>()
        / MASS)
        .sqrt();
    for (q, m) in gas.cells.iter().zip(old) {
        t.change += 0.5 * (q.mass - m).abs() / MASS;
    }
    Ok(())
}

fn run() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [mode, n, count, substeps, path] = args.as_slice() else {
        return Err(
            "usage: isolated-disk sph|lloyd|fluid SIDE|COLSxROWS INTERVALS SUBSTEPS|adaptive SNAPSHOTS"
                .into(),
        );
    };
    let shape = dimensions(n)?;
    let count = count.parse::<usize>()?;
    let adaptive = substeps == "adaptive";
    let substeps = if adaptive {
        clocks::WINDOWS
    } else {
        substeps.parse::<usize>()?
    };
    assert!(substeps > 0 && count <= 1000);
    let initial = initial(shape);
    let mut out = output::History::new(path, &initial)?;
    let dt = CADENCE / substeps as f64;
    let mut p = initial.clone();
    let mut gas = match mode.as_str() {
        "sph" => None,
        "lloyd" | "fluid" => Some(gas_from(&p)?),
        _ => return Err("unknown mode".into()),
    };
    // Keep h at 1.5 times the square root of the mean area per site.
    let h = 1.5 * 2. * HALF / (initial.len() as f64).sqrt();
    let mut sigma = vec![0.; p.len()];
    let mut step = 0;
    let mut previous = Vec::new();
    for frame in 0..=count {
        let mut now = frame as f64 * CADENCE;
        if frame == 0 {
            if gas.is_none() {
                sigma = sph::densities(&p, h);
            }
            out.record(
                0,
                0.,
                &mut p,
                &mut sigma,
                gas.as_ref(),
                Tracking::default(),
                true,
            )?;
        } else {
            for k in 0..substeps {
                if adaptive {
                    let plan = clocks::schedule(&p, gas.as_ref(), h)?;
                    let stats = if let Some(gas) = &mut gas {
                        clocks::mesh_window(gas, &plan, if mode == "lloyd" { 0.20 } else { 0. })?
                    } else {
                        sigma = sph::window(&mut p, h, &plan);
                        Tracking::default()
                    };
                    step += 1;
                    plan.report(step, &mut previous);
                    out.record(
                        step,
                        step as f64 * dt,
                        &mut p,
                        &mut sigma,
                        gas.as_ref(),
                        stats,
                        k + 1 == substeps,
                    )?;
                    continue;
                }
                let mut left = dt;
                let mut trial = dt;
                while left > 1e-12 {
                    let mut retries = 0;
                    let mut stats = if let Some(gas) = &mut gas {
                        loop {
                            let saved = gas.cells.clone();
                            match mesh_step(gas, trial, if mode == "lloyd" { 0.20 } else { 0. }) {
                                Ok(s) => break s,
                                Err(e) => {
                                    gas.cells = saved;
                                    eprintln!(
                                        "rejected t={:.8} dt={trial} {e}",
                                        now - CADENCE + (k + 1) as f64 * dt - left
                                    );
                                    retries += 1;
                                    if retries > 8 {
                                        return Err(e);
                                    }
                                    trial *= 0.5;
                                }
                            }
                        }
                    } else {
                        sigma = sph::advance(&mut p, h, trial);
                        Tracking::default()
                    };
                    left -= trial;
                    trial = trial.min(left);
                    stats.retries = retries;
                    step += 1;
                    now = (frame - 1) as f64 * CADENCE + (k + 1) as f64 * dt - left;
                    out.record(
                        step,
                        now,
                        &mut p,
                        &mut sigma,
                        gas.as_ref(),
                        stats,
                        k + 1 == substeps && left < 1e-12,
                    )?;
                    now = frame as f64 * CADENCE;
                }
            }
        }
    }
    out.file.flush()?;
    Ok(())
}
fn main() -> Result<()> {
    run()
}

#[test]
fn rectangular_disk_sampling() {
    assert_eq!(dimensions("80").unwrap(), [80, 80]);
    assert!(dimensions("160x0").is_err());
    assert!(dimensions("160x200x2").is_err());
    let group = initial(dimensions("160x200").unwrap());
    assert_eq!(group.len(), 5 * 80 * 80);
    assert!(
        group
            .iter()
            .all(|q| DOMAIN.contains(q.x) && q.m > 0. && q.u > 0.)
    );
    assert!((group.iter().map(|q| q.m).sum::<f64>() / MASS - 1.).abs() < 1e-12);
    // In the untwisted outer corners the two spacings and row offset are exact.
    assert!((group[1].x[0] - group[0].x[0] - 0.225).abs() < 1e-12);
    assert!((group[160].x[1] - group[0].x[1] - 0.18).abs() < 1e-12);
    assert!((group[160].x[0] - group[0].x[0] + 0.09).abs() < 1e-12);
}

#[test]
fn shared_disk_and_planar_geometry() {
    let group = initial([32, 32]);
    let gas = gas_from(&group).unwrap();
    let mut area = 0.;
    for (i, p) in group.iter().enumerate() {
        let q = &gas.cells[i];
        assert_eq!(p.m, q.mass);
        assert!(norm(sub(p.v, q.velocity())) < 1e-14);
        assert!((p.u - q.thermal() / q.mass).abs() < 1e-14);
        area += gas.mesh.shapes[i].volume;
        assert!(norm(gas.mesh.shapes[i].center) < 2.);
        assert!(gas.mesh.shapes[i].center[2].abs() < 1e-10);
    }
    assert!((area - 4. * HALF * HALF).abs() < 1e-8);
    assert!((gas.total().mass / MASS - 1.).abs() < 1e-12);
}

#[test]
fn predicted_lloyd_and_shared_fluxes() {
    let mut gas = gas_from(&initial([32, 32])).unwrap();
    let t = mesh_step(&mut gas, 0.25, 0.20).unwrap();
    assert!(t.after < t.before && t.max_slip > 0.);
    assert!(t.change > 0. && (gas.total().mass / MASS - 1.).abs() < 1e-12);
    assert_eq!(gas.added, 0.);
}
