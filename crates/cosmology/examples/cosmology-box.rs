mod block_checkpoint;
mod block_trace;
mod box_io;
use box_io::{SNAPSHOT_COLUMNS, read_epochs};
use cosmology::{ComovingParticle, ComovingSystem, FlatLambdaCdm, Multipole, ParticleMesh};
use std::{
    error::Error,
    fs,
    io::{self, BufWriter, Write},
    num::NonZeroUsize,
    path::Path,
};

type Result<T> = std::result::Result<T, Box<dyn Error>>;

fn read_particles(path: &str, a: f64) -> Result<Vec<ComovingParticle>> {
    parse_particles(&fs::read_to_string(path)?, a)
}

fn parse_particles(csv: &str, a: f64) -> Result<Vec<ComovingParticle>> {
    let mut lines = csv.lines();
    let columns = box_io::columns(lines.next(), a)?;
    lines
        .map(|line| box_io::parse_row(line, columns, a))
        .collect()
}

fn write_snapshot(dir: &Path, snapshot: usize, system: &ComovingSystem) -> Result<()> {
    let name = dir.join(format!("particles-{snapshot:04}.csv"));
    let mut file = BufWriter::new(fs::File::create_new(name)?);
    let a = system.scale_factor();
    writeln!(file, "{SNAPSHOT_COLUMNS}")?;
    for p in system.particles() {
        box_io::write_row(&mut file, p, a)?;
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

enum InitialProfile {
    Standard(ForceProfile),
    FixedTsc { softening: f64, smoothing: f64 },
}

fn initial_options(
    profile: ForceProfile,
    args: &[String],
) -> Result<Option<(InitialProfile, &[String])>> {
    match (profile, args) {
        (ForceProfile::GaussianTsc(softening), [flag, length, mode, rest @ ..])
            if flag == "--split-length"
                && mode == "--initial-forces"
                && !rest.iter().any(|arg| arg == "--split-length") =>
        {
            let smoothing: f64 = length.parse()?;
            if !smoothing.is_finite() || smoothing <= 0. {
                return Err("split length must be finite and positive".into());
            }
            Ok(Some((
                InitialProfile::FixedTsc {
                    softening,
                    smoothing,
                },
                rest,
            )))
        }
        (_, args) if args.iter().any(|arg| arg == "--split-length") => {
            Err("expected --gaussian-split-tsc EPS --split-length RS --initial-forces".into())
        }
        (_, [mode, rest @ ..]) if mode == "--initial-forces" => {
            Ok(Some((InitialProfile::Standard(profile), rest)))
        }
        _ => Ok(None),
    }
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
    if let Some((initial, rest)) = initial_options(profile, args)? {
        return initial_forces(rest, initial);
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
    let (delay, args) = match args {
        [flag, rest @ ..] if flag == "--delay-crossings" => {
            if !matches!(timestep, Timestep::Block { .. })
                || !matches!(
                    profile,
                    ForceProfile::GaussianCic(_)
                        | ForceProfile::GaussianTsc(_)
                        | ForceProfile::TreeTsc(..)
                )
            {
                return Err("crossing delay requires Gaussian-split block steps".into());
            }
            (true, rest)
        }
        _ => (false, args),
    };
    let (checkpoint, args) = block_checkpoint::options(delay, args)?;
    let (trace_ids, args) = block_trace::options(matches!(timestep, Timestep::Block { .. }), args)?;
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
            "[--acceleration-step ETA | --block-step ETA MAXIMUM_BIN [--delay-crossings [--save-clock] [--resume-clock FILE]] [--trace-ids ID,ID,...]] ",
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
    if let Some(path) = checkpoint.resume {
        let Timestep::Block { eta, maximum_bin } = timestep else {
            return Err("clock restart requires block steps".into());
        };
        system.restore_crossing_clock(&fs::read(path)?, eta, maximum_bin, max_step)?;
    }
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
    let mut crossings = if delay {
        let rule = if matches!(profile, ForceProfile::TreeTsc(..)) {
            "tree-bidirectional-v1"
        } else {
            "direct-bidirectional-v1"
        };
        writeln!(header, "crossing_delay={rule}")?;
        let mut file = BufWriter::new(fs::File::create_new(dir.join("crossings.csv"))?);
        writeln!(file, "step,compared,inward,outward,preparation_ns,retained")?;
        Some(file)
    } else {
        None
    };
    let mut tree_work = if delay && matches!(profile, ForceProfile::TreeTsc(..)) {
        let mut file = BufWriter::new(fs::File::create_new(dir.join("tree_kicks.csv"))?);
        writeln!(file, "step,exact_pair_kicks,accepted_group_kicks")?;
        Some(file)
    } else {
        None
    };
    let mut trace = (!trace_ids.is_empty())
        .then(|| block_trace::Files::create(dir))
        .transpose()?;
    let mut index = BufWriter::new(fs::File::create_new(dir.join("snapshots.csv"))?);
    writeln!(index, "snapshot,scale_factor,redshift,step")?;
    write_snapshot(dir, 0, &system)?;
    writeln!(index, "0,{a:.17e},{:.17e},0", a.recip() - 1.0)?;
    let mut steps = 0_usize;
    for (i, end) in requested.into_iter().enumerate() {
        while system.scale_factor() < end {
            let start = system.scale_factor();
            let ceiling = box_io::ceiling(start, end, max_step);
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
                    let (report, samples) = if let Some(log) = &mut crossings {
                        let (work, rows, info) =
                            system.block_step_to_crossing(ceiling, eta, maximum_bin, &trace_ids)?;
                        if let Some(out) = &mut tree_work {
                            writeln!(
                                out,
                                "{steps},{},{}",
                                info.tree_exact_kicks, info.tree_group_kicks
                            )?;
                        }
                        write!(
                            log,
                            "{steps},{},{},{},{},",
                            info.compared,
                            info.inward,
                            info.outward,
                            info.preparation.as_nanos()
                        )?;
                        for (i, (id, new, held)) in info.retained.into_iter().enumerate() {
                            if i > 0 {
                                write!(log, "|")?;
                            }
                            write!(log, "{}:{new}:{held}", id.entity().counter())?;
                        }
                        writeln!(log)?;
                        (work, rows)
                    } else {
                        system.block_step_to_traced(ceiling, eta, maximum_bin, &trace_ids)?
                    };
                    if let Some(files) = &mut trace {
                        files.record(steps, start, ceiling, &samples)?;
                    }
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
        if checkpoint.save {
            let path = dir.join(format!("clock-{:04}.bin", i + 1));
            mhd_io::write_atomic(&path, &system.crossing_clock_checkpoint(max_step)?)?;
        }
        writeln!(
            index,
            "{},{end:.17e},{:.17e},{steps}",
            i + 1,
            end.recip() - 1.0
        )?;
    }
    index.flush()?;
    if let Some(mut log) = tree_work {
        log.flush()?;
    }
    if let Some(mut log) = crossings {
        log.flush()?;
    }
    if let Some(files) = trace {
        files.finish()?;
    }
    if let Some(mut log) = timestep_log {
        log.flush()?;
    }
    Ok(())
}

fn initial_forces(args: &[String], profile: InitialProfile) -> Result<()> {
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
            "OMEGA_M H0 G INITIAL_A SHIFT_X SHIFT_Y SHIFT_Z",
            "\nFor direct TSC only, --split-length RS may precede --initial-forces (comoving RS >= 1.5 cells)."
        )
        .into());
    };
    let length: f64 = length.parse()?;
    let side: usize = side.parse()?;
    let a: f64 = initial.parse()?;
    let background = FlatLambdaCdm::new(hubble.parse()?, matter.parse()?, gravity.parse()?)?;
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
    match profile {
        InitialProfile::Standard(profile) => {
            let mesh = force_mesh(side, length, profile)?;
            let system = ComovingSystem::new(background, mesh, a, particles)?;
            write_forces(system.particles(), system.forces())
        }
        InitialProfile::FixedTsc {
            softening,
            smoothing,
        } => {
            let (catalogue, forces) = ParticleMesh::initial_tsc_forces(
                side, length, softening, smoothing, background, a, particles,
            )?;
            write_forces(&catalogue, &forces)
        }
    }
}

fn write_forces(particles: &[ComovingParticle], forces: &[cosmology::Vec3]) -> Result<()> {
    let mut out = BufWriter::new(io::stdout().lock());
    writeln!(out, "id,mass,x,y,z,gx,gy,gz")?;
    for (particle, acceleration) in particles.iter().zip(forces) {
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
    fn physical_split_requires_direct_initial_forces() {
        let tsc = ForceProfile::GaussianTsc(0.01);
        let args = |s: &str| s.split_whitespace().map(str::to_owned).collect::<Vec<_>>();
        let fixed = args("--split-length 1.171875 --initial-forces initial.csv");
        let (mode, rest) = initial_options(tsc, &fixed).unwrap().unwrap();
        assert!(matches!(
            mode,
            InitialProfile::FixedTsc {
                softening: 0.01,
                smoothing: 1.171875
            }
        ));
        assert_eq!(rest, ["initial.csv"]);
        for other in [
            ForceProfile::ParticleMesh,
            ForceProfile::Planar,
            ForceProfile::GaussianCic(0.01),
            ForceProfile::TreeTsc(0.01, 0., None),
        ] {
            assert!(initial_options(other, &fixed).is_err());
        }
        for invalid in [
            "--split-length",
            "--split-length 1.171875 input 100 128 0.3 1 1 1 0.01 epochs out",
            "--split-length 1.171875 --block-step 0.01 4",
            "--split-length 1.171875 --restart snapshot",
            "--initial-forces --split-length 1.171875",
            "--split-length 1.171875 --initial-forces --split-length 1.171875",
            "--split-length NaN --initial-forces",
            "--split-length inf --initial-forces",
            "--split-length -1 --initial-forces",
            "--split-length 0 --initial-forces",
        ] {
            assert!(initial_options(tsc, &args(invalid)).is_err(), "{invalid}");
        }
        assert!(
            initial_options(tsc, &args("input 100 128"))
                .unwrap()
                .is_none()
        );
        assert!(matches!(
            initial_options(tsc, &args("--initial-forces initial.csv")).unwrap(),
            Some((InitialProfile::Standard(ForceProfile::GaussianTsc(0.01)), _))
        ));
    }

    #[test]
    fn physical_split_reproduces_legacy_and_conserves_momentum() {
        let background = FlatLambdaCdm::new(1., 0.3, 1.).unwrap();
        let m = background.mean_density_today() / 4.;
        // An unequal-mass pair across the seam and a distant source. Start
        // unsorted and outside the fundamental box to exercise the CSV ordering.
        let particles = parse_particles(
            &format!("{}\n3,{m},0.42,0.51,0.6,0,0,0\n2,{m},0.02,0.2,0.3,0,0,0\n1,{},-0.01,0.2,0.3,0,0,0\n",
                     box_io::INITIAL_COLUMNS, 2. * m),
            1.,
        ).unwrap();
        let legacy = ComovingSystem::new(
            background,
            ParticleMesh::gaussian_split_tsc(32, 1., 0.01).unwrap(),
            1.,
            particles.clone(),
        )
        .unwrap();
        let measure = |r| {
            ParticleMesh::initial_tsc_forces(32, 1., 0.01, r, background, 1., particles.clone())
                .unwrap()
        };
        let (catalogue, old) = measure(1.5 / 32.);
        assert_eq!(catalogue, legacy.particles());
        assert_eq!(old, legacy.forces());
        let (fixed, forces) = measure(1.875 / 32.);
        assert_eq!(catalogue, fixed);
        assert_ne!(forces, old);
        assert!(forces[0][0] > 0. && forces[1][0] < 0.);
        for axis in 0..3 {
            let residual = fixed
                .iter()
                .zip(&forces)
                .map(|(p, g)| p.mass() * g[axis])
                .sum::<f64>();
            let scale = fixed
                .iter()
                .zip(&forces)
                .map(|(p, g)| p.mass() * g.iter().map(|x| x.abs()).sum::<f64>())
                .sum::<f64>();
            assert!(scale.is_finite() && residual.abs() < 1e-12 * scale);
        }
    }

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
        let input = format!("{}\n17,2,3,4,5,8,10,12\n", box_io::INITIAL_COLUMNS);
        let particles = parse_particles(&input, 0.25).unwrap();
        assert_eq!(particles[0].id().entity().counter(), 17);
        assert_eq!(particles[0].canonical_momentum(), [2.0, 2.5, 3.0]);
    }
}
