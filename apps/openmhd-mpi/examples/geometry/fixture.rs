use galaxy_types::{CellId, EntityId};
use mhd_io::digest;
use moving_mesh::three_d::{Generator3, Image3};

pub(super) fn sites(n: usize) -> Vec<Generator3> {
    (0..n.pow(3))
        .map(|i| {
            let hash = digest(&[&(i as u64).to_le_bytes()]);
            let grid = [i % n, (i / n) % n, i / (n * n)];
            Generator3 {
                id: CellId::new(EntityId::new(73, i as u64)),
                position: std::array::from_fn(|k| {
                    (grid[k] as f64 + 0.5 + (f64::from(hash[k]) - 128.) / 2048.) / n as f64
                }),
                winding: Image3::ZERO,
            }
        })
        .collect()
}
