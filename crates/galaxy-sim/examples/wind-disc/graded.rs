//! Frame zero only. The original, independently bound restart supplies
//! the collisionless sample and the frozen isolated galaxy settings.
use super::{Galaxy, Result, SEED, START, Stars, System, Wind, galaxy, initial};
use galaxy_sim::{
    magnetic::{Toroidal, resolution::compare, tesla},
    models::{Matter, assemble_graded},
    system::Body,
    voronoi::WALL,
};
use sha2::{Digest, Sha256};
use std::path::Path;

fn hash_values(hash: &mut Sha256, values: impl IntoIterator<Item = f64>) {
    for value in values {
        hash.update(value.to_le_bytes());
    }
}

fn bodies_hash(bodies: &[Body]) -> [u8; 32] {
    let mut sha = Sha256::new();
    for b in bodies {
        sha.update(b.id.to_le_bytes());
        sha.update([b.kind as u8]);
        hash_values(
            &mut sha,
            [b.mass]
                .into_iter()
                .chain(b.position)
                .chain(b.velocity)
                .chain([b.metals, b.born]),
        );
    }
    sha.finalize().into()
}

fn disc_hash(matter: &Matter) -> [u8; 32] {
    let mut sha = Sha256::new();
    hash_values(&mut sha, [matter.metals]);
    for &(x, v, m, u) in &matter.gas {
        hash_values(&mut sha, x.into_iter().chain(v).chain([m, u]));
    }
    sha.finalize().into()
}

fn geometry(s: &System, count: usize) -> Result<()> {
    let gas = &s.gas;
    let mut sites = Sha256::new();
    let mut fields = Sha256::new();
    let mut names = Sha256::new();
    let mut max_jump = 0.0_f64;
    let mut walls = 0;
    let mut interfaces = 0;
    let mut volume = 0.;
    let mut totals = [[0.; 7]; 2];
    let mut atmospheric_height = f64::INFINITY;
    for (i, q) in gas.cells.iter().enumerate() {
        let v = gas.mesh.shapes[i].volume;
        if (q.tracers[0] == 0.) != (i >= count) || !(v.is_finite() && v > 0.) {
            return Err("unidentified gas phase or bad volume".into());
        }
        let row = &mut totals[usize::from(i >= count)];
        let [px, py, pz] = q.momentum;
        for (sum, x) in
            row.iter_mut()
                .zip([q.mass, q.tracers[0], px, py, pz, q.thermal(), q.energy])
        {
            *sum += x;
        }
        if i >= count {
            let [x, y, z] = gas.center(i).map(|p| p - 250.);
            if x.hypot(y) < 9. {
                atmospheric_height = atmospheric_height.min(z.abs());
            }
        }
        volume += v;
        hash_values(&mut sites, gas.sites[i]);
        hash_values(
            &mut fields,
            [v, q.mass, q.energy]
                .into_iter()
                .chain(q.momentum)
                .chain(q.tracers),
        );
        names.update(s.names[i].to_le_bytes());
    }
    for f in &gas.mesh.faces {
        if f.right == WALL {
            walls += 1;
        } else {
            let (i, j) = (f.left as usize, f.right as usize);
            if (i < count) != (j < count) {
                interfaces += 1;
                let [a, b] = [i, j].map(|k| gas.mesh.shapes[k].volume);
                max_jump = max_jump.max((a.max(b) / a.min(b)).cbrt());
            }
        }
    }
    for (label, row) in ["disc", "atmosphere"].into_iter().zip(totals) {
        for (key, value) in ["mass", "metal", "px", "py", "pz", "heat", "energy"]
            .into_iter()
            .zip(row)
        {
            println!("{label}_{key} {value:.15e}");
        }
    }
    let closure = (volume / 500.0_f64.powi(3) - 1.).abs();
    println!("sites_sha256 {:x}", sites.finalize());
    println!("gas_sha256 {:x}", fields.finalize());
    println!("ids_sha256 {:x}", names.finalize());
    println!("wall_faces {walls}\ntransition_faces {interfaces}");
    println!("max_transition_h_ratio {max_jump:.15e}");
    println!("minimum_ambient_height_kpc {atmospheric_height:.15e}");
    println!("volume_relative_error {closure:.15e}");
    if !(closure <= 1e-9
        && walls > 0
        && interfaces > 0
        && atmospheric_height.is_finite()
        && totals.into_iter().flatten().all(f64::is_finite))
    {
        return Err("invalid closed box or phase budgets".into());
    }
    Ok(())
}

pub(super) fn inspect(case: &str, from: &Path) -> Result<()> {
    let (old, digest) = initial::load(case, from)?;
    let galaxy = Galaxy::barred();
    let matter = galaxy.sample(galaxy::counts(5), START);
    let count = matter.gas.len();
    let model = match case {
        "thermal" => None,
        "kinetic" => Some(Wind::new(0.25, 2.)?),
        _ => return Err("invalid feedback".into()),
    };
    println!("feedback {case}");
    println!("legacy_sha256 {}", initial::hex(&digest));
    println!("disc_tuples_sha256 {}", initial::hex(&disc_hash(&matter)));
    let body_hash = bodies_hash(old.bodies());
    println!("bodies_sha256 {}", initial::hex(&body_hash));
    let (mut gas, bodies) = assemble_graded(matter, 500., 1e-9, 2.1e4)?;
    if count != 100_000
        || bodies_hash(&bodies) != body_hash
        || gas.sites[..count] != old.gas.sites[..count]
        || gas.cells[..count] != old.gas.cells[..count]
    {
        return Err("assembly changed the supplied fivefold sample".into());
    }
    let settings = old.settings;
    let legacy_ids = old.names[..count].to_vec();
    drop(old);
    let stars = Stars::with_wind(SEED, settings.cell_mass, model)?;
    gas.floor = stars.floor();
    let s = System::new(settings, Some(stars), gas, bodies)?;
    if bodies_hash(s.bodies()) != body_hash || s.names[..count] != legacy_ids {
        return Err("changed bodies or disc identities during initialization".into());
    }
    geometry(&s, count)?;
    let seed = Toroidal::new(9., 0.125, 0.1)?;
    let (samples, stats) = seed.sample(&s)?;
    let mut field = Sha256::new();
    let mut atmosphere = Sha256::new();
    let mut contaminated = 0;
    for (i, sample) in samples.iter().enumerate() {
        let id = sample.id.entity();
        field.update(id.namespace().to_le_bytes());
        field.update(id.counter().to_le_bytes());
        hash_values(&mut field, sample.a.into_iter().chain([sample.phi]));
        if i >= count {
            hash_values(&mut atmosphere, s.gas.sites[i]);
            let (_, b) = seed.at(s.gas.center(i).map(|p| p - 250.));
            contaminated += usize::from(b != [0.; 3]);
        }
    }
    println!("field_sha256 {:x}", field.finalize());
    println!("atmosphere_sha256 {:x}", atmosphere.finalize());
    println!("analytic_ambient_nonzero {contaminated}");
    let input = Sha256::digest(s.to_bytes()).into();
    let support = initial::print_support(&s, &samples, &input);
    // Keep diagnostics even on a rejected geometry. No evolution is exposed.
    let resolution = initial::print_resolution(&compare(&s, seed, &samples)?, samples.len());
    if support? != 0 {
        return Err("unresolved diameter bounds".into());
    }
    resolution?;
    if !((stats.peak * tesla() / 1e-11 - 1.).abs() <= 0.01
        && stats.max_pressure_ratio < 1.
        && stats.ambient_pressure_ratio == 0.
        && contaminated == 0)
    {
        return Err("analytic field clearance or pressure".into());
    }
    println!("FRAME ZERO ONLY");
    Ok(())
}
