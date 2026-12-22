//! Pair oriented owner-local face components in the continuous periodic lift.
use super::{KineticPeriodicIndex3, Result};
use crate::three_d::{
    FaceKey3, GeometryError3,
    kinetic::{
        clock::{DyadicClock3, MissedStage3, StageTime3},
        contact::{
            OwnerConstraint3,
            topology::{FaceTopologyEvent3, FaceTopologyLimits3, OwnerFaceTopology3},
        },
    },
    oracle::lifted_face_key,
};
use std::{collections::BTreeMap, num::NonZeroUsize};

#[derive(Clone, Copy)]
struct Incidence {
    owner: usize,
    constraint: OwnerConstraint3,
}

/// Both original incidences have the same strict positive time components.
pub struct PeriodicFaceTopology3 {
    owners: Vec<OwnerFaceTopology3>,
    faces: BTreeMap<FaceKey3, [Incidence; 2]>,
}

pub struct PeriodicFaceWitness3 {
    pub face: FaceKey3,
    pub component: usize,
    pub root_fraction_bits: u8,
    pub root_bounds: [[u64; 2]; 2],
    pub stage: StageTime3,
    pub rejected: Vec<(StageTime3, MissedStage3)>,
}

impl PeriodicFaceWitness3 {
    /// Add guards and nested knots using this component's certificate.
    pub fn refinement_knots(&self, clock: DyadicClock3, level: u8) -> Result<Vec<u32>> {
        if clock.stage(self.stage.tick)? != self.stage {
            return Err(GeometryError3::EpochMismatch);
        }
        clock.component_knots(
            level,
            self.root_bounds,
            self.root_fraction_bits,
            self.stage.tick,
        )
    }

    /// The same certificate on the opt-in schedule with a coarse base grid.
    pub fn coarse_knots(&self, clock: DyadicClock3, base: u8) -> Result<Vec<u32>> {
        if clock.stage(self.stage.tick)? != self.stage {
            return Err(GeometryError3::EpochMismatch);
        }
        clock.coarse_component_knots(
            base,
            self.root_bounds,
            self.root_fraction_bits,
            self.stage.tick,
        )
    }
}

impl KineticPeriodicIndex3 {
    /// Build the complete indexed certificate for each owner. The index
    /// bounds the catalog size and the per-owner limits bound each proof.
    pub fn paired_face_topology(
        &self,
        max_planes: usize,
        limits: FaceTopologyLimits3,
    ) -> Result<PeriodicFaceTopology3> {
        let mut owners = Vec::with_capacity(self.sites.len());
        crate::parallel::visit_ordered(
            self.sites.len(),
            // The cost of a proof varies strongly between owners, so give
            // each worker several of them before the ordered barrier.
            NonZeroUsize::new(crate::parallel::team_size().saturating_mul(16)).unwrap(),
            NonZeroUsize::MIN,
            |i| {
                self.owner_path(i, max_planes)?
                    .face_components(limits)
                    .map(OwnerFaceTopology3::retain_component_endpoints)
            },
            |_, proof| -> Result<()> {
                owners.push(proof?);
                Ok(())
            },
        )?;
        let mut pending = BTreeMap::<_, [Option<Incidence>; 2]>::new();
        for (i, (owner, proof)) in self.sites.iter().zip(&owners).enumerate() {
            for &constraint in proof.components().keys() {
                let OwnerConstraint3::Neighbour(peer, image) = constraint else {
                    return Err(GeometryError3::InvalidTopology("wall in a periodic path"));
                };
                let (key, sign) = lifted_face_key(owner.id, peer, image)?;
                let slot = &mut pending.entry(key).or_default()[usize::from(sign < 0)];
                if slot
                    .replace(Incidence {
                        owner: i,
                        constraint,
                    })
                    .is_some()
                {
                    return Err(GeometryError3::FaceMismatch { key });
                }
            }
        }
        let mut faces = BTreeMap::new();
        for (key, incidences) in pending {
            let [Some(a), Some(b)] = incidences else {
                return Err(GeometryError3::FaceMismatch { key });
            };
            let (left, right) = (&owners[a.owner], &owners[b.owner]);
            let (l, r) = (
                &left.components()[&a.constraint],
                &right.components()[&b.constraint],
            );
            if l.len() != r.len() {
                return Err(GeometryError3::FaceMismatch { key });
            }
            for (p, q) in l.iter().zip(r) {
                if p.start_positive != q.start_positive
                    || p.end_positive != q.end_positive
                    || !same_time(
                        &left.events()[p.start],
                        &right.events()[q.start],
                        limits.fraction_bits,
                    )?
                    || !same_time(
                        &left.events()[p.end],
                        &right.events()[q.end],
                        limits.fraction_bits,
                    )?
                {
                    return Err(GeometryError3::FaceMismatch { key });
                }
            }
            faces.insert(key, [a, b]);
        }
        Ok(PeriodicFaceTopology3 { owners, faces })
    }
}

fn same_time(a: &FaceTopologyEvent3, b: &FaceTopologyEvent3, bits: u8) -> Result<bool> {
    if a.bounds != b.bounds {
        return Ok(false);
    }
    if a.bounds[0] == a.bounds[1] {
        return Ok(true);
    }
    let (a, b) = (&a.members[0], &b.members[0]);
    Ok(b.predicate.sign_at_root(&a.predicate, a.root_index, bits)? == 0)
}

impl PeriodicFaceTopology3 {
    pub fn keys(&self) -> impl ExactSizeIterator<Item = FaceKey3> + '_ {
        self.faces.keys().copied()
    }

    /// The geometry query uses only the canonical face key and the rounded
    /// physical stage. The candidate must find a stage for every component.
    pub fn witnesses(
        &self,
        clock: DyadicClock3,
        mut positive_face: impl FnMut(StageTime3, FaceKey3) -> Result<bool>,
    ) -> Result<Vec<PeriodicFaceWitness3>> {
        let mut witnesses = Vec::new();
        for (&face, &[incidence, _]) in &self.faces {
            self.face_witnesses(clock, face, incidence, &mut positive_face, &mut witnesses)?;
        }
        Ok(witnesses)
    }

    /// The same witnesses from independent queries on several workers. `S` is
    /// a private cache for one run of consecutive canonical faces; it must not
    /// change an answer.
    pub fn shared_witnesses<S: Default>(
        &self,
        clock: DyadicClock3,
        positive_face: impl Fn(&mut S, StageTime3, FaceKey3) -> Result<bool> + Sync + Send,
    ) -> Result<Vec<PeriodicFaceWitness3>> {
        const RUN: usize = 32;
        let faces: Vec<_> = self.faces.iter().map(|(&key, &[a, _])| (key, a)).collect();
        let mut witnesses = Vec::with_capacity(faces.len());
        crate::parallel::visit_ordered(
            faces.len().div_ceil(RUN),
            NonZeroUsize::new(crate::parallel::team_size().saturating_mul(16)).unwrap(),
            NonZeroUsize::MIN,
            |run| {
                let mut cache = S::default();
                let mut found = Vec::with_capacity(RUN);
                for &(face, incidence) in &faces[run * RUN..faces.len().min((run + 1) * RUN)] {
                    let mut query = |t, key| positive_face(&mut cache, t, key);
                    self.face_witnesses(clock, face, incidence, &mut query, &mut found)?;
                }
                Ok(found)
            },
            |_, found: Result<Vec<_>>| {
                witnesses.extend(found?);
                Ok(())
            },
        )?;
        Ok(witnesses)
    }

    fn face_witnesses(
        &self,
        clock: DyadicClock3,
        face: FaceKey3,
        incidence: Incidence,
        positive_face: &mut impl FnMut(StageTime3, FaceKey3) -> Result<bool>,
        witnesses: &mut Vec<PeriodicFaceWitness3>,
    ) -> Result<()> {
        let owner = &self.owners[incidence.owner];
        for (component, span) in owner.components()[&incidence.constraint].iter().enumerate() {
            let selection =
                owner.choose_component_stage(incidence.constraint, component, clock, |t| {
                    Ok(positive_face(t, face)?.then_some(()))
                })?;
            let Some((stage, ())) = selection.chosen else {
                return Err(GeometryError3::Unrepresentable(
                    "positive face has no admissible physical clock stage",
                ));
            };
            witnesses.push(PeriodicFaceWitness3 {
                face,
                component,
                root_fraction_bits: owner.fraction_bits(),
                root_bounds: [span.start, span.end].map(|i| owner.events()[i].bounds),
                stage,
                rejected: selection.rejected,
            });
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::three_d::{
        Boundary3, Domain3, Generator3, HalfSpaceOracle3, Image3, IndexedPeriodicFaces3,
        kinetic::frozen_periodic_cloud3,
    };
    use galaxy_types::{CellId, EntityId};
    use std::sync::Mutex;

    #[test]
    fn pairs_self_images_and_witnesses_the_rounded_wrapping_cloud() {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let id = CellId::new(EntityId::new(1, 1));
        let sites = [Generator3 {
            id,
            position: [0.25, 0.5, 0.75],
            winding: Image3([2, -1, 1]),
        }];
        let velocity = BTreeMap::from([(id, [2., -2., 1.])]);
        let index = KineticPeriodicIndex3::new(domain, &sites, &velocity, 1.).unwrap();
        let topology = index
            .paired_face_topology(
                512,
                FaceTopologyLimits3 {
                    fraction_bits: 52,
                    max_minors: 80_000,
                    max_root_occurrences: 100,
                    max_basis_checks: 400_000,
                },
            )
            .unwrap();
        let source = HalfSpaceOracle3::build(domain, &sites).unwrap();
        let clock = DyadicClock3::new(0., 1., 1.).unwrap();
        let stage = clock.stage(clock.ticks() / 2).unwrap();
        let cloud = frozen_periodic_cloud3(&source, &velocity, stage.elapsed_arg).unwrap();
        assert_ne!(cloud[0].winding, sites[0].winding);
        let rebuilt = HalfSpaceOracle3::build(domain, &cloud).unwrap();
        let keys: Vec<_> = topology.keys().collect();
        assert!(keys.into_iter().eq(rebuilt.faces().iter().map(|f| f.key)));
        let witnesses = topology
            .witnesses(clock, |t, key| {
                assert_eq!(t, stage);
                Ok(rebuilt.faces().iter().any(|f| f.key == key && f.area > 0.))
            })
            .unwrap();
        assert_eq!(witnesses.len(), 3);
        assert!(
            witnesses
                .iter()
                .all(|w| w.stage == stage && w.rejected.is_empty())
        );
    }

    #[test]
    fn worker_runs_select_the_serial_witnesses_on_a_shear() {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let sites: Vec<_> = (0..27)
            .map(|i| {
                let j = [i % 3, (i / 3) % 3, i / 9];
                // Break the lattice so that faces appear and vanish.
                let bump = |k: usize| 0.02 * ((3 * j[k] + 5 * j[(k + 1) % 3]) % 7) as f64;
                Generator3 {
                    id: CellId::new(EntityId::new(9, i as u64)),
                    position: std::array::from_fn(|k| (j[k] as f64 + 0.3 + bump(k)) / 3.),
                    winding: Image3::ZERO,
                }
            })
            .collect();
        let velocity: BTreeMap<_, _> = sites
            .iter()
            .map(|g| {
                let sine = |k: usize| (std::f64::consts::TAU * g.position[(k + 1) % 3]).sin();
                (g.id, std::array::from_fn(|k| 0.05 * sine(k)))
            })
            .collect();
        let clock = DyadicClock3::new(0., 0.0625, 1.).unwrap();
        let limits = FaceTopologyLimits3 {
            fraction_bits: 60,
            max_minors: 120_000,
            max_root_occurrences: 100_000,
            max_basis_checks: 50_000_000,
        };
        let source = HalfSpaceOracle3::build_indexed_periodic(domain, &sites).unwrap();
        let clouds = Mutex::new(BTreeMap::new());
        let positive = |t: StageTime3, key| {
            let mut clouds = clouds.lock().unwrap();
            let faces = clouds.entry(t.tick).or_insert_with(|| {
                let cloud = frozen_periodic_cloud3(&source, &velocity, t.elapsed_arg).unwrap();
                IndexedPeriodicFaces3::new(domain, &cloud).unwrap()
            });
            faces.positive_face(key)
        };
        let index = KineticPeriodicIndex3::new(domain, &sites, &velocity, 0.0625).unwrap();
        let summary = |found: Vec<PeriodicFaceWitness3>| -> Vec<_> {
            found
                .into_iter()
                .map(|w| {
                    (
                        w.face,
                        w.component,
                        w.root_bounds,
                        w.stage.tick,
                        w.rejected.len(),
                    )
                })
                .collect()
        };
        let topology = index.paired_face_topology(100_000, limits).unwrap();
        let serial = summary(topology.witnesses(clock, positive).unwrap());
        assert!(serial.len() > source.faces().len());
        let select = |topology: &PeriodicFaceTopology3| {
            topology.shared_witnesses(clock, |calls: &mut usize, t, key| {
                *calls += 1;
                positive(t, key)
            })
        };
        let team = crate::parallel::with_threads(4, || {
            select(&index.paired_face_topology(100_000, limits)?)
        });
        assert_eq!(summary(team.unwrap().unwrap()), serial);
        for workers in [1, 3] {
            let shared = crate::parallel::with_threads(workers, || select(&topology));
            assert_eq!(summary(shared.unwrap().unwrap()), serial);
        }
        let refused = crate::parallel::with_threads(3, || {
            topology.shared_witnesses(clock, |_: &mut (), _, _| Ok(false))
        })
        .unwrap();
        assert!(matches!(refused, Err(GeometryError3::Unrepresentable(_))));
    }

    #[cfg(feature = "large-geometry-budget")]
    #[test]
    fn pairs_every_face_on_a_16_cubed_periodic_path() {
        let n = 16;
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let sites: Vec<_> = (0..n * n * n)
            .map(|i| Generator3 {
                id: CellId::new(EntityId::new(73, i)),
                position: [i / (n * n), (i / n) % n, i % n].map(|k| (k as f64 + 0.5) / n as f64),
                winding: Image3::ZERO,
            })
            .collect();
        let speeds = sites.iter().map(|g| (g.id, [2., -1., 0.5])).collect();
        let clock = DyadicClock3::new(0., 1. / 16., 1.).unwrap();
        let index = KineticPeriodicIndex3::new(domain, &sites, &speeds, 1. / 16.).unwrap();
        let topology = crate::parallel::with_threads(4, || {
            index.paired_face_topology(
                100_000,
                FaceTopologyLimits3 {
                    fraction_bits: 60,
                    max_minors: 120_000,
                    max_root_occurrences: 100_000,
                    max_basis_checks: 50_000_000,
                },
            )
        })
        .unwrap()
        .unwrap();
        assert_eq!(topology.keys().len(), 3 * sites.len());
        let initial = HalfSpaceOracle3::try_supported_product(domain, &sites)
            .unwrap()
            .unwrap();
        let middle = clock.stage(clock.ticks() / 2).unwrap();
        let cloud =
            frozen_periodic_cloud3(initial.geometry(), &speeds, middle.elapsed_arg).unwrap();
        assert!(cloud.iter().any(|g| g.winding != Image3::ZERO));
        let geometry = HalfSpaceOracle3::try_supported_product(domain, &cloud)
            .unwrap()
            .unwrap();
        let faces: BTreeMap<_, _> = geometry
            .geometry()
            .faces()
            .iter()
            .map(|f| (f.key, f.area))
            .collect();
        assert!(topology.keys().eq(faces.keys().copied()));
        let positive = topology
            .witnesses(clock, |stage, key| {
                assert_eq!(stage, middle);
                Ok(faces[&key] > 0.)
            })
            .unwrap();
        assert_eq!(positive.len(), faces.len());
        assert!(positive.iter().all(|w| w.rejected.is_empty()));
    }
}
