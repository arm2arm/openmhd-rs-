//! Optional one-interval delay at crossings of the comoving softening.
mod checkpoint;

use super::{ComovingSystem, Error, ParticleId, ShortRange};
use std::sync::Arc;
use std::time::{Duration, Instant};

/// Counts refer to slowing pairs. Each retained particle occurs once.
#[derive(Debug, Default)]
pub struct CrossingReport {
    pub inward: usize,
    pub outward: usize,
    /// Particle ID, proposed bin and retained bin in system order.
    pub retained: Vec<(ParticleId, u8, u8)>,
    /// Includes preparing the opening neighbour index when cold.
    pub preparation: Duration,
    /// True if the previous opening is comparable.
    pub compared: bool,
    /// TreePM only. Scheduled exact short pair half kicks, including fused or cached terms.
    pub tree_exact_kicks: u64,
    /// TreePM only. Scheduled accepted group half kicks, with the same multiplicities.
    pub tree_group_kicks: u64,
}

pub(super) struct History {
    pub(super) index: Arc<ShortRange>,
    bins: Vec<u8>,
    eta: f64,
    maximum: u8,
    width: f64,
}

impl History {
    pub(super) fn prepare(
        system: &ComovingSystem,
        bins: &mut [u8],
        eta: f64,
        maximum: u8,
        width: f64,
        report: &mut CrossingReport,
    ) -> Result<Self, Error> {
        let start = Instant::now();
        // The index tests exact endpoint separations for either force
        // model. It neither groups particles nor contributes tree forces.
        let index = match &system.block_short_range {
            Some(index) => Arc::clone(index),
            None => Arc::new(
                system
                    .mesh
                    .short_range(&system.particles)?
                    .ok_or(Error::Invalid("missing short force"))?,
            ),
        };
        // Remember the proposal rather than the applied bins. A retained
        // bin cannot by itself trigger another hold on the next step.
        let current = Self {
            index,
            bins: bins.to_vec(),
            eta,
            maximum,
            width,
        };
        if let Some(old) = system
            .block_mesh_force
            .as_ref()
            .and_then(|e| e.history.as_ref())
            && old.eta == eta
            && old.maximum == maximum
            && (old.width - width).abs() <= 64. * f64::EPSILON * width.max(1.)
        {
            let eps = system
                .mesh
                .comoving_softening()
                .ok_or(Error::Invalid("missing softening"))?;
            report.compared = true;
            old.delay(&current, eps, bins, report);
            for (i, &bin) in bins.iter().enumerate() {
                if bin != current.bins[i] {
                    report
                        .retained
                        .push((system.particles[i].id(), current.bins[i], bin));
                }
            }
        }
        report.preparation = start.elapsed();
        Ok(current)
    }

    fn delay(&self, current: &Self, eps: f64, bins: &mut [u8], report: &mut CrossingReport) {
        // A crossing is inside epsilon at precisely one opening. Visit it
        // from that index, once, owned by the previously fastest member.
        let old = &self.bins;
        let new = &current.bins;
        for (inside, outside, count) in [
            (&current.index, &self.index, &mut report.inward),
            (&self.index, &current.index, &mut report.outward),
        ] {
            for i in 0..old.len() {
                if old[i] <= new[i] {
                    continue;
                }
                inside.for_each_within(
                    i,
                    |j| {
                        (old[i] > old[j] || old[i] == old[j] && i < j)
                            && old[i] > new[j]
                            && inside.closer_than(i, j, eps)
                            && !outside.closer_than(i, j, eps)
                    },
                    |j, _, _| {
                        *count += 1;
                        bins[i] = old[i];
                        if old[i] == old[j] {
                            bins[j] = old[j];
                        }
                    },
                );
            }
        }
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    use crate::{ComovingParticle, EntityId, FlatLambdaCdm, ParticleMesh};

    fn states(before: &[f64], after: &[f64]) -> (Vec<ComovingParticle>, ComovingSystem) {
        let bg = FlatLambdaCdm::new(1., 0.3, 1.).unwrap();
        let mesh = ParticleMesh::gaussian_split_tsc(32, 1., 0.01).unwrap();
        let make = |x: &[f64]| {
            x.iter()
                .enumerate()
                .map(|(i, &r)| {
                    ComovingParticle::from_canonical_momentum(
                        ParticleId::new(EntityId::new(1, 100 + 3 * i as u64)),
                        bg.mean_density_today() / x.len() as f64,
                        [r, 0.5, 0.5],
                        [0.; 3],
                    )
                    .unwrap()
                })
                .collect::<Vec<_>>()
        };
        (
            make(before),
            ComovingSystem::new(bg, mesh, 1., make(after)).unwrap(),
        )
    }

    fn seed(s: &mut ComovingSystem, old: &[ComovingParticle], bins: &[u8]) {
        let index = Arc::new(s.mesh.short_range(old).unwrap().unwrap());
        s.block_mesh_force = Some(super::super::Endpoint {
            long: s
                .mesh
                .mesh_forces(&s.particles, s.background.gravitational_constant())
                .unwrap(),
            tree: None,
            history: Some(History {
                index,
                bins: bins.to_vec(),
                eta: 0.1,
                maximum: 12,
                width: 1.0001f64.ln(),
            }),
        });
    }

    fn delay(s: &ComovingSystem, bins: &mut [u8]) -> CrossingReport {
        let mut report = CrossingReport::default();
        History::prepare(s, bins, 0.1, 12, 1.0001f64.ln(), &mut report).unwrap();
        report
    }

    #[test]
    fn opposite_crossings_include_the_periodic_seam() {
        let (p, mut s) = states(&[0.985, 0.002, 0.5, 0.505], &[0.998, 0.002, 0.5, 0.52]);
        seed(&mut s, &p, &[0, 2, 2, 0]);
        let mut bins = [0, 1, 1, 0];
        let r = delay(&s, &mut bins);
        assert_eq!((r.inward, r.outward, r.retained.len()), (1, 1, 2));
        assert_eq!(bins, [0, 2, 2, 0]);
    }

    #[test]
    fn tied_and_shared_fast_members_are_held_once() {
        let (p, mut s) = states(&[0.45, 0.5, 0.55], &[0.494, 0.5, 0.506]);
        seed(&mut s, &p, &[3, 3, 1]);
        let mut bins = [2, 1, 2];
        let r = delay(&s, &mut bins);
        assert_eq!((r.inward, r.outward, r.retained.len()), (2, 0, 2));
        assert_eq!(bins, [3, 3, 2]);
    }

    #[test]
    fn a_crossing_alone_never_blocks_a_faster_proposal() {
        let (p, mut s) = states(&[0.45, 0.5, 0.501], &[0.494, 0.5, 0.501]);
        seed(&mut s, &p, &[1, 2, 2]);
        let mut bins = [3, 1, 0];
        let r = delay(&s, &mut bins);
        assert!(r.retained.is_empty());
        assert_eq!(bins, [3, 1, 0]);
    }

    #[test]
    fn rejected_step_preserves_one_reciprocal_delay() {
        let (p, mut s) = states(&[0.98, 0.002], &[0.998, 0.002]);
        seed(&mut s, &p, &[3, 0]);
        let ids = p.iter().map(|p| p.id()).collect::<Vec<_>>();
        assert!(s.block_step_to_crossing(1., 0.1, 12, &ids).is_err());
        let (report, rows, info) = s.block_step_to_crossing(1.0001, 0.1, 12, &ids).unwrap();
        assert_eq!(info.retained, vec![(ids[0], 0, 3)]);
        assert_eq!(report.particles_per_bin, [1, 0, 0, 1]);
        assert_ne!(rows[0].short_impulses[3][0], 0.);
        for axis in 0..3 {
            assert!(
                (rows[0].short_impulses[3][axis] + rows[1].short_impulses[3][axis]).abs() < 1e-14
            );
        }
        let history = s
            .block_mesh_force
            .as_ref()
            .unwrap()
            .history
            .as_ref()
            .unwrap();
        assert_eq!(history.bins, [0, 0]);
    }

    #[test]
    fn changed_and_ordinary_steps_reset_history() {
        let (_, mut s) = states(&[0.1, 0.2], &[0.1, 0.2]);
        let mut advance = |end, eta, max| {
            s.block_step_to_crossing(end, eta, max, &[])
                .unwrap()
                .2
                .compared
        };
        assert!(!advance(1.0001, 0.1, 12));
        assert!(advance(1.0001f64.powi(2), 0.1, 12));
        assert!(!advance(1.0001f64.powi(3), 0.2, 12));
        assert!(!advance(1.0001f64.powi(4), 0.2, 11));
        assert!(!advance(1.0001f64.powi(6), 0.2, 11));
        s.block_step_to(1.001, 0.1, 12).unwrap();
        assert!(s.block_mesh_force.as_ref().unwrap().history.is_none());
    }
}
