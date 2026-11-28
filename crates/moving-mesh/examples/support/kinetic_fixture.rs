//! The original 69-site unit-box words used by the DE transient-face cases.
use crate::kinetic_words::{Result, generator, token, vector, word};
use moving_mesh::three_d::{Boundary3, Domain3, Generator3, Image3, Vec3};

pub struct Fixture {
    pub domain: Domain3,
    pub dt: f64,
    pub sites: Vec<Generator3>,
    pub velocities: Vec<Vec3>,
}

pub fn read(args: &mut impl Iterator<Item = String>) -> Result<Fixture> {
    let boundary = match token(args)?.as_str() {
        "bounded" => Boundary3::Bounded,
        "periodic" => Boundary3::Periodic,
        _ => return Err("unknown boundary".into()),
    };
    let dt = word(args)?;
    let domain = Domain3 {
        anchor: vector(args)?,
        width: vector(args)?,
        boundary,
    };
    let n: usize = token(args)?.parse()?;
    if n != 69 || domain.anchor != [0.; 3] || domain.width != [1.; 3] {
        return Err("expected the 69-site unit-box family".into());
    }
    let mut entries = Vec::with_capacity(n);
    for _ in 0..n {
        entries.push(generator(args)?);
    }
    if args.next().is_some() {
        return Err("trailing input".into());
    }
    let (sites, velocities): (Vec<_>, Vec<_>) = entries.into_iter().unzip();
    if sites.iter().any(|site| site.winding != Image3::ZERO) {
        return Err("fixture has a nonzero initial lift".into());
    }
    Ok(Fixture {
        domain,
        dt,
        sites,
        velocities,
    })
}
