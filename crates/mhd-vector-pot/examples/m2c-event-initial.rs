//! Initial coupled state for the periodic 69-generator S20 face-event case.
#[path = "support/event_branch.rs"]
mod event_branch;
#[path = "support/event_material.rs"]
mod event_material;
#[path = "support/event_stage.rs"]
mod event_stage;
use event_material::InitialFields;
use mhd_vector_pot::moving3::{PeriodicMhd3, Result};
use moving_mesh::three_d::{Boundary3, Image3, motion_io};
use std::io::{self, Write};

fn words(out: &mut impl Write, values: impl IntoIterator<Item = f64>) -> io::Result<()> {
    for x in values {
        write!(out, " {:016x}", x.to_bits())?;
    }
    writeln!(out)
}

fn main() -> Result<()> {
    let mut args = std::env::args().skip(1).peekable();
    let exposure_bins = args.next_if(|x| x == "--exposure-bins").is_some();
    let inspect = if args.next_if(|x| x == "--inspect-tick").is_some() {
        Some(
            args.next()
                .ok_or("missing diagnostic tick")?
                .parse::<u32>()?,
        )
    } else {
        None
    };
    let branch = if inspect.is_none() && args.next_if(|x| x == "--branch").is_some() {
        let level = args.next().ok_or("missing branch level")?.parse()?;
        let steps = args.next().ok_or("missing branch interval count or full")?;
        let sampling = args.next().ok_or("missing face sampling mode")?.parse()?;
        Some(event_branch::BranchOutput {
            level,
            steps,
            sampling,
            exposure_bins,
        })
    } else {
        None
    };
    if exposure_bins && branch.is_none() {
        return Err("--exposure-bins requires --branch".into());
    }
    let mut word = || -> Result<f64> {
        let s = args.next().ok_or("missing S20 parameter word")?;
        if s.len() != 16 || !s.bytes().all(|c| c.is_ascii_hexdigit()) {
            return Err("expected one 16-digit binary64 word".into());
        }
        Ok(f64::from_bits(u64::from_str_radix(&s, 16)?))
    };
    let fields = InitialFields {
        gamma: word()?,
        pressure: word()?,
        density: word()?,
        density_amplitudes: [word()?, word()?, word()?],
        potential_amplitude: word()?,
        velocity: [word()?, word()?, word()?],
        mean_field: [word()?, word()?, word()?],
    };
    let dt = word()?;
    let input = args.next().ok_or("missing motion catalog")?;
    let catalog = motion_io::parse_catalog(&input).map_err(|e| e.to_string())?;
    if args.next().is_some()
        || !dt.is_finite()
        || dt <= 0.
        || catalog.domain.boundary != Boundary3::Periodic
        || catalog.domain.anchor != [0.; 3]
        || catalog.domain.width != [1.; 3]
        || catalog.generators.len() != 69
        || catalog.generators.iter().any(|g| g.winding != Image3::ZERO)
        || catalog.flow.values().any(|s| s.sound_speed != 0.)
    {
        return Err("expected the initial periodic S20 unit-box motion catalog".into());
    }
    let velocity: std::collections::BTreeMap<_, _> = catalog
        .flow
        .iter()
        .map(|(&id, s)| (id, s.velocity))
        .collect();
    let model = fields.model()?;
    let sim = PeriodicMhd3::from_material_integrals(
        catalog.domain,
        &catalog.generators,
        velocity.clone(),
        model,
        |g, owner| fields.cell(g, owner),
    )?;
    let mut out = io::BufWriter::new(io::stdout().lock());
    if let Some(tick) = inspect {
        return event_stage::inspect(&mut out, &sim, &velocity, dt, tick);
    }
    writeln!(out, "m2c-s20-initial-v1 {}", sim.cells().len())?;
    write!(out, "scales")?;
    words(
        &mut out,
        [sim.time(), dt, sim.timestep_limit(), model.field_scale]
            .into_iter()
            .chain(sim.conservation_scales()),
    )?;
    let mut volume = 0.;
    let mut mass = 0.;
    let mut pressure_error = 0_f64;
    for (i, cell) in sim.geometry().cells().iter().enumerate() {
        let s = sim.cells()[i];
        let p = sim.primitives()[i];
        let site = cell.generator;
        write!(out, "cell {}", site.id.entity())?;
        words(
            &mut out,
            site.position
                .into_iter()
                .chain(catalog.flow[&site.id].velocity)
                .chain(cell.centroid_offset)
                .chain([cell.volume])
                .chain(s.conserved)
                .chain(s.potential)
                .chain([s.phi])
                .chain(sim.field()[i])
                .chain([p.density, p.pressure])
                .chain(p.velocity),
        )?;
        volume += cell.volume;
        mass += s.conserved[0];
        pressure_error = pressure_error.max((p.pressure - fields.pressure).abs());
    }
    write!(out, "integrals")?;
    words(&mut out, [volume, mass, pressure_error])?;
    out.flush()?;
    if (volume - 1_f64).abs() > 2e-12
        || (mass - fields.density).abs() > 2e-12 * fields.density
        || pressure_error > 2e-12 * fields.pressure
    {
        return Err("initial periodic volume, mass or pressure failed its registered check".into());
    }
    if let Some(config) = branch {
        event_branch::run(&mut out, &sim, &velocity, dt, config)?;
    }
    Ok(())
}
