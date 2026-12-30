//! Passive quadrature and particle-load measurements on one full TreePM step.
use super::*;
use cosmology::{ShortCross, VolumeCic};

const SLAB_RESERVE: usize = 2_000_000;

fn fixture(args: &[&str]) -> Result<Case> {
    let [n @ ("3" | "6"), d @ ("3" | "15")] = args else {
        return Err("expected short-probe NX ND with NX=3,6 and ND=3,15".into());
    };
    let mut case = Case::parse(&["tree", "guide", n, "4"])?;
    case.nd = d.parse()?;
    Ok(case)
}

fn remaining(field: usize, search: usize) -> Result<usize> {
    WORK_LIMIT
        .checked_sub(SLAB_RESERVE)
        .and_then(|n| n.checked_sub(field))
        .and_then(|n| n.checked_sub(search))
        .ok_or("short probe budget".into())
}

pub(super) fn inspect(
    map: &VolumeCic<'_>,
    gas: &PeriodicMhd3,
    dm: &[Point],
    case: Case,
    masses: &[f64],
    field: &VolumeTreePm,
    text: &mut String,
) -> Result<ShortCross> {
    let geometry = gas.geometry();
    let search = masses.len() + dm.len() + 27 * masses.len() * dm.len();
    let left = remaining(field.evaluations, search)?;
    let base = map.short_cross(geometry, masses, dm, 1., 0, left)?;
    let left = left - base.evaluations;
    // At fixed geometry doubling both nested rules uses at most four
    // times the nodes. Let the kernel enforce the remaining budget too.
    let refined = if search + 4 * base.evaluations <= left {
        Some(map.short_cross(geometry, masses, dm, 1., 1, left - search)?)
    } else {
        None
    };
    let extra = refined.as_ref().map_or(0, |r| search + r.evaluations);
    writeln!(
        text,
        "COST nodes={} field={} search={} replay={} extra={} reserve={}",
        map.node_bound(),
        field.evaluations,
        search,
        base.evaluations,
        extra,
        SLAB_RESERVE
    )?;
    let mut fixed = Vec::new();
    for d in [3, 15] {
        let points = State::point_seed(case.setup, d)?;
        let p = map.interactions(geometry, masses, &points, 1.)?;
        row(text, &format!("FIX d={d}"), "u", &[p.gas_particle])?;
        fixed.push(p.from_particles.gas);
    }
    if let Some(r) = &refined {
        row(text, "FINE", "u", &[r.energy])?;
    }
    for (i, c) in geometry.cells().iter().enumerate() {
        let x = c.generator.position[0] + c.centroid_offset[0];
        let [vx, vy, vz] = gas.primitives()[i].velocity;
        let [gx, gy, gz] = field.acceleration.gas[i];
        let mut values = vec![
            x,
            9. * c.volume,
            masses[i],
            vx,
            vy,
            vz,
            gx,
            gy,
            gz,
            base.acceleration.gas[i][0],
            fixed[0][i][0],
            fixed[1][i][0],
        ];
        let mut keys = "x width mass vx vy vz gx gy gz sx lx3 lx15";
        if let Some(r) = &refined {
            values.push(r.acceleration.gas[i][0]);
            keys = "x width mass vx vy vz gx gy gz sx lx3 lx15 fine";
        }
        row(text, &format!("GAS id={i}"), keys, &values)?;
    }
    for (i, p) in dm.iter().enumerate() {
        let [vx, vy, vz] = p.canonical_momentum();
        let [gx, gy, gz] = field.acceleration.particles[i];
        let mut values = vec![
            p.position()[0],
            p.mass(),
            vx,
            vy,
            vz,
            gx,
            gy,
            gz,
            base.acceleration.particles[i][0],
        ];
        let mut keys = "x mass vx vy vz gx gy gz sx";
        if let Some(r) = &refined {
            values.push(r.acceleration.particles[i][0]);
            keys = "x mass vx vy vz gx gy gz sx fine";
        }
        row(text, &format!("DM id={i}"), keys, &values)?;
    }
    Ok(base)
}

pub(crate) fn run(args: &[&str]) -> Result<()> {
    let case = fixture(args)?;
    let start = Instant::now();
    let pm = ParticleMesh::gaussian_split(case.setup.pm, 1., SOFTENING)?;
    let mut run = Run::new(case)?;
    println!(
        "PROBE n={} d={} tag={}",
        case.nx,
        case.nd,
        digest(&run.gas.checkpoint_bytes(b"")?)
    );
    let mut initial = String::new();
    run.observe(&mut initial)?;
    print!("{initial}");
    print!("{}", run.advance_record(&pm, Trace::Short)?);
    println!(
        "END final={} rss={} seconds={:.6}",
        digest(&run.save()?),
        peak_kib()?,
        start.elapsed().as_secs_f64()
    );
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn short_scope() -> Result<()> {
        for args in [["3", "3"], ["6", "15"]] {
            let c = fixture(&args)?;
            assert!(c.tree && !c.gauge && !c.zero && c.setup.steps == 4 && c.setup.pm == 30);
        }
        for args in [["12", "3"], ["6", "6"], ["24", "15"]] {
            assert!(fixture(&args).is_err());
        }
        assert!(remaining(WORK_LIMIT - SLAB_RESERVE, 1).is_err());
        assert_eq!(remaining(WORK_LIMIT - SLAB_RESERVE - 50, 25)?, 25);
        Ok(())
    }

    #[test]
    fn common_grid() -> Result<()> {
        let a = Run::new(fixture(&["6", "3"])?)?;
        let b = Run::new(fixture(&["6", "15"])?)?;
        assert_eq!(a.gas.checkpoint_bytes(b"")?, b.gas.checkpoint_bytes(b"")?);
        assert!(Run::restore(a.case, &b.save()?).is_err());
        for (i, p) in a.points.iter().enumerate() {
            assert_eq!(p.position(), b.points[i * 5].position());
        }
        Ok(())
    }
}
