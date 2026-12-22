//! Rank-owned particles on one Peano–Hilbert curve, with a rank-local octree
//! for the short force. No rank stores the full particle list.
//!
//! The octree is the serial one: the same octants, leaf size, opening rule and
//! pair law. A cell is a curve-contiguous leaf of the shared upper tree. Its
//! owner evaluates the field on it in an order that depends on the particles
//! only, so results do not depend on the number of ranks or workers.
//! See benchmarks/cosmology/treepm/distributed/PROTOCOL.md.
mod cells;
mod evolve;
mod forest;
mod law;
mod walk;

pub use evolve::{DistributedTreePm, TreePmBalance, TreePmLoad, TreePmSeconds};

type Result<T> = std::result::Result<T, String>;

fn text(e: crate::Error) -> String {
    e.to_string()
}
