//! Optional single-wave rank profile. Only the driver and its synchronous
//! MPI server delimit stages. Never time a parallel loop on each worker.
#[cfg(feature = "wave-profile")]
mod enabled;
#[cfg(feature = "wave-profile")]
pub use enabled::*;

#[cfg(not(feature = "wave-profile"))]
mod disabled {
    pub fn active() -> bool {
        false
    }
    pub fn window(_: usize) {}
    pub fn window_at(_: usize, _: std::time::Instant) {}
    pub fn metric(_: &'static str, _: usize) {}
    pub struct Stage;
    impl Drop for Stage {
        fn drop(&mut self) {}
    }
    pub fn stage(_: &'static str) -> Stage {
        Stage
    }
}
#[cfg(not(feature = "wave-profile"))]
pub use disabled::*;

/// Allocated element storage, excluding the Vec header and allocator metadata.
pub fn capacity<T>(values: &Vec<T>) -> usize {
    values.capacity() * size_of::<T>()
}
