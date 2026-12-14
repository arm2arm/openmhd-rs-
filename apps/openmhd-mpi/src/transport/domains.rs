//! MPI shared-memory domains need not be consecutive or equally sized.
use super::*;
use mpi::collective::SystemOperation;

pub(super) struct Domains {
    pub local: SimpleCommunicator,
    pub group: Vec<usize>,
    pub forward: bool,
}

impl MpiLayout<'_> {
    /// Collective on the whole layout. Discover shared-memory domains for
    /// sparse, repeated 3-vectors. False measures direct inter-domain
    /// traffic. True sends one copy to each subscribing remote domain.
    pub fn with_node_relays(mut self, forward: bool) -> Result<Self, String> {
        self.agree_bytes(&[u8::from(forward), u8::from(self.sparse)])?;
        if !self.sparse {
            return Err("node relays require sparse halos".into());
        }
        let me = self.world.rank();
        let local = self.world.split_shared(me);
        let mut leader = 0_i32;
        local.all_reduce_into(&me, &mut leader, SystemOperation::min());
        let mut groups = vec![0_i32; self.ranks().get()];
        self.world.all_gather_into(&leader, &mut groups);
        let group: Vec<usize> = groups.into_iter().map(|id| id as usize).collect();
        // split_shared uses world rank as key. The subcommunicator is
        // ordered by increasing world rank even with cyclic placement.
        let mut members = group
            .iter()
            .enumerate()
            .filter_map(|(i, &id)| (id == leader as usize).then_some(i));
        let valid = members.clone().count() == local.size() as usize
            && members.nth(local.rank() as usize) == Some(self.rank());
        self.agree_bytes(&[u8::from(valid)])?;
        if !valid {
            return Err("inconsistent MPI shared-memory membership".into());
        }
        self.domains = Some(Domains {
            local,
            group,
            forward,
        });
        Ok(self)
    }

    /// The smallest participating world rank in this rank's domain.
    pub fn node_leader(&self) -> Option<usize> {
        self.domains.as_ref().map(|d| d.group[self.rank()])
    }
}
