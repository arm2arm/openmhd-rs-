//! Cut a moving polygon by the two independently propagated planes.
use super::Plane;
use crate::{
    vector::{Vec3, dot, scale, shift},
    voronoi::{
        Mesh,
        planar::{Patch, clip, integrate},
    },
};

impl Plane {
    pub(super) fn patches(self, vertices: &[Vec3], normal: Vec3) -> [Patch; 3] {
        assert!(vertices.len() >= 3);
        let d = |x: Vec3| self.offset + dot(self.axis, x);
        let mut low = f64::INFINITY;
        let mut high = f64::NEG_INFINITY;
        for &v in vertices {
            let z = d(v);
            low = low.min(z);
            high = high.max(z);
        }
        let s = self.spread;
        let mut pieces = [Patch::default(); 3];
        let whole = if high < -s {
            Some(0)
        } else if low > s {
            Some(2)
        } else if low >= -s && high <= s {
            Some(1)
        } else {
            None
        };
        if let Some(i) = whole {
            pieces[i] = integrate(vertices, normal);
        } else {
            if low < -s {
                pieces[0] = integrate(&clip(vertices, |x| d(x) + s), normal);
            }
            if high > s {
                pieces[2] = integrate(&clip(vertices, |x| s - d(x)), normal);
            }
            if s > 0. {
                let slab = clip(&clip(vertices, |x| -s - d(x)), |x| d(x) - s);
                pieces[1] = integrate(&slab, normal);
            }
        }
        pieces
    }

    /// The divergence of (I − n nᵀ)x/2 is one. On either cut cap its
    /// normal component is zero. Only integrals on the native faces remain.
    pub(super) fn fractions(
        self,
        mesh: &Mesh,
        rings: &[Vec<Vec3>],
        cell: usize,
    ) -> ([f64; 3], f64) {
        let mut f = [0.; 3];
        for &index in mesh.faces_of(cell) {
            let face = mesh.faces[index as usize];
            let left = face.left as usize == cell;
            let offset = if left {
                [0.; 3]
            } else {
                scale(-1., face.offset)
            };
            let sign = if left { 1. } else { -1. };
            let patches = self
                .moved(offset)
                .patches(&rings[index as usize], face.normal);
            for (p, value) in patches.into_iter().zip(&mut f) {
                let rel = shift(p.moment, p.area, offset);
                let tangent = shift(rel, -dot(self.axis, rel), self.axis);
                *value += 0.5 * sign * dot(tangent, face.normal);
            }
        }
        let volume = mesh.shapes[cell].volume;
        let error = (f.iter().sum::<f64>() / volume - 1.).abs();
        for x in &mut f {
            assert!(*x >= -1e-10 * volume);
            *x = x.max(0.) / volume;
        }
        (f, error)
    }
}

#[test]
fn oblique() {
    use crate::{
        vector::{add, norm, sub},
        voronoi::{Domain, Mesh, planar::Sections},
    };
    let (_, pair) = super::example();
    let axis = [0.6, 0.8, 0.];
    let p = Plane {
        axis,
        offset: 0.,
        speed: 1.,
        spread: 0.1,
        states: [pair[0]; 3],
    };
    let ring = [
        [-0.5, -0.5, 0.],
        [0.5, -0.5, 0.],
        [0.5, 0.5, 0.],
        [-0.5, 0.5, 0.],
    ];
    let a = p.patches(&ring, [0., 0., 1.]);
    for (q, f) in a.into_iter().zip([0.375, 0.25, 0.375]) {
        assert!((q.area - f).abs() < 1e-12);
    }
    assert!(norm(add(a[0].moment, a[2].moment)) < 1e-12);
    let aligned = Plane {
        axis: [0., 0., 1.],
        spread: 0.,
        ..p
    }
    .patches(&ring, [0., 0., 1.]);
    assert_eq!(aligned.map(|q| q.area), [0., 1., 0.]);

    // Periodic cube with oblique volume cuts of the central cell.
    let sites = (0..125)
        .map(|id| [id % 5, (id / 5) % 5, id / 25].map(|i| (i as f64 + 0.5) * 0.0625))
        .collect::<Vec<_>>();
    let domain = Domain::cube(5. * 0.0625, true);
    let mesh = Mesh::new(&sites, domain).unwrap();
    let rings = Sections::new(&mesh, &sites, domain, &[62], 0.).rings;
    let (f, err) = Plane {
        spread: 0.00625,
        ..p
    }
    .fractions(&mesh, &rings, 62);
    assert!(err < 1e-12 && norm(sub(f, [0.375, 0.25, 0.375])) < 1e-12);
}
