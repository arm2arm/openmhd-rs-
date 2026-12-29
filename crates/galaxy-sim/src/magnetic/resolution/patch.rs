//! Frame-zero resolution study near the peak. Local gauges and artificial
//! geometry here are for a spatial diagnostic, never for a galaxy restart.
use super::{Choice, Diagnostics, Gas, Potential, Toroidal, measure_cells, reconstruct};
use crate::{
    gas::{Motion, Primitive},
    vector::{Vec3, add, norm, scale, sub},
    voronoi::{Domain, WALL},
};
use galaxy_types::{CellId, EntityId};

/// A + grad(-integral_0^z A_z). The exterior potential has constant
/// vertical tails, so this is not a prescription for the physical wall.
pub fn radial(seed: Toroidal, [x, y, z]: Vec3) -> Vec3 {
    let edge = seed.height
        * (1. - (x / seed.radius).powi(2) - (y / seed.radius).powi(2))
            .max(0.)
            .sqrt();
    let end = z.clamp(-edge, edge);
    if end == 0. {
        return [0.; 3];
    }
    // Eight-point Gauss-Legendre on sixteen panels; exploit symmetry
    // of the nodes, not symmetry of the magnetic components.
    const NODES: [(f64, f64); 4] = [
        (0.1834346424956498, 0.362683783378362),
        (0.525532409916329, 0.3137066458778873),
        (0.7966664774136267, 0.2223810344533745),
        (0.9602898564975363, 0.1012285362903763),
    ];
    let half = end / 32.;
    let mut result = [0.; 3];
    for panel in 0..16 {
        let centre = f64::from(2 * panel + 1);
        for (u, w) in NODES {
            for point in [centre - u, centre + u] {
                let [bx, by, _] = seed.at([x, y, point * half]).1;
                result[0] += w * by;
                result[1] -= w * bx;
            }
        }
    }
    scale(half, result)
}

pub struct ResultRow {
    pub count: usize,
    pub total: usize,
    pub l1: f64,
    pub reference: Diagnostics,
    pub fit: Diagnostics,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Layout {
    Regular,
    Columns,
    Perturbed,
}

fn sites(dx: f64, dz: f64, nz: usize, layout: Layout) -> Vec<Vec3> {
    let mut state = 0x9e37_79b9_7f4a_7c15u64;
    let mut draw = || {
        state = state.wrapping_mul(6364136223846793005).wrapping_add(1);
        let u = (state >> 11) as f64 / (1u64 << 53) as f64;
        0.2 * (u - 0.5)
    };
    let columns: [[f64; 3]; 256] = std::array::from_fn(|_| match layout {
        Layout::Columns => [draw(), draw(), 0.],
        _ => [0.; 3],
    });
    (0..256 * nz)
        .map(|i| {
            let index = [i % 16, (i / 16) % 16, i / 256];
            std::array::from_fn(|k| {
                let stride = [dx, dx, dz][k];
                let shift = if layout == Layout::Perturbed {
                    draw() * (dz / stride)
                } else {
                    columns[i % 256][k]
                };
                stride * (index[k] as f64 + 0.5 + shift)
            })
        })
        .collect()
}

fn lattice(dx: f64, dz: f64, layout: Layout) -> Result<Gas, &'static str> {
    let nz = 2 * ((0.15 / dz).ceil() as usize + 6);
    let domain = Domain::cube(16. * dx, false).with_width([16. * dx, 16. * dx, nz as f64 * dz]);
    Gas::new(
        domain,
        5. / 3.,
        Motion::Fixed,
        sites(dx, dz, nz, layout),
        |_| Primitive {
            density: 1.,
            pressure: 1.,
            velocity: [0.; 3],
            tracers: [0.; 4],
        },
    )
    .map_err(|_| "failed to build Voronoi patch")
}

/// Measure a local cut through the field peak. The synthetic gas only
/// provides a Voronoi geometry. No thermodynamic ratios are scored here.
pub fn probe(spacing_pc: f64, jitter: bool, use_radial: bool) -> Result<ResultRow, &'static str> {
    if ![40., 20., 10., 5., 2.5, 1.25].contains(&spacing_pc) {
        return Err("unregistered patch spacing");
    }
    let layout = if jitter {
        Layout::Perturbed
    } else {
        Layout::Regular
    };
    measure(spacing_pc, spacing_pc, layout, use_radial)
}

/// Isolate vertical spacing without changing the registered compact seed.
pub fn layers(dx_pc: f64, dz_pc: f64, layout: Layout) -> Result<ResultRow, &'static str> {
    if ![40., 60., 80., 100.].contains(&dx_pc) || ![5., 10.].contains(&dz_pc) {
        return Err("unregistered layer spacing");
    }
    measure(dx_pc, dz_pc, layout, false)
}

fn measure(
    dx_pc: f64,
    dz_pc: f64,
    layout: Layout,
    use_radial: bool,
) -> Result<ResultRow, &'static str> {
    let seed = Toroidal::new(9., 0.125, 0.1)?;
    let centre = [seed.radius / 3.0_f64.powf(0.25), 0., 0.];
    let peak = norm(seed.at(centre).1);
    let h = dx_pc / 1000.;
    let gas = lattice(h, dz_pc / 1000., layout)?;
    let mid = scale(0.5, gas.domain.width);
    let mut samples = Vec::with_capacity(gas.len());
    let mut reference = Vec::with_capacity(gas.len());
    let mut cells = Vec::new();
    let mut needed = vec![false; gas.len()];
    for i in 0..gas.len() {
        let offset = sub(gas.center(i), mid);
        let location = add(centre, offset);
        let (a, b) = seed.at(location);
        samples.push(Potential {
            id: CellId::new(EntityId::new(1, i as u64)),
            a: if use_radial {
                radial(seed, location)
            } else {
                a
            },
            phi: 0.,
        });
        reference.push(b);
        if offset[0].abs() < 2. * h && offset[1].abs() < 2. * h && offset[2].abs() <= 0.15 {
            cells.push(i);
            needed[i] = true;
            for &index in gas.mesh.faces_of(i) {
                let f = &gas.mesh.faces[index as usize];
                if f.right == WALL {
                    return Err("artificial wall in patch core");
                }
                needed[f.left as usize] = true;
                needed[f.right as usize] = true;
            }
        }
    }
    let mut fitted = vec![[f64::NAN; 3]; gas.len()];
    for (i, active) in needed.into_iter().enumerate() {
        if active {
            fitted[i] = reconstruct(&gas, &samples, i, Choice::Rings)?;
        }
    }
    let error = cells
        .iter()
        .map(|&i| gas.mesh.shapes[i].volume * norm(sub(reference[i], fitted[i])))
        .sum::<f64>();
    let reference = measure_cells(&gas, &reference, peak, &cells)?;
    let fit = measure_cells(&gas, &fitted, peak, &cells)?;
    Ok(ResultRow {
        count: cells.len(),
        total: gas.len(),
        l1: error / reference.magnitude,
        reference,
        fit,
    })
}

#[test]
fn columns_preserve_vertical_lines_while_perturbed_sites_move_independently() {
    let regular = sites(0.08, 0.005, 3, Layout::Regular);
    let columns = sites(0.08, 0.005, 3, Layout::Columns);
    let perturbed = sites(0.08, 0.005, 3, Layout::Perturbed);
    for (i, &v) in regular.iter().enumerate() {
        assert_eq!(columns[i][2], v[2]);
        assert_eq!(columns[i][..2], columns[i % 256][..2]);
        for (k, original) in v.into_iter().enumerate() {
            assert!((columns[i][k] - original).abs() <= 0.008);
            assert!((perturbed[i][k] - original).abs() <= 0.0005);
        }
    }
    assert_ne!(columns[0][..2], regular[0][..2]);
    assert_ne!(perturbed[0][..2], perturbed[256][..2]);
}
