"""Generate a private diagnostic build of the exact archived trace solver."""
import argparse
import io
from pathlib import Path
import subprocess
import tarfile

SOURCE = "522fb0e2ab555e121fd35bf6e524869135c202bd"
HERE = Path(__file__).resolve().parent


def change(path, old, new):
    text = path.read_text()
    if text.count(old) != 1:
        raise ValueError(f"unrecognized source in {path}")
    path.write_text(text.replace(old, new))


def prepare(target):
    packet = subprocess.check_output(["git", "archive", SOURCE, "crates", "apps/openmhd",
                                      "apps/field-loop", "Cargo.toml", "Cargo.lock", "rust-toolchain.toml"],
                                     cwd=HERE.parents[5])
    target.mkdir(parents=True, exist_ok=False)
    with tarfile.open(fileobj=io.BytesIO(packet)) as source:
        source.extractall(target, filter="data")
    root = target/"crates/cosmology"
    block = root/"src/block.rs"
    example = root/"examples/cosmology-box.rs"
    (root/"src/block/midpoint.rs").write_bytes((HERE/"midpoint.rs").read_bytes())
    change(root/"src/lib.rs", "pub use block::{", "pub use block::midpoint::Experiment;\npub use block::{")
    change(block, "mod trace;", "pub mod midpoint;\nmod trace;")
    change(block, "        let selected = trace::select", """        self.step_with_schedule(scale_end, eta, maximum_bin, ids, &[])
    }

    fn step_with_schedule(
        &mut self,
        scale_end: f64,
        eta: f64,
        maximum_bin: u8,
        ids: &[ParticleId],
        schedule: &[u8],
    ) -> Result<(BlockStepReport, Vec<BlockStepSample>), Error> {
        if !schedule.is_empty()
            && (schedule.len() != self.particles.len() || schedule.iter().any(|&b| b > maximum_bin))
        {
            return Err(Error::Invalid("invalid diagnostic schedule"));
        }
        let selected = trace::select""")
    change(block, "let bin = rule.bin(force)?;", """let proposed = rule.bin(force)?;
            let bin = schedule.get(index).copied().unwrap_or(proposed);""")
    change(example, "    let mut steps = 0_usize;", """    let mut experiment = cosmology::Experiment::from_env()?;
    let mut steps = 0_usize;""")
    change(example, """let (report, samples) =
                        system.block_step_to_traced(ceiling, eta, maximum_bin, &trace_ids)?;""",
           """let (report, samples) = if let Some(trial) = &mut experiment {
                        let outcome =
                            trial.step(&mut system, ceiling, eta, maximum_bin, &trace_ids)?;
                        if steps == 1 {
                            write_snapshot(dir, 9, &system)?;
                        }
                        outcome
                    } else {
                        system.block_step_to_traced(ceiling, eta, maximum_bin, &trace_ids)?
                    };""")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("target", type=Path)
    prepare(cli.parse_args().target)
