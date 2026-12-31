//! Stage as a temporary sibling of cosmic-box.rs in an isolated build archive.
//! The existing driver owns all integration and file writes. Export is read-only.
#[path = "cosmic-box.rs"]
#[allow(dead_code)]
mod driver;

use cosmology::FlatLambdaCdm;
use galaxy_ism::wind::Wind;
use galaxy_sim::cosmic::{Accuracy, K08Config, StarConfig, Universe};
use galaxy_types::EntityId;
use std::{error::Error, fs};

type Result<T> = std::result::Result<T, Box<dyn Error>>;

fn export(case: &str, path: &str) -> Result<()> {
    let k08 = match case {
        "dense" | "launch" => None,
        "seed" | "active" => Some(K08Config {
            seed_a: if case == "seed" { 0.0100001 } else { 0.0101 },
            radius_kpc_h: if case == "seed" { 1.0 } else { 245.0 },
            anchor: 0,
        }),
        _ => return Err("unknown dense fixture".into()),
    };
    let mut seed = [0; 32];
    seed[0] = 17;
    let config = StarConfig {
        h: 0.678,
        target_mass: 1e-12,
        seed,
        wind: match case {
            "launch" => Some(Wind::new(0.25, 1e8)?),
            "dense" => None,
            _ => Some(Wind::new(0.1, 2.0)?),
        },
    };
    let background = FlatLambdaCdm::new(100., 0.308, 43.018_708_368_144_7)?;
    let accuracy = Accuracy {
        mesh: 32,
        softening: 0.5,
        opening: 0.3,
        longest: 0.02,
        fall: 0.01,
        courant: 0.3,
        gas_steps: 4,
        cool: 1.5 * 8.2544e-3 * 1e4 / 1.22,
    };
    let bytes = fs::read(path)?;
    let u = Universe::from_source_checkpoint(&bytes, background, accuracy, config, k08)?;
    if u.gas.len() != 64
        || u.dark.len() != 64
        || u.gas.domain.width != [50.; 3]
        || u.stellar_checkpoint()? != bytes
    {
        return Err("wrong box or failed checkpoint round trip".into());
    }
    let s = u.sources().ok_or("missing source")?;
    println!("{}\t{}\t{}\t{}", u.a, u.steps, s.total.seconds, u.repeated);
    println!("kind\tid\tmass\tmetals\tx\ty\tz\tparent\tbirth_step\tbirth_a\tbirth_s");
    for (i, q) in u.gas.cells.iter().enumerate() {
        let [x, y, z] = u.gas.home(i);
        println!(
            "gas\t{}\t{}\t{}\t{x}\t{y}\t{z}\t-\t-\t-\t-",
            EntityId::new(0, i as u64),
            q.mass,
            q.tracers[0]
        );
    }
    for (i, p) in u.dark.iter().enumerate() {
        let [x, y, z] = p.position;
        println!(
            "dm\t{}\t{}\t-\t{x}\t{y}\t{z}\t-\t-\t-\t-",
            EntityId::new(0, (u.gas.len() + i) as u64),
            p.mass
        );
    }
    for p in u.stars() {
        let [x, y, z] = p.position;
        println!(
            "stars\t{}\t{}\t{}\t{x}\t{y}\t{z}\t{}\t{}\t{}\t{}",
            p.id.entity(),
            p.mass,
            p.metals,
            p.parent.entity(),
            p.step,
            p.birth_a,
            p.birth_seconds
        );
    }
    if let Some(p) = u.black_hole() {
        let [x, y, z] = p.position;
        println!(
            "holes\t{}\t{}\t{}\t{x}\t{y}\t{z}\t-\t-\t-\t-",
            EntityId::new(1, 0),
            p.mass,
            p.metals
        );
    }
    Ok(())
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    match args.as_slice() {
        [cmd] if cmd == "format" => {
            println!("dense observer v1");
            Ok(())
        }
        [cmd, case, path] if cmd == "export" => export(case, path),
        [mode, input, side, ..] if mode == "stars-zero-uv" && input == "--dense" && side == "4" => {
            driver::run(&args)
        }
        _ => Err("expected format, export or the 4^3 dense driver".into()),
    }
}
