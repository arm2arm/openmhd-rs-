//! Read five affine periodic-image trajectories as exact hexadecimal binary64 words.
use galaxy_types::{CellId, EntityId};
use moving_mesh::three_d::{
    Generator3, Image3, Vec3,
    kinetic::{CircuitRoots3, circumsphere_events3},
};
type Result<T> = std::result::Result<T, Box<dyn std::error::Error>>;

fn token(args: &mut impl Iterator<Item = String>) -> Result<String> {
    args.next()
        .ok_or_else(|| "truncated kinetic circuit".into())
}
fn word(args: &mut impl Iterator<Item = String>) -> Result<f64> {
    let w = token(args)?;
    if w.len() != 16 || !w.bytes().all(|c| c.is_ascii_hexdigit()) {
        return Err("expected a 16-digit binary64 word".into());
    }
    Ok(f64::from_bits(u64::from_str_radix(&w, 16)?))
}
fn vector(args: &mut impl Iterator<Item = String>) -> Result<Vec3> {
    Ok([word(args)?, word(args)?, word(args)?])
}

fn main() -> Result<()> {
    let mut args = std::env::args().skip(1);
    let bits = token(&mut args)?.parse()?;
    let dt = word(&mut args)?;
    let width = vector(&mut args)?;
    let mut sites = Vec::with_capacity(5);
    let mut velocities = Vec::with_capacity(5);
    for _ in 0..5 {
        let id = CellId::new(token(&mut args)?.parse::<EntityId>()?);
        let position = vector(&mut args)?;
        velocities.push(vector(&mut args)?);
        let winding = Image3([
            token(&mut args)?.parse()?,
            token(&mut args)?.parse()?,
            token(&mut args)?.parse()?,
        ]);
        sites.push(Generator3 {
            id,
            position,
            winding,
        });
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
