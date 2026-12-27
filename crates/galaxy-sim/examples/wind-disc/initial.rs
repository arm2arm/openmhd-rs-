//! Bind the registered magnetic input to the exact hydro sample.
//! Materializing this field never advances or rewrites a hydro checkpoint.

use super::{Galaxy, Result, SEED, Stars, System, Wind, galaxy};
use galaxy_sim::{
    magnetic::{Toroidal, tesla},
    system::ENERGY,
    voronoi::Domain,
};
use sha2::{Digest, Sha256};
use std::{fs, io::Write, path::Path};

const THERMAL: &str = "f5dd7f742abca5a2f339a8bab38c66b38607c181af13e93f94365c4eb9ec689a";
const KINETIC: &str = "330de79cdb9d975397e8a4833d0c9b526176bbf1d5cd1d0e6b60f62af72a8de4";

pub(super) fn prepare(case: &str, from: &Path, to: &Path) -> Result<()> {
    let (expected, model) = match case {
        "thermal" => (THERMAL, None),
        "kinetic" => (KINETIC, Some(Wind::new(0.25, 2.0)?)),
        _ => return Err("unknown feedback prescription".into()),
    };
    let bytes = fs::read(from)?;
    let digest = Sha256::digest(&bytes);
    if format!("{digest:x}") != expected {
        return Err("expected the registered fivefold frame zero for this feedback".into());
    }
    let mass = Galaxy::barred().gas_mass / galaxy::counts(5).gas as f64;
    let stars = Stars::with_wind(SEED, mass, model)?;
    let s = System::from_bytes(&bytes, Some(stars))?;
    if s.gas.domain != Domain::cube(500.0, false)
        || s.settings.cell_mass != mass
        || s.gas.len() != 227_521
        || s.bodies().len() != 1_275_000
        || s.to_bytes() != bytes
    {
        return Err("fivefold gas, particle or restart mismatch".into());
    }
    let (radius, height, peak) = (9.0_f64, 0.125_f64, 0.1_f64);
    let seed = Toroidal::new(radius, height, peak)?;
    let (samples, stats) = seed.sample(&s)?;
    let measured = stats.peak * tesla() / 1e-10;
    println!("input_sha256 {digest:x}");
    println!("field_cells {}", stats.field_cells);
    println!("analytic_peak_uG {measured:.15e}");
    println!("analytic_energy_J {:.15e}", stats.energy * ENERGY);
    println!("max_magnetic_over_gas {:.15e}", stats.max_pressure_ratio);
    println!(
        "ambient_max_magnetic_over_gas {:.15e}",
        stats.ambient_pressure_ratio
    );
    println!("max_alfven_km_s {:.15e}", stats.max_alfven);
    if (measured / peak - 1.0).abs() > 0.01 {
        return Err("analytic field peak is undersampled".into());
    }
    // The evolving solver will need a separate versioned checkpoint. This
    // file only carries A and phi at the epoch of the named hydro input.
    let mut buffer = b"MWseed01".to_vec();
    buffer.extend(digest);
    for value in [radius, height, peak, tesla()] {
        buffer.extend(value.to_le_bytes());
    }
    buffer.extend((samples.len() as u64).to_le_bytes());
    let start = buffer.len();
    for sample in samples {
        let id = sample.id.entity();
        buffer.extend(id.namespace().to_le_bytes());
        buffer.extend(id.counter().to_le_bytes());
        for v in sample.a.into_iter().chain([sample.phi]) {
            buffer.extend(v.to_le_bytes());
        }
    }
    println!("field_sha256 {:x}", Sha256::digest(&buffer[start..]));
    buffer.extend(Sha256::digest(&buffer));
    let mut out = fs::File::create_new(to)?;
    out.write_all(&buffer)?;
    out.sync_all()?;
    if stats.max_pressure_ratio >= 1.0 || stats.ambient_pressure_ratio != 0.0 {
        return Err("local magnetic pressure requires equilibrium review".into());
    }
    println!("INITIAL DATA ONLY");
    Ok(())
}
