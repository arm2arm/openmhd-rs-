//! Untracked: galaxy-steps with local processes.
#[path = "galaxy-steps.rs"]
#[allow(dead_code)]
mod steps;
fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let size: usize = args[0].parse().unwrap();
    mhd_parallel::peers::local::run(size, |_| steps::run(&args[1..]).unwrap());
}
