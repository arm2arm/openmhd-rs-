//! Necessary geometry checks for O1, independent of the curl fit.
//! Counts all real owners including cells with zero potential.
use super::{Gas, Potential, WALL, checked_gradients, norm, sub};
use rayon::prelude::*;
use std::collections::BTreeSet;

#[derive(Clone, Copy, Debug)]
pub struct Support {
    pub count: usize,
    pub ambient: bool,
    pub active: bool,
    pub singular: bool,
    pub opposite: bool,
    pub reach_h: f64,
}

fn neighbours(gas: &Gas, i: usize) -> impl Iterator<Item = usize> + '_ {
    gas.mesh.faces_of(i).iter().filter_map(move |&index| {
        let f = &gas.mesh.faces[index as usize];
        if f.right == WALL {
            None
        } else if f.left as usize == i {
            Some(f.right as usize)
        } else {
            Some(f.left as usize)
        }
    })
}

/// The real support has no ghosts or periodic images. The caller provides
/// samples in gas order solely to label the nonzero subset after counting.
pub fn survey(gas: &Gas, samples: &[Potential]) -> Result<Vec<Support>, &'static str> {
    if gas.domain.periodic != [false; 3] || samples.len() != gas.len() {
        return Err("expected closed full mesh and one sample per cell");
    }
    (0..gas.len())
        .into_par_iter()
        .map(|i| {
            let mesh = &gas.mesh;
            let h = mesh.shapes[i].volume.cbrt();
            let reach_h = mesh.shapes[i].reach / h;
            if !(reach_h.is_finite() && reach_h > 0. && h > 0.) {
                return Err("invalid cell extent");
            }
            let mut walls = [[false; 2]; 3];
            for &idx in mesh.faces_of(i) {
                let face = &mesh.faces[idx as usize];
                if face.right == WALL {
                    for (pair, normal) in walls.iter_mut().zip(face.normal) {
                        if normal.abs() > 0.5 {
                            pair[usize::from(normal > 0.)] = true;
                        }
                    }
                }
            }
            let mut ids = BTreeSet::from([i]);
            for j in neighbours(gas, i) {
                ids.insert(j);
                ids.extend(neighbours(gas, j));
            }
            let centre = gas.center(i);
            ids.retain(|&j| norm(sub(gas.center(j), centre)) <= 4. * h);
            let singular = checked_gradients(mesh, i, [], |_, _| [], |_| []).is_none();
            Ok(Support {
                count: ids.len(),
                ambient: gas.cells[i].tracers[0] == 0.,
                active: ids.iter().any(|&j| samples[j].a != [0.; 3]),
                singular,
                opposite: walls.contains(&[true, true]),
                reach_h,
            })
        })
        .collect()
}
