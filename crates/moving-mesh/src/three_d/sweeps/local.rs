//! Swept volumes on two owner-local periodic meshes with a common cut.
//! Retain only incident faces. Never assemble the global graph or a global
//! field. The partition and generator ordinals are still common inputs.
use super::{ComponentSweep3, FaceKey3, FaceSweep3, Sum, SweepError3, exact};
use crate::three_d::{LocalMotionRates3, LocalSupportedGeometry3};
use galaxy_types::CellId;
use mhd_io::{Encoder, digest};
use mhd_parallel::{
    halo::{PeerPlan, RepeatedRows},
    reduction::Reductions,
};
use std::collections::BTreeMap;

mod endpoint;
mod exchange;
mod graph;
use endpoint::Endpoint;

type Result<T> = std::result::Result<T, SweepError3>;

fn check(layout: &impl Reductions, valid: bool) -> Result<()> {
    layout
        .agree(&[u8::from(valid)])
        .map_err(SweepError3::Distribution)?;
    if valid {
        Ok(())
    } else {
        Err(SweepError3::ExchangeCatalog)
    }
}

struct Bond {
    ordinals: [usize; 2],
    local: [Option<usize>; 2],
    slots: [usize; 2],
    endpoints: [Option<usize>; 2],
    row: FaceSweep3,
}

impl Bond {
    fn active(&self) -> bool {
        self.ordinals[0] != self.ordinals[1] && self.row.weight > 0.
    }
    fn incidences(&self) -> impl Iterator<Item = (usize, f64)> {
        self.local
            .into_iter()
            .zip([1., -1.])
            .filter_map(|(i, s)| i.map(|j| (j, s)))
    }
}

/// A finite-time ledger on one rank. Both incident ranks retain each cut
/// face. Only the canonical left rank publishes its correction and exchange.
/// The scalar diagnostics describe the whole periodic box.
pub struct LocalSweeps3<'a, L> {
    layout: &'a L,
    plan: PeerPlan<'a>,
    owners: Vec<CellId>,
    predictor: bool,
    generation: [u8; 32],
    bonds: BTreeMap<FaceKey3, Bond>,
    pub component: ComponentSweep3,
    pub max_raw_relative_defect: f64,
    pub max_corrected_relative_defect: f64,
    pub max_relative_face_correction: f64,
}

impl<'a, L: Reductions> LocalSweeps3<'a, L> {
    pub fn faces(&self) -> impl ExactSizeIterator<Item = (&FaceKey3, &FaceSweep3)> {
        self.bonds.iter().map(|(key, b)| (key, &b.row))
    }

    /// Indices in this rank's two patches. A missing endpoint supplies zero area and flux.
    pub fn endpoint_faces(&self, key: &FaceKey3) -> Option<[Option<usize>; 2]> {
        self.bonds.get(key).map(|b| b.endpoints)
    }

    /// Canonical left producers, including periodic self-images.
    pub fn produced(&self) -> impl Iterator<Item = (&FaceKey3, &FaceSweep3)> {
        self.bonds
            .iter()
            .filter(|(_, b)| b.local[0].is_some())
            .map(|(key, b)| (key, &b.row))
    }

    pub fn euler(
        old: &LocalMotionRates3<'_>,
        end: &LocalSupportedGeometry3,
        dt: f64,
        owners: &'a [usize],
        layout: &'a L,
    ) -> Result<Self> {
        Self::build(
            Endpoint::local(old.patch, Some(old)),
            Endpoint::local(end, None),
            dt,
            owners,
            layout,
        )
    }

    pub fn heun(
        old: &LocalMotionRates3<'_>,
        new: &LocalMotionRates3<'_>,
        dt: f64,
        owners: &'a [usize],
        layout: &'a L,
    ) -> Result<Self> {
        Self::build(
            Endpoint::local(old.patch, Some(old)),
            Endpoint::local(new.patch, Some(new)),
            dt,
            owners,
            layout,
        )
    }

    fn build(
        start: Endpoint<'_>,
        end: Endpoint<'_>,
        dt: f64,
        owners: &'a [usize],
        layout: &'a L,
    ) -> Result<Self> {
        let rank = layout.rank();
        let size = layout.ranks().get();
        let predictor = end.trajectory.is_none();
        let mut stamp = Encoder::new();
        stamp.bytes(&start.generation);
        stamp.bytes(&end.generation);
        stamp.float(dt);
        stamp.boolean(predictor);
        let generation = digest(&[b"local-sweep-v1", &stamp.finish()]);
        layout
            .agree(&generation)
            .map_err(SweepError3::Distribution)?;
        if !dt.is_finite() || dt <= 0. {
            return Err(SweepError3::InvalidTimestep);
        }
        let valid = rank < size
            && (size == 1 || layout.peer_halos())
            && !owners.is_empty()
            && u32::try_from(owners.len()).is_ok()
            && owners.len() == start.site_count
            && owners.len() == end.site_count
            && start.domain == end.domain
            && owners.iter().all(|&r| r < size)
            && start
                .owned_cells()
                .map(|(i, _)| i)
                .eq((0..owners.len()).filter(|&i| owners[i] == rank))
            && start
                .owned_cells()
                .map(|(i, c)| (i, c.generator.id))
                .eq(end.owned_cells().map(|(i, c)| (i, c.generator.id)));
        check(layout, valid)?;
        let same = predictor || start.trajectory == end.trajectory;
        layout
            .agree(&[u8::from(same)])
            .map_err(SweepError3::Distribution)?;
        if !same {
            return Err(SweepError3::ChangedTrajectory);
        }

        let length = start.domain.width.into_iter().fold(0., f64::max);
        let area_scale = length * length;
        if !area_scale.is_finite() || area_scale <= 0. {
            return Err(SweepError3::NonFinite);
        }
        let mut bonds = BTreeMap::new();
        let mut valid = true;
        for (stage, (rows, fraction)) in [
            (start.faces, if predictor { 1. } else { 0.5 }),
            (end.faces, 0.5),
        ]
        .into_iter()
        .enumerate()
        {
            for (j, f, flux) in rows {
                let pair = [
                    f.left as usize,
                    f.right.expect("validated periodic face") as usize,
                ];
                let b = bonds.entry(f.key).or_insert_with(|| Bond {
                    ordinals: pair,
                    local: [None; 2],
                    slots: [0; 2],
                    endpoints: [None; 2],
                    row: FaceSweep3 {
                        raw: 0.,
                        weight: 0.,
                        correction: 0.,
                    },
                });
                valid &= b.ordinals == pair && b.endpoints[stage].replace(j).is_none();
                if let Some(flux) = flux {
                    b.row.raw += dt * (fraction * flux);
                    b.row.weight += fraction * (f.area / area_scale);
                    valid &= b.row.raw.is_finite() && b.row.weight.is_finite() && b.row.weight > 0.;
                }
            }
        }
        check(layout, valid)?;
        let ordinals: Vec<_> = start.cells.iter().map(|&(i, _)| i).collect();
        let plan = LocalSupportedGeometry3::subscriptions(
            ordinals.iter().copied(),
            owners,
            layout,
            bonds.values().map(|b| b.ordinals),
        );
        for b in bonds.values_mut() {
            b.local = b.ordinals.map(|i| ordinals.binary_search(&i).ok());
            b.slots = b
                .ordinals
                .map(|i| plan.wanted.binary_search(&i).expect("incident slot"));
        }

        let n = ordinals.len();
        let mut raw = vec![Sum::default(); n];
        let volumes: Vec<_> = start
            .cells
            .iter()
            .zip(&end.cells)
            .map(|((_, a), (_, b))| [a.volume, b.volume])
            .collect();
        let mut scales: Vec<_> = volumes.iter().map(|[a, b]| a + b).collect();
        for b in bonds.values().filter(|b| b.active()) {
            for (i, sign) in b.incidences() {
                raw[i].add(sign * b.row.raw);
                scales[i] += b.row.raw.abs();
            }
        }
        let defects: Vec<_> = volumes
            .iter()
            .zip(raw)
            .map(|([a, b], f)| b - a - f.get())
            .collect();
        // Every closed periodic Voronoi patch covers the same connected
        // torus. Check reachability through positive non-self faces as well.
        let residual = exact::sum(layout, defects.iter().copied())?;
        let bound = 128. * f64::EPSILON * exact::sum(layout, scales.into_iter())?;
        let mut identity = [0i64; 2];
        if rank == owners[0] {
            let id = start.cells[0].1.generator.id.entity();
            identity = [id.namespace() as i64, id.counter() as i64];
        }
        // Exactly one contributor. Signed words preserve all 64 bits.
        let [ns, id] = layout.sum_words(identity);
        let anchor = CellId::new(galaxy_types::EntityId::new(ns as u64, id as u64));
        if residual.abs() > bound {
            return Err(SweepError3::IncompatibleComponent {
                anchor,
                residual,
                bound,
            });
        }
        let mut result = Self {
            plan,
            layout,
            predictor,
            generation,
            bonds,
            owners: start.cells.iter().map(|(_, c)| c.generator.id).collect(),
            component: ComponentSweep3 {
                anchor,
                count: owners.len(),
                raw_compatibility_residual: residual,
                grounded_condition_inf: 1.,
            },
            max_raw_relative_defect: 0.,
            max_corrected_relative_defect: 0.,
            max_relative_face_correction: 0.,
        };
        let (potentials, condition) = graph::solve(&result, &ordinals, &defects)?;
        result.component.grounded_condition_inf = condition;
        let corrections = result.publish(|_, b| {
            let [left, right] = b.slots;
            Ok([if b.active() {
                b.row.weight * (potentials[left] - potentials[right])
            } else {
                0.
            }])
        })?;
        let mut corrected = vec![Sum::default(); n];
        let mut face = 0_f64;
        for (b, [delta]) in result.bonds.values_mut().zip(corrections) {
            b.row.correction = delta;
            if !b.active() {
                continue;
            }
            for (i, sign) in b.incidences() {
                corrected[i].add(sign * (b.row.raw + delta));
                face = face.max(delta.abs() / volumes[i][0].min(volumes[i][1]));
            }
        }
        let mut after = 0_f64;
        let mut before = 0_f64;
        for (([a, b], d), f) in volumes.into_iter().zip(defects).zip(corrected) {
            before = before.max(d.abs() / a.max(b));
            let residual = (b - a - f.get()).abs() / a.max(b);
            after = if residual.is_finite() {
                after.max(residual)
            } else {
                f64::INFINITY
            };
        }
        let [before, after, face] = layout.maxima([before, after, face]);
        if !before.is_finite() || !face.is_finite() || !after.is_finite() {
            return Err(SweepError3::NonFinite);
        }
        if after > 1e-12 {
            return Err(SweepError3::Distribution(format!(
                "unclosed periodic volume, maximum relative defect {after:e}"
            )));
        }
        result.max_raw_relative_defect = before;
        result.max_corrected_relative_defect = after;
        result.max_relative_face_correction = face;
        Ok(result)
    }

    fn route<const N: usize>(&self) -> Result<Option<Box<dyn RepeatedRows<N> + '_>>> {
        if self.layout.ranks().get() == 1 {
            return Ok(None);
        }
        self.layout
            .repeat_peer_halo(
                "periodic-sweep",
                PeerPlan {
                    owners: self.plan.owners,
                    wanted: self.plan.wanted.clone(),
                    send: self.plan.send.clone(),
                },
            )
            .map(Some)
            .map_err(SweepError3::Distribution)
    }
}
