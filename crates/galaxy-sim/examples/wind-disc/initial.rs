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

pub(super) fn support(case: &str, from: &Path) -> Result<()> {
    let (s, digest) = load(case, from)?;
    let (samples, _) = Toroidal::new(9., 0.125, 0.1)?.sample(&s)?;
    print_support(&s, &samples, &digest).map(|_| ())
}

pub(super) fn print_support(
    s: &System,
    samples: &[galaxy_sim::magnetic::Potential],
    digest: &[u8; 32],
) -> Result<usize> {
    let rows = galaxy_sim::magnetic::resolution::support::survey(&s.gas, samples)?;
    let mut sha = Sha256::new();
    for (sample, row) in samples.iter().zip(&rows) {
        let id = sample.id.entity();
        sha.update(id.namespace().to_le_bytes());
        sha.update(id.counter().to_le_bytes());
        sha.update((row.count as u64).to_le_bytes());
    }
    println!("input_sha256 {}", hex(digest));
    println!("ordered_counts_sha256 {:x}", sha.finalize());
    for (ambient, name) in [(false, "disc"), (true, "ambient")] {
        let mut counts: Vec<_> = rows
            .iter()
            .filter(|r| r.ambient == ambient)
            .map(|r| r.count)
            .collect();
        counts.sort_unstable();
        let n = counts.len();
        if n == 0 {
            return Err("missing gas phase".into());
        }
        println!("{name}_cells {n}");
        println!("{name}_min {}", counts[0]);
        println!(
            "{name}_median {}",
            (counts[n / 2] + counts[(n - 1) / 2]) as f64 / 2.
        );
        println!("{name}_max {}", counts[n - 1]);
        println!(
            "{name}_over {}",
            counts.iter().filter(|x| **x > 256).count()
        );
    }
    let over = rows.iter().filter(|r| r.count > 256).count();
    let active = rows.iter().filter(|r| r.active && r.count > 256).count();
    let singular = rows.iter().filter(|r| r.singular).count();
    let opposite = rows.iter().filter(|r| r.opposite).count();
    let diameter = rows.iter().filter(|r| r.reach_h > 8.).count();
    let uncertain = rows
        .iter()
        .filter(|r| r.reach_h > 4. && r.reach_h <= 8.)
        .count();
    println!("overfull {over}\nactive_overfull {active}\nsingular_gradient {singular}");
    println!("opposite {opposite}\ndiameter_failed {diameter}\ndiameter_unresolved {uncertain}");
    if over + singular + opposite + diameter > 0 {
        return Err("FAIL necessary geometric conditions".into());
    }
    println!("NO CONFIRMED VIOLATION");
    Ok(uncertain)
}

pub(super) fn patch(layout: &str, gauge: &str, spacing: f64) -> Result<()> {
    let jitter = match layout {
        "regular" => false,
        "jitter" => true,
        _ => return Err("unknown patch layout".into()),
    };
    let radial = match gauge {
        "vertical" => false,
        "radial" => true,
        _ => return Err("unknown patch gauge".into()),
    };
    let result = galaxy_sim::magnetic::resolution::patch::probe(spacing, jitter, radial)?;
    println!("layout {layout}\ngauge {gauge}\nspacing_pc {spacing}");
    print_patch(&result);
    Ok(())
}

pub(super) fn layers(layout: &str, dx: f64, dz: f64) -> Result<()> {
    use galaxy_sim::magnetic::resolution::patch::{Layout, layers};
    let shape = match layout {
        "regular" => Layout::Regular,
        "columns" => Layout::Columns,
        "perturbed" => Layout::Perturbed,
        _ => return Err("unknown layer layout".into()),
    };
    println!("layout {layout}\nhorizontal_pc {dx}\nvertical_pc {dz}");
    match layers(dx, dz, shape) {
        Ok(row) => print_patch(&row),
        Err(reason) => {
            println!("REJECT {reason}");
            return Err(reason.into());
        }
    }
    Ok(())
}

fn print_patch(result: &galaxy_sim::magnetic::resolution::patch::ResultRow) {
    println!("cells {}\ncore {}", result.total, result.count);
    println!("vector_l1 {:.15e}", result.l1);
    println!(
        "energy_ratio {:.15e}",
        result.fit.energy / result.reference.energy
    );
    for (name, data) in [("analytic", &result.reference), ("fit", &result.fit)] {
        println!("{name}_peak_uG {:.15e}", data.peak * tesla() / 1e-10);
        for (k, key) in ["ls", "face"].into_iter().enumerate() {
            println!("{name}_{key}_l1 {:.15e}", data.divergence_l1[k]);
            println!("{name}_{key}_max {:.15e}", data.divergence_max[k]);
        }
    }
    println!("PATCH MEASURED");
}

pub(super) fn load(case: &str, from: &Path) -> Result<(System, [u8; 32])> {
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
    Ok((s, digest.into()))
}

pub(super) fn prepare(case: &str, from: &Path, to: &Path) -> Result<()> {
    let (s, digest) = load(case, from)?;
    let (radius, height, peak) = (9.0_f64, 0.125_f64, 0.1_f64);
    let seed = Toroidal::new(radius, height, peak)?;
    let (samples, stats) = seed.sample(&s)?;
    let measured = stats.peak * tesla() / 1e-10;
    println!("input_sha256 {}", hex(&digest));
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

pub(super) fn hex(bytes: &[u8]) -> String {
    use std::fmt::Write;
    bytes.iter().fold(String::new(), |mut s, v| {
        write!(s, "{v:02x}").unwrap();
        s
    })
}

pub(super) fn check_resolution(case: &str, from: &Path, file: &Path) -> Result<()> {
    use galaxy_sim::magnetic::{Potential, resolution::compare};
    use galaxy_types::{CellId, EntityId};
    let (s, digest) = load(case, from)?;
    let bytes = fs::read(file)?;
    let end = 80 + 48 * s.gas.len();
    let word = |p: usize| u64::from_le_bytes(bytes[p..p + 8].try_into().unwrap());
    if bytes.len() != end + 32
        || &bytes[..8] != b"MWseed01"
        || bytes[8..40] != digest
        || [40, 48, 56, 64].map(|p| f64::from_bits(word(p))) != [9., 0.125, 0.1, tesla()]
        || word(72) != s.gas.len() as u64
        || Sha256::digest(&bytes[..end])[..] != bytes[end..]
    {
        return Err("unbound or corrupt initial seed".into());
    }
    let hash = hex(&Sha256::digest(&bytes[80..end]));
    if hash != "e57aee83647a8d52dff5877cf7fa7a086b55879616e8cd918677eeae7d8adb08" {
        return Err("unregistered potential payload".into());
    }
    let samples: Vec<_> = (80..end)
        .step_by(48)
        .map(|p| Potential {
            id: CellId::new(EntityId::new(word(p), word(p + 8))),
            a: [16, 24, 32].map(|k| f64::from_bits(word(p + k))),
            phi: f64::from_bits(word(p + 40)),
        })
        .collect();
    let seed = Toroidal::new(9., 0.125, 0.1)?;
    let result = compare(&s, seed, &samples)?;
    println!("input_sha256 {}", hex(&digest));
    println!("field_sha256 {hash}");
    print_resolution(&result, samples.len())
}

pub(super) fn print_resolution(
    result: &galaxy_sim::magnetic::resolution::Comparison,
    count: usize,
) -> Result<()> {
    println!("gas_cells {count}");
    println!("failed_fits {}", result.failures.values().sum::<usize>());
    for (failure, count) in &result.failures {
        println!("REJECT {failure} {count}");
    }
    println!("ring_cells {}", result.ring_cells);
    println!("median_width_h {:.15e}", result.widths);
    println!("vector_l1 {:.15e}", result.l1);
    let (a, b) = (&result.analytic, &result.reconstructed);
    for (label, d) in [("analytic", a), ("fit", b)] {
        println!("{label}_peak_uG {:.15e}", d.peak * tesla() / 1e-10);
        println!("{label}_energy_J {:.15e}", d.energy * ENERGY);
        println!("{label}_max_pressure_ratio {:.15e}", d.max_ratio);
        println!("{label}_ambient_max_ratio {:.15e}", d.ambient_ratio);
        for (k, key) in ["ls", "face"].into_iter().enumerate() {
            println!("{label}_{key}_l1 {:.15e}", d.divergence_l1[k]);
            println!("{label}_{key}_max {:.15e}", d.divergence_max[k]);
        }
    }
    let energy = b.energy / a.energy;
    let leakage = b.ambient_energy / a.energy;
    println!("energy_ratio {energy:.15e}");
    println!("ambient_energy_over_reference {leakage:.15e}");
    if !(result.failures.is_empty()
        && (b.peak * tesla() / 1e-11 - 1.).abs() <= 0.01
        && result.l1 <= 0.1
        && (energy - 1.).abs() <= 0.1
        && b.max_ratio < 1.
        && leakage < 0.01
        && b.divergence_l1.iter().all(|d| *d <= 0.1))
    {
        return Err("FAIL magnetic resolution".into());
    }
    println!("PASS magnetic resolution");
    Ok(())
}
