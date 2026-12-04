//! Rank-owned independent kernels, plus a serial/explicit-Rayon implementation.
//! MPI implementations perform communication on the calling thread, outside the compute team.
use crate::halo::{HaloPlan, HaloRows};
use std::num::NonZeroUsize;

/// The owner vector is in canonical work order. The return vector has the same ordering,
/// including zero-length inputs and ranks which own no work. Errors must reach all ranks.
pub trait Layout {
    fn agree(&self, _generation: &[u8]) -> Result<(), String> {
        Ok(())
    }
    /// Propagate a local validation failure before peers enter the next collective.
    fn agree_result<T>(&self, result: Result<T, String>) -> Result<T, String> {
        let agreement = self.agree(&[u8::from(result.is_ok())]);
        let value = result?;
        agreement?;
        Ok(value)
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

    /// Gather canonical owner packets on rank zero for a root-only consumer.
    fn packets_to_root<F>(
        &self,
        owners: &[usize],
        compute: F,
    ) -> Result<Option<Vec<Vec<u8>>>, String>
    where
        F: Fn(usize) -> Result<Vec<u8>, String> + Send + Sync,
    {
        let packets = self.packets(owners, compute)?;
        Ok((self.rank() == 0).then_some(packets))
    }

    /// Gather a batch from each rank's sorted local ordinals. Only rank zero
    /// supplies the complete owner table and receives the canonical packets.
    fn owned_packets_to_root<F>(
        &self,
        count: usize,
        local: &[usize],
        owners_at_root: Option<&[usize]>,
        compute: F,
    ) -> Result<Option<Vec<Vec<u8>>>, String>
    where
        F: Fn(usize) -> Result<Vec<u8>, String> + Send + Sync,
    {
        if self.rank() != 0 || self.ranks() != NonZeroUsize::MIN {
            return Err("this layout does not support rank-local packet ownership".into());
        }
        let owners = owners_at_root.ok_or("owner table required at root")?;
        if owners.len() != count
            || owners.iter().any(|&owner| owner != 0)
            || !local.iter().copied().eq(0..count)
        {
            return Err("invalid local packet ownership".into());
        }
        self.packets_to_root(owners, compute)
    }

    /// Prepare one variable-size message per rank on rank zero and distribute
    /// them collectively. A preparation error is reported to every rank.
    fn packet_from_root<F>(&self, prepare: F) -> Result<Vec<u8>, String>
    where
        F: FnOnce() -> Result<Vec<Vec<u8>>, String>,
    {
        if self.rank() != 0 || self.ranks() != NonZeroUsize::MIN {
            return Err("this layout does not support rank-specific root packets".into());
        }
        let packets = prepare()?;
        let [packet] = <[Vec<u8>; 1]>::try_from(packets)
            .map_err(|_| "one root packet is required for the local rank")?;
        Ok(packet)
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
    /// Collect completed rows only on the writer, in canonical row order.
    fn rows_to_root<const N: usize, F>(
        &self,
        stage: &str,
        owners: &[usize],
        compute: F,
    ) -> Result<Option<Vec<[f64; N]>>, String>
    where
        F: Fn(usize) -> Result<[f64; N], String> + Send + Sync,
    {
        let plan = HaloPlan::new(owners.to_vec(), (0..owners.len()).map(|i| (i, 0)))?;
        let rows = self.halo_rows(stage, &plan, compute)?;
        let result = if self.rank() == 0 && rows.keys().copied().eq(0..owners.len()) {
            Ok(Some(rows.into_values().collect()))
        } else if self.rank() != 0 && rows.is_empty() {
            Ok(None)
        } else {
            Err(format!("incomplete or misrouted output rows at {stage}"))
        };
        self.agree_result(result)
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
    fn rank_count(&self) -> NonZeroUsize;
    fn agree_bytes(&self, bytes: &[u8]) -> Result<(), String>;
    fn exchange(
        &self,
        owners: &[usize],
        compute: &(dyn Fn(usize) -> Result<Vec<u8>, String> + Send + Sync),
    ) -> Result<Vec<Vec<u8>>, String>;
}
impl<L: Layout> Exchange for L {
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
