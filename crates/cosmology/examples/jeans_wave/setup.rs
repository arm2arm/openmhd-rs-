//! Start of the gravitational waves: displaced gas sites and lattice points.
use cosmology::EntityId;
use mhd_core::Vec3;
use mhd_vector_pot::moving3::PeriodicMhd3;
use moving_mesh::three_d::{FaceKey3, Generator3, Image3, operator_mesh::CellId};
use std::collections::BTreeSet;

pub fn wrapped(x: Vec3) -> Vec3 {
    x.map(|x| {
        let y = x.rem_euclid(1.);
        if y == 1. { 0. } else { y }
    })
}

fn mix(mut z: u64) -> u64 {
    z = z.wrapping_add(0x9e37_79b9_7f4a_7c15);
    z = (z ^ (z >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
    z ^ (z >> 31)
}

pub fn lattice(n: usize, i: usize) -> Vec3 {
    [i / (n * n), i / n % n, i % n].map(|j| (j as f64 + 0.5) / n as f64)
}

/// Lattice points moved by at most 0.15 widths along each axis.
pub fn sites(n: usize) -> Vec<Generator3> {
    (0..n.pow(3))
        .map(|i| {
            let x = lattice(n, i);
            Generator3 {
                id: CellId::new(EntityId::new(401, i as u64 + 1)),
                position: std::array::from_fn(|k| {
                    let word = mix((i * 3 + k) as u64) >> 11;
                    let unit = word as f64 / (1_u64 << 53) as f64;
                    x[k] + 0.3 * (unit - 0.5) / n as f64
                }),
                winding: Image3::ZERO,
            }
        })
        .collect()
}

pub fn keys(gas: &PeriodicMhd3) -> BTreeSet<FaceKey3> {
    gas.geometry().faces().iter().map(|f| f.key).collect()
}
