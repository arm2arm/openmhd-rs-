//! Exchange the three original defining halfspaces per clipped vertex. Reconstructing
//! the exact intersections preserves the dyadic coordinates and their rounding during
//! moment integration. Every receiver runs the ordinary manifold and closure checks.
use super::*;
use mhd_io::{Decoder, Encoder, digest};
use mhd_parallel::{layout::Layout, partition::Partition};
use std::{collections::btree_map::Entry, num::NonZeroUsize, ops::Range};

mod catalogue;

// An owner clip has at most 4,096 polygon incidences. Batching keeps each
// geometry gather below MPI's signed count limit even at the clipping cap.
const ROOT_PACKET_BATCH: NonZeroUsize = NonZeroUsize::new(1024).unwrap();

fn agree_root_export<T>(
    layout: &impl Layout,
    result: std::result::Result<T, String>,
) -> std::result::Result<T, String> {
    let agreed = layout.agree(if result.is_ok() {
        b"valid indexed export"
    } else {
        b"invalid indexed export"
    });
    let accepted = result?;
    agreed?;
    Ok(accepted)
}

struct IndexedClipPlan {
    cloud: IndexedPeriodicFaces3,
    generation: [u8; 32],
    owners: Vec<usize>,
}

impl IndexedClipPlan {
    fn new(
        domain: Domain3,
        sites: &[Generator3],
        partition: &Partition,
        ranks: NonZeroUsize,
        root_batch: Option<NonZeroUsize>,
    ) -> std::result::Result<Self, String> {
        if ranks != partition.ranks() {
            return Err("different layout and partition rank counts".into());
        }
        let cloud = IndexedPeriodicFaces3::new(domain, sites).map_err(|error| error.to_string())?;
        let (generation, owners) = cloud.clipping(false).clip_plan(partition, root_batch)?;
        Ok(Self {
            cloud,
            generation,
            owners,
        })
    }
}

/// A root-only indexed mesh and the generator catalogue footprint of this rank.
pub struct ScatteredIndexedGeometry3 {
    pub root: Option<(ValidatedGeometry3, Vec<u64>)>,
    pub local_coordinates: usize,
    pub total_coordinates: usize,
    pub received_catalogue_bytes: usize,
}

impl OwnerClipping<'_> {
    fn clip_plan(
        &self,
        partition: &Partition,
        root_batch: Option<NonZeroUsize>,
    ) -> std::result::Result<([u8; 32], Vec<usize>), String> {
        let mut id = Encoder::new();
        if self.bins.is_some() {
            id.string("openmhd-indexed-owner-clip-v2");
            id.usize(root_batch.map_or(0, NonZeroUsize::get));
        } else {
            id.string("openmhd-owner-clip-v1");
        }
        id.floats(&self.domain.width);
        id.floats(&self.domain.anchor);
        id.boolean(self.domain.boundary == Boundary3::Periodic);
        id.boolean(self.motion_bounds);
        id.boolean(self.supported);
        let mut owners = Vec::with_capacity(self.generators.len());
        for site in self.generators {
            let entity = site.id.entity();
            id.u64(entity.namespace());
            id.u64(entity.counter());
            id.floats(&site.position);
            for wind in site.winding.0 {
                id.u64(wind as u64);
            }
            owners.push(partition.owner(entity)?);
        }
        Ok((digest(&[&id.finish()]), owners))
    }

    fn packet(&self, owner: usize, generation: &[u8; 32]) -> std::result::Result<Vec<u8>, String> {
        self.packet_for(owner, owner, generation)
    }

    fn packet_for(
        &self,
        local_owner: usize,
        global_owner: usize,
        generation: &[u8; 32],
    ) -> std::result::Result<Vec<u8>, String> {
        let planes = self.planes(local_owner).map_err(|e| e.to_string())?;
        let mut budget = Budget::default();
        let polygons = self.clip(&planes, &mut budget).map_err(|e| e.to_string())?;
        let mut e = Encoder::new();
        e.bytes(generation);
        e.usize(global_owner);
        for n in [
            budget.predicates,
            budget.planes,
            budget.contacts,
            polygons.len(),
        ] {
            e.usize(n);
        }
        for p in polygons {
            e.usize(p.plane);
            e.usize(p.vertices.len());
            for v in p.vertices {
                for index in v.defining {
                    e.usize(index);
                }
            }
        }
        Ok(e.finish())
    }
    fn receive(
        &self,
        owner: usize,
        generation: &[u8; 32],
        packet: &[u8],
        result: &mut OwnerAssembly,
    ) -> std::result::Result<u64, String> {
        let mut d = Decoder::new(packet);
        if d.bytes()? != generation || d.usize()? != owner {
            return Err("different clipping generation or owner".into());
        }
        let predicates = d.usize()?;
        let planes_count = d.usize()?;
        let contacts = d.usize()?;
        let clipping = Budget {
            predicates,
            planes: planes_count,
            contacts,
        };
        if !result.budget.can_append(&clipping) {
            return Err(GeometryError3::ResourceLimit("predicate operations").to_string());
        }
        let planes = self.planes(owner).map_err(|e| e.to_string())?;
        if planes_count > planes.len() || contacts > predicates {
            return Err("invalid clipping work counters".into());
        }
        let count = d.count(16)?;
        if !(4..=clip::MAX_FACES).contains(&count) {
            return Err("invalid number of owner polygons".into());
        }
        let mut polygons = Vec::with_capacity(count);
        // Reconstruction performs extra local checks, excluded from the serial-equivalent
        // predicate ledger. Its own hard budget stays active.
        let mut extra = Budget::default();
        let mut intersections = BTreeMap::new();
        for _ in 0..count {
            let plane = d.usize()?;
            let n = d.count(24)?;
            if plane >= planes.len() || !(3..=256).contains(&n) {
                return Err("invalid owner polygon header".into());
            }
            let mut vertices = Vec::with_capacity(n);
            for _ in 0..n {
                let indices = [d.usize()?, d.usize()?, d.usize()?];
                if indices.iter().any(|&i| i >= planes.len()) {
                    return Err("unknown vertex support in clipping packet".into());
                }
                // Face incidences sharing a defining triple use the same immutable
                // planes. Charge each incidence to the reconstruction budget.
                let vertex = match intersections.entry(indices) {
                    Entry::Occupied(entry) => {
                        extra.tick().map_err(|e| e.to_string())?;
                        entry.into_mut()
                    }
                    Entry::Vacant(entry) => entry.insert(
                        clip::intersection(indices, &planes, &mut extra)
                            .map_err(|e| e.to_string())?,
                    ),
                };
                vertices.push(vertex.clone());
            }
            polygons.push(clip::Polygon { plane, vertices });
        }
        d.finish()?;
        self.check_cover(&polygons)
            .map_err(|error| error.to_string())?;
        result.budget.append(clipping);
        self.finish_owner(owner, &planes, polygons, result)
            .map_err(|e| e.to_string())?;
        Ok(predicates.max(1) as u64)
    }
}

fn gather_indexed<L, F>(
    receiver: Option<&OwnerClipping<'_>>,
    generation: &[u8; 32],
    total: usize,
    root_batch: Option<NonZeroUsize>,
    layout: &L,
    mut exchange: F,
) -> std::result::Result<Option<(ValidatedGeometry3, Vec<u64>)>, String>
where
    L: Layout,
    F: FnMut(Range<usize>) -> std::result::Result<Option<Vec<Vec<u8>>>, String>,
{
    let mut assembly = receiver.map(|_| {
        (
            assembly::PeriodicAssembly::default(),
            Vec::with_capacity(total),
        )
    });
    let mut append = |first, packets: Vec<Vec<u8>>| {
        let work = receiver.ok_or("indexed packets received outside the assembly rank")?;
        let (geometry, weights) = assembly
            .as_mut()
            .ok_or("missing indexed assembly on the receiving rank")?;
        layout.with_local_team(|| {
            let batch = NonZeroUsize::new(crate::parallel::team_size().saturating_mul(4)).unwrap();
            crate::parallel::visit_ordered(
                packets.len(),
                batch,
                NonZeroUsize::MIN,
                |relative| -> std::result::Result<_, String> {
                    let mut piece = OwnerAssembly::default();
                    let weight =
                        work.receive(first + relative, generation, &packets[relative], &mut piece)?;
                    Ok((piece, weight))
                },
                |relative, decoded| -> std::result::Result<(), String> {
                    let (piece, weight) = decoded?;
                    geometry
                        .append(
                            first + relative,
                            piece,
                            work.generators,
                            work.width,
                            work.length,
                        )
                        .map_err(|error| error.to_string())?;
                    weights.push(weight);
                    Ok(())
                },
            )
        })?
    };
    if let Some(batch) = root_batch {
        for first in (0..total).step_by(batch.get()) {
            let end = first + batch.get().min(total - first);
            let packets = exchange(first..end)?;
            let result = match packets {
                Some(packets) if packets.len() == end - first => append(first, packets),
                None if layout.rank() != 0 => Ok(()),
                _ => Err("incomplete indexed export batch".into()),
            };
            agree_root_export(layout, result)?;
        }
    } else {
        let packets = exchange(0..total)?
            .filter(|packets| packets.len() == total)
            .ok_or("incomplete indexed owner clipping exchange")?;
        append(0, packets)?;
    }
    let result = receiver
        .zip(assembly)
        .map(|(work, (geometry, weights))| {
            layout.with_local_team(|| {
                let mesh = geometry
                    .finish(work.domain, work.length, None)
                    .map_err(|error| error.to_string())?;
                Ok((mesh, weights))
            })?
        })
        .transpose();
    if root_batch.is_some() {
        agree_root_export(layout, result)
    } else {
        result
    }
}

impl HalfSpaceOracle3 {
    /// Clip rank-owned cells with the certified periodic index. Each rank
    /// reconstructs the shared geometry in persistent-ID order and returns
    /// the work weights for the next partition.
    pub fn build_indexed_layout<L: Layout>(
        domain: Domain3,
        sites: &[Generator3],
        partition: &Partition,
        layout: &L,
    ) -> std::result::Result<(ValidatedGeometry3, Vec<u64>), String> {
        Self::build_indexed_layout_inner(domain, sites, partition, layout, None)?
            .ok_or_else(|| "missing all-rank indexed geometry".into())
    }

    /// Gather the exact owner packets to rank zero and certify the exported mesh there.
    pub fn build_indexed_root_layout<L: Layout>(
        domain: Domain3,
        sites: &[Generator3],
        partition: &Partition,
        layout: &L,
    ) -> std::result::Result<Option<(ValidatedGeometry3, Vec<u64>)>, String> {
        Self::build_indexed_layout_inner(domain, sites, partition, layout, Some(ROOT_PACKET_BATCH))
    }

    /// Keep the full periodic catalogue at root and distribute each worker's
    /// certified candidate bins with local ownership markers. Exact vertex
    /// recovery and mesh closure run at root.
    pub fn build_indexed_scattered_layout<L: Layout>(
        root_input: Option<(Domain3, &[Generator3], &Partition)>,
        layout: &L,
    ) -> std::result::Result<ScatteredIndexedGeometry3, String> {
        let rank = layout.rank();
        let ranks = layout.ranks();
        let prepared = if rank == 0 {
            root_input
                .ok_or_else(|| String::from("indexed catalogue missing at root"))
                .and_then(|(domain, sites, partition)| {
                    IndexedClipPlan::new(domain, sites, partition, ranks, Some(ROOT_PACKET_BATCH))
                })
                .map(Some)
        } else {
            Ok(None)
        };
        let payload = layout.packet_from_root(|| {
            let plan = prepared
                .as_ref()
                .map_err(Clone::clone)?
                .as_ref()
                .ok_or("indexed catalogue missing at root")?;
            Ok(catalogue::packets(
                &plan.cloud,
                &plan.generation,
                &plan.owners,
                ranks.get(),
            ))
        })?;
        let prepared = prepared?;
        let decoded =
            catalogue::RankCatalogue::decode(&payload, rank, ranks.get()).and_then(|local| {
                if (rank == 0) != root_input.is_some()
                    || prepared.as_ref().is_some_and(|root| {
                        root.owners.len() != local.total_coordinates
                            || root.generation != local.generation
                    })
                {
                    return Err("inconsistent root input for indexed catalogue scatter".into());
                }
                Ok(local)
            });
        let agreement = match &decoded {
            Ok(local) => {
                let mut signature = Encoder::new();
                signature.bytes(&local.generation);
                signature.usize(local.total_coordinates);
                layout.agree(&signature.finish())
            }
            Err(_) => layout.agree(b"invalid indexed catalogue"),
        };
        let local = decoded?;
        agreement?;
        let work = prepared.as_ref().map(|plan| plan.cloud.clipping(false));
        let total_coordinates = local.total_coordinates;
        let local_coordinates = if rank == 0 {
            total_coordinates
        } else {
            local.coordinates()
        };
        let received_catalogue_bytes = if rank == 0 { 0 } else { payload.len() };
        drop(payload);
        let root = gather_indexed(
            work.as_ref(),
            &local.generation,
            total_coordinates,
            Some(ROOT_PACKET_BATCH),
            layout,
            |window| {
                let first = window.start;
                let count = window.len();
                let root_owners = prepared.as_ref().map(|plan| &plan.owners[window.clone()]);
                let owned: Vec<_> = match root_owners {
                    Some(owners) => owners
                        .iter()
                        .enumerate()
                        .filter_map(|(i, &owner)| (owner == 0).then_some(i))
                        .collect(),
                    None => {
                        let start = local.owned_ordinals.partition_point(|&i| i < first);
                        let end = local.owned_ordinals.partition_point(|&i| i < window.end);
                        local.owned_ordinals[start..end]
                            .iter()
                            .map(|i| i - first)
                            .collect()
                    }
                };
                layout.owned_packets_to_root(count, &owned, root_owners, |relative| match &work {
                    Some(clipping) => clipping.packet(first + relative, &local.generation),
                    None => local.packet(first + relative),
                })
            },
        )?;
        Ok(ScatteredIndexedGeometry3 {
            root,
            local_coordinates,
            total_coordinates,
            received_catalogue_bytes,
        })
    }

    fn build_indexed_layout_inner<L: Layout>(
        domain: Domain3,
        sites: &[Generator3],
        partition: &Partition,
        layout: &L,
        root_batch: Option<NonZeroUsize>,
    ) -> std::result::Result<Option<(ValidatedGeometry3, Vec<u64>)>, String> {
        let prepared = IndexedClipPlan::new(domain, sites, partition, layout.ranks(), root_batch);
        // All ranks participate in agreement even if local preparation fails.
        match &prepared {
            Ok(plan) => layout.agree(&plan.generation)?,
            Err(_) => layout.agree(b"invalid indexed tessellation input")?,
        }
        let plan = prepared?;
        let work = plan.cloud.clipping(false);
        gather_indexed(
            (root_batch.is_none() || layout.rank() == 0).then_some(&work),
            &plan.generation,
            plan.owners.len(),
            root_batch,
            layout,
            |window| {
                let first = window.start;
                let owners = &plan.owners[window];
                let compute = |relative| work.packet(first + relative, &plan.generation);
                if root_batch.is_some() {
                    layout.packets_to_root(owners, compute)
                } else {
                    layout.packets(owners, compute).map(Some)
                }
            },
        )
    }

    /// Exact rank-owned clipping with a conservative, full-generator halo.
    /// Measured work per persistent owner can weight the next Morton partition.
    pub fn build_motion_layout<L: Layout>(
        domain: Domain3,
        sites: &[Generator3],
        partition: &Partition,
        layout: &L,
    ) -> std::result::Result<(ValidatedGeometry3, Vec<u64>), String> {
        Self::layout_inner(domain, sites, partition, layout, true, None)
    }
    /// Static geometry with the same plane inventory as the serial reference.
    pub fn build_layout<L: Layout>(
        domain: Domain3,
        sites: &[Generator3],
        partition: &Partition,
        layout: &L,
    ) -> std::result::Result<(ValidatedGeometry3, Vec<u64>), String> {
        Self::layout_inner(domain, sites, partition, layout, false, None)
    }
    /// Retains every active periodic bisector used by the differentiable field operators.
    pub fn build_supported_layout<L: Layout>(
        domain: Domain3,
        sites: &[Generator3],
        partition: &Partition,
        layout: &L,
    ) -> std::result::Result<(SupportedGeometry3, Vec<u64>), String> {
        if domain.boundary != Boundary3::Periodic {
            return Err(GeometryError3::InvalidDomain.to_string());
        }
        let mut support = Vec::new();
        let (geometry, weights) =
            Self::layout_inner(domain, sites, partition, layout, false, Some(&mut support))?;
        Ok((
            SupportedGeometry3 {
                geometry,
                support,
                cartesian_product: false,
            },
            weights,
        ))
    }
    fn layout_inner<L: Layout>(
        domain: Domain3,
        sites: &[Generator3],
        partition: &Partition,
        layout: &L,
        motion_bounds: bool,
        catalog: Option<&mut Vec<FaceSupport3>>,
    ) -> std::result::Result<(ValidatedGeometry3, Vec<u64>), String> {
        if layout.ranks() != partition.ranks() {
            return Err("different layout and partition rank counts".into());
        }
        let generators = inputs(domain, sites).map_err(|e| e.to_string())?;
        let width = domain.width.map(D::from_f64);
        let length = domain.width.into_iter().fold(0.0_f64, f64::max);
        let work = OwnerClipping {
            generators: &generators,
            domain,
            width: &width,
            length,
            motion_bounds,
            bins: None,
            supported: catalog.is_some(),
        };
        let (generation, owners) = work.clip_plan(partition, None)?;
        let parts = layout.packets(&owners, |i| work.packet(i, &generation))?;
        if parts.len() != owners.len() {
            return Err("incomplete owner clipping exchange".into());
        }
        let mut result = OwnerAssembly::default();
        let mut weights = Vec::with_capacity(parts.len());
        for (i, p) in parts.into_iter().enumerate() {
            weights.push(work.receive(i, &generation, &p, &mut result)?);
        }
        let g = Self::finish_geometry(result, &generators, domain, width, length, catalog)
            .map_err(|e| e.to_string())?;
        Ok((g, weights))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use galaxy_types::EntityId;
    use mhd_parallel::{layout::LocalLayout, partition::Site};
    use std::cell::RefCell;

    struct RecordingRoot {
        sizes: RefCell<Vec<usize>>,
        truncate_batch: Option<usize>,
    }

    impl Layout for RecordingRoot {
        fn rank(&self) -> usize {
            0
        }

        fn ranks(&self) -> NonZeroUsize {
            NonZeroUsize::MIN
        }

        fn packets<F>(
            &self,
            owners: &[usize],
            compute: F,
        ) -> std::result::Result<Vec<Vec<u8>>, String>
        where
            F: Fn(usize) -> std::result::Result<Vec<u8>, String> + Send + Sync,
        {
            LocalLayout(self.ranks()).packets(owners, compute)
        }

        fn packets_to_root<F>(
            &self,
            owners: &[usize],
            compute: F,
        ) -> std::result::Result<Option<Vec<Vec<u8>>>, String>
        where
            F: Fn(usize) -> std::result::Result<Vec<u8>, String> + Send + Sync,
        {
            let mut sizes = self.sizes.borrow_mut();
            let truncate = self.truncate_batch == Some(sizes.len());
            sizes.push(owners.len());
            let mut packets = self.packets(owners, compute)?;
            if truncate {
                packets.pop();
            }
            Ok(Some(packets))
        }
    }

    #[test]
    fn indexed_root_gathers_bounded_batches_without_reordering_geometry() {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let generators: Vec<_> = (0..8)
            .map(|i| Generator3 {
                id: CellId::new(EntityId::new(1, i)),
                position: std::array::from_fn(|axis| {
                    0.25 + 0.5 * ((i >> axis) & 1) as f64 + i as f64 / 256.0
                }),
                winding: Image3::ZERO,
            })
            .collect();
        let sites: Vec<_> = generators
            .iter()
            .map(|site| Site {
                id: site.id.entity(),
                position: site.position,
                weight: 1,
            })
            .collect();
        let partition =
            Partition::new(&sites, domain.anchor, domain.width, NonZeroUsize::MIN).unwrap();
        let run = |layout| {
            HalfSpaceOracle3::build_indexed_layout_inner(
                domain,
                &generators,
                &partition,
                layout,
                NonZeroUsize::new(3),
            )
        };
        let root = RecordingRoot {
            sizes: RefCell::default(),
            truncate_batch: None,
        };
        let (actual, weights) = run(&root).unwrap().unwrap();
        assert_eq!(*root.sizes.borrow(), [3, 3, 2]);
        let (reference, expected_weights) = HalfSpaceOracle3::build_indexed_layout(
            domain,
            &generators,
            &partition,
            &LocalLayout(NonZeroUsize::MIN),
        )
        .unwrap();
        let data = |mesh: &ValidatedGeometry3| {
            format!("{:?}|{:?}|{:?}", mesh.cells(), mesh.faces(), mesh.quality())
        };
        assert_eq!(data(&actual), data(&reference));
        assert_eq!(weights, expected_weights);

        let incomplete = RecordingRoot {
            sizes: RefCell::default(),
            truncate_batch: Some(1),
        };
        assert!(
            matches!(run(&incomplete), Err(error) if error == "incomplete indexed export batch")
        );
        assert_eq!(*incomplete.sizes.borrow(), [3, 3]);
    }
}
