//! A fixed-width row has one producer and zero or more consumer ranks.
//! Repeated periodic images share the transferred row, not the numerical incidence.
mod faces;
pub use faces::RowRoutes;
/// Two-endpoint routes and cell sample routes share one checked transport.
pub type FaceRoutes = RowRoutes;
use std::collections::BTreeMap;

#[derive(Debug)]
pub struct HaloPlan {
    owners: Vec<usize>,
    receivers: Vec<Vec<usize>>,
}
impl HaloPlan {
    pub fn new(
        owners: Vec<usize>,
        needs: impl IntoIterator<Item = (usize, usize)>,
    ) -> Result<Self, String> {
        let mut receivers = vec![Vec::new(); owners.len()];
        for (row, rank) in needs {
            receivers
                .get_mut(row)
                .ok_or("halo dependency outside row catalog")?
                .push(rank);
        }
        for peers in &mut receivers {
            peers.sort_unstable();
            peers.dedup();
        }
        Ok(Self { owners, receivers })
    }
    pub fn owners(&self) -> &[usize] {
        &self.owners
    }
    pub fn receivers(&self, row: usize) -> &[usize] {
        &self.receivers[row]
    }
    pub fn wanted(&self, row: usize, rank: usize) -> bool {
        self.receivers[row].binary_search(&rank).is_ok()
    }
    pub fn validate(&self, ranks: usize) -> Result<(), String> {
        if self
            .owners
            .iter()
            .chain(self.receivers.iter().flatten())
            .any(|&r| r >= ranks)
        {
            return Err("halo owner or receiver outside communicator".into());
        }
        Ok(())
    }
}
pub type HaloRows<const N: usize> = BTreeMap<usize, [f64; N]>;

/// Subscriptions visible to one producer/consumer. Only the canonical
/// owner vector is shared. The sending and receiving ranks independently
/// identify each transfer by its global row ordinal.
#[derive(Debug)]
pub struct PeerPlan<'a> {
    pub owners: &'a [usize],
    /// Required ordinals in increasing order, including local values.
    pub wanted: Vec<usize>,
    /// Owned ordinals for each destination, including this rank.
    pub send: Vec<Vec<usize>>,
}

impl PeerPlan<'_> {
    /// Local shape and ownership. Before moving a payload the transport
    /// must also check the ordered keys against each peer.
    pub fn valid(&self, rank: usize, size: usize) -> bool {
        let ordered = |ids: &[usize]| ids.windows(2).all(|p| p[0] < p[1]);
        rank < size
            && self.send.len() == size
            && self.owners.iter().all(|&r| r < size)
            && ordered(&self.wanted)
            && self.wanted.iter().all(|&i| i < self.owners.len())
            && self
                .send
                .iter()
                .all(|ids| ordered(ids) && ids.iter().all(|&i| self.owners.get(i) == Some(&rank)))
            && self.send[rank].iter().copied().eq(self
                .wanted
                .iter()
                .copied()
                .filter(|&i| self.owners[i] == rank))
    }
}

/// Persistent sparse graph for a repeated fixed-width matrix action.
/// Producers supply rows in increasing global index on this rank.
/// Consumers receive the same ordering over this rank's subscriptions.
/// Fail length and finite-value checks collectively, even on empty ranks.
pub trait RepeatedRows<const N: usize> {
    fn apply(&self, local: &[[f64; N]]) -> Result<Vec<[f64; N]>, String>;
}

/// Each face ordinal, in canonical order, appears on its physical incidences.
/// A self-image contributes no net exchange; each image face still has a producer.
pub struct FaceHalo {
    pub to_faces: HaloPlan,
    pub to_cells: HaloPlan,
    pub incidences: Vec<Vec<(usize, bool)>>,
}
impl FaceHalo {
    pub fn new(
        cells: Vec<usize>,
        faces: Vec<usize>,
        endpoints: &[(usize, Option<usize>)],
    ) -> Result<Self, String> {
        if faces.len() != endpoints.len() {
            return Err("face owner and endpoint counts differ".into());
        }
        let mut to_faces = Vec::new();
        let mut to_cells = Vec::new();
        let mut incidences = vec![Vec::new(); cells.len()];
        for (j, (&producer, &(left, right))) in faces.iter().zip(endpoints).enumerate() {
            for (i, forward) in [(Some(left), true), (right, false)] {
                if let Some(i) = i {
                    let &rank = cells.get(i).ok_or("face endpoint outside cell catalog")?;
                    to_faces.push((i, producer));
                    to_cells.push((j, rank));
                    if right != Some(left) {
                        incidences[i].push((j, forward));
                    }
                }
            }
        }
        Ok(Self {
            to_faces: HaloPlan::new(cells, to_faces)?,
            to_cells: HaloPlan::new(faces, to_cells)?,
            incidences,
        })
    }
}

#[cfg(test)]
mod peer_tests {
    use super::*;

    #[test]
    fn only_sorted_owned_unique_rows_and_consistent_local_copies() {
        let mut plan = PeerPlan {
            owners: &[0, 1, 0],
            wanted: vec![0, 1],
            send: vec![vec![0], vec![0, 2], vec![]],
        };
        assert!(plan.valid(0, 3));
        assert!(!plan.valid(1, 3));
        assert!(!plan.valid(0, 2));
        for ids in [vec![2, 0], vec![1], vec![2, 2], vec![3]] {
            plan.send[1] = ids;
            assert!(!plan.valid(0, 3));
        }
        plan.send[1].clear();
        for ids in [vec![], vec![0, 2], vec![0, 3], vec![0, 1, 1]] {
            plan.wanted = ids;
            assert!(!plan.valid(0, 3));
        }
    }
}
