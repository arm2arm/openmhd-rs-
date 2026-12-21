//! One sealed measurement block per contributing owner in a bounded tile.
//! The ownership vector supplies the interleave order. A block never contains
//! an unrelated cell, and idle ranks still verify every producer's digest.
use super::*;

pub(super) struct Tile {
    pub(super) ranks: Vec<usize>,
    start: usize,
    groups: Vec<Vec<usize>>,
    pub(super) slots: Vec<usize>,
}

impl Tile {
    pub(super) fn new(start: usize, placement: &[usize]) -> Self {
        // Allocate by the number of participating ranks, even on a sparse cut.
        let mut lookup = BTreeMap::new();
        let mut ranks = Vec::new();
        let mut groups = Vec::new();
        let mut slots = Vec::with_capacity(placement.len());
        for (i, &rank) in placement.iter().enumerate() {
            let slot = *lookup.entry(rank).or_insert_with(|| {
                ranks.push(rank);
                groups.push(Vec::new());
                groups.len() - 1
            });
            groups[slot].push(start + i);
            slots.push(slot);
        }
        Self {
            ranks,
            start,
            groups,
            slots,
        }
    }

    pub(super) fn record<const MODE: u8>(
        &self,
        pair: &patch::Paired,
        rank: usize,
        slot: usize,
    ) -> Wire<Vec<u8>> {
        if self.ranks.get(slot) != Some(&rank) {
            return Err("wrong drift block producer".into());
        }
        let ids = &self.groups[slot];
        let first = pair
            .patch
            .indices
            .binary_search(&ids[0])
            .map_err(|_| "missing first cell of drift block")?;
        let range = first..first + ids.len();
        if pair.patch.indices.get(range.clone()) != Some(ids.as_slice()) {
            return Err("drift block disagrees with owner directory".into());
        }
        let mut out = Encoder::new();
        out.bytes(&pair.patch.generation);
        out.usize(self.start);
        out.usize(rank);
        out.usize(ids.len());
        let mut charge = summary(
            pair.charges
                .get(range.clone())
                .ok_or("missing drift charges")?,
        )?;
        if owner_fans(MODE) {
            // Maxima are idempotent. Include the rank-wide shared closure
            // in each tile it contributes to, even on disjoint owner cuts.
            for (peak, x) in charge
                .closure
                .iter_mut()
                .zip(pair.patch.support.shared_closure)
            {
                if !(0.0..=1e-10).contains(&x) {
                    return Err("invalid owner closure".into());
                }
                *peak = peak.max(x);
            }
        }
        charge.write(&mut out);
        for (s, &index) in range.zip(ids) {
            pair.write_cell::<MODE>(&mut out, index, s)?;
        }
        Ok(seal(tag(MODE), &out.finish()))
    }

    pub(super) fn decode<const MODE: u8>(
        &self,
        state: &mut Inventory<MODE>,
        packets: &[Vec<u8>],
        motion: &Drift<'_>,
        patch: &LocalSupportedGeometry3,
        cut: SupportCut<'_>,
    ) -> Wire<()> {
        if !grouped(MODE) || self.start != state.cells.len() || packets.len() != self.ranks.len() {
            return Err("incomplete or misplaced drift blocks".into());
        }
        let mut readers = Vec::with_capacity(packets.len());
        for (slot, (packet, &rank)) in packets.iter().zip(&self.ranks).enumerate() {
            let payload = unseal(packet, tag(MODE))?;
            // unseal borrows a subslice. Keep offsets relative to the
            // original allocation without assuming a fixed envelope size.
            let base = payload.as_ptr().addr() - packet.as_ptr().addr();
            let mut input = Decoder::new(payload);
            let n = self.groups[slot].len();
            if input.bytes()? != patch.generation
                || input.usize()? != self.start
                || input.usize()? != rank
                || input.usize()? != n
            {
                return Err("drift block generation, tile, producer or coverage".into());
            }
            state.charge(&mut input, n)?;
            state.measure_packet(rank == cut.rank, packet.len());
            readers.push((input, base));
        }
        for &slot in &self.slots {
            let (input, base) = &mut readers[slot];
            state.append_cell(input, motion, patch, cut, *base)?;
        }
        for (input, _) in readers {
            input.finish()?;
        }
        Ok(())
    }
}

impl crate::three_d::routed_faces::publication::Packed {
    // Same grouped wire fields as read_face for OWNED and LOCAL_MOMENTS.
    // The global ordinal already identifies the positive-side cell.
    pub(in crate::three_d) fn read_block_face(
        bytes: &[u8],
        right: u32,
        image: Image3,
        normal: Vec3,
    ) -> Wire<(f64, Vec3, f64)> {
        let mut input = Decoder::new(bytes);
        if incident::read_pair(&mut input)? != (right as usize, image) {
            return Err("misplaced deferred owner surface".into());
        }
        let area = positive(&mut input)?;
        let centroid = vector(&mut input)?;
        let (distance, _) = read_distance(&mut input, true, centroid, normal)?;
        Ok((area, centroid, distance))
    }
}

// Clipping has already checked each owner's local budget. Preserve exact
// integer totals and maxima without publishing one cost row per generator.
fn summary(rows: &[Charge]) -> Wire<Charge> {
    let mut total = Charge::default();
    for row in rows {
        for (sum, n) in [
            (&mut total.kept, row.kept),
            (&mut total.bytes, row.bytes),
            (&mut total.work.predicates, row.work.predicates),
            (&mut total.work.contacts, row.work.contacts),
            (&mut total.work.planes, row.work.planes),
        ] {
            *sum = sum.checked_add(n).ok_or("drift block cost overflow")?;
        }
        for (peak, x) in total.closure.iter_mut().zip(row.closure) {
            if !x.is_finite() || x < 0. {
                return Err("invalid drift closure residual".into());
            }
            *peak = peak.max(x);
        }
    }
    Ok(total)
}

#[cfg(test)]
mod tests {
    use super::super::super::tests::fixture;
    use super::*;
    use mhd_parallel::layout::LocalLayout;

    #[test]
    fn interleaved_nonzero_tile_and_invalid_costs() {
        let tile = Tile::new(TILE, &[9, 2, 9, 7, 2, 9]);
        assert_eq!(tile.ranks, [9, 2, 7]);
        assert_eq!(tile.slots, [0, 1, 0, 2, 1, 0]);
        assert_eq!(tile.groups[0], [TILE, TILE + 2, TILE + 5]);
        assert_eq!(tile.groups[1], [TILE + 1, TILE + 4]);
        assert_eq!(tile.groups[2], [TILE + 3]);
        let mut rows = [Charge::default(), Charge::default()];
        rows[0].bytes = usize::MAX;
        rows[1].bytes = 1;
        assert!(summary(&rows).is_err());
        rows[0].bytes = 0;
        rows[0].closure[0] = f64::NAN;
        assert!(summary(&rows).is_err());
    }

    #[test]
    fn verify_block_membership_and_exact_distance_escape() -> Wire<()> {
        let (domain, sites) = fixture();
        let layout = LocalLayout(NonZeroUsize::MIN);
        let owners = [0; 8];
        let cut = SupportCut {
            owners: &owners,
            rank: 0,
        };
        let start = mesh(HalfSpaceOracle3::build_supported_periodic(domain, &sites))?;
        let path = GeneratorPath3::new(start.geometry());
        let v = sites.iter().map(|g| (g.id, [0.; 3])).collect();
        let motion = Drift {
            path: &path,
            velocities: &v,
            dt: 0.25,
        };
        let cloud = mesh(IndexedPeriodicFaces3::new(domain, &sites))?;
        let pair = cloud
            .clipping(true)
            .paired(&[41; 32], &owners, 0, &layout, None, false)?
            .unwrap();
        let tile = Tile::new(0, &owners);
        let packet = tile.record::<BLOCKS>(&pair, 0, 0)?;
        assert!(tile.record::<BLOCKS>(&pair, 1, 0).is_err());
        let decode = |rows: &[Vec<u8>]| {
            tile.decode(
                &mut Inventory::<BLOCKS>::new(&pair, (8, false)),
                rows,
                &motion,
                &pair.patch,
                cut,
            )
        };
        decode(std::slice::from_ref(&packet))?;
        assert!(decode(&[]).is_err());
        let payload = unseal(&packet, tag(BLOCKS))?;
        // Reseal individually damaged generation, tile, producer, coverage
        // and first cell ordinal. A valid checksum is insufficient.
        for offset in [8, 40, 48, 56, 128 + 89 + 4] {
            let mut altered = payload.to_vec();
            altered[offset] ^= 1;
            assert!(decode(&[seal(tag(BLOCKS), &altered)]).is_err());
        }
        let mut trailing = payload.to_vec();
        trailing.push(0);
        assert!(decode(&[seal(tag(BLOCKS), &trailing)]).is_err());
        assert!(decode(&[seal(tag(BLOCKS), &payload[..payload.len() - 1])]).is_err());
        let mut face = pair.patch.faces[0].clone();
        let left = face.left as usize;
        let dot = moments::dot(face.centroid_offset, face.normal);
        for explicit in [false, true] {
            face.plane_distance = f64::from_bits(dot.to_bits() ^ u64::from(explicit));
            let bytes = face_record::<BLOCKS>(&face, pair.patch.support.translations[0])?;
            assert_eq!(bytes.len(), if explicit { 49 } else { 41 });
            let mut input = Decoder::new(&bytes);
            let (got, _, sent) = read_face::<BLOCKS>(&mut input, &motion, left, motion.at(left)?)?;
            input.finish()?;
            assert_eq!(sent, explicit);
            assert!(got.same_surface(&face));
            let packed = crate::three_d::routed_faces::publication::Packed::read_block_face;
            let right = face.right.unwrap();
            let image = face.right_wrapped_image;
            let (area, centroid, d) = packed(&bytes, right, image, face.normal)?;
            assert_eq!(area.to_bits(), face.area.to_bits());
            assert_eq!(
                centroid.map(f64::to_bits),
                face.centroid_offset.map(f64::to_bits)
            );
            assert_eq!(d.to_bits(), face.plane_distance.to_bits());
            assert!(packed(&bytes, right + 1, image, face.normal).is_err());
            assert!(packed(&bytes[..bytes.len() - 1], right, image, face.normal).is_err());
        }
        Ok(())
    }
}
