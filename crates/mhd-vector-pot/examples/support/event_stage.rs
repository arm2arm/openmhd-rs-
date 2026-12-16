//! Inspect a materialized S20 stage through the production mesh and curl operators.
use super::words;
use mhd_vector_pot::{
    moving3::{PeriodicMhd3, Result},
    operators3::{MovingSharedFaceCurl3, SharedFaceCurl3},
};
use moving_mesh::three_d::{
    FaceKey3, HalfSpaceOracle3, PrescribedPolygonRates3, Vec3,
    fit::FitOrder3,
    kinetic::{clock::DyadicClock3, frozen_periodic_cloud3},
    operator_mesh::{CellId, OperatorMesh3},
};
use std::{collections::BTreeMap, io::Write};

pub fn inspect(
    out: &mut impl Write,
    initial: &PeriodicMhd3,
    velocity: &BTreeMap<CellId, Vec3>,
    duration: f64,
    tick: u32,
) -> Result<()> {
    let clock = DyadicClock3::new(initial.time(), duration, 1.)?;
    let stage = clock.stage(tick)?;
    let base = initial.geometry();
    let sites = frozen_periodic_cloud3(base, velocity, stage.elapsed_arg)?;
    write!(
        out,
        "INSPECT {} {tick} {}",
        clock.fraction_bits(),
        sites.len()
    )?;
    words(out, [duration, stage.elapsed_arg, stage.time_arg])?;
    for site in &sites {
        let [x, y, z] = site.winding.0;
        write!(out, "SITE {} {x} {y} {z}", site.id.entity())?;
        words(out, site.position)?;
    }
    let domain = base.domain();
    let support = match HalfSpaceOracle3::try_supported_product(domain, &sites)? {
        Some(product) => product,
        None => HalfSpaceOracle3::build_supported_periodic(domain, &sites)?,
    };
    let geometry = support.geometry();
    writeln!(
        out,
        "GEOMETRY {} {}",
        geometry.cells().len(),
        geometry.faces().len()
    )?;
    for face in geometry.faces() {
        let FaceKey3::Interior { lo, hi, hi_image } = face.key else {
            return Err("boundary face in periodic diagnostic".into());
        };
        let [x, y, z] = hi_image.0;
        write!(
            out,
            "METRIC {} {} {x} {y} {z} {}",
            lo.entity(),
            hi.entity(),
            face.polygon.len()
        )?;
        words(
            out,
            [face.area]
                .into_iter()
                .chain(face.normal)
                .chain(face.centroid_offset)
                .chain(face.covariance()?.into_iter().flatten())
                .chain(face.polygon.iter().flatten().copied()),
        )?;
    }
    out.flush()?;
    let rates = PrescribedPolygonRates3::build(&support, velocity)
        .map_err(|e| format!("prescribed polygon rates at tick {tick}: {e}"))?;
    writeln!(out, "CHECK polygon_rates")?;
    let mesh = OperatorMesh3::from_validated(geometry)
        .map_err(|e| format!("operator mesh at tick {tick}: {e}"))?;
    writeln!(out, "CHECK operator_mesh")?;
    for (i, cell) in geometry.cells().iter().enumerate() {
        mesh.fit(i, FitOrder3::Quadratic).map_err(|e| {
            format!(
                "quadratic fit for {} at tick {tick}: {e}",
                cell.generator.id.entity()
            )
        })?;
    }
    writeln!(out, "CHECK quadratic_fits")?;
    SharedFaceCurl3::from_validated(geometry)
        .map_err(|e| format!("shared-face curl at tick {tick}: {e}"))?;
    writeln!(out, "CHECK shared_face_curl")?;
    MovingSharedFaceCurl3::assemble(&support, &rates)
        .map_err(|e| format!("moving shared-face curl at tick {tick}: {e}"))?;
    writeln!(out, "CHECK moving_shared_face_curl")?;
    out.flush()?;
    Ok(())
}
