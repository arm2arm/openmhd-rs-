//! Coupled S20 initial state and separate 128-site two-contact experiment.
#[path = "support/coupled_trace.rs"]
mod coupled_trace;
#[path = "support/event_branch.rs"]
mod event_branch;
#[path = "support/event_material.rs"]
mod event_material;
#[path = "support/event_stage.rs"]
mod event_stage;
use coupled_trace::words;
use event_material::InitialFields;
use mhd_vector_pot::moving3::{
    CoupledMethods3, FaceReconstruction3, MagneticReconstruction3, PeriodicMhd3, Result,
    event::CertifiedEventLimits3,
};
use moving_mesh::three_d::{
    Boundary3, FaceKey3, Image3,
    kinetic::{clock::DyadicClock3, contact::topology::FaceTopologyLimits3},
    motion_io,
};
use std::io::{self, Write};

fn main() -> Result<()> {
    let mut args = std::env::args().skip(1).peekable();
    let two_contacts = args.next_if(|x| x == "--two-contacts").is_some();
    let refine = args.next_if(|x| x == "--refine-events").is_some();
    let level = if args.next_if(|x| x == "--refine-event-level").is_some() {
        let level = args
            .next()
            .ok_or("missing event refinement level")?
            .parse::<u8>()?;
        if refine || ![8, 9, 10].contains(&level) {
            return Err("select one registered event refinement level".into());
        }
        Some(level)
    } else {
        None
    };
    let windows =
        !refine && level.is_none() && args.next_if(|x| x == "--certify-event-windows").is_some();
    let certify = if refine
        || level.is_some()
        || windows
        || args.next_if(|x| x == "--certify-events").is_some()
    {
        let mut read_limit =
            || -> Result<usize> { Ok(args.next().ok_or("missing event resource limit")?.parse()?) };
        let max_minors = read_limit()?;
        let max_root_occurrences = read_limit()?;
        let max_basis_checks = read_limit()?;
        let max_candidate_clouds = read_limit()?;
        Some(CertifiedEventLimits3 {
            max_owner_images: 100_000,
            topology: FaceTopologyLimits3 {
                fraction_bits: 60,
                max_minors,
                max_root_occurrences,
                max_basis_checks,
            },
            max_candidate_clouds,
        })
    } else {
        None
    };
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
    if certify.is_some() && (inspect.is_some() || branch.is_some()) {
        return Err("select automatic event planning or an explicit diagnostic branch".into());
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
        || catalog.generators.len() != if two_contacts { 128 } else { 69 }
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
    let (schema, methods) = if two_contacts {
        if !(windows || level.is_some())
            || exposure_bins
            || fields.potential_amplitude == 0.
            || catalog
                .flow
                .values()
                .filter(|s| s.velocity != [0.; 3])
                .count()
                != 2
        {
            return Err("two contacts require a guarded clock or level, two moving sites and a nonzero potential".into());
        }
        (
            "m2c-two-contact-initial-v1",
            CoupledMethods3 {
                magnetic: MagneticReconstruction3::PeriodicMetric,
                face: FaceReconstruction3::LimitedLinearResolvedLimiters,
                ..CoupledMethods3::default()
            },
        )
    } else {
        ("m2c-s20-initial-v1", CoupledMethods3::default())
    };
    let sim = PeriodicMhd3::from_material_integrals_with_methods(
        catalog.domain,
        &catalog.generators,
        (velocity.clone(), two_contacts.then_some([0.; 3])),
        model,
        methods,
        |g, owner| {
            if two_contacts {
                fields.cell_with_local_fan(g, owner)
            } else {
                fields.cell(g, owner)
            }
        },
    )?;
    let mut out = io::BufWriter::new(io::stdout().lock());
    if let Some(tick) = inspect {
        return event_stage::inspect(&mut out, &sim, &velocity, dt, tick);
    }
    writeln!(out, "{schema} {}", sim.cells().len())?;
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
    if let Some(limits) = certify {
        let clock = DyadicClock3::new(sim.time(), dt, 1.)?;
        let plan = if two_contacts {
            sim.plan_certified_event_indexed_witnesses(clock, limits)?
        } else {
            sim.plan_certified_event(clock, limits)?
        };
        writeln!(
            out,
            "CERTIFIED_CLOCK {} {} {}",
            clock.fraction_bits(),
            clock.ticks(),
            plan.witnesses().len()
        )?;
        for witness in plan.witnesses() {
            let FaceKey3::Interior { lo, hi, hi_image } = witness.face else {
                return Err("boundary face in periodic event plan".into());
            };
            let [x, y, z] = hi_image.0;
            write!(
                out,
                "CLOCK_WITNESS {} {} {x} {y} {z} {} {} {}",
                lo.entity(),
                hi.entity(),
                witness.component,
                witness.stage.tick,
                witness.rejected.len()
            )?;
            words(
                &mut out,
                [witness.stage.elapsed_arg, witness.stage.time_arg],
            )?;
        }
        out.flush()?;
        if refine {
            event_branch::refine_certified(&mut out, &sim, &plan)?;
        } else if let Some(level) = level {
            event_branch::refine_certified_level(&mut out, &sim, &plan, level)?;
        } else if windows {
            event_branch::inspect_certified_clock(&mut out, &sim, &plan)?;
        }
    }
    Ok(())
}
