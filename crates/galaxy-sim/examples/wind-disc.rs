//! Matched isolated, rotating discs. See benchmarks/galaxy/stellar-winds/PROTOCOL.md.
//! Usage: wind-disc {thermal|kinetic} LAST_FRAME DIRECTORY [--fivefold] [--snapshots]
//! Prepare only the registered seed: wind-disc magnetic-start {thermal|kinetic} FRAME_ZERO OUTPUT
//! Check its spatial representation: wind-disc magnetic-resolution {thermal|kinetic} FRAME_ZERO SEED
//! A local spatial test: wind-disc magnetic-patch {regular|jitter} {vertical|radial} SPACING_PC
//! Layered test: wind-disc magnetic-layers {regular|columns|perturbed} HORIZONTAL_PC VERTICAL_PC
//! All real owners: wind-disc magnetic-support {thermal|kinetic} FRAME_ZERO
//! Change atmosphere only: wind-disc magnetic-graded {thermal|kinetic} FRAME_ZERO
//! Each frame spans 5 Myr. The intermediate files are measurements for display,
//! not initial conditions. Restart only from the full double-precision checkpoint.

#[path = "galaxy.rs"]
#[allow(dead_code)]
mod galaxy;

#[path = "wind-disc/initial.rs"]
mod initial;

#[path = "wind-disc/graded.rs"]
mod graded;

use galaxy_sim::{
    models::Galaxy,
    system::{ENERGY, GIGAYEARS, Kind, MASS, Stars, System, wind::Wind},
    vector::{norm, scale, shift, sub},
};
use std::{
    error::Error,
    fs::{self, File},
    io::{BufWriter, Write},
    path::Path,
    time::Instant,
};

const DT: f64 = 0.005 / GIGAYEARS;
const START: u64 = 2;
const SEED: [u8; 32] = *b"openmhd-rs galaxy 24 December 26";
type Result<T> = std::result::Result<T, Box<dyn Error>>;

fn frame(s: &System, dir: &Path, index: usize) -> Result<()> {
    let (mut center, mut speed, mut mass) = ([0.; 3], [0.; 3], 0.);
    for b in s.bodies().iter().filter(|b| b.kind == Kind::Bulge) {
        center = shift(center, b.mass, b.position);
        speed = shift(speed, b.mass, b.velocity);
        mass += b.mass;
    }
    if mass <= 0.0 {
        return Err("missing bulge centre".into());
    }
    center = scale(1.0 / mass, center);
    speed = scale(1.0 / mass, speed);
    let disk = s
        .bodies()
        .iter()
        .filter(|b| matches!(b.kind, Kind::Disk | Kind::Young));
    let path = dir.join(format!("frame-{index:04}.bin"));
    let mut file = BufWriter::new(File::create(path.with_extension("tmp"))?);
    file.write_all(b"MWflow01")?;
    for n in [s.gas.len(), disk.clone().count()] {
        file.write_all(&(n as u64).to_le_bytes())?;
    }
    file.write_all(&(s.time * GIGAYEARS).to_le_bytes())?;
    let mut put = |data: &[f64]| -> std::io::Result<()> {
        for &x in data {
            file.write_all(&(x as f32).to_le_bytes())?;
        }
        Ok(())
    };
    let mut rates = [0.0; 4];
    let mut sfr = 0.0;
    for (i, q) in s.gas.cells.iter().enumerate() {
        let [x, y, z] = sub(s.gas.center(i), center);
        let [u, v, w] = sub(q.velocity(), speed);
        let volume = s.gas.mesh.shapes[i].volume;
        let rate = s.cell_sfr_msun_per_year(i);
        sfr += rate;
        put(&[
            x,
            y,
            z,
            u,
            v,
            w,
            q.mass * 1e10,
            volume,
            rate,
            q.thermal() / q.mass,
        ])?;
        // Two slabs, each 0.5 kpc thick. Above and below have opposite
        // outward normals. Positive inward and outward rates are separate.
        if x.hypot(y) < 15.0 && (0.75..1.25).contains(&z.abs()) {
            let flux = q.mass * 10.0 * w.abs() / (0.5 * GIGAYEARS);
            if z * w > 0.0 {
                rates[usize::from(z < 0.0)] += flux;
                if w.abs() > 50.0 {
                    rates[3] += flux;
                }
            } else {
                rates[2] += flux;
            }
        }
    }
    for b in disk {
        let [x, y, z] = sub(b.position, center);
        let born = if b.kind == Kind::Young {
            b.born * GIGAYEARS
        } else {
            -1.0
        };
        put(&[x, y, z, b.mass * 1e10, born])?;
    }
    file.flush()?;
    fs::rename(path.with_extension("tmp"), path)?;
    let b = s.wind_budget().unwrap_or_default();
    let (l, t) = (s.ledger, s.totals());
    let mass = t.bodies + t.gas;
    let budget = t.energy() - l.exchanged - s.gas.added - b.launched.spent_j / ENERGY;
    let [up, down, inward, fast] = rates;
    if !(sfr.is_finite()
        && mass.is_finite()
        && budget.is_finite()
        && rates.iter().all(|v| v.is_finite())
        && (b.credited_j - b.pending_j - b.launched.spent_j).abs() <= 1e-10 * b.credited_j.max(1.0))
    {
        return Err("invalid measurement or wind energy balance".into());
    }
    let text = format!(
        "{index}\t{}\t{}\t{}\t{sfr}\t{}\t{}\t{up}\t{down}\t{inward}\t{fast}\t{}\t{}\t{}\t{}\t{}\t{mass}\t{}\t{budget}\t{}\t{}\t{}\t{}",
        s.time * GIGAYEARS,
        s.steps,
        s.gas.len(),
        l.expected * 1e10,
        l.drawn * 1e10,
        b.launched.events,
        b.launched.launched_kg / MASS * 1e10,
        b.credited_j,
        b.launched.spent_j,
        b.pending_j,
        t.metals - l.metals,
        norm(t.momentum) / t.momenta,
        l.refused,
        l.mixed,
        s.gas.added
    );
    fs::write(dir.join(format!("row-{index:04}.tsv")), format!("{text}\n"))?;
    println!("ROW {text}");
    Ok(())
}

fn options(flags: &[String]) -> Result<(u32, bool)> {
    let (mut multiplier, mut snapshots) = (1, false);
    for flag in flags {
        match flag.as_str() {
            "--fivefold" if multiplier == 1 => multiplier = 5,
            "--snapshots" if !snapshots => snapshots = true,
            _ => return Err(format!("invalid or repeated switch {flag}").into()),
        }
    }
    Ok((multiplier, snapshots))
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    if let [command, case, input] = args.as_slice()
        && command == "magnetic-graded"
    {
        return graded::inspect(case, Path::new(input));
    }
    if let [command, layout, dx, dz] = args.as_slice()
        && command == "magnetic-layers"
    {
        return initial::layers(layout, dx.parse()?, dz.parse()?);
    }
    if let [command, case, input] = args.as_slice()
        && command == "magnetic-support"
    {
        return initial::support(case, Path::new(input));
    }
    if let [command, layout, gauge, spacing] = args.as_slice()
        && command == "magnetic-patch"
    {
        return initial::patch(layout, gauge, spacing.parse()?);
    }
    if let [command, case, input, seed] = args.as_slice()
        && command == "magnetic-resolution"
    {
        return initial::check_resolution(case, Path::new(input), Path::new(seed));
    }
    if let [command, case, input, output] = args.as_slice()
        && command == "magnetic-start"
    {
        return initial::prepare(case, Path::new(input), Path::new(output));
    }
    let [case, last, folder, flags @ ..] = args.as_slice() else {
        return Err("expected {thermal|kinetic} LAST_FRAME DIRECTORY".into());
    };
    let (multiplier, snapshots) = options(flags)?;
    let model = match case.as_str() {
        "thermal" => None,
        "kinetic" => Some(Wind::new(0.25, 2.0)?),
        _ => return Err("unknown wind experiment".into()),
    };
    let last = last.parse::<usize>()?;
    let dir = Path::new(folder);
    fs::create_dir_all(dir)?;
    let restart = dir.join("restart.bin");
    let galaxy = Galaxy::barred();
    let target = galaxy.gas_mass / galaxy::counts(multiplier).gas as f64;
    let clock = Instant::now();
    let (mut s, first) = if restart.exists() {
        let source = Stars::with_wind(SEED, target, model)?;
        let s = System::from_bytes(&fs::read(&restart)?, Some(source))?;
        // Thermal checkpoints leave the stellar target to the caller.
        if s.settings.cell_mass != target {
            return Err("particle resolution differs from the checkpoint".into());
        }
        let n = (s.time / DT).round() as usize;
        if s.time != n as f64 * DT || last < n {
            return Err("checkpoint is outside the requested sampling sequence".into());
        }
        (s, n + 1)
    } else {
        (
            galaxy::start_sampled(galaxy, false, multiplier, 0.0, START, model)?,
            0,
        )
    };
    let archive = dir.join("snapshots");
    if snapshots {
        fs::create_dir_all(&archive)?;
    }
    fs::write(
        dir.join("columns.tsv"),
        "frame\tgyr\tsteps\tcells\tsfr\texpected_msun\tdrawn_msun\tup\tdown\tin\tfast\tevents\tlaunched_msun\tcredited_J\tspent_J\tpending_J\tmass\tmetal_invariant\tenergy_budget\tmomentum_ratio\trefused\tmixed\tadded\n",
    )?;
    for index in first..=last {
        let end = index as f64 * DT;
        while s.time < end {
            s.step(end)?;
        }
        s.unite()?;
        frame(&s, dir, index)?;
        if snapshots {
            let path = archive.join(format!("{index:04}.bin"));
            s.save(&path)?;
            // Replace the previous restart only after the new copy is complete.
            let tmp = dir.join("new-restart.bin");
            fs::copy(&path, &tmp)?;
            fs::rename(tmp, &restart)?;
        } else if index % 10 == 0 || index == last {
            s.save(&restart)?;
        }
        println!("SAVED {index} {:.3}", clock.elapsed().as_secs_f64());
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn exact_fivefold_sampling() {
        let base = galaxy::counts(1);
        let fine = galaxy::counts(5);
        assert_eq!(
            [base.halo, base.bulge, base.disk, base.gas],
            [150_000, 25_000, 80_000, 20_000]
        );
        assert_eq!(
            [fine.halo, fine.bulge, fine.disk, fine.gas],
            [750_000, 125_000, 400_000, 100_000]
        );
        assert_eq!(Galaxy::barred().gas_mass / fine.gas as f64, 5e-6);
    }

    #[test]
    fn distinct_sample_and_archive_options() {
        assert_eq!(options(&[]).unwrap(), (1, false));
        assert_eq!(options(&["--fivefold".into()]).unwrap(), (5, false));
        assert_eq!(options(&["--snapshots".into()]).unwrap(), (1, true));
        for (a, b) in [("--fivefold", "--snapshots"), ("--snapshots", "--fivefold")] {
            assert_eq!(options(&[a.into(), b.into()]).unwrap(), (5, true));
            assert!(options(&[a.into(), a.into()]).is_err());
        }
        assert!(options(&["--level".into()]).is_err());
    }
}
