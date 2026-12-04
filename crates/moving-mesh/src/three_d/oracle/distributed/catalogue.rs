//! Rank-specific generator coordinates with the exact cover chosen at root.
use super::*;
use crate::three_d::exact::MAX_WORDS;
use galaxy_types::EntityId;

pub(super) fn packets(
    cloud: &IndexedPeriodicFaces3,
    generation: &[u8; 32],
    owners: &[usize],
    ranks: usize,
) -> Vec<Vec<u8>> {
    let clipping = cloud.clipping(false);
    let (size, radius) = cloud.cover();
    let (_, exponent, words) = radius.components();
    let mut common = Encoder::new();
    common.bytes(generation);
    common.floats(&clipping.domain.anchor);
    common.floats(&clipping.domain.width);
    common.usize(size as usize);
    common.i32(exponent);
    common.usize(words.len());
    for &word in words {
        common.i32(word as i32);
    }
    common.usize(owners.len());
    let common = common.finish();

    cloud
        .worker_ordinals(owners, ranks)
        .into_iter()
        .enumerate()
        .map(|(rank, ordinals)| {
            let mut packet = Encoder::new();
            packet.usize(rank);
            packet.bytes(&common);
            packet.usize(ordinals.len());
            for ordinal in ordinals {
                let generator = clipping.generators[ordinal];
                packet.usize(ordinal);
                packet.boolean(owners[ordinal] == rank);
                packet.u64(generator.id.entity().namespace());
                packet.u64(generator.id.entity().counter());
                packet.floats(&generator.position);
                for image in generator.winding.0 {
                    packet.u64(image as u64);
                }
            }
            packet.finish()
        })
        .collect()
}

pub(super) struct RankCatalogue {
    pub generation: [u8; 32],
    pub total_coordinates: usize,
    pub owned_ordinals: Vec<usize>,
    ordinals: Vec<usize>,
    cloud: Option<IndexedPeriodicFaces3>,
}

impl RankCatalogue {
    pub(super) fn decode(
        body: &[u8],
        rank: usize,
        ranks: usize,
    ) -> std::result::Result<Self, String> {
        let mut packet = Decoder::new(body);
        if rank >= ranks || packet.usize()? != rank {
            return Err("indexed catalogue delivered to the wrong rank".into());
        }
        let mut header = Decoder::new(packet.bytes()?);
        let generation = <[u8; 32]>::try_from(header.bytes()?)
            .map_err(|_| "invalid indexed catalogue generation")?;
        let domain = Domain3 {
            anchor: header.floats()?,
            width: header.floats()?,
            boundary: Boundary3::Periodic,
        };
        let size = header.usize()?;
        let exponent = header.i32()?;
        let count = header.count(4)?;
        if count > MAX_WORDS {
            return Err("invalid size of the exact cover radius".into());
        }
        let words = (0..count)
            .map(|_| header.i32().map(|word| word as u32))
            .collect::<std::result::Result<_, _>>()?;
        let radius = D::cover_radius_squared(exponent, words).map_err(|error| error.to_string())?;
        let total_coordinates = header.usize()?;
        if total_coordinates > HalfSpaceOracle3::MAX_INDEXED_GENERATORS
            || !size.is_power_of_two()
            || size
                .checked_pow(3)
                .is_none_or(|bins| bins > total_coordinates)
        {
            return Err("invalid indexed catalogue size or cover dimensions".into());
        }
        header.finish()?;

        let count = packet.count(73)?;
        if count > total_coordinates || (rank == 0 && count != 0) {
            return Err("invalid indexed worker catalogue size".into());
        }
        let mut ordinals = Vec::with_capacity(count);
        let mut owned_ordinals = Vec::new();
        let mut sites: Vec<Generator3> = Vec::with_capacity(count);
        for _ in 0..count {
            let ordinal = packet.usize()?;
            let owned = packet.boolean()?;
            let id = CellId::new(EntityId::new(packet.u64()?, packet.u64()?));
            if ordinal >= total_coordinates
                || ordinals.last().is_some_and(|&last| last >= ordinal)
                || sites.last().is_some_and(|last| last.id >= id)
            {
                return Err("noncanonical indexed worker catalogue row".into());
            }
            ordinals.push(ordinal);
            if owned {
                owned_ordinals.push(ordinal);
            }
            sites.push(Generator3 {
                id,
                position: packet.floats()?,
                winding: Image3([
                    packet.u64()? as i64,
                    packet.u64()? as i64,
                    packet.u64()? as i64,
                ]),
            });
        }
        packet.finish()?;
        if count != 0 && owned_ordinals.is_empty() {
            return Err("indexed worker catalogue lacks an owned generator".into());
        }
        let cloud = if sites.is_empty() {
            None
        } else {
            Some(
                IndexedPeriodicFaces3::from_root_cover(domain, &sites, size as i64, radius)
                    .map_err(|error| error.to_string())?,
            )
        };
        Ok(Self {
            generation,
            total_coordinates,
            owned_ordinals,
            ordinals,
            cloud,
        })
    }

    pub(super) fn coordinates(&self) -> usize {
        self.ordinals.len()
    }

    pub(super) fn packet(&self, global_owner: usize) -> std::result::Result<Vec<u8>, String> {
        if self.owned_ordinals.binary_search(&global_owner).is_err() {
            return Err("generator is outside local clipping ownership".into());
        }
        let local = self
            .ordinals
            .binary_search(&global_owner)
            .map_err(|_| "missing owned generator in the worker catalogue")?;
        self.cloud
            .as_ref()
            .ok_or("missing local indexed cover")?
            .clipping(false)
            .packet_for(local, global_owner, &self.generation)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use mhd_parallel::partition::Site;

    fn plan(side: u64, ranks: usize) -> IndexedClipPlan {
        let domain = Domain3 {
            anchor: [0.0; 3],
            width: [1.0; 3],
            boundary: Boundary3::Periodic,
        };
        let generators: Vec<_> = (0..side.pow(3))
            .rev()
            .map(|ordinal| Generator3 {
                id: CellId::new(EntityId::new(1, ordinal)),
                position: [
                    ordinal % side,
                    (ordinal / side) % side,
                    ordinal / (side * side),
                ]
                .map(|coordinate| (coordinate as f64 + 0.5) / side as f64),
                winding: Image3([i64::from(ordinal % 5 == 0), 0, -1]),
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
        let ranks = NonZeroUsize::new(ranks).unwrap();
        let partition = Partition::new(&sites, domain.anchor, domain.width, ranks).unwrap();
        IndexedClipPlan::new(
            domain,
            &generators,
            &partition,
            ranks,
            Some(ROOT_PACKET_BATCH),
        )
        .unwrap()
    }

    #[test]
    fn worker_subset_matches_exact_periodic_clipping_packets() {
        let full = plan(8, 64);
        let shapes = packets(&full.cloud, &full.generation, &full.owners, 64);
        let clipping = full.cloud.clipping(false);
        for rank in [1, 21, 63] {
            let worker = RankCatalogue::decode(&shapes[rank], rank, 64).unwrap();
            assert!(worker.coordinates() < full.owners.len());
            assert_eq!(worker.total_coordinates, full.owners.len());
            assert_eq!(worker.generation, full.generation);
            let owned: Vec<_> = full
                .owners
                .iter()
                .enumerate()
                .filter_map(|(i, &owner)| (owner == rank).then_some(i))
                .collect();
            assert_eq!(worker.owned_ordinals, owned);
            for &ordinal in &worker.ordinals {
                if full.owners[ordinal] == rank {
                    assert_eq!(
                        worker.packet(ordinal).unwrap(),
                        clipping.packet(ordinal, &full.generation).unwrap()
                    );
                } else {
                    assert!(worker.packet(ordinal).is_err());
                }
            }
        }
    }

    #[test]
    fn empty_worker_gets_no_coordinates_and_wrong_rank_is_rejected() {
        let full = plan(1, 4);
        let shapes = packets(&full.cloud, &full.generation, &full.owners, 4);
        assert_eq!(full.owners, [2]);
        let empty = RankCatalogue::decode(&shapes[1], 1, 4).unwrap();
        assert_eq!(empty.coordinates(), 0);
        assert!(empty.owned_ordinals.is_empty());
        assert!(empty.packet(0).is_err());
        assert!(RankCatalogue::decode(&shapes[1], 2, 4).is_err());
        let worker = RankCatalogue::decode(&shapes[2], 2, 4).unwrap();
        assert_eq!(worker.coordinates(), 1);
        assert_eq!(worker.owned_ordinals, [0]);
        assert_eq!(
            worker.packet(0).unwrap(),
            full.cloud
                .clipping(false)
                .packet(0, &full.generation)
                .unwrap()
        );
    }
}
