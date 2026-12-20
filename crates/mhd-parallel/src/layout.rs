//! Rank-owned independent kernels, plus a serial/explicit-Rayon implementation.
//! MPI implementations perform communication on the calling thread, outside the compute team.
use crate::halo::{FaceRoutes, HaloPlan, HaloRows, PeerPlan, RepeatedRows};
use crate::partition::Curve;
use std::num::NonZeroUsize;

/// Update the running state for a single position in a collective path.
/// The callback runs on the calling thread, outside any MPI operation.
pub type FoldStep<'a> = dyn Fn(usize, &[u8]) -> Result<Vec<u8>, String> + 'a;

/// The owner vector is in canonical work order. The return vector has the same ordering,
/// including zero-length inputs and ranks which own no work. Errors must reach all ranks.
pub trait Layout {
    fn partition_curve(&self) -> Curve {
        Curve::Morton
    }
    fn agree(&self, _generation: &[u8]) -> Result<(), String> {
        Ok(())
    }
    fn rank(&self) -> usize;
    fn ranks(&self) -> NonZeroUsize;

    /// Run local work after the collective has returned. This callback may run
    /// on a worker and must not capture the communicator.
    fn with_local_team<T, F>(&self, compute: F) -> Result<T, String>
    where
        T: Send,
        F: FnOnce() -> T + Send,
    {
        Ok(compute())
    }

    fn packets<F>(&self, owners: &[usize], compute: F) -> Result<Vec<Vec<u8>>, String>
    where
        F: Fn(usize) -> Result<Vec<u8>, String> + Send + Sync;

    /// Visit each listed rank once, preserving order and byte width. All
    /// ranks receive the final state or all fail, including idle ranks.
    fn ordered_fold(
        &self,
        path: &[usize],
        seed: &[u8],
        step: &FoldStep<'_>,
    ) -> Result<Vec<u8>, String> {
        if self.ranks().get() != 1 || path != [0] {
            return Err("ordered fold unavailable or invalid".into());
        }
        let value = step(0, seed)?;
        if value.len() != seed.len() {
            return Err("ordered fold width changed".into());
        }
        Ok(value)
    }

    /// One outgoing byte string per destination, returned in source order.
    /// No local loopback. A distributed layout must supply a direct route.
    fn peer_messages(&self, out: &[Vec<u8>]) -> Result<Vec<Vec<u8>>, String> {
        if self.ranks().get() == 1 && out.len() == 1 && out[0].is_empty() {
            Ok(vec![Vec::new()])
        } else {
            Err("direct peer messages unavailable or invalid".into())
        }
    }

    /// Opt in only when the transport validates pairwise row identities
    /// and supports sparse repeated exchange without a global receiver list.
    fn peer_halos(&self) -> bool {
        false
    }

    /// One solve per producer and one delivery per distinct cell rank.
    /// The transport must agree on the entire ordered route signature first.
    fn local_face_routes(&self) -> bool {
        false
    }

    fn face_rows<const N: usize, F>(
        &self,
        _stage: &str,
        _routes: &FaceRoutes,
        _compute: F,
    ) -> Result<HaloRows<N>, String>
    where
        F: Fn(usize) -> Result<[f64; N], String> + Send + Sync,
    {
        Err("local face delivery is unavailable".into())
    }

    fn repeat_peer_halo<const N: usize>(
        &self,
        _stage: &'static str,
        _plan: PeerPlan<'_>,
    ) -> Result<Box<dyn RepeatedRows<N> + '_>, String> {
        Err("layout does not implement peer halo plans".into())
    }

    /// Reuse a graph during a solve. MPI can precompute the displacements.
    fn repeat_halo<const N: usize>(
        &self,
        stage: &'static str,
        plan: HaloPlan,
    ) -> Result<Box<dyn RepeatedRows<N> + '_>, String>
    where
        Self: Sized,
    {
        plan.validate(self.ranks().get())?;
        let mut slot = vec![usize::MAX; plan.owners().len()];
        let mut count = 0;
        for (i, &r) in plan.owners().iter().enumerate() {
            if r == self.rank() {
                slot[i] = count;
                count += 1;
            }
        }
        Ok(Box::new(Repeated {
            layout: self,
            plan,
            slot,
            count,
            stage,
        }))
    }

    /// Compute on producers and return only rows subscribed to by this rank.
    fn halo_rows<const N: usize, F>(
        &self,
        _stage: &str,
        plan: &HaloPlan,
        compute: F,
    ) -> Result<HaloRows<N>, String>
    where
        F: Fn(usize) -> Result<[f64; N], String> + Send + Sync,
    {
        plan.validate(self.ranks().get())?;
        Ok(self
            .rows(plan.owners(), compute)?
            .into_iter()
            .enumerate()
            .filter(|(i, _)| plan.wanted(*i, self.rank()))
            .collect())
    }
    fn rows<const N: usize, F>(&self, owners: &[usize], compute: F) -> Result<Vec<[f64; N]>, String>
    where
        F: Fn(usize) -> Result<[f64; N], String> + Send + Sync,
    {
        self.packets(owners, |i| {
            let row = compute(i)?;
            let mut bytes = Vec::with_capacity(8 * N);
            for value in row {
                bytes.extend_from_slice(&value.to_bits().to_le_bytes());
            }
            Ok(bytes)
        })?
        .into_iter()
        .map(|bytes| {
            if bytes.len() != N * 8 {
                return Err("incorrect distributed row width".into());
            }
            Ok(std::array::from_fn(|k| {
                f64::from_le_bytes(bytes[8 * k..8 * k + 8].try_into().unwrap())
            }))
        })
        .collect()
    }
}

struct Repeated<'a, L> {
    layout: &'a L,
    plan: HaloPlan,
    slot: Vec<usize>,
    count: usize,
    stage: &'static str,
}

impl<L: Layout, const N: usize> RepeatedRows<N> for Repeated<'_, L> {
    fn apply(&self, local: &[[f64; N]]) -> Result<Vec<[f64; N]>, String> {
        let valid = local.len() == self.count && local.iter().flatten().all(|v| v.is_finite());
        self.layout.agree(&[u8::from(valid)])?;
        if !valid {
            return Err("invalid repeated halo input".into());
        }
        let slots = &self.slot;
        let rows = self.layout.halo_rows(self.stage, &self.plan, |i| {
            local
                .get(slots[i])
                .copied()
                .ok_or_else(|| "wrong repeated halo producer".into())
        })?;
        let expected = (0..self.slot.len()).filter(|&i| self.plan.wanted(i, self.layout.rank()));
        let valid =
            rows.keys().copied().eq(expected) && rows.values().flatten().all(|x| x.is_finite());
        self.layout.agree(&[u8::from(valid)])?;
        if !valid {
            return Err("invalid repeated halo output".into());
        }
        Ok(rows.into_values().collect())
    }
}

/// Single-rank reference with the same numerical compute closures as MPI.
pub struct LocalLayout(pub NonZeroUsize);
impl Layout for LocalLayout {
    fn rank(&self) -> usize {
        0
    }
    fn ranks(&self) -> NonZeroUsize {
        NonZeroUsize::MIN
    }
    fn with_local_team<T, F>(&self, compute: F) -> Result<T, String>
    where
        T: Send,
        F: FnOnce() -> T + Send,
    {
        super::with_team(self.0, compute)
    }
    fn packets<F>(&self, owners: &[usize], compute: F) -> Result<Vec<Vec<u8>>, String>
    where
        F: Fn(usize) -> Result<Vec<u8>, String> + Send + Sync,
    {
        if owners.iter().any(|&rank| rank != 0) {
            return Err("owner outside local layout".into());
        }
        super::with_team(self.0, || {
            super::map_indexed(owners.len(), NonZeroUsize::MIN, compute)
        })?
        .into_iter()
        .collect()
    }
}

/// Borrowed object-safe view for existing solver entry points. The concrete MPI
/// communicator stays outside the scientific crates and outside worker threads.
pub trait Exchange {
    fn rank_curve(&self) -> Curve {
        Curve::Morton
    }
    fn rank_count(&self) -> NonZeroUsize;
    /// Routes byte packets without replicating them on unrelated ranks.
    fn direct_messages(&self, _out: &[Vec<u8>]) -> Result<Vec<Vec<u8>>, String> {
        Err("direct peer messages unavailable".into())
    }
    fn agree_bytes(&self, bytes: &[u8]) -> Result<(), String>;
    fn exchange(
        &self,
        owners: &[usize],
        compute: &(dyn Fn(usize) -> Result<Vec<u8>, String> + Send + Sync),
    ) -> Result<Vec<Vec<u8>>, String>;
}
impl<L: Layout> Exchange for L {
    fn rank_curve(&self) -> Curve {
        self.partition_curve()
    }
    fn direct_messages(&self, out: &[Vec<u8>]) -> Result<Vec<Vec<u8>>, String> {
        self.peer_messages(out)
    }
    fn rank_count(&self) -> NonZeroUsize {
        self.ranks()
    }
    fn agree_bytes(&self, bytes: &[u8]) -> Result<(), String> {
        self.agree(bytes)
    }
    fn exchange(
        &self,
        owners: &[usize],
        compute: &(dyn Fn(usize) -> Result<Vec<u8>, String> + Send + Sync),
    ) -> Result<Vec<Vec<u8>>, String> {
        self.packets(owners, compute)
    }
}
