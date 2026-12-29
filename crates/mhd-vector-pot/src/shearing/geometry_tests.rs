use super::{Config, mesh::BACK};
use crate::moving3::OrbitalShear3;

#[test]
fn faces_match_the_actual_images_and_integrate_a_linear_field() {
    for nz in [1, 5] {
        let c = Config {
            cells: [7, 8, nz],
            lengths: [1.5, 1., 2.],
            orbit: OrbitalShear3 {
                rate: 1.,
                shear: 1.5,
            },
            gamma: 1.4,
            mean: [0.; 3],
            vertical_speed: 0.25,
        };
        for t in [-2.7, -0.01, 0., 1e-20, 0.125, 4. / 9., 1.4, 13.2] {
            let m = c.mesh(t).unwrap();
            let mut metric = [[0.; 3]; 3];
            for face in &m.faces {
                for (i, row) in metric.iter_mut().enumerate() {
                    for (j, value) in row.iter_mut().enumerate() {
                        *value += face.area * face.normal[i] * face.offset[j] / m.volume;
                    }
                }
                for i in 0..7 * 8 * nz {
                    let j = m.adjacent(i, face.way);
                    assert_eq!(m.adjacent(j, face.way + BACK), i);
                    let wraps = i % 7 == 6 && face.shift[0] == 1;
                    let (p, _) = m.image(m.position(j), i32::from(wraps));
                    for (k, v) in p.into_iter().enumerate() {
                        let d = (v - m.position(i)[k] - face.offset[k]) / c.lengths[k];
                        assert!((d - d.round()).abs() < 2e-13);
                    }
                }
            }
            for (i, row) in metric.iter().enumerate() {
                for (j, &value) in row.iter().enumerate() {
                    let one = i == j && (i < 2 || nz > 1);
                    assert!((value - f64::from(one)).abs() < 1e-14);
                }
            }
        }
    }
}
