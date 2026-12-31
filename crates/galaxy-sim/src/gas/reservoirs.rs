//! Conservative retry for transported G3 metal and cold masses.
//!
//! The spatial limiter on the opening mesh cannot bound a time prediction
//! sampled on a different closing face. Identify each failed reservoir
//! *after* both face sums and the swept-volume correction. Give every face
//! a common donor state by changing slopes before replaying the step.
//! The signed work debt and the entropy tracer are independent of G3.

use super::{Conserved, Gas, GasError, Mesh, WALL};

fn invalid(mass: f64) -> bool {
    !mass.is_finite() || mass < 0.
}

impl Gas {
    pub(super) fn reservoir_retry(
        &self,
        end: &Mesh,
        cells: &[Conserved],
        retries: usize,
    ) -> Result<Option<Vec<[f64; 2]>>, GasError> {
        // Only owners vote. The step has already distributed complete
        // candidate rows to the copies on the union of both meshes.
        let first = self
            .own()
            .find(|&i| cells[i].tracers[..2].iter().copied().any(invalid));
        let lowest = -self.most(-first.map_or(f64::INFINITY, |i| self.name(i) as f64));
        if !lowest.is_finite() {
            return Ok(None);
        }
        // One local retry can move the violation into a neighbour. In
        // that case use donor transport everywhere, then let the gas
        // clock shorten the step if even that exhausts a reservoir.
        if retries >= 2 {
            return Err(GasError::Reservoir(lowest as usize));
        }
        if retries == 1 {
            return Ok(Some(vec![[1.; 2]; cells.len()]));
        }
        let mut flags = vec![[0.; 2]; cells.len()];
        for (i, q) in cells.iter().enumerate() {
            for k in 0..2 {
                if !invalid(q.tracers[k]) {
                    continue;
                }
                flags[i][k] = 1.;
                for mesh in [&self.mesh, end] {
                    for &index in mesh.faces_of(i) {
                        let face = &mesh.faces[index as usize];
                        flags[face.left as usize][k] = 1.;
                        if face.right != WALL {
                            flags[face.right as usize][k] = 1.;
                        }
                    }
                }
            }
        }
        // Owners have all their faces. A ghost can have only a subset,
        // so it takes the union computed by its owner.
        if let Some(part) = &self.part {
            part.renew(&mut flags);
        }
        Ok(Some(flags))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{
        gas::{Motion, Primitive},
        voronoi::Domain,
    };
    use mhd_parallel::peers::local;

    fn layer(n: usize, motion: Motion) -> Gas {
        let sites = (0..n.pow(3))
            .map(|i| [i % n, i / n % n, i / n / n].map(|j| (j as f64 + 0.5) / n as f64))
            .collect();
        Gas::new(Domain::cube(1., true), 5. / 3., motion, sites, |x| {
            let donor = x[2] < 0.5 && x[2] > 0.5 - 1. / n as f64;
            Primitive {
                density: 1.,
                velocity: [0., 0., 1.],
                pressure: 1.,
                tracers: if donor {
                    [0.01, 0.2, -0.5, 1.]
                } else {
                    [0., 0., -0.5, 1.]
                },
            }
        })
        .unwrap()
    }

    fn advect(mut g: Gas, n: usize, slot: usize, retry: bool) -> Vec<Conserved> {
        let mut p = g.prepare();
        if g.motion != Motion::Fixed {
            p.velocities.fill([0., 0., 0.25]);
        }
        // Deliberately give the upstream layer a face value below zero.
        // On two ranks the receiving layer is owned by the other rank.
        for (state, grad) in p.states.iter().zip(&mut p.slopes) {
            if state.tracers[slot] > 0. {
                grad[5 + slot][2] = -4. * n as f64 * state.tracers[slot];
            }
        }
        g.transport(&p, 0.1 / n as f64, retry).unwrap();
        g.cells[g.own()].to_vec()
    }

    fn check(before: &[Conserved], failed: &[Conserved], after: &[Conserved], k: usize) {
        assert!(failed.iter().any(|q| q.tracers[k] < 0.));
        assert_eq!(before.len(), after.len());
        let inventory = |rows: &[Conserved]| rows.iter().map(|q| q.tracers[k]).sum::<f64>();
        assert!((inventory(after) / inventory(before) - 1.).abs() < 1e-12);
        for (old, new) in failed.iter().zip(after) {
            assert!(new.tracers[k] >= 0.);
            let mut reference = *old;
            reference.tracers[k] = new.tracers[k];
            assert_eq!(reference, *new);
            assert!(new.tracers[2] < 0.);
        }
    }

    #[test]
    fn fixed_metal_flux_preserves_inventory_and_all_other_fields() {
        let init = || layer(4, Motion::Fixed);
        check(
            &init().cells,
            &advect(init(), 4, 0, false),
            &advect(init(), 4, 0, true),
            0,
        );
    }

    #[test]
    fn moving_clouds_repeat_across_a_partition() {
        let init = || layer(16, Motion::Drift);
        let reference = advect(init(), 16, 1, true);
        check(&init().cells, &advect(init(), 16, 1, false), &reference, 1);
        let pieces = local::run(2, |rank| {
            let gas = layer(16, Motion::Drift).divide().unwrap();
            assert_eq!(gas.name(gas.own().start), 2048 * rank);
            advect(gas, 16, 1, true)
        });
        assert_eq!(reference, pieces.concat());
    }

    #[test]
    fn exhausted_donor_rejects_without_clipping() {
        let mut gas = layer(4, Motion::Fixed);
        gas.cells[7].tracers[0] = -1e-12;
        let cells = gas.cells.clone();
        let p = gas.prepare();
        assert!(matches!(
            gas.transport(&p, 1e-9, true),
            Err(GasError::Reservoir(7))
        ));
        assert_eq!(gas.cells, cells);
    }
}
