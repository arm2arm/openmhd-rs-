//! Single-process front end of the rank-owned TreePM box. It writes the same
//! snapshot bytes as `treepm-box-mpi`. Usage: treepm-box THREADS ARGUMENTS
mod treepm_box;
use mhd_parallel::layout::LocalLayout;

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let (threads, rest) = args.split_first().ok_or("expected THREADS ARGUMENTS")?;
    treepm_box::run(&LocalLayout(threads.parse()?), rest)
}
