//! Voronoi cells: exact lattices, sums over the box and a direct check.

use galaxy_sim::{
    vector::{Vec3, add, dot, norm, scale, shift, sub},
    voronoi::{Domain, Mesh, MeshError, WALL},
};

/// Numbers in [0, 1) from a simple reproducible generator.
fn random(seed: u64) -> impl FnMut() -> f64 {
    let mut state = seed;
    move || {
        state = state.wrapping_add(0x9e37_79b9_7f4a_7c15);
        let mut z = state;
        z = (z ^ (z >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
        ((z ^ (z >> 31)) >> 11) as f64 / (1_u64 << 53) as f64
    }
}

/// Half of the sites fill the box and half gather in a thin, dense disk.
fn galaxy(count: usize) -> Vec<Vec3> {
    let mut next = random(5);
    (0..count)
        .map(|site| {
            if site % 2 == 0 {
                return [next(), next(), next()];
            }
            let (radius, angle) = (0.05 * next().sqrt(), std::f64::consts::TAU * next());
            let height = 0.001 * (next() - 0.5);
            [
                0.5 + radius * angle.cos(),
                0.5 + radius * angle.sin(),
                0.5 + height,
            ]
        })
        .collect()
}

#[test]
fn a_lattice_gives_cubes() {
    for periodic in [true, false] {
        let n = 6;
        let sites: Vec<Vec3> = (0..n * n * n)
            .map(|i| [i % n, i / n % n, i / (n * n)].map(|k| (k as f64 + 0.5) / n as f64))
            .collect();
        let mesh = Mesh::new(&sites, Domain::cube(1.0, periodic), &[]).unwrap();
        let area: f64 = mesh.faces.iter().map(|face| face.area).sum();
        let sides = if periodic { 3 * n } else { 3 * (n + 1) } as f64;
        assert!((area - sides).abs() < 1e-12, "{area}");
        for shape in &mesh.shapes {
            assert!((shape.volume * (n * n * n) as f64 - 1.0).abs() < 1e-12);
            assert!(norm(shape.center) < 1e-14);
        }
    }
}

#[test]
fn cells_fill_the_box_and_close() {
    for periodic in [true, false] {
        let sites = galaxy(4000);
        let mesh = Mesh::new(&sites, Domain::cube(1.0, periodic), &[]).unwrap();
        let volume: f64 = mesh.shapes.iter().map(|shape| shape.volume).sum();
        assert!((volume - 1.0).abs() < 1e-12, "{volume}");
        for cell in 0..mesh.len() {
            let (mut sum, mut area, mut from_faces) = ([0.0; 3], 0.0, 0.0);
            for &index in mesh.faces_of(cell) {
                let face = &mesh.faces[index as usize];
                let left = face.left as usize == cell;
                let sign = if left { 1.0 } else { -1.0 };
                sum = shift(sum, sign * face.area, face.normal);
                area += face.area;
                let place = if left {
                    face.from_left
                } else {
                    sub(face.from_left, face.offset)
                };
                from_faces += sign * face.area * dot(face.normal, place) / 3.0;
            }
            assert!(
                norm(sum) < 1e-10 * area,
                "cell {cell} is open: {sum:?} {area}"
            );
            let volume = mesh.shapes[cell].volume;
            assert!((from_faces / volume - 1.0).abs() < 1e-9, "cell {cell}");
        }
    }
}

#[test]
fn every_point_belongs_to_the_cell_of_its_nearest_site() {
    let sites = galaxy(1000);
    let mesh = Mesh::new(&sites, Domain::cube(1.0, false), &[]).unwrap();
    // The centre of a face is equally far from both sites and from no site nearer.
    for face in &mesh.faces {
        let point = add(sites[face.left as usize], face.from_left);
        let near = norm(face.from_left);
        if face.right != WALL {
            let other = norm(sub(point, sites[face.right as usize]));
            assert!((near - other).abs() < 1e-11);
        }
        let nearest = sites
            .iter()
            .map(|site| norm(sub(*site, point)))
            .fold(f64::INFINITY, f64::min);
        assert!(near <= nearest + 1e-11);
    }
    // Each pair whose middle is nearest to both must share a face.
    let mut pairs: Vec<_> = mesh
        .faces
        .iter()
        .map(|face| (face.left, face.right))
        .collect();
    pairs.sort_unstable();
    for a in 0..sites.len() {
        for b in a + 1..sites.len() {
            let middle = scale(0.5, add(sites[a], sites[b]));
            let reach = 0.5 * norm(sub(sites[a], sites[b]));
            if sites
                .iter()
                .all(|site| norm(sub(*site, middle)) >= reach * (1.0 - 1e-9))
            {
                assert!(
                    pairs.binary_search(&(a as u32, b as u32)).is_ok(),
                    "{a} {b}"
                );
            }
        }
    }
}

#[test]
fn the_guess_of_the_radius_changes_nothing() {
    let sites = galaxy(1000);
    let domain = Domain::cube(1.0, true);
    let first = Mesh::new(&sites, domain, &[]).unwrap();
    for radii in [first.radii(), vec![1e-3; 1000], vec![0.5; 1000]] {
        let again = Mesh::new(&sites, domain, &radii).unwrap();
        for (a, b) in first.shapes.iter().zip(&again.shapes) {
            assert_eq!(a.volume, b.volume);
        }
        assert_eq!(first.faces.len(), again.faces.len());
    }
}

#[test]
fn unusable_sites_are_refused() {
    let domain = Domain::cube(1.0, false);
    let error = |sites: &[Vec3]| Mesh::new(sites, domain, &[]).err();
    assert_eq!(
        error(&[[0.5; 3], [1.5, 0.5, 0.5]]),
        Some(MeshError::Outside(1))
    );
    assert_eq!(error(&[[f64::NAN; 3]]), Some(MeshError::Outside(0)));
    assert_eq!(error(&[[0.5; 3], [0.5; 3]]), Some(MeshError::Coincident(0)));
}

#[test]
fn lattices_with_rounding_errors_give_cells() {
    // Eight cells meet in each corner, up to noise near the rounding error.
    let mut next = random(11);
    for noise in [0.0, 1e-16, 1e-15, 1e-14, 1e-12, 1e-10, 1e-8] {
        for n in [7_u32, 10, 13] {
            let sites: Vec<Vec3> = (0..n * n * n)
                .map(|i| {
                    [i % n, i / n % n, i / (n * n)].map(|k| {
                        10.0 * (f64::from(k) + 0.5) / f64::from(n) + noise * (next() - 0.5)
                    })
                })
                .collect();
            for periodic in [true, false] {
                let mesh = Mesh::new(&sites, Domain::cube(10.0, periodic), &[]).unwrap();
                let volume: f64 = mesh.shapes.iter().map(|shape| shape.volume).sum();
                assert!((volume / 1000.0 - 1.0).abs() < 1e-10, "{volume}");
            }
        }
    }
}
