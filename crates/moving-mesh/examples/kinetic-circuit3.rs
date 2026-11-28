//! Read five affine periodic-image trajectories as exact hexadecimal binary64 words.
#[path = "support/kinetic_words.rs"]
mod kinetic_words;
use kinetic_words::{Result, generator, token, vector, word};
use moving_mesh::three_d::kinetic::{CircuitRoots3, circumsphere_events3};

fn main() -> Result<()> {
    let mut args = std::env::args().skip(1);
    let bits = token(&mut args)?.parse()?;
    let dt = word(&mut args)?;
    let width = vector(&mut args)?;
    let mut sites = Vec::with_capacity(5);
    let mut velocities = Vec::with_capacity(5);
    for _ in 0..5 {
        let (site, velocity) = generator(&mut args)?;
        sites.push(site);
        velocities.push(velocity);
    }
    if args.next().is_some() {
        return Err("unexpected trailing circuit input".into());
    }
    let sites = sites.try_into().map_err(|_| "expected five sites")?;
    let velocities = velocities
        .try_into()
        .map_err(|_| "expected five velocities")?;
    match circumsphere_events3(&sites, &velocities, width, dt, bits)? {
        CircuitRoots3::Persistent => println!("PERSISTENT"),
        CircuitRoots3::Isolated {
            degree,
            fraction_bits,
            start_sign,
            end_sign,
            first_open_sign,
            roots,
        } => {
            println!(
                "CLOCK {degree} {fraction_bits} {start_sign} {end_sign} {first_open_sign} {}",
                roots.len()
            );
            for r in roots {
                println!("ROOT {} {} {}", r.lower, r.upper, r.multiplicity);
            }
        }
    }
    Ok(())
}
