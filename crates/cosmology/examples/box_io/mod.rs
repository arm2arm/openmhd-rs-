//! Identical particle and synchronized snapshot formats for the serial and MPI examples.
use cosmology::{ComovingParticle, EntityId, ParticleId};
use std::{error::Error, fs, io::Write};
type Result<T> = std::result::Result<T, Box<dyn Error>>;

pub const INITIAL_COLUMNS: &str = "id,mass,x,y,z,vx,vy,vz";
pub const SNAPSHOT_COLUMNS: &str = "id,mass,x,y,z,vx,vy,vz,qx,qy,qz";

pub fn columns(header: Option<&str>, a: f64) -> Result<usize> {
    let columns = match header {
        Some(INITIAL_COLUMNS) => 8,
        Some(SNAPSHOT_COLUMNS) => 11,
        _ => return Err("expected initial particle or synchronized snapshot CSV header".into()),
    };
    if !a.is_finite() || a <= 0.0 {
        return Err("particle scale factor must be positive and finite".into());
    }
    Ok(columns)
}
pub fn parse_row(line: &str, columns: usize, a: f64) -> Result<ComovingParticle> {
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
        return Err(
            "snapshot canonical momentum and velocity disagree at the supplied scale factor".into(),
        );
    }
    Ok(ComovingParticle::from_canonical_momentum(
        id, mass, position, momentum,
    )?)
}
pub fn read_epochs(path: &str, first: f64) -> Result<Vec<f64>> {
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

pub fn write_row(file: &mut impl Write, p: &ComovingParticle, a: f64) -> Result<()> {
    let q = p.canonical_momentum();
    write!(file, "{},{:.17e}", p.id().entity().counter(), p.mass())?;
    for value in p.position().into_iter().chain(q.map(|q| q / a)).chain(q) {
        if !value.is_finite() {
            return Err("non-finite snapshot component".into());
        }
        write!(file, ",{value:.17e}")?;
    }
    writeln!(file)?;
    Ok(())
}
pub fn ceiling(start: f64, end: f64, max_step: f64) -> f64 {
    let target_log = start.ln() + max_step;
    if target_log >= end.ln() {
        end
    } else {
        target_log.exp().min(end)
    }
}
