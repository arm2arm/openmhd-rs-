//! Passive companion to inclined-tube. See benchmarks/m2/inclined-tube/transport.
use mhd_vector_pot::{
    moving3::{
        Result,
        kinematic::{KinematicDonor3, KinematicStage3, PrescribedFlow3},
    },
    operators3::{SharedFaceCurl3, independent_divergence},
};
use moving_mesh::three_d::{
    Boundary3, Domain3, Generator3, HalfSpaceOracle3, Image3, Vec3, fit::FitOrder3,
    operator_mesh::CellId,
};
use std::io::{self, Write};

const FLOW: Vec3 = [1., 1., 2.];
const BOX: Domain3 = Domain3 {
    anchor: [0.; 3],
    width: [1., 1., 2.],
    boundary: Boundary3::Periodic,
};

fn potential([x, y, z]: Vec3) -> Vec3 {
    let phase = x + 0.5 * z;
    let xp = 2. * (phase - phase.round()) / 5_f64.sqrt();
    let radius = xp.hypot(y - y.round());
    let a = 1e-3 * (0.3 - radius).max(0.) / 5_f64.sqrt();
    [-a, 0., 2. * a]
}

fn initialize(n: u32, motion: &str) -> Result<(KinematicStage3, Vec<Vec3>)> {
    let (mesh, velocity) = match motion {
        "fixed" => ([0.; 3], FLOW),
        "boost" => ([2., -1., 0.5], [3., 0., 2.5]),
        "comoving" => (FLOW, FLOW),
        _ => return Err("select fixed, boost or comoving".into()),
    };
    let sites = (0..2 * n.pow(3))
        .map(|i| {
            let entity = format!("{:016x}{i:016x}", 609_u64).parse()?;
            Ok(Generator3 {
                id: CellId::new(entity),
                position: [i % n, (i / n) % n, i / (n * n)]
                    .map(|j| (f64::from(j) + 0.5) / f64::from(n)),
                winding: Image3::ZERO,
            })
        })
        .collect::<Result<Vec<_>>>()?;
    let product = HalfSpaceOracle3::try_supported_product(BOX, &sites)?
        .ok_or("expected a supported Cartesian product")?;
    let g = product.geometry();
    let curl = SharedFaceCurl3::from_validated(g)?;
    let cells = curl.mesh().cells();
    if cells.len() != sites.len()
        || g.cells().len() != sites.len()
        || curl.mesh().faces().len() != 3 * sites.len()
    {
        return Err("incomplete periodic grid".into());
    }
    let mut a = Vec::with_capacity(sites.len());
    for ((c, cell), site) in cells.iter().zip(g.cells()).zip(&sites) {
        if c.id != site.id
            || cell.generator.id != site.id
            || cell.volume != f64::from(n).powi(-3)
            || cell.centroid_offset != [0.; 3]
        {
            return Err("expected ordered cubic Voronoi cells".into());
        }
        a.push(potential(cell.generator.position));
    }
    // Rigid translations leave the relative geometry and face metrics unchanged.
    let speeds: Vec<_> = cells.iter().map(|c| (c.id, mesh)).collect();
    drop(product);
    let flow = PrescribedFlow3 {
        velocity,
        reference_velocity: velocity,
        mean_field: [0.; 3],
    };
    let stage =
        KinematicStage3::from_curl(curl, &speeds, flow)?.with_donor(KinematicDonor3::WideQuadratic);
    Ok((stage, a))
}

fn snapshot(out: &mut impl Write, stage: &KinematicStage3, a: &[Vec3], step: u32) -> Result<()> {
    let mesh = stage.mesh();
    let b = stage.magnetic(a)?;
    let fits = (0..a.len())
        .map(|i| mesh.fit(i, FitOrder3::Linear))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let div = independent_divergence(mesh, &b, &fits)?;
    out.write_all(&u64::from(step).to_le_bytes())?;
    for (i, (a, b)) in a.iter().zip(&b).enumerate() {
        let d = [div.cell_ls[i], div.face_mean[i], div.face_limited[i]];
        for value in a.iter().chain(b).chain(&d) {
            if !value.is_finite() {
                return Err("nonfinite state".into());
            }
            out.write_all(&value.to_le_bytes())?;
        }
    }
    Ok(())
}

fn run(stop: &str, n: u32, motion: &str, factor: u32) -> Result<()> {
    if !matches!(n, 16 | 32 | 64) {
        return Err("unregistered grid".into());
    }
    let steps = match (stop, motion, factor) {
        ("seed", "fixed", 1) => 0,
        ("short", _, 1) | ("short", "fixed", 2) => 4 * n * factor,
        ("full", "fixed", 1) if n <= 32 => 64 * n,
        _ => return Err("unregistered clock or endpoint".into()),
    };
    let (stage, mut a) = initialize(n, motion)?;
    let dt = 1. / f64::from(64 * n * factor);
    let mut out = io::BufWriter::new(io::stdout().lock());
    writeln!(out, "TUBE_A1 {n} {motion} {factor} {stop}")?;
    snapshot(&mut out, &stage, &a, 0)?;
    for step in 1..=steps {
        let next = stage.heun_step(&stage, &a, dt)?;
        if next.gauge_increment != [0.; 3] {
            return Err("unexpected gauge source".into());
        }
        a = next.potential;
        if step == 4 * n * factor || step == steps {
            snapshot(&mut out, &stage, &a, step)?;
        }
    }
    out.flush()?;
    Ok(())
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [stop, n, motion, factor, threads] = args.as_slice() else {
        return Err(
            "usage: inclined-transport seed|short|full N fixed|comoving|boost 1|2 threads".into(),
        );
    };
    moving_mesh::parallel::with_threads(threads.parse()?, || {
        run(stop, n.parse()?, motion, factor.parse()?)
    })?
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn periods() {
        let p = [0.125, 0.0625, 0.25];
        let a = potential(p);
        assert!(a[2] > 0.);
        for d in [
            FLOW,
            [0., 0., 2.],
            [0., 1., 0.],
            [1., 0., 0.],
            [-0.125, 0., 0.25],
        ] {
            assert_eq!(a, potential(std::array::from_fn(|k| p[k] + d[k])));
        }
    }
    #[test]
    fn comoving() -> Result<()> {
        let (s, a) = initialize(8, "comoving")?;
        let step = s.heun_step(&s, &a, 1. / 512.)?;
        assert_eq!(a, step.potential);
        assert_eq!(s.magnetic(&a)?, s.magnetic(&step.potential)?);
        Ok(())
    }
    #[test]
    fn boost() -> Result<()> {
        let (s, a) = initialize(8, "fixed")?;
        let (b, c) = initialize(8, "boost")?;
        let x = s.heun_step(&s, &a, 1. / 512.)?.potential;
        let y = b.heun_step(&b, &c, 1. / 512.)?.potential;
        assert_ne!(a, x);
        assert_eq!(x, y);
        assert_eq!(s.magnetic(&x)?, b.magnetic(&y)?);
        Ok(())
    }
    #[test]
    fn clock() -> Result<()> {
        let (s, a) = initialize(8, "fixed")?;
        let limit = s.timestep_limit();
        assert!(limit.is_finite() && limit > 0.);
        for dt in [0., -1., 2. * limit, f64::NAN] {
            assert!(s.heun_step(&s, &a, dt).is_err());
        }
        Ok(())
    }
}
