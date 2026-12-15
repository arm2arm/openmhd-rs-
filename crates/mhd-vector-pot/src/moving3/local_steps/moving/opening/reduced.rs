//! Reduce one tile of path predicates in global cell order. Each participating
//! owner checks all its cells on its rank team and publishes one record.
use super::*;

struct Group {
    rank: usize,
    indices: Vec<usize>,
}

fn groups(start: usize, owners: &[usize]) -> Vec<Group> {
    let mut by_rank = BTreeMap::<usize, Vec<usize>>::new();
    for (j, &rank) in owners.iter().enumerate() {
        by_rank.entry(rank).or_default().push(start + j);
    }
    by_rank
        .into_iter()
        .map(|(rank, indices)| Group { rank, indices })
        .collect()
}

impl Group {
    // The generation already binds the full owner map. Include both ends
    // of this tile and the rank so rows cannot be replayed or interchanged.
    fn key(&self, epoch: &[u8; 32], start: usize, len: usize) -> [u8; 32] {
        let mut e = Encoder::new();
        e.usize(start);
        e.usize(len);
        e.usize(self.rank);
        e.usize(self.indices.len());
        digest(&[b"path-owner-v1", epoch, &e.finish()])
    }

    fn evaluate(
        &self,
        key: &[u8; 32],
        check: &(impl Fn(usize) -> std::result::Result<bool, GeometryError3> + Sync),
    ) -> Vec<u8> {
        let results = parallel::map_indexed(self.indices.len(), NonZeroUsize::MIN, |j| {
            check(self.indices[j])
        });
        for (&i, result) in self.indices.iter().zip(results) {
            if !matches!(result, Ok(true)) {
                let mut row = (i as u64).to_le_bytes().to_vec();
                row.extend(packet(key, i, result));
                return row;
            }
        }
        packet(key, self.rank, Ok(true))
    }

    fn decode(&self, key: &[u8; 32], row: &[u8]) -> Result<Option<(usize, Verdict)>> {
        if row.len() == 33 {
            return match decode(key, self.rank, row)? {
                Verdict::Fixed => Ok(None),
                _ => Err("missing failing path ordinal".into()),
            };
        }
        let (ordinal, payload) = row.split_at_checked(8).ok_or("truncated path summary")?;
        let i = usize::try_from(u64::from_le_bytes(ordinal.try_into()?))?;
        if self.indices.binary_search(&i).is_err() {
            return Err("unowned path ordinal".into());
        }
        let result = decode(key, i, payload)?;
        if matches!(result, Verdict::Fixed) {
            return Err("redundant fixed path ordinal".into());
        }
        Ok(Some((i, result)))
    }
}

pub(super) fn exchange(
    layout: &dyn Exchange,
    epoch: &[u8; 32],
    start: usize,
    owners: &[usize],
    check: impl Fn(usize) -> std::result::Result<bool, GeometryError3> + Sync,
) -> Result<(Option<usize>, usize)> {
    let parts = groups(start, owners);
    let ranks: Vec<_> = parts.iter().map(|g| g.rank).collect();
    let keys: Vec<_> = parts
        .iter()
        .map(|g| g.key(epoch, start, owners.len()))
        .collect();
    let rows = unanimous(
        layout,
        layout.exchange(&ranks, &|j| Ok(parts[j].evaluate(&keys[j], &check))),
    )?;
    if rows.len() != parts.len() {
        return Err("incomplete path summaries".into());
    }
    let mut first = None;
    for ((part, key), row) in parts.iter().zip(&keys).zip(&rows) {
        let Some((i, result)) = part.decode(key, row)? else {
            continue;
        };
        if first.as_ref().is_none_or(|(j, _)| i < *j) {
            first = Some((i, result));
        }
    }
    let event = match first {
        None => None,
        Some((i, result)) => {
            result.fixed()?;
            Some(i)
        }
    };
    Ok((event, rows.iter().map(Vec::len).sum()))
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::atomic::{AtomicUsize, Ordering};

    // Span three owners, leaving one rank idle. The first reporting
    // rank owns a later ordinal than either of the other two.
    struct Tiles(bool);
    impl Exchange for Tiles {
        fn rank_count(&self) -> NonZeroUsize {
            NonZeroUsize::new(4).unwrap()
        }
        fn agree_bytes(&self, _: &[u8]) -> std::result::Result<(), String> {
            Ok(())
        }
        fn exchange(
            &self,
            owners: &[usize],
            compute: &(dyn Fn(usize) -> std::result::Result<Vec<u8>, String> + Send + Sync),
        ) -> std::result::Result<Vec<Vec<u8>>, String> {
            assert_eq!(owners, [0, 1, 3]);
            let mut rows = (0..owners.len())
                .map(compute)
                .collect::<std::result::Result<Vec<_>, _>>()?;
            if self.0 {
                rows.pop();
            }
            Ok(rows)
        }
    }

    #[test]
    fn interleaved_events_and_errors_follow_cell_order() -> Result<()> {
        let owners = [3, 1, 0, 3, 1, 0, 1];
        let count = AtomicUsize::new(0);
        let epoch = [7; 32];
        let (first, size) = exchange(&Tiles(false), &epoch, 4096, &owners, |i| {
            count.fetch_add(1, Ordering::Relaxed);
            match i {
                4097 | 4101 => Ok(false),
                4098 | 4099 => Err(GeometryError3::ResourceLimit("later")),
                _ => Ok(true),
            }
        })?;
        assert_eq!(count.load(Ordering::Relaxed), owners.len());
        assert_eq!(first, Some(4097));
        assert!(size > 3 * 33);
        let error = exchange(&Tiles(false), &epoch, 4096, &owners, |i| {
            if i == 4096 {
                Err(GeometryError3::ResourceLimit("early"))
            } else {
                Ok(false)
            }
        })
        .unwrap_err();
        assert!(error.to_string().contains("early"));
        assert!(!error.is::<NeedsEvent>());
        assert_eq!(
            exchange(&Tiles(false), &epoch, 4096, &owners, |_| Ok(true))?,
            (None, 3 * 33)
        );
        assert!(exchange(&Tiles(true), &epoch, 4096, &owners, |_| Ok(true)).is_err());
        Ok(())
    }

    #[test]
    fn bind_proof_to_rank_tile_generation_and_failing_cell() -> Result<()> {
        let owners = [2, 2, 1, 2];
        let parts = groups(4096, &owners);
        let g = &parts[1];
        let key = g.key(&[9; 32], 4096, 4);
        let good = g.evaluate(&key, &|_| Ok(true));
        assert!(g.decode(&key, &good)?.is_none());
        for other in [
            parts[0].key(&[9; 32], 4096, 4),
            g.key(&[9; 32], 0, 4),
            g.key(&[9; 32], 4096, 3),
            g.key(&[8; 32], 4096, 4),
        ] {
            assert!(g.decode(&other, &good).is_err());
        }
        let mut bad = g.evaluate(&key, &|i| Ok(i != 4097));
        assert!(matches!(
            g.decode(&key, &bad)?,
            Some((4097, Verdict::Event))
        ));
        for len in 0..bad.len() {
            assert!(g.decode(&key, &bad[..len]).is_err());
        }
        bad[0] ^= 1;
        assert!(g.decode(&key, &bad).is_err());
        bad[0] ^= 1;
        *bad.last_mut().unwrap() ^= 1;
        assert!(g.decode(&key, &bad).is_err());
        for (i, fixed) in [(4098_u64, false), (4097_u64, true)] {
            let mut forged = i.to_le_bytes().to_vec();
            forged.extend(packet(&key, i as usize, Ok(fixed)));
            assert!(g.decode(&key, &forged).is_err());
        }
        assert!(g.decode(&key, &packet(&key, g.rank, Ok(false))).is_err());
        Ok(())
    }
}
