//! Whole-time triangular support certificate for the registered S20 face.
#[path = "support/kinetic_fixture.rs"]
mod kinetic_fixture;
#[path = "support/kinetic_words.rs"]
mod kinetic_words;
use kinetic_words::Result;
use moving_mesh::three_d::{
    Image3,
    kinetic::contact::{KineticCellPath3, OwnerConstraint3, predicates::KineticPredicate3},
};
use std::io::{self, Write};

const BITS: u8 = 48;

fn write_coefficients(out: &mut impl Write, p: &KineticPredicate3) -> Result<()> {
    for (sign, exp, limbs) in p.coefficients() {
        write!(out, " {sign}:{exp}:")?;
        if let Some((hi, rest)) = limbs.split_last() {
            write!(out, "{hi:x}")?;
            for w in rest.iter().rev() {
                write!(out, "{w:08x}")?;
            }
        } else {
            write!(out, "0")?;
        }
    }
    writeln!(out)?;
    Ok(())
}

fn main() -> Result<()> {
    let f = kinetic_fixture::read(&mut std::env::args().skip(1))?;
    let mut out = io::BufWriter::new(io::stdout().lock());
    let [d, e] = [3, 4].map(|i| f.sites[i].id);
    let key = |id| OwnerConstraint3::Neighbour(id, Image3::ZERO);
    let sides = [0, 1, 2].map(|i| key(f.sites[i].id));
    let mut core = Vec::with_capacity(2);
    for (owner, peer) in [(d, e), (e, d)] {
        let path = KineticCellPath3::new(
            f.domain,
            [0.; 3],
            &f.sites,
            &f.velocities,
            owner,
            f.dt,
            100_000,
        )?;
        let planes = path.predicate_rows(1.)?;
        let cert = planes.transient_triangle(key(peer), sides, BITS)?;
        writeln!(
            out,
            "OWNER {} {} {} {}",
            owner.entity(),
            planes.constraints().len(),
            cert.determinant_sign,
            cert.guard_checks
        )?;
        write!(out, "ROOTS {BITS}")?;
        for r in cert.roots {
            write!(out, " {} {} {}", r.lower, r.upper, r.multiplicity)?;
        }
        writeln!(out)?;
        write!(out, "CORE")?;
        write_coefficients(&mut out, &cert.contact_polynomial)?;
        for (i, basis) in cert.vertices.iter().enumerate() {
            writeln!(out, "VERTEX {i}")?;
            for (name, p) in ["DELTA", "NX", "NY", "NZ"]
                .into_iter()
                .zip(std::iter::once(&basis.determinant).chain(&basis.numerators))
            {
                write!(out, "{name}")?;
                write_coefficients(&mut out, p)?;
            }
            for k in planes.constraints() {
                match k {
                    OwnerConstraint3::Wall(w) => write!(out, "W {}", w.0)?,
                    OwnerConstraint3::Neighbour(id, img) => write!(
                        out,
                        "P {} {} {} {}",
                        id.entity(),
                        img.0[0],
                        img.0[1],
                        img.0[2]
                    )?,
                }
                write_coefficients(&mut out, &basis.slack(k)?)?;
            }
        }
        core.push(cert.contact_polynomial);
    }
    for i in 0..2 {
        let a = core[0].sign_at_root(&core[1], i, BITS)?;
        let b = core[1].sign_at_root(&core[0], i, BITS)?;
        if a != 0 || b != 0 {
            return Err("owner charts disagree at an algebraic root".into());
        }
        writeln!(out, "MATCH {i} {a} {b}")?;
    }
    Ok(out.flush()?)
}
