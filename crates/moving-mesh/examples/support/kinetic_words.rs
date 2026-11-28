use galaxy_types::{CellId, EntityId};
use moving_mesh::three_d::{Generator3, Image3, Vec3};

pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error>>;

pub fn token(args: &mut impl Iterator<Item = String>) -> Result<String> {
    args.next().ok_or_else(|| "truncated linear path".into())
}
pub fn word(args: &mut impl Iterator<Item = String>) -> Result<f64> {
    let w = token(args)?;
    if w.len() != 16 || !w.bytes().all(|c| c.is_ascii_hexdigit()) {
        return Err("expected a 16-digit binary64 word".into());
    }
    Ok(f64::from_bits(u64::from_str_radix(&w, 16)?))
}
pub fn vector(args: &mut impl Iterator<Item = String>) -> Result<Vec3> {
    Ok([word(args)?, word(args)?, word(args)?])
}
pub fn generator(args: &mut impl Iterator<Item = String>) -> Result<(Generator3, Vec3)> {
    let id = CellId::new(token(args)?.parse::<EntityId>()?);
    let position = vector(args)?;
    let velocity = vector(args)?;
    let winding = Image3([
        token(args)?.parse()?,
        token(args)?.parse()?,
        token(args)?.parse()?,
    ]);
    Ok((
        Generator3 {
            id,
            position,
            winding,
        },
        velocity,
    ))
}
