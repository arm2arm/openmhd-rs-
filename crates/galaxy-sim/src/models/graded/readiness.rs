//! Independent, non-evolving stop before allocating a full Voronoi mesh.
use super::{GradedError, MAX_ATMOSPHERE, Sizing, Vec3, fill, fill_with};
use crate::models::{Counts, Galaxy, layered::continuation, layered_barred_disc};
use sha2::{Digest, Sha256};

mod frame;

fn pinned(label: &str, digest: Sha256) {
    let value = format!("{:x}", digest.finalize());
    println!("{label} {value}");
    assert_eq!(std::env::var(label).as_deref(), Ok(value.as_str()));
}

#[test]
#[ignore = "requires the reviewed whole-sample preflight and its two digests"]
fn layered_atmosphere_budget() {
    proposal(false);
}

#[test]
#[ignore = "volume spacing, requires reviewed sample digests and separate controls"]
fn volume_atmosphere_budget() {
    proposal(true);
}

fn proposal(volume_spacing: bool) {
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
    assert_eq!(count, 2_181_464);
    let status = if volume_spacing {
        let sizing = volume_envelope(&sites).unwrap();
        fill_with(&mut sites, 500., MAX_ATMOSPHERE, sizing)
    } else {
        fill(&mut sites, 500., MAX_ATMOSPHERE)
    };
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

// Only this non-evolving experiment can select the alternate base length.
// Validate raw distances with the original code before raising any length.
fn volume_envelope(sites: &[Vec3]) -> Result<Sizing, GradedError> {
    let mut sizing = Sizing::new(sites, 500.)?;
    let length = (0.100_f64 * 0.100 * 0.005).cbrt();
    for pitch in &mut sizing.base {
        *pitch = pitch.max(length).min(sizing.cap);
    }
    sizing.index(0);
    Ok(sizing)
}

/// Continue every gas column upwards before the random fill starts. The fill
/// then sees the column width everywhere, which keeps it out of the gaps.
/// Returns the number of sites on columns, gas included.
fn columns_then_fill(sites: &mut Vec<Vec3>) -> Result<usize, GradedError> {
    let (mut widths, above) = continuation();
    assert_eq!(widths.len(), sites.len());
    for (p, width) in above {
        sites.push(p.map(|x| 250. + x));
        widths.push(width);
    }
    let mut sizing = Sizing::new(sites, 500.)?;
    for (pitch, width) in sizing.base.iter_mut().zip(widths) {
        *pitch = width.min(sizing.cap);
    }
    sizing.index(0);
    let count = sites.len();
    fill_with(sites, 500., MAX_ATMOSPHERE, sizing)?;
    Ok(count)
}

#[test]
fn fill_stays_out_of_the_columns() {
    // A slab of 9 x 9 columns, 100 pc apart, with 5 pc layers in the middle.
    // Centred 11 kpc out, because no site may enter the plane within 9 kpc.
    let mut heights = vec![];
    let (mut low, mut step) = (0., 0.005);
    while low < 0.6 {
        heights.push(low + 0.5 * step);
        low += step;
        step = (1.25_f64 * step).min(0.1);
    }
    let mut sites = vec![];
    for i in 0..81 {
        for &z in &heights {
            for z in [z, -z] {
                sites.push([
                    260.6 + 0.1 * f64::from(i % 9),
                    249.6 + 0.1 * f64::from(i / 9),
                    250. + z,
                ]);
            }
        }
    }
    let count = sites.len();
    let mut old = sites.clone();
    let inside = |p: &Vec3| {
        (260.6..261.4).contains(&p[0])
            && (249.6..250.4).contains(&p[1])
            && (p[2] - 250.).abs() < low
    };
    let mut sizing = Sizing::new(&sites, 500.).unwrap();
    sizing.base.fill(0.1);
    sizing.index(0);
    fill_with(&mut sites, 500., MAX_ATMOSPHERE, sizing).unwrap();
    assert!(!sites[count..].iter().any(inside));
    // The earlier rule does enter the gaps of the same columns.
    let sizing = volume_envelope(&old).unwrap();
    fill_with(&mut old, 500., MAX_ATMOSPHERE, sizing).unwrap();
    assert!(old[count..].iter().any(inside));
}

#[test]
fn thin_column_envelope() {
    use crate::vector::{norm, sub};
    let points: Vec<_> = (0..100)
        .map(|k| {
            [
                249.95 + 0.1 * f64::from(k / 25),
                250.,
                249.94 + f64::from(k % 25) * 0.005,
            ]
        })
        .collect();
    let sizes = volume_envelope(&points).unwrap();
    let floor = (0.100_f64 * 0.100 * 0.005).cbrt();
    assert!((floor - 0.03684031498640387).abs() < 1e-15);
    // At the end of each line even 0.55 * (12 * 5 pc) is below the floor.
    assert!(sizes.base.iter().all(|&b| b == floor));
    assert!(sizes.minimum.iter().all(|&v| v >= floor));
    for i in 0..=96 {
        let x = [249.90 + 0.005 * f64::from(i), 249.996, 250.002];
        let nearest = points
            .iter()
            .map(|&p| norm(sub(p, x)))
            .fold(f64::INFINITY, f64::min);
        let actual = sizes.at(x);
        assert_eq!(actual.distance, nearest);
        assert_eq!(actual.pitch, floor + 0.18 * nearest);
    }
}

#[test]
fn sparse_envelope_unchanged() {
    let points: Vec<_> = (0..27)
        .map(|i| [i % 3, (i / 3) % 3, i / 9].map(|x| 180. + 70. * f64::from(x)))
        .collect();
    let original = Sizing::new(&points, 500.).unwrap();
    let alternate = volume_envelope(&points).unwrap();
    assert_eq!(original.base, alternate.base);
    assert_eq!(original.minimum, alternate.minimum);
    assert!(alternate.base.iter().all(|&h| h == 31.25));
}

#[test]
fn floor_cannot_hide_invalid_raw_pitch() {
    let mut points: Vec<_> = (0..13)
        .map(|i| [250., 250., 250. + f64::from(i) * 1e-6])
        .collect();
    assert!(matches!(
        volume_envelope(&points),
        Err(GradedError::TooFine(0))
    ));
    points[1] = points[0];
    assert!(matches!(
        volume_envelope(&points),
        Err(GradedError::Gas(super::GasError::Mesh(
            super::MeshError::Coincident(0)
        )))
    ));
}
