//! Registered M01 prescribed-motion measurements and the smooth M02 swept-volume test.
use mhd_io::Encoder;
use mhd_vector_pot::moving3::Result;
use moving_mesh::three_d::{fit::SampleKey3, operator_mesh::CellId, *};
use std::collections::BTreeMap;
use std::fs::OpenOptions;
use std::io::{BufWriter, Write};

#[path = "motion_gates/rates.rs"]
mod rates;
#[path = "motion_gates/shear.rs"]
mod shear;

type Velocities = BTreeMap<CellId, Vec3>;
const RIGID: Vec3 = [2., -1., 0.5];

fn sites(n: usize, product: bool) -> Vec<Generator3> {
    (0..n.pow(3))
        .map(|i| {
            let indices = [i % n, (i / n) % n, i / (n * n)];
            let position = std::array::from_fn(|axis| {
                let j = indices[axis];
                let shift = if product {
                    (((3 * j + axis + 1) % 5) as f64 - 2.) / 32.
                } else {
                    0.
                };
                (j as f64 + 0.5 + shift) / n as f64
            });
            Generator3 {
                id: SampleKey3::from_words(0x4d3032, i as u64, Image3::ZERO).owner,
                position,
                winding: Image3::ZERO,
            }
        })
        .collect()
}

fn domain(boundary: Boundary3) -> Domain3 {
    Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary,
    }
}

/// Each timestep family samples the same material trajectory from the original epoch.
fn rebuild(
    initial: &ValidatedGeometry3,
    speeds: &Velocities,
    time: f64,
) -> Result<ValidatedGeometry3> {
    let reversed;
    let velocities = if time < 0. {
        reversed = speeds.iter().map(|(&id, w)| (id, w.map(|x| -x))).collect();
        &reversed
    } else {
        speeds
    };
    let endpoints = generator_endpoints3(initial, velocities, time.abs())?;
    Ok(HalfSpaceOracle3::build_motion_epoch(
        initial.domain(),
        &endpoints,
    )?)
}

fn face_key(out: &mut Encoder, key: FaceKey3) -> Result<()> {
    match key {
        FaceKey3::Interior { lo, hi, hi_image } => {
            out.boolean(true);
            out.u64(lo.entity().counter());
            out.u64(hi.entity().counter());
            for v in hi_image.0 {
                out.i32(i32::try_from(v)?);
            }
        }
        FaceKey3::Boundary { cell, patch } => {
            out.boolean(false);
            out.u64(cell.entity().counter());
            out.u64(u64::from(patch.0));
        }
    }
    Ok(())
}

fn run(args: &[String]) -> Result<()> {
    let (path, selection) = args
        .split_last()
        .ok_or("expected mode, resolution, parameters, output path")?;
    let resolution: usize = selection.get(1).ok_or("missing resolution")?.parse()?;
    if !matches!(resolution, 4 | 8) {
        return Err("registered resolutions are 4 and 8".into());
    }
    let mut output = BufWriter::new(OpenOptions::new().write(true).create_new(true).open(path)?);
    match selection {
        [mode, _, family]
            if mode == "rigid" && matches!(family.as_str(), "regular" | "product") =>
        {
            rates::motion(
                resolution,
                family == "product",
                Boundary3::Periodic,
                None,
                &mut output,
            )?;
        }
        [mode, _, boundary, level] if mode == "rates" => {
            let boundary = match boundary.as_str() {
                "periodic" => Boundary3::Periodic,
                "bounded" => Boundary3::Bounded,
                _ => return Err("unknown boundary".into()),
            };
            let denom: u32 = level.parse()?;
            if !matches!(denom, 256 | 512 | 1024 | 2048) {
                return Err("unregistered difference interval".into());
            }
            rates::motion(resolution, true, boundary, Some(denom), &mut output)?;
        }
        [mode, _, steps] if mode == "shear" => {
            let steps = steps.parse()?;
            if !matches!(steps, 10 | 20 | 40) {
                return Err("unregistered shear step count".into());
            }
            shear::evolve(resolution, steps, &mut output)?;
        }
        _ => return Err(
            "expected rigid N regular|product, rates N periodic|bounded DENOM, or shear N STEPS"
                .into(),
        ),
    }
    output.flush()?;
    Ok(())
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    moving_mesh::parallel::with_threads(1, || run(&args))??;
    Ok(())
}
