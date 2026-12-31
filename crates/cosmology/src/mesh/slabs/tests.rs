use super::*;
use crate::{EntityId, ParticleId};
use mhd_parallel::{
    layout::LocalLayout,
    peers::{PeerLayout, current, local},
};
use std::num::NonZeroUsize;

fn points() -> Vec<ComovingParticle> {
    (0..23)
        .map(|i| {
            ComovingParticle::from_canonical_momentum(
                ParticleId::new(EntityId::new(1, i)),
                0.1 + (i % 3) as f64,
                [
                    2. - i as f64 / 31.,
                    (0.25 * i as f64).cos(),
                    -0.02 * i as f64,
                ],
                [0.; 3],
            )
            .unwrap()
        })
        .collect()
}

#[test]
fn one_rank_repeats_the_serial_force_bits() {
    let points = points();
    for mesh in [
        ParticleMesh::new(5, 2.),
        ParticleMesh::new(8, 2.),
        ParticleMesh::gaussian_split(31, 2., 0.01),
        ParticleMesh::gaussian_split_tsc(32, 2., 0.01),
    ] {
        let mesh = mesh.unwrap();
        let reference = mesh.mesh_forces(&points, 1.3).unwrap();
        let energy = mesh.mesh_energy(&points, 1.3).unwrap().pairs();
        for n in [1, 3] {
            let layout = LocalLayout(NonZeroUsize::new(n).unwrap());
            let (field, stats) = mesh.distributed_mesh_forces(&layout, &points, 1.3).unwrap();
            assert_eq!(field.len(), reference.len());
            for (a, b) in field.iter().zip(&reference) {
                assert_eq!(a.map(f64::to_bits), b.map(f64::to_bits));
            }
            assert_eq!(stats.fft_lines, 12 * mesh.side * mesh.side);
            assert_eq!(stats.sources, points.len());
        }
        for size in [1, 2, 5] {
            for found in local::run(size, |rank| {
                let layout = PeerLayout::new(current().unwrap());
                let own = &points[block(points.len(), rank, size)];
                mesh.distributed_mesh_energy(&layout, own, 1.3).unwrap()
            }) {
                assert_eq!(found.binding().to_bits(), energy.to_bits());
            }
        }
    }
}

#[test]
fn point_potentials_match_serial_even_with_empty_owners() {
    let points = points();
    for mesh in [
        ParticleMesh::new(5, 2.),
        ParticleMesh::gaussian_split(31, 2., 0.01),
        ParticleMesh::gaussian_split_tsc(32, 2., 0.01),
    ] {
        let mesh = mesh.unwrap();
        for p in [&points[..], &points[..1]] {
            let serial = mesh.mesh_energy(p, 1.3).unwrap();
            let wanted = serial
                .potential
                .iter()
                .map(|x| x.to_bits())
                .collect::<Vec<_>>();
            for size in [1, 2, 5] {
                let found = local::run(size, |rank| {
                    let layout = PeerLayout::new(current().unwrap());
                    let own = &p[block(p.len(), rank, size)];
                    let (binding, values) =
                        mesh.distributed_mesh_potentials(&layout, own, 1.3).unwrap();
                    assert_eq!(binding.deposited.to_bits(), serial.deposited.to_bits());
                    assert_eq!(
                        binding.particle_diagonal.to_bits(),
                        serial.diagonal.to_bits()
                    );
                    assert_eq!(own.len(), values.len());
                    values
                });
                let bits = found
                    .into_iter()
                    .flatten()
                    .map(f64::to_bits)
                    .collect::<Vec<_>>();
                assert_eq!(
                    bits,
                    wanted,
                    "side {} size {size} rows {}",
                    mesh.side,
                    p.len()
                );
            }
        }
    }
}

#[test]
fn half_of_the_modes_gives_the_serial_force() {
    let points = points();
    for mesh in [
        ParticleMesh::new(5, 2.),
        ParticleMesh::new(8, 2.),
        ParticleMesh::gaussian_split(31, 2., 0.01),
        ParticleMesh::gaussian_split_tsc(32, 2., 0.01),
    ] {
        let mesh = mesh.unwrap();
        let reference = mesh.mesh_forces(&points, 1.3).unwrap();
        let most = (reference.iter().flatten()).fold(0., |most: f64, x| most.max(x.abs()));
        let mut bits = None;
        for size in [1, 2, 5, 9] {
            let found = local::run(size, |rank| {
                let layout = PeerLayout::new(current().unwrap());
                let own = &points[block(points.len(), rank, size)];
                let starts: Vec<_> = (0..=own.len()).collect();
                let (force, work) = mesh
                    .grouped_mesh_forces(&layout, own, &starts, 1.3)
                    .unwrap();
                (force, work.fft_lines)
            });
            let half = mesh.side / 2 + 1;
            let lines: usize = found.iter().map(|(_, lines)| lines).sum();
            assert_eq!(lines, 4 * mesh.side * (mesh.side + 2 * half));
            let force: Vec<_> = found.into_iter().flat_map(|(force, _)| force).collect();
            for (a, b) in force.iter().flatten().zip(reference.iter().flatten()) {
                assert!((a - b).abs() < 1e-14 * most, "{a} {b}");
            }
            let found: Vec<_> = force.iter().flatten().map(|x| x.to_bits()).collect();
            assert_eq!(*bits.get_or_insert(found.clone()), found);
        }
    }
}

#[test]
fn invalid_scales_and_column_meshes_do_not_return_a_field() {
    let l = LocalLayout(NonZeroUsize::MIN);
    assert!(
        ParticleMesh::planar(5, 2.)
            .unwrap()
            .distributed_mesh_forces(&l, &[], 1.)
            .is_err()
    );
    let m = ParticleMesh::new(5, 2.).unwrap();
    for g in [0., -1., f64::NAN, f64::INFINITY] {
        assert!(m.distributed_mesh_forces(&l, &[], g).is_err());
    }
    let (a, w) = m.distributed_mesh_forces(&l, &[], 1.).unwrap();
    assert!(a.is_empty());
    assert_eq!(w.sampled_nodes, 0);
}

#[test]
fn unequal_and_empty_source_ranges_preserve_the_catalogue() {
    for n in [0, 1, 7, 8, 512] {
        for p in [1, 2, 3, 7, 16, 96] {
            assert!((0..p).flat_map(|r| block(n, r, p)).eq(0..n));
        }
    }
}
