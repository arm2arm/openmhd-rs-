//! Probe the registered S20 DE face at clock times derived from the circuit
//! alone. Emit both owner charts of the exact trajectory, rounded stage cloud
//! and backend polygon. A backend rejection is retained for the final comparison.
#[path = "support/kinetic_words.rs"]
mod kinetic_words;
use kinetic_words::{Result, generator, token, vector, word};
use moving_mesh::three_d::{
    Boundary3, Domain3, Generator3, HalfSpaceOracle3, Image3, ValidatedGeometry3, Vec3,
    kinetic::{
        CircuitRoots3, DyadicRoot3, circumsphere_events3,
        contact::{KineticCellPath3, OwnerConstraint3},
    },
};
use std::io::{self, Write};

const ROOT_BITS: u8 = 48;
const CLOCK_BITS: u8 = 20;
const RAW_LIMIT: usize = 100_000;

fn knots(roots: &[DyadicRoot3]) -> Result<[u64; 7]> {
    let [a, b] = roots else {
        return Err("expected two roots".into());
    };
    let scale = 1_u64 << (ROOT_BITS - CLOCK_BITS);
    if a.multiplicity != 1
        || b.multiplicity != 1
        || a.lower == 0
        || a.upper >= b.lower
        || b.upper >= (1_u64 << ROOT_BITS)
    {
        return Err("expected distinct interior simple roots".into());
    }
    let mut nodes = [
        0,
        (a.lower - 1) / scale,
        0,
        0,
        0,
        b.upper / scale + 1,
        1 << CLOCK_BITS,
    ];
    for q in 1..=3_u64 {
        let denominator = 4 * scale;
        // For ties choose the earlier node. Both conservative ends of the
        // rational bound must certify the same nearest node.
        let nearest = |x: u64, y: u64| ((4 - q) * x + q * y + (denominator - 1) / 2) / denominator;
        let k = nearest(a.lower, b.lower);
        if k != nearest(a.upper, b.upper) || k * scale <= a.upper || k * scale >= b.lower {
            return Err("quarter position unresolved on the dyadic clock".into());
        }
        nodes[1 + q as usize] = k;
    }
    if nodes.windows(2).any(|p| p[0] >= p[1]) {
        return Err("unresolved contact clock".into());
    }
    Ok(nodes)
}

fn write_exact(
    out: &mut impl Write,
    mode: &str,
    g: &[Generator3],
    cells: &[KineticCellPath3],
    tag: u64,
    bits: u8,
) -> Result<()> {
    for (i, path) in cells.iter().enumerate() {
        let owner = g[3 + i];
        let other = g[4 - i];
        let f = path
            .at(tag, bits)?
            .contact(OwnerConstraint3::Neighbour(other.id, Image3::ZERO))?;
        writeln!(out, "{mode} {} {}", owner.id.entity(), f.vertices().len())?;
        for v in f.vertices() {
            write!(out, "V")?;
            for (sign, exp, limbs) in v.components() {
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
        }
    }
    Ok(())
}

fn paths(d: Domain3, g: &[Generator3], v: &[Vec3], dt: f64) -> Result<Vec<KineticCellPath3>> {
    [g[3].id, g[4].id]
        .into_iter()
        .map(|owner| {
            Ok(KineticCellPath3::new(
                d, [0.; 3], g, v, owner, dt, RAW_LIMIT,
            )?)
        })
        .collect()
}

fn write_backend(out: &mut impl Write, g: &[Generator3], mesh: &ValidatedGeometry3) -> Result<()> {
    writeln!(
        out,
        "BACKEND OK {} {}",
        mesh.cells().len(),
        mesh.faces().len()
    )?;
    for (owner, other) in [(g[3], g[4]), (g[4], g[3])] {
        let c = mesh.cell(mesh.cell_by_id(owner.id).ok_or("missing backend owner")?)?;
        let mut incident = c
            .incidences
            .iter()
            .filter(|i| i.neighbour == Some((other.id, Image3::ZERO)));
        let Some(inc) = incident.next() else {
            writeln!(out, "METRIC {} 0", owner.id.entity())?;
            continue;
        };
        if incident.next().is_some() {
            return Err("duplicate backend incidence".into());
        }
        let face = &mesh.faces()[inc.face as usize];
        write!(
            out,
            "METRIC {} {} {:016x}",
            owner.id.entity(),
            face.polygon.len(),
            face.area.to_bits()
        )?;
        for x in face.normal {
            write!(out, " {:016x}", (x * f64::from(inc.sign)).to_bits())?;
        }
        writeln!(out)?;
        for offset in 0..face.polygon.len() {
            let k = if inc.sign > 0 {
                offset
            } else {
                face.polygon.len() - 1 - offset
            };
            write!(out, "P")?;
            for (x, shift) in face.polygon[k].iter().zip(inc.chart_translation) {
                write!(out, " {:016x}", (x + shift).to_bits())?;
            }
            writeln!(out)?;
        }
    }
    Ok(())
}

fn main() -> Result<()> {
    let mut args = std::env::args().skip(1);
    let boundary = match token(&mut args)?.as_str() {
        "bounded" => Boundary3::Bounded,
        "periodic" => Boundary3::Periodic,
        _ => return Err("unknown boundary".into()),
    };
    let dt = word(&mut args)?;
    let domain = Domain3 {
        anchor: vector(&mut args)?,
        width: vector(&mut args)?,
        boundary,
    };
    let n: usize = token(&mut args)?.parse()?;
    if n != 69 || domain.anchor != [0.; 3] || domain.width != [1.; 3] {
        return Err("expected the 69-site unit-box family".into());
    }
    let mut entries = Vec::with_capacity(n);
    for _ in 0..n {
        entries.push(generator(&mut args)?);
    }
    if args.next().is_some() {
        return Err("trailing input".into());
    }
    let (g, v): (Vec<_>, Vec<_>) = entries.into_iter().unzip();
    if g.iter().any(|site| site.winding != Image3::ZERO) {
        return Err("fixture has a nonzero initial lift".into());
    }
    let roots = match circumsphere_events3(
        g[..5].try_into()?,
        v[..5].try_into()?,
        domain.width,
        dt,
        ROOT_BITS,
    )? {
        CircuitRoots3::Isolated { roots, .. } => roots,
        CircuitRoots3::Persistent => return Err("persistent circuit".into()),
    };
    let nodes = knots(&roots)?;
    let original = paths(domain, &g, &v, dt)?;
    let zeros = vec![[0.; 3]; n];
    let mut out = io::BufWriter::new(io::stdout().lock());
    writeln!(
        out,
        "CLOCK {ROOT_BITS} {CLOCK_BITS} {} {} {} {}",
        roots[0].lower, roots[0].upper, roots[1].lower, roots[1].upper
    )?;
    for tag in nodes {
        // Every 20-bit tag is exactly representable. The two stage drift
        // operations below round individually; the original path is retained.
        let elapsed = dt * ((tag as f64) / ((1_u64 << CLOCK_BITS) as f64));
        writeln!(out, "NODE {tag} {:016x}", elapsed.to_bits())?;
        let mut cloud = g.clone();
        for (s, velocity) in cloud.iter_mut().zip(&v) {
            write!(out, "SITE {}", s.id.entity())?;
            for (x, w) in s.position.iter_mut().zip(velocity) {
                let delta = w * elapsed;
                *x += delta;
                if !(*x > 0. && *x < 1.) {
                    return Err("fixture requires a recentered stage cloud".into());
                }
                write!(out, " {:016x}", x.to_bits())?;
            }
            writeln!(out)?;
        }
        write_exact(&mut out, "TARGET", &g, &original, tag, CLOCK_BITS)?;
        let rounded = paths(domain, &cloud, &zeros, dt)?;
        write_exact(&mut out, "CLOUD", &cloud, &rounded, 0, 0)?;
        match HalfSpaceOracle3::build_motion_epoch(domain, &cloud) {
            Ok(mesh) => write_backend(&mut out, &cloud, &mesh)?,
            Err(e) => writeln!(out, "BACKEND ERROR {e:?}")?,
        }
    }
    out.flush()?;
    Ok(())
}
