//! Single-process planar gas pilot. The MPI example shares the same numerical driver.
mod planar_gas;

fn main() -> std::result::Result<(), Box<dyn std::error::Error>> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    mhd_parallel::run_cli(&args, |rest| planar_gas::run(rest, None, true))?;
    Ok(())
}
