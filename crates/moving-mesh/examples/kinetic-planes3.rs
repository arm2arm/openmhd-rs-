//! Stream every raw image decision for every real owner on a linear path.
#[path = "support/kinetic_words.rs"]
mod kinetic_words;
use kinetic_words::{Result, generator, token, vector, word};
use moving_mesh::three_d::{
    Boundary3, Domain3,
    kinetic::inventory::{MinimumAt3, PlaneDecision3, owner_plane_inventory3},
};
use std::io::{self, Write};

fn code(p: PlaneDecision3) -> u32 {
    match p {
        PlaneDecision3::Bounded => 0,
        PlaneDecision3::AxisSelf => 1,
        PlaneDecision3::DistantSelf => 2,
        PlaneDecision3::SelfContact { dimension } => 3 + u32::from(dimension),
        PlaneDecision3::Candidate { corner, minimum } => {
            0x100
                + 4 * u32::from(corner)
                + match minimum {
                    MinimumAt3::Start => 0,
                    MinimumAt3::End => 1,
                    MinimumAt3::Interior => 2,
                }
        }
        PlaneDecision3::StrictBox { at_end, interior } => {
            0x10000 + (u32::from(at_end) << 8) + u32::from(interior)
        }
    }
}

fn main() -> Result<()> {
    let mut args = std::env::args().skip(1);
    let boundary = match token(&mut args)?.as_str() {
        "periodic" => Boundary3::Periodic,
        "bounded" => Boundary3::Bounded,
        _ => return Err("unknown boundary".into()),
    };
    let dt = word(&mut args)?;
    let domain = Domain3 {
        anchor: vector(&mut args)?,
        width: vector(&mut args)?,
        boundary,
    };
    let wall = vector(&mut args)?;
    let budget: usize = token(&mut args)?.parse()?;
    let n: usize = token(&mut args)?.parse()?;
    if !(1..=512).contains(&n) {
        return Err("expected 1 to 512 sites".into());
    }
    let mut entries = Vec::with_capacity(n);
    for _ in 0..n {
        entries.push(generator(&mut args)?);
    }
    if args.next().is_some() {
        return Err("unexpected trailing plane input".into());
    }
    entries.sort_by_key(|(site, _)| site.id);
    let (g, v): (Vec<_>, Vec<_>) = entries.into_iter().unzip();
    let mut out = io::BufWriter::new(io::stdout().lock());
    for site in &g {
        let data = owner_plane_inventory3(domain, wall, &g, &v, site.id, dt, budget)?;
        writeln!(
            out,
            "OWNER {} {} {}",
            site.id.entity(),
            data.neighbours.len(),
            data.walls.len()
        )?;
        for row in data.neighbours {
            write!(out, "ROW {}", row.neighbour.entity())?;
            for a in row.lower.0.into_iter().chain(row.upper.0) {
                write!(out, " {a}")?;
            }
            write!(out, " ")?;
            for p in row.decisions {
                write!(out, "{:05x}", code(p))?;
            }
            writeln!(out)?;
        }
        for patch in data.walls {
            writeln!(out, "WALL {}", patch.0)?;
        }
    }
    out.flush()?;
    Ok(())
}
