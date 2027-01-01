use super::*;
use std::io::Write;
use voronoi::WALL;

// Fixed candidate identifiers for the spherical direction sampler of Gas::halves.
// The first height sample of each is exactly on the equator (the first
// 64-bit sample is 2^63 + j, j = 0..31 or as marked, before truncation to 53 bits).
// The solver considers seven more axes too, so check the actual winner.
const EQUATOR: [u64; 40] = [
    0x2fedf1efce1d5545,
    0x2a0e0e6476080c4f,
    0xca8ba860deb75283,
    0x959314f71689efcf,
    0x269453dd030a8d45,
    0x851e329cc0854b8b,
    0xf45463962a3e5a4c,
    0x9eb5aff6068dd245,
    0xb58e784e9f33c4bb,
    0x28c4ff6a5ed0e453,
    0xda4beb6d0af8c1ae,
    0xc5f8a41f7be6a349,
    0xc2dc619d4ade2bae,
    0xf7d766b963a716d7,
    0xf7d464024b75b780,
    0x9505867b03acf1ae,
    0x92e1534b9c6c93ab,
    0x31aad16708732aac,
    0x28285553a69d6549,
    0x5af9548cd62877c,
    0x104e019e99f5e31f,
    0x9c11fe9f512d86a,
    0x229bf42a89d6aa5c,
    0xf89d60525ed40019,
    0xd3cc85ed720ec083,
    0xca81fc1c4792d202,
    0xde2de71c5edb538b,
    0x740ce781377c12da,
    0xbab265be008f9,
    0x2365b7a7f082a7f6,
    0x728b9c0b062f8f37,
    0x891473f007785cf5,
    0xcc392338a7ce2d7e, // 56
    0xc29a4a7e0aa19d85, // 58
    0xde2af3a628b9ca91, // 63
    0x95a5441770f55478, // 97
    0xa12bc551c1df1a32, // 103
    0x74dd7d2136766030, // 156
    0x59854b2f2e629d95, // 201
    0x59d47b407cb7c589, // 283
];

pub fn read(path: &str, nx: usize, ny: usize) -> impl Fn([f64; 3]) -> Primitive + Sync {
    let bytes = std::fs::read(path).unwrap();
    assert_eq!(bytes.len(), 4 * nx * ny);
    move |[x, y, _]| {
        let i = (x * ny as f64) as usize;
        let j = (y * ny as f64) as usize;
        let f = f32::from_le_bytes(bytes.as_chunks::<4>().0[i + j * nx]) as f64;
        assert!((0.0..=1.0).contains(&f));
        Primitive {
            density: 1. + f,
            velocity: [
                0.4 * (2. * f - 1.),
                0.032 * (TAU * 12. * x * 9. / 16.).sin(),
                0.,
            ],
            pressure: 2.5,
            tracers: [0.; TRACERS],
        }
    }
}

pub fn edit(g: &mut Gas, base_volume: f64, epoch: usize) -> [usize; 2] {
    let mut jumps = vec![0_f64; g.len()];
    let states: Vec<_> = (0..g.len()).map(|i| g.primitive(i)).collect();
    for f in &g.mesh.faces {
        if f.right == WALL {
            continue;
        }
        let (i, j) = (f.left as usize, f.right as usize);
        let (a, b) = (states[i], states[j]);
        let contrast = (a.density / b.density).ln().abs();
        let shear = (a.velocity[0] - b.velocity[0]).hypot(a.velocity[1] - b.velocity[1]);
        let jump = contrast.max(shear);
        for k in [i, j] {
            jumps[k] = jumps[k].max(jump);
        }
    }
    let mut light = Vec::new();
    let mut heavy = Vec::new();
    let mut names = vec![0; g.len()];
    let plane = 0.5 * g.domain.width[2];
    for (i, &jump) in jumps.iter().enumerate() {
        let size = g.mesh.shapes[i].volume / base_volume;
        if size < 0.7 && jump < 0.045 {
            light.push(i);
        }
        if size > 0.85 && jump > 0.12 && g.center(i)[2] == plane {
            for j in 0..EQUATOR.len() {
                let name = EQUATOR[(i + epoch + j) % EQUATOR.len()];
                if g.halves(i, name)[2] == 0. {
                    names[i] = name;
                    heavy.push(i);
                    break;
                }
            }
        }
    }
    light.sort_by(|&a, &b| g.mesh.shapes[a].volume.total_cmp(&g.mesh.shapes[b].volume));
    heavy.sort_by(|&a, &b| jumps[b].total_cmp(&jumps[a]));
    let pull = vec![[0.; 3]; g.len()];
    let Some(new) = g.adapted(&light, &heavy, |i| names[i], &pull, 0.).unwrap() else {
        return [0, 0];
    };
    assert_eq!(new.sites.len(), g.len() + new.split - new.joined);
    assert!(new.sites.iter().all(|p| p[2] == plane));
    (g.sites, g.cells, g.mesh) = (new.sites, new.cells, new.mesh);
    [new.split, new.joined]
}

// Each row describes the exact generator, density and a conservative search
// radius for rasterizing the planar nearest-site diagram.
pub fn write(g: &Gas, frame: usize) {
    let mut buffer = Vec::with_capacity(32 * g.len());
    for (i, p) in g.sites.iter().enumerate() {
        assert_eq!(p[2], g.domain.width[2] * 0.5);
        for x in [p[0], p[1], g.primitive(i).density, g.mesh.shapes[i].reach] {
            buffer.extend_from_slice(&x.to_le_bytes());
        }
    }
    let file = format!("cells{frame:04}.bin");
    std::fs::File::create_new(file)
        .unwrap()
        .write_all(&buffer)
        .unwrap();
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn in_plane_edits_preserve_uniform_pressure_and_budgets() {
        let h = 1. / 16.;
        let domain = Domain::cube(1., true).with_width([1., 1., h]);
        let sites = (0..256)
            .map(|i| {
                [
                    ((i % 16) as f64 + 0.5) * h,
                    ((i / 16) as f64 + 0.5) * h,
                    0.5 * h,
                ]
            })
            .collect();
        let mut g = Gas::new(domain, 5. / 3., Motion::Flow, sites, |p| Primitive {
            density: if p[1] < 0.5 { 1. } else { 2. },
            velocity: [0.; 3],
            pressure: 2.5,
            tracers: [0.; TRACERS],
        })
        .unwrap();
        let before = g.total();
        let [split, merged] = edit(&mut g, h * h * h, 0);
        assert!(split > 0);
        assert_eq!(merged, 0);
        assert_eq!(g.len(), 256 + split);
        let after = g.total();
        assert!((before.mass - after.mass).abs() < 1e-14);
        assert!((before.energy - after.energy).abs() < 1e-14);
        // Give every surviving cell the same state so the quiet-cell
        // coarsening test is independent of the original density jump.
        let uniform = Primitive {
            density: 1.,
            velocity: [0.; 3],
            pressure: 2.5,
            tracers: [0.; TRACERS],
        };
        for (c, s) in g.cells.iter_mut().zip(&g.mesh.shapes) {
            *c = gas::conserved(&uniform, s.volume, g.gamma);
        }
        let [split, merged] = edit(&mut g, h * h * h, 1);
        assert!(merged > 0);
        assert_eq!(split, 0);
        assert!((g.total().mass - h).abs() < 1e-14);
        assert!((g.total().energy - 3.75 * h).abs() < 1e-14);
        for i in 0..g.len() {
            assert!((g.primitive(i).pressure - 2.5).abs() < 1e-10);
        }
    }
}
