//! Conservative integrals of planar states on the actual periodic cells.
use super::*;

pub(crate) const H: f64 = 6. / 96.;
pub(crate) const V: f64 = H * H * H;

#[derive(Clone, Copy, Default)]
pub(crate) struct Patch {
    pub area: f64,
    pub moment: Vec3, // First area moment relative to the left site
}

pub(crate) struct Sections {
    pub rings: Vec<Vec<Vec3>>,
    pub volumes: Vec<[f64; 3]>,
    pub faces: Vec<[Patch; 3]>,
    pub worst: [f64; 4],
}

pub(crate) fn clip(vertices: &[Vec3], distance: impl Fn(Vec3) -> f64) -> Vec<Vec3> {
    let Some(&mut_start) = vertices.last() else {
        return Vec::new();
    };
    let mut a = mut_start;
    let mut d = distance(a);
    let mut out = Vec::new();
    for &b in vertices {
        let e = distance(b);
        if (d < 0. && e > 0.) || (d > 0. && e < 0.) {
            out.push(shift(a, d / (d - e), sub(b, a)));
        }
        if e <= 0. {
            out.push(b);
        }
        a = b;
        d = e;
    }
    out
}

pub(crate) fn integrate(polygon: &[Vec3], unit: Vec3) -> Patch {
    let mut value = Patch::default();
    if let Some(&a) = polygon.first() {
        for edge in polygon[1..].windows(2) {
            let (b, c) = (edge[0], edge[1]);
            let area = 0.5 * dot(unit, cross(sub(b, a), sub(c, a)));
            assert!(area >= -1e-12 * H * H);
            value.area += area;
            value.moment = shift(value.moment, area / 3., add(add(a, b), c));
        }
    }
    value
}

/// At t = 0 also split the far velocity discontinuity at the box seam.
pub(crate) fn slice(ring: &[Vec3], normal: Vec3, x: f64, travel: f64) -> [Patch; 3] {
    let center = (x - 3.).abs() < 1.5;
    assert!(center || travel == 0.);
    let pos = |v: Vec3| {
        if center {
            x - 3. + v[0]
        } else {
            (x / 6.).round() * 6. - x - v[0]
        }
    };
    if ring.iter().all(|v| pos(*v).abs() <= 1e-12 * H) && travel == 0. {
        // A face on a discontinuity has area but contributes zero volume
        // in either of the transverse divergence identities.
        return [Patch::default(), integrate(ring, normal), Patch::default()];
    }
    let left = clip(ring, |v| pos(v) + travel);
    let right = clip(ring, |v| travel - pos(v));
    let middle = clip(&clip(ring, |v| -travel - pos(v)), |v| pos(v) - travel);
    [left, middle, right].map(|p| integrate(&p, normal))
}

/// Independent intermediate geometry for the integral observer. Unlike
/// polygons(), this uses no endpoint mesh and also visits lower neighbours.
pub(crate) fn periodic_sides(
    sites: &[Vec3],
    domain: Domain,
    ids: &[usize],
    mut visit: impl FnMut(usize, usize, Vec3, &[Vec3]),
) {
    let search = Search::new(sites);
    let mut body = Polyhedron::default();
    let mut queue = BinaryHeap::new();
    let mut out = Block::default();
    let mut ring = Vec::new();
    for &i in ids {
        out.shapes.clear();
        out.faces.clear();
        build_cell(i, sites, domain, &search, &mut body, &mut queue, &mut out).unwrap();
        for &(other, offset, first, last) in &body.sides {
            assert_ne!(other, WALL);
            assert_ne!(other as usize, i);
            ring.clear();
            ring.extend(
                body.loops[first as usize..last as usize]
                    .iter()
                    .map(|&ix| body.vertices[ix as usize]),
            );
            visit(i, other as usize, offset, &ring);
        }
    }
}

/// Visit raw polygons of the requested owners without supplying a shock model.
pub(crate) fn polygons(
    mesh: &Mesh,
    sites: &[Vec3],
    domain: Domain,
    wanted: Vec<bool>,
    mut visit: impl FnMut(usize, Vec<Vec3>),
) {
    let search = Search::new(sites);
    let mut body = Polyhedron::default();
    let mut queue = BinaryHeap::new();
    let mut out = Block::default();
    for (i, take) in wanted.into_iter().enumerate() {
        if !take {
            continue;
        }
        out.shapes.clear();
        out.faces.clear();
        build_cell(i, sites, domain, &search, &mut body, &mut queue, &mut out).unwrap();
        assert_eq!(out.shapes[0], mesh.shapes[i]);
        // Reuse only the shared face stored by its owner. Both cells use
        // this same polygon with opposite outward normals.
        let mut used = 0;
        for &(other, offset, first, last) in &body.sides {
            if other as usize <= i {
                continue;
            }
            assert_ne!(other, WALL);
            let Some(&j) = mesh.faces_of(i).iter().find(|&&j| {
                let f = &mesh.faces[j as usize];
                f.left as usize == i && f.right == other && f.offset == offset
            }) else {
                continue;
            };
            let f = mesh.faces[j as usize];
            assert_eq!(f, out.faces[used]);
            used += 1;
            let ring = body.loops[first as usize..last as usize]
                .iter()
                .map(|&ix| body.vertices[ix as usize])
                .collect::<Vec<_>>();
            visit(j as usize, ring);
        }
        assert_eq!(used, out.faces.len());
    }
}

impl Sections {
    pub(crate) fn new(
        mesh: &Mesh,
        sites: &[Vec3],
        domain: Domain,
        ids: &[usize],
        travel: f64,
    ) -> Self {
        let mut wanted = vec![false; mesh.len()];
        for &i in ids {
            for &j in mesh.faces_of(i) {
                wanted[mesh.faces[j as usize].left as usize] = true;
            }
        }
        let mut values = Self {
            rings: vec![Vec::new(); mesh.faces.len()],
            volumes: vec![[0.; 3]; mesh.len()],
            faces: vec![[Patch::default(); 3]; mesh.faces.len()],
            worst: [0.; 4],
        };
        polygons(mesh, sites, domain, wanted, |j, ring| {
            let f = mesh.faces[j];
            let i = f.left as usize;
            let patches = slice(&ring, f.normal, sites[i][0], travel);
            let area = patches.iter().map(|p| p.area).sum::<f64>();
            let moment = patches.iter().fold([0.; 3], |a, p| add(a, p.moment));
            values.worst[0] = values.worst[0].max((area - f.area).abs() / (H * H));
            values.worst[1] =
                values.worst[1].max(norm(sub(moment, scale(f.area, f.from_left))) / V);
            values.rings[j] = ring;
            values.faces[j] = patches;
        });
        for &i in ids {
            let mut cross_volumes = [[0.; 2]; 3];
            for &j in mesh.faces_of(i) {
                let f = mesh.faces[j as usize];
                let left = f.left as usize == i;
                assert!(f.right != WALL && f.boost == 0.);
                for (p, sums) in values.faces[j as usize].iter().zip(&mut cross_volumes) {
                    for k in [1, 2] {
                        sums[k - 1] += f.normal[k]
                            * if left {
                                p.moment[k]
                            } else {
                                p.area * f.offset[k] - p.moment[k]
                            };
                    }
                }
            }
            // Fluxes of (0,y,0) and (0,0,z) both integrate volume. Caps on
            // the x-directed cuts make no contribution to either sum.
            for (v, [y, z]) in values.volumes[i].iter_mut().zip(cross_volumes) {
                values.worst[2] = values.worst[2].max((y - z).abs() / V);
                *v = 0.5 * (y + z);
                assert!(*v >= -1e-10 * V);
            }
            let total = values.volumes[i].iter().sum::<f64>();
            values.worst[3] = values.worst[3].max((total - mesh.shapes[i].volume).abs() / V);
        }
        assert!(
            values.worst.iter().all(|x| *x <= 1e-10),
            "{:?}",
            values.worst
        );
        values
    }
}

#[test]
fn polygon_and_moving_slab() {
    let vertices = [[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]];
    let triangle = clip(&vertices, |v| 0.5 - v[0]);
    let value = integrate(&triangle, [0., 0., 1.]);
    assert!((value.area - 0.125).abs() <= 1e-14);
    assert!((value.moment[0] - 1. / 12.).abs() <= 1e-14);
    assert!((value.moment[1] - 1. / 48.).abs() <= 1e-14);
    let xy = [
        [-0.5, -0.5, 0.],
        [0.5, -0.5, 0.],
        [0.5, 0.5, 0.],
        [-0.5, 0.5, 0.],
    ];
    for (x, travel, exact) in [
        (3., 0.25, [0.25, 0.5, 0.25]),
        (3.125, 0.125, [0.25, 0.25, 0.5]),
        (0.125, 0., [0.625, 0., 0.375]),
    ] {
        let parts = slice(&xy, [0., 0., 1.], x, travel);
        for (part, q) in parts.iter().zip(exact) {
            assert!((part.area - q).abs() < 1e-14);
        }
    }
}
