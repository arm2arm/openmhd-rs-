use cosmology::{
    ComovingParticle, ComovingSystem, EntityId, FlatLambdaCdm, Multipole, ParticleId, ParticleMesh,
};
use std::{
    error::Error,
    fs,
    io::{self, BufWriter, Write},
    num::NonZeroUsize,
    path::Path,
};

type Result<T> = std::result::Result<T, Box<dyn Error>>;

const INITIAL_COLUMNS: &str = "id,mass,x,y,z,vx,vy,vz";
const SNAPSHOT_COLUMNS: &str = "id,mass,x,y,z,vx,vy,vz,qx,qy,qz";

fn read_particles(path: &str, a: f64) -> Result<Vec<ComovingParticle>> {
    parse_particles(&fs::read_to_string(path)?, a)
}

fn parse_particles(csv: &str, a: f64) -> Result<Vec<ComovingParticle>> {
    let mut lines = csv.lines();
    let columns = match lines.next() {
        Some(INITIAL_COLUMNS) => 8,
        Some(SNAPSHOT_COLUMNS) => 11,
        _ => return Err("expected initial particle or synchronized snapshot CSV header".into()),
    };
    if !a.is_finite() || a <= 0.0 {
        return Err("particle scale factor must be positive and finite".into());
    }
    lines
        .map(|line| {
            let fields: Vec<_> = line.split(',').map(str::trim).collect();
            if fields.len() != columns {
                return Err("particle row does not match the CSV header".into());
            }
            let id = ParticleId::new(EntityId::new(1, fields[0].parse()?));
            let mass = fields[1].parse()?;
            let position = [fields[2].parse()?, fields[3].parse()?, fields[4].parse()?];
            let velocity = [
                fields[5].parse::<f64>()?,
                fields[6].parse()?,
                fields[7].parse()?,
            ];
            if columns == 8 {
                return Ok(ComovingParticle::from_peculiar_velocity(
                    id, mass, position, velocity, a,
                )?);
            }
            let momentum = [
                fields[8].parse::<f64>()?,
                fields[9].parse()?,
                fields[10].parse()?,
            ];
            if momentum.map(|q| (q / a).to_bits()) != velocity.map(f64::to_bits) {
                return Err("snapshot canonical momentum and velocity disagree at the supplied scale factor".into());
            }
            Ok(ComovingParticle::from_canonical_momentum(id, mass, position, momentum)?)
        })
        .collect()
}

fn read_epochs(path: &str, first: f64) -> Result<Vec<f64>> {
    let epochs = fs::read_to_string(path)?
        .split_whitespace()
        .map(str::parse::<f64>)
        .collect::<std::result::Result<Vec<_>, _>>()?;
    if epochs.is_empty()
        || epochs.iter().any(|a| !a.is_finite() || *a <= first)
        || epochs.windows(2).any(|p| p[0] >= p[1])
    {
        return Err(
            "provide increasing finite output scale factors after the initial epoch".into(),
        );
    }
    Ok(epochs)
}

fn write_snapshot(dir: &Path, snapshot: usize, system: &ComovingSystem) -> Result<()> {
    let name = dir.join(format!("particles-{snapshot:04}.csv"));
    let mut file = BufWriter::new(fs::File::create_new(name)?);
    let a = system.scale_factor();
    writeln!(file, "{SNAPSHOT_COLUMNS}")?;
    for p in system.particles() {
        let q = p.canonical_momentum();
        write!(file, "{},{:.17e}", p.id().entity().counter(), p.mass())?;
        for value in p.position().into_iter().chain(q.map(|q| q / a)).chain(q) {
            if !value.is_finite() {
                return Err("non-finite snapshot component".into());
            }
            write!(file, ",{value:.17e}")?;
        }
        writeln!(file)?;
    }
    file.flush()?;
    Ok(())
}

#[derive(Clone, Copy)]
enum ForceProfile {
    ParticleMesh,
    Planar,
    GaussianCic(f64),
    GaussianTsc(f64),
    TreeTsc(f64, f64, Option<NonZeroUsize>),
}

#[derive(Clone, Copy)]
enum Timestep {
    Logarithmic,
    Acceleration(f64),
    Block { eta: f64, maximum_bin: u8 },
}

fn force_mesh(side: usize, length: f64, profile: ForceProfile) -> Result<ParticleMesh> {
    Ok(match profile {
        ForceProfile::ParticleMesh => ParticleMesh::new(side, length)?,
        ForceProfile::Planar => ParticleMesh::planar(side, length)?,
        ForceProfile::GaussianCic(eps) => ParticleMesh::gaussian_split(side, length, eps)?,
        ForceProfile::TreeTsc(eps, theta, lanes) => {
            let mesh = ParticleMesh::gaussian_split_tsc(side, length, eps)?
                .with_octree(theta, Multipole::Quadrupole)?;
            match lanes {
                Some(n) => mesh.with_tree_lanes(n)?,
                None => mesh,
            }
        }
        ForceProfile::GaussianTsc(eps) => ParticleMesh::gaussian_split_tsc(side, length, eps)?,
    })
}

fn run(args: &[String]) -> Result<()> {
    let (profile, args) = match args.first().map(String::as_str) {
        Some("--treepm-quadrupole") => {
            let eps = args.get(1).ok_or("missing TreePM softening")?.parse()?;
            let theta = args.get(2).ok_or("missing opening parameter")?.parse()?;
            let (lanes, rest) = match &args[3..] {
                [flag, n, rest @ ..] if flag == "--tree-lanes" => (Some(n.parse()?), rest),
                [flag] if flag == "--tree-lanes" => return Err("missing tree lane count".into()),
                rest => (None, rest),
            };
            (ForceProfile::TreeTsc(eps, theta, lanes), rest)
        }
        Some("--planar-pm") => (ForceProfile::Planar, &args[1..]),
        Some(option @ ("--gaussian-split" | "--gaussian-split-tsc")) => {
            let softening = args
                .get(1)
                .ok_or("a Gaussian split requires a comoving softening length")?
                .parse()?;
            let profile = if option == "--gaussian-split" {
                ForceProfile::GaussianCic(softening)
            } else {
                ForceProfile::GaussianTsc(softening)
            };
            (profile, &args[2..])
        }
        _ => (ForceProfile::ParticleMesh, args),
    };
    if args.first().is_some_and(|arg| arg == "--initial-forces") {
        return initial_forces(&args[1..], profile);
    }
    let (timestep, args) = match args {
        [option, eta, rest @ ..] if option == "--acceleration-step" => {
            (Timestep::Acceleration(eta.parse()?), rest)
        }
        [option, eta, maximum_bin, rest @ ..] if option == "--block-step" => (
            Timestep::Block {
                eta: eta.parse()?,
                maximum_bin: maximum_bin.parse()?,
            },
            rest,
        ),
        _ => (Timestep::Logarithmic, args),
    };
    if let Timestep::Acceleration(eta) | Timestep::Block { eta, .. } = timestep {
        if !(eta.is_finite() && eta > 0.0) {
            return Err("timestep accuracy must be positive and finite".into());
        }
        if matches!(profile, ForceProfile::ParticleMesh | ForceProfile::Planar) {
            return Err("force-limited timesteps require a softened Gaussian split".into());
        }
    };
    let [
        input,
        box_length,
        mesh,
        matter,
        hubble,
        gravity,
        initial,
        max_step,
        epochs,
        output,
    ] = args
    else {
        return Err(concat!(
            "usage: cosmology-box [--threads N] [--planar-pm | --gaussian-split SOFTENING | --gaussian-split-tsc SOFTENING | --treepm-quadrupole SOFTENING THETA [--tree-lanes N]] ",
            "[--acceleration-step ETA | --block-step ETA MAXIMUM_BIN] ",
            "INPUT BOX_LENGTH MESH_SIDE OMEGA_M H0 G ",
            "INITIAL_A MAX_LOG_STEP OUTPUT_EPOCHS OUTPUT_DIRECTORY"
        )
        .into());
    };
    let (a, max_step) = (initial.parse::<f64>()?, max_step.parse::<f64>()?);
    if !(max_step.is_finite() && max_step > 0.0) {
        return Err("maximum log-scale step must be positive and finite".into());
    }
    let box_length: f64 = box_length.parse()?;
    let side: usize = mesh.parse()?;
    let (omega_m, hubble_today, gravitational_constant) =
        (matter.parse()?, hubble.parse()?, gravity.parse()?);
    let background = FlatLambdaCdm::new(hubble_today, omega_m, gravitational_constant)?;
    let requested = read_epochs(epochs, a)?;
    let mut system = ComovingSystem::new(
        background,
        force_mesh(side, box_length, profile)?,
        a,
        read_particles(input, a)?,
    )?;
    let dir = Path::new(output);
    fs::create_dir(dir)?;
    let mut header = fs::File::create_new(dir.join("configuration.txt"))?;
    match profile {
        ForceProfile::ParticleMesh => writeln!(header, "model=flat-lambda-cdm-pm-v1")?,
        ForceProfile::Planar => {
            writeln!(header, "model=flat-lambda-cdm-planar-pm-v1\ncolumn_axis=z")?
        }
        ForceProfile::GaussianCic(eps) => writeln!(
            header,
            "model=flat-lambda-cdm-gaussian-split-v1\nsoftening_comoving={eps:.17e}"
        )?,
        ForceProfile::TreeTsc(eps, theta, lanes) => {
            writeln!(
                header,
                "model=flat-lambda-cdm-treepm-quadrupole-tsc-v1\nsoftening_comoving={eps:.17e}\nopening_theta={theta:.17e}"
            )?;
            if let Some(n) = lanes {
                writeln!(header, "tree_lanes={n}")?;
            }
        }
        ForceProfile::GaussianTsc(eps) => writeln!(
            header,
            "model=flat-lambda-cdm-gaussian-split-tsc-v1\nsoftening_comoving={eps:.17e}"
        )?,
    }
    writeln!(
        header,
        "box_length={box_length:.17e}\nmesh_side={side}\nparticles={}",
        system.particles().len()
    )?;
    writeln!(
        header,
        "omega_m={omega_m:.17e}\nhubble_today={hubble_today:.17e}\ng={gravitational_constant:.17e}"
    )?;
    writeln!(header, "max_log_step={max_step:.17e}")?;
    let mut timestep_log = match timestep {
        Timestep::Logarithmic => None,
        Timestep::Acceleration(eta) => {
            writeln!(
                header,
                "timestep=acceleration-limited-global-v1\nacceleration_step_eta={eta:.17e}"
            )?;
            let mut log = BufWriter::new(fs::File::create_new(dir.join("timesteps.csv"))?);
            writeln!(
                log,
                "step,scale_start,scale_ceiling,scale_end,maximum_force_norm"
            )?;
            Some(log)
        }
        Timestep::Block { eta, maximum_bin } => {
            writeln!(
                header,
                "timestep=gaussian-split-adaptive-block-v1\nacceleration_step_eta={eta:.17e}\nmaximum_bin={maximum_bin}"
            )?;
            let mut log = BufWriter::new(fs::File::create_new(dir.join("block_timesteps.csv"))?);
            writeln!(
                log,
                "step,scale_start,scale_end,bin,particles,pair_kicks,finest_intervals,mesh_evaluations"
            )?;
            Some(log)
        }
    };
    let mut index = BufWriter::new(fs::File::create_new(dir.join("snapshots.csv"))?);
    writeln!(index, "snapshot,scale_factor,redshift,step")?;
    write_snapshot(dir, 0, &system)?;
    writeln!(index, "0,{a:.17e},{:.17e},0", a.recip() - 1.0)?;
    let mut steps = 0_usize;
    for (i, end) in requested.into_iter().enumerate() {
        while system.scale_factor() < end {
            let start = system.scale_factor();
            let target_log = start.ln() + max_step;
            let ceiling = if target_log >= end.ln() {
                end
            } else {
                target_log.exp().min(end)
            };
            steps = steps.checked_add(1).ok_or("step count overflow")?;
            match timestep {
                Timestep::Logarithmic => system.step_to(ceiling)?,
                Timestep::Acceleration(eta) => {
                    let (target, g_max) = system.acceleration_limited_epoch(ceiling, eta)?;
                    system.step_to(target)?;
                    let log = timestep_log.as_mut().unwrap();
                    writeln!(
                        log,
                        "{steps},{start:.17e},{ceiling:.17e},{target:.17e},{g_max:.17e}"
                    )?;
                }
                Timestep::Block { eta, maximum_bin } => {
                    let report = system.block_step_to(ceiling, eta, maximum_bin)?;
                    let log = timestep_log.as_mut().unwrap();
                    for (bin, (particles, pairs)) in report
                        .particles_per_bin
                        .into_iter()
                        .zip(report.pair_kicks_per_bin)
                        .enumerate()
                    {
                        writeln!(
                            log,
                            "{steps},{start:.17e},{ceiling:.17e},{bin},{particles},{pairs},{},{}",
                            report.finest_intervals, report.mesh_evaluations,
                        )?;
                    }
                }
            }
        }
        write_snapshot(dir, i + 1, &system)?;
        writeln!(
            index,
            "{},{end:.17e},{:.17e},{steps}",
            i + 1,
            end.recip() - 1.0
        )?;
    }
    index.flush()?;
    if let Some(mut log) = timestep_log {
        log.flush()?;
    }
    Ok(())
}

fn initial_forces(args: &[String], profile: ForceProfile) -> Result<()> {
    let [
        input,
        length,
        side,
        matter,
        hubble,
        gravity,
        initial,
        sx,
        sy,
        sz,
    ] = args
    else {
        return Err(concat!(
            "usage: cosmology-box [--threads N] [--planar-pm | --gaussian-split SOFTENING | --gaussian-split-tsc SOFTENING | --treepm-quadrupole SOFTENING THETA [--tree-lanes N]] ",
            "--initial-forces INPUT BOX_LENGTH MESH_SIDE ",
            "OMEGA_M H0 G INITIAL_A SHIFT_X SHIFT_Y SHIFT_Z"
        )
        .into());
    };
    let length: f64 = length.parse()?;
    let side: usize = side.parse()?;
    let a: f64 = initial.parse()?;
    let background = FlatLambdaCdm::new(hubble.parse()?, matter.parse()?, gravity.parse()?)?;
    let mesh = force_mesh(side, length, profile)?;
    let width = length / side as f64;
    let shift = [
        sx.parse::<f64>()? * width,
        sy.parse::<f64>()? * width,
        sz.parse::<f64>()? * width,
    ];
    let particles = read_particles(input, a)?
        .into_iter()
        .map(|particle| {
            let position = particle.position();
            ComovingParticle::from_peculiar_velocity(
                particle.id(),
                particle.mass(),
                std::array::from_fn(|axis| position[axis] + shift[axis]),
                particle.canonical_momentum().map(|q| q / a),
                a,
            )
        })
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let system = ComovingSystem::new(background, mesh, a, particles)?;
    let mut out = BufWriter::new(io::stdout().lock());
    writeln!(out, "id,mass,x,y,z,gx,gy,gz")?;
    for (particle, acceleration) in system.particles().iter().zip(system.forces()) {
        write!(
            out,
            "{},{:.17e}",
            particle.id().entity().counter(),
            particle.mass()
        )?;
        for value in particle.position().into_iter().chain(*acceleration) {
            write!(out, ",{value:.17e}")?;
        }
        writeln!(out)?;
    }
    out.flush()?;
    Ok(())
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    mhd_parallel::run_cli(&args, run)?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn snapshot_preserves_stored_canonical_momentum() {
        let a = f64::from_bits(0x3fe3_06fe_0a31_b715);
        let q = f64::from_bits(0xc05d_e2b5_3b6c_b6bd);
        let v = q / a;
        assert_ne!((a * v).to_bits(), q.to_bits());
        let input = format!("{SNAPSHOT_COLUMNS}\n1,2,3,4,5,0,{v:.17e},0,0,{q:.17e},0\n");
        let particles = parse_particles(&input, a).unwrap();
        assert_eq!(particles[0].canonical_momentum()[1].to_bits(), q.to_bits());
        assert!(parse_particles(&input, a * 2.0).is_err());
    }

    #[test]
    fn initial_particle_csv_converts_peculiar_velocity() {
        let input = format!("{INITIAL_COLUMNS}\n17,2,3,4,5,8,10,12\n");
        let particles = parse_particles(&input, 0.25).unwrap();
        assert_eq!(particles[0].id().entity().counter(), 17);
        assert_eq!(particles[0].canonical_momentum(), [2.0, 2.5, 3.0]);
    }
}
