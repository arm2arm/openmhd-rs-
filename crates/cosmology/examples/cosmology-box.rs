use cosmology::{
    ComovingParticle, ComovingSystem, EntityId, FlatLambdaCdm, ParticleId, ParticleMesh,
};
use std::{
    error::Error,
    fs,
    io::{BufWriter, Write},
    path::Path,
};

type Result<T> = std::result::Result<T, Box<dyn Error>>;

fn read_particles(path: &str, a: f64) -> Result<Vec<ComovingParticle>> {
    let bytes = fs::read_to_string(path)?;
    let mut lines = bytes.lines();
    if lines.next() != Some("id,mass,x,y,z,vx,vy,vz") {
        return Err("expected CSV header id,mass,x,y,z,vx,vy,vz".into());
    }
    lines
        .map(|line| {
            let fields: Vec<_> = line.split(',').map(str::trim).collect();
            let [id, mass, x, y, z, vx, vy, vz] = fields.as_slice() else {
                return Err("expected eight columns in each particle row".into());
            };
            Ok(ComovingParticle::from_peculiar_velocity(
                ParticleId::new(EntityId::new(1, id.parse()?)),
                mass.parse()?,
                [x.parse()?, y.parse()?, z.parse()?],
                [vx.parse()?, vy.parse()?, vz.parse()?],
                a,
            )?)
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
    writeln!(file, "id,mass,x,y,z,vx,vy,vz,qx,qy,qz")?;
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

fn run(args: &[String]) -> Result<()> {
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
            "usage: cosmology-box [--threads N] INPUT BOX_LENGTH MESH_SIDE OMEGA_M H0 G ",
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
        ParticleMesh::new(side, box_length)?,
        a,
        read_particles(input, a)?,
    )?;
    let dir = Path::new(output);
    fs::create_dir(dir)?;
    let mut header = fs::File::create_new(dir.join("configuration.txt"))?;
    writeln!(header, "model=flat-lambda-cdm-pm-v1")?;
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
    let mut index = BufWriter::new(fs::File::create_new(dir.join("snapshots.csv"))?);
    writeln!(index, "snapshot,scale_factor,redshift,step")?;
    write_snapshot(dir, 0, &system)?;
    writeln!(index, "0,{a:.17e},{:.17e},0", a.recip() - 1.0)?;
    let mut steps = 0_usize;
    for (i, end) in requested.into_iter().enumerate() {
        while system.scale_factor() < end {
            let target_log = system.scale_factor().ln() + max_step;
            let target = if target_log >= end.ln() {
                end
            } else {
                target_log.exp().min(end)
            };
            system.step_to(target)?;
            steps = steps.checked_add(1).ok_or("step count overflow")?;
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
    Ok(())
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    mhd_parallel::run_cli(&args, run)?;
    Ok(())
}
