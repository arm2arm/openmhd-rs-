//! Independent, non-evolving stop before allocating a full Voronoi mesh.
use super::{MAX_ATMOSPHERE, fill};
use crate::models::{Counts, Galaxy, layered_barred_disc};
use sha2::{Digest, Sha256};

fn pinned(label: &str, digest: Sha256) {
    let value = format!("{:x}", digest.finalize());
    println!("{label} {value}");
    assert_eq!(std::env::var(label).as_deref(), Ok(value.as_str()));
}

#[test]
#[ignore = "requires the reviewed whole-sample preflight and its two digests"]
fn layered_atmosphere_budget() {
    let mut disc = Galaxy::barred().sample(
        Counts {
            halo: 750_000,
            bulge: 125_000,
            disk: 400_000,
            gas: 100_000,
        },
        2,
    );
    layered_barred_disc(&mut disc).unwrap();
    let mut bodies = Sha256::new();
    for b in &disc.bodies {
        bodies.update(b.id.to_le_bytes());
        bodies.update([b.kind as u8]);
        for v in [b.mass]
            .into_iter()
            .chain(b.position)
            .chain(b.velocity)
            .chain([b.metals, b.born])
        {
            bodies.update(v.to_le_bytes());
        }
    }
    pinned("OPENMHD_LAYERED_BODIES", bodies);
    let mut gas = Sha256::new();
    let mut sites = Vec::with_capacity(disc.gas.len());
    let mut low_mass = 0;
    for &(x, v, m, u) in &disc.gas {
        for value in x.into_iter().chain(v).chain([m, u]) {
            gas.update(value.to_le_bytes());
        }
        low_mass += usize::from(m < 0.5 * (0.5 / 100_000.0));
        sites.push(x.map(|value| 250.0 + value));
    }
    pinned("OPENMHD_LAYERED_GAS", gas);
    let count = sites.len();
    println!("disc_sites {count}\nbelow_half_original_mass_target {low_mass}");
    drop(disc);
    let status = fill(&mut sites, 500., MAX_ATMOSPHERE);
    println!("atmospheric_points_retained {}", sites.len() - count);
    if let Err(reason) = status {
        println!("REJECT {reason:?}");
        panic!("no complete atmosphere");
    }
    assert!(sites.len() > count && sites.len() - count <= MAX_ATMOSPHERE);
    let mut atmosphere = Sha256::new();
    for p in &sites[count..] {
        for value in p {
            assert!(value.is_finite() && (0.0..500.0).contains(value));
            atmosphere.update(value.to_le_bytes());
        }
    }
    println!("atmosphere_sha256 {:x}", atmosphere.finalize());
    println!("SITES ONLY");
}
