//! Recover a fitted stencil from its direct periodic neighbours.
//! A k-ring fit contains every reachable (cell, trajectory image) pair
//! up to k edges away, except the original centre. The accepted depth
//! is data: never infer it from the new geometry or from the halo.
use super::*;
use std::collections::BTreeSet;

#[derive(Clone, Copy, PartialEq, Eq)]
pub(super) struct Extent {
    pub(super) samples: u16,
    center_image: bool,
}

impl Row {
    /// Discard indirect keys and the direct-slot map as soon as the
    /// validated row has been read. No second complete key table.
    pub(super) fn restrict(&mut self, i: usize) -> Result<(), FitError3> {
        if !(2..=3).contains(&self.rings)
            || self.direct.len() < 4
            || self.owners.len() > 256
            || self.owners.len() != self.images.len()
            || self.direct.windows(2).any(|p| p[0] >= p[1])
            || self
                .direct
                .last()
                .is_some_and(|&k| usize::from(k) >= self.owners.len())
        {
            return Err(FitError3::InvalidSample);
        }
        self.extent = Some(Extent {
            samples: self.owners.len() as u16,
            center_image: self.owners.contains(&i),
        });
        self.owners = self
            .direct
            .iter()
            .map(|&k| self.owners[usize::from(k)])
            .collect();
        self.images = match &self.images {
            Images::Short(v) => {
                Images::Short(self.direct.iter().map(|&k| v[usize::from(k)]).collect())
            }
            Images::Wide(v) => {
                Images::Wide(self.direct.iter().map(|&k| v[usize::from(k)]).collect())
            }
        };
        self.direct = Box::default();
        Ok(())
    }
}

impl StencilKeys3 {
    /// Topological fits retain direct neighbours in (permanent ID,
    /// trajectory image) order. Preserve *all* periodic incidences. Both
    /// signs of a self image are in one row, only the positive one owns
    /// a face. Callers must certify the sequence against the opening mesh
    /// before using it as a clock catalogue.
    pub(crate) fn canonical_pairs(&self) -> impl Iterator<Item = [usize; 2]> + Clone + '_ {
        self.rows.iter().enumerate().flat_map(|(i, row)| {
            row.owners.iter().enumerate().filter_map(move |(k, &j)| {
                (i < j || (i == j && row.images.get(k).is_some_and(|im| im > Image3::ZERO)))
                    .then_some([i, j])
            })
        })
    }

    pub(crate) fn has_direct_rows(&self, n: usize) -> bool {
        self.rows.len() == n
            && self.rows.iter().all(|row| {
                row.extent.is_some()
                    && row.direct.is_empty()
                    && row.owners.len() == row.images.len()
            })
    }

    /// Native pending replay precedes MPI configuration. An accepted
    /// window may also have been closed with explicit keys. Check every
    /// old ordinal and image before replacing the immutable table.
    pub(crate) fn first_ring(self: &Arc<Self>) -> Result<Arc<Self>, FitError3> {
        if self.rows.first().is_some_and(|r| r.extent.is_some()) {
            return Ok(Arc::clone(self));
        }
        let rows = self
            .rows
            .iter()
            .cloned()
            .enumerate()
            .map(|(i, mut row)| {
                row.restrict(i)?;
                Ok(row)
            })
            .collect::<Result<_, FitError3>>()?;
        let graph = Self { rows };
        for (i, row) in self.rows.iter().enumerate() {
            let keys = graph.expand(i, row.rings)?;
            if keys.len() != row.owners.len()
                || keys.iter().enumerate().any(|(k, &(owner, image))| {
                    owner != row.owners[k] || Some(image) != row.images.get(k)
                })
            {
                return Err(FitError3::InvalidSample);
            }
        }
        Ok(Arc::new(graph))
    }

    /// The winding at the intermediate site cancels in a sum of
    /// trajectory offsets. This walk is independent of the fit's walk
    /// over wrapped coordinates in the current surface metric.
    fn expand(&self, i: usize, depth: u8) -> Result<BTreeSet<(usize, Image3)>, FitError3> {
        let start = (i, Image3::ZERO);
        let mut keys = BTreeSet::from([start]);
        let mut frontier = vec![start];
        for _ in 0..depth {
            let mut next = Vec::new();
            for (from, image) in frontier {
                let row = self.rows.get(from).ok_or(FitError3::MissingNeighbour)?;
                if row.extent.is_none() || row.owners.len() != row.images.len() {
                    return Err(FitError3::InvalidSample);
                }
                for (k, &target) in row.owners.iter().enumerate() {
                    let step = row.images.get(k).ok_or(FitError3::InvalidSample)?;
                    let mut sum = image;
                    for (x, y) in sum.0.iter_mut().zip(step.0) {
                        *x = x.checked_add(y).ok_or(FitError3::ImageOverflow)?;
                    }
                    let key = (target, sum);
                    if keys.insert(key) {
                        if keys.len() > 257 {
                            return Err(FitError3::SampleLimit);
                        }
                        next.push(key);
                    }
                }
            }
            frontier = next;
        }
        keys.remove(&start);
        Ok(keys)
    }

    pub(super) fn matches_fit(&self, i: usize, fit: &MeshFit3, mesh: &OperatorMesh3) -> bool {
        let row = &self.rows[i];
        let Some(extent) = row.extent else {
            return row.matches(fit, mesh);
        };
        let samples = fit.fit.samples();
        if row.rings != fit.rings
            || usize::from(extent.samples) != samples.len()
            || samples.len() != fit.owners.len()
            || row.images.len() != row.owners.len()
            || !row.direct.is_empty()
            || extent.center_image != fit.owners.contains(&i)
            || !samples
                .iter()
                .zip(&fit.owners)
                .filter(|(s, _)| s.face_area.is_some())
                .map(|(s, &owner)| (owner, Some(s.key.image)))
                .eq(row
                    .owners
                    .iter()
                    .enumerate()
                    .map(|(k, &owner)| (owner, row.images.get(k))))
        {
            return false;
        }
        // OperatorMesh3 requires strictly increasing cell IDs. Sorting
        // ordinals then images gives exactly the SampleKey3 order.
        let Ok(keys) = self.expand(i, row.rings) else {
            return false;
        };
        keys.len() == samples.len()
            && keys.into_iter().zip(samples.iter().zip(&fit.owners)).all(
                |((owner, image), (s, &index))| {
                    owner == index
                        && image == s.key.image
                        && mesh.get_cell(owner).is_some_and(|c| c.id == s.key.owner)
                },
            )
    }

    /// Communication needs only the set of real owners. Forgetting the
    /// image commutes with reachability because each periodic translate
    /// has the same successors. A nonzero image of the centre is the one
    /// exception to excluding the centre itself. Never use this for a fit.
    fn remote_sources(&self, i: usize, extent: Extent) -> Vec<usize> {
        let mut ids = vec![i];
        for _ in 0..self.rows[i].rings {
            let end = ids.len();
            for k in 0..end {
                let at = ids[k];
                ids.extend_from_slice(&self.rows[at].owners);
            }
            ids.sort_unstable();
            ids.dedup();
        }
        if !extent.center_image {
            ids.retain(|&j| j != i);
        }
        ids
    }
}

impl SharedFaceCurl3 {
    /// Structural membership only. A physical fit always uses its own
    /// ordered sample list, including repeated owners and periodic images.
    pub(crate) fn routing_owners(&self, i: usize) -> impl Iterator<Item = usize> + '_ {
        let mut remote = Vec::new();
        let borrowed: &[usize] = match &self.cut {
            None => &self.fit(i).expect("fitted cell").owners,
            Some(cut) => {
                let row = &cut.parent.rows[i];
                if let Some(extent) = row.extent {
                    if let Some(fit) = self.local_fit(i) {
                        &fit.owners
                    } else {
                        remote = cut.parent.remote_sources(i, extent);
                        &[]
                    }
                } else {
                    &row.owners
                }
            }
        };
        borrowed.iter().copied().chain(remote)
    }

    /// Only a checked first-ring key table can replace the explicit
    /// sample inventory by graph reachability at the original fit depth.
    pub(crate) fn routing_ring(&self, i: usize) -> Option<(u8, &[usize])> {
        let row = &self.cut.as_ref()?.parent.rows[i];
        row.extent.map(|_| (row.rings, row.owners.as_ref()))
    }

    pub(crate) fn direct_owners(&self, i: usize) -> Option<&[usize]> {
        self.routing_ring(i).map(|(_, owners)| owners)
    }

    pub(crate) fn sample_count(&self, i: usize) -> usize {
        match &self.cut {
            None => self.fit(i).expect("fitted cell").owners.len(),
            Some(cut) => {
                let row = &cut.parent.rows[i];
                row.extent
                    .map_or_else(|| row.owners.len(), |e| usize::from(e.samples))
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn clock_sequence_keeps_every_periodic_image_and_one_side_of_each_self_pair() {
        use moving_mesh::three_d::fit::SampleKey3;
        let make = |i, owners: [usize; 6], images| Row {
            center: SampleKey3::from_words(19, i, Image3::ZERO).owner,
            rings: 2,
            owners: Box::new(owners),
            images,
            direct: Box::default(),
            extent: Some(Extent {
                samples: 6,
                center_image: true,
            }),
        };
        let keys = StencilKeys3 {
            rows: Box::new([
                make(
                    0,
                    [0, 0, 0, 0, 1, 1],
                    Images::Wide(Box::new(
                        [-300, -1, 1, 300, -1, 0].map(|x| Image3([x, 0, 0])),
                    )),
                ),
                make(
                    1,
                    [0, 0, 1, 1, 1, 1],
                    Images::Short(Box::new([0, 1, -3, -2, 2, 3].map(|x| [x, 0, 0]))),
                ),
            ]),
        };
        assert!(keys.has_direct_rows(2));
        assert!(
            keys.canonical_pairs()
                .eq([[0, 0], [0, 0], [0, 1], [0, 1], [1, 1], [1, 1]])
        );
    }

    #[test]
    fn three_hops_keep_nonzero_images_and_cancel_intermediate_windings() -> Result<(), FitError3> {
        use moving_mesh::three_d::fit::SampleKey3;
        // A three-site ring with two paths to each off-centre owner and
        // a winding jump larger than an i8. Traverse one full period.
        let make = |i, owners: [usize; 2], steps: [i64; 2]| Row {
            center: SampleKey3::from_words(19, i, Image3::ZERO).owner,
            rings: 3,
            owners: Box::new(owners),
            images: Images::Wide(Box::new(steps.map(|x| Image3([x, 0, 0])))),
            direct: Box::default(),
            extent: Some(Extent {
                samples: 6,
                center_image: true,
            }),
        };
        let mut keys = StencilKeys3 {
            rows: Box::new([
                make(0, [1, 2], [300, -1]),
                make(1, [0, 2], [-300, -300]),
                make(2, [0, 1], [1, 300]),
            ]),
        };
        let set = |k: &StencilKeys3, depth| {
            k.expand(0, depth).map(|v| {
                v.into_iter()
                    .map(|(i, im)| (i, im.0[0]))
                    .collect::<Vec<_>>()
            })
        };
        assert_eq!(set(&keys, 2)?, [(1, 299), (1, 300), (2, -1), (2, 0)]);
        assert_eq!(
            set(&keys, 3)?,
            [(0, -1), (0, 1), (1, 299), (1, 300), (2, -1), (2, 0)]
        );
        assert_eq!(
            keys.remote_sources(0, keys.rows[0].extent.unwrap()),
            [0, 1, 2]
        );
        keys.rows[0].rings = 2;
        assert_eq!(
            keys.remote_sources(
                0,
                Extent {
                    samples: 4,
                    center_image: false
                }
            ),
            [1, 2]
        );
        keys.rows[1].images = Images::Wide(Box::new([Image3::ZERO, Image3([i64::MAX, 0, 0])]));
        assert!(matches!(set(&keys, 2), Err(FitError3::ImageOverflow)));
        Ok(())
    }
}
