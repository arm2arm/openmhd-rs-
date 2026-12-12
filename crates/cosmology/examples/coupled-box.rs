//! Synchronized periodic gas and particle controls.
mod coupled;

fn main() -> std::result::Result<(), String> {
    mhd_parallel::run_cli(&std::env::args().skip(1).collect::<Vec<_>>(), |args| {
        coupled::run(args, &coupled::Serial)
    })
}
