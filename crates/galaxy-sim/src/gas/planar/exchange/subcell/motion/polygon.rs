//! Rebuild a shared polygon at an arbitrary point on the solver's linear
//! generator paths. Every bound is relative to the stored left generator.
use crate::{
    vector::{Vec3, add, cross, dot, norm, scale, shift, sub},
    voronoi::{
        Domain, Face,
        planar::{H, V, integrate},
    },
};

struct Neighbour {
    index: usize,
    offset: Vec3,
    displacement: Vec3,
}

pub(super) struct Cloud {
    radius: f64,
    neighbours: Vec<Neighbour>,
}

impl Cloud {
    pub(super) fn new(l: usize, sites: &[Vec3], speeds: &[Vec3], domain: Domain, dt: f64) -> Self {
        assert!(domain.periodic.iter().all(|&x| x) && domain.shear.rate == 0.);
        let width = domain.width.into_iter().fold(f64::INFINITY, f64::min);
        let mut neighbours = Vec::new();
        let mut movement = 0.0_f64;
        for (index, &site) in sites.iter().enumerate() {
            if index == l {
                continue;
            }
            let displacement = scale(dt, sub(speeds[index], speeds[l]));
            movement = movement.max(norm(displacement));
            let offset = domain.nearest_image(sub(site, sites[l]));
            if norm(offset) < 0.5 * width {
                neighbours.push(Neighbour {
                    index,
                    offset,
                    displacement,
                });
            }
        }
        // Every omitted image stays at least twice this far from the
        // origin. Verify that every returned vertex lies inside the ball.
        let radius = 0.5 * (0.5 * width - movement);
        assert!(radius > 0.);
        neighbours
            .sort_unstable_by(|a, b| dot(a.offset, a.offset).total_cmp(&dot(b.offset, b.offset)));
        Self { radius, neighbours }
    }

    pub(super) fn face(&self, face: Face, delta: Vec3, x: f64) -> Option<(Face, Vec<Vec3>)> {
        let offset = shift(face.offset, x, delta);
        let normal = scale(1. / norm(offset), offset);
        let origin = scale(0.5, offset);
        let direction = if normal[0].abs() < 0.8 {
            [1., 0., 0.]
        } else {
            [0., 1., 0.]
        };
        let u = cross(normal, direction);
        let u = scale(self.radius / norm(u), u);
        let v = cross(normal, u);
        let mut vertices = vec![
            sub(sub(origin, u), v),
            sub(add(origin, u), v),
            add(add(origin, u), v),
            add(sub(origin, u), v),
        ];
        let mut next = Vec::with_capacity(16);
        let mut far = dot(vertices[0], vertices[0]);
        for other in &self.neighbours {
            if other.index == face.right as usize {
                continue;
            }
            let d = shift(other.offset, x, other.displacement);
            let d2 = dot(d, d);
            if d2 >= 4. * far {
                continue;
            }
            let signed = |p| dot(d, p) - 0.5 * d2;
            let mut a = *vertices.last().unwrap();
            let mut s = signed(a);
            next.clear();
            for &b in &vertices {
                let t = signed(b);
                if s * t < 0. {
                    next.push(shift(a, s / (s - t), sub(b, a)));
                }
                if t <= 0. {
                    next.push(b);
                }
                a = b;
                s = t;
            }
            if next.len() < 3 {
                return None;
            }
            std::mem::swap(&mut vertices, &mut next);
            far = vertices.iter().map(|&v| dot(v, v)).fold(0., f64::max);
        }
        assert!(
            far < self.radius * self.radius,
            "uncertified outer bisector"
        );
        let p = integrate(&vertices, normal);
        if p.area <= 0. {
            return None;
        }
        Some((
            Face {
                normal,
                offset,
                area: p.area,
                from_left: scale(1. / p.area, p.moment),
                ..face
            },
            vertices,
        ))
    }
}

pub(super) fn mismatch(a: Face, b: Face) -> f64 {
    ((a.area - b.area).abs() / (H * H))
        .max(norm(sub(a.normal, b.normal)))
        .max(norm(sub(a.offset, b.offset)) / H)
        .max(norm(sub(scale(a.area, a.from_left), scale(b.area, b.from_left))) / V)
}

#[test]
fn rebuilt() {
    use crate::voronoi::Mesh;
    let domain = Domain::cube(7. * H, true);
    let initial: Vec<_> = (0..343)
        .map(|k| [k % 7, (k / 7) % 7, k / 49].map(|a| (a as f64 + 0.5) * H))
        .collect();
    let flow: Vec<_> = (0..343)
        .map(|k| [7, 11, 13].map(|j| 0.11 * ((k * j) as f64).sin()))
        .collect();
    let cell = 171;
    let neighbours = Cloud::new(cell, &initial, &flow, domain, H);
    let face = Face {
        left: cell as u32,
        right: (cell + 1) as u32,
        area: H * H,
        normal: [1., 0., 0.],
        offset: [H, 0., 0.],
        from_left: [0.5 * H, 0., 0.],
        boost: 0.,
    };
    let delta = scale(H, sub(flow[cell + 1], flow[cell]));
    for x in [0., 0.23, 0.71, 1.] {
        let sites: Vec<_> = initial
            .iter()
            .zip(&flow)
            .map(|(&p, &v)| domain.wrap(shift(p, x * H, v)))
            .collect();
        let mesh = Mesh::new(&sites, domain).unwrap();
        let actual = mesh
            .faces
            .iter()
            .find(|f| f.left == face.left && f.right == face.right)
            .unwrap();
        let (found, _) = neighbours.face(face, delta, x).unwrap();
        assert!(mismatch(*actual, found) < 1e-10);
    }
}
