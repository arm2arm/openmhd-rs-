//! Optional sparse output for the synchronized block-step box example.
use super::Result;
use cosmology::{BlockStepSample, EntityId, ParticleId};
use std::fs::File;
use std::io::{BufWriter, Write};
use std::path::Path;

pub fn options(block: bool, args: &[String]) -> Result<(Vec<ParticleId>, &[String])> {
    let [flag, rest @ ..] = args else {
        return Ok((Vec::new(), args));
    };
    if flag != "--trace-ids" {
        return Ok((Vec::new(), args));
    }
    if !block {
        return Err("--trace-ids requires --block-step ETA MAXIMUM_BIN".into());
    }
    let (text, rest) = rest.split_first().ok_or("missing comma-separated IDs")?;
    let ids = text
        .split(',')
        .map(|s| Ok(ParticleId::new(EntityId::new(1, s.parse()?))))
        .collect::<Result<Vec<_>>>()?;
    Ok((ids, rest))
}

pub struct Files {
    states: BufWriter<File>,
    impulses: BufWriter<File>,
}

impl Files {
    pub fn create(dir: &Path) -> Result<Self> {
        let mut states = BufWriter::new(File::create_new(dir.join("block_trace.csv"))?);
        let mut impulses = BufWriter::new(File::create_new(dir.join("block_impulses.csv"))?);
        write!(states, "step,id,bin,scale_start,scale_end")?;
        for field in [
            "x0", "q0", "g0", "pm0", "q_open", "q_close", "x1", "q1", "g1", "pm1",
        ] {
            write!(states, ",{field}_x,{field}_y,{field}_z")?;
        }
        writeln!(states)?;
        writeln!(impulses, "step,id,pair_bin,dqx,dqy,dqz")?;
        Ok(Self { states, impulses })
    }

    pub fn record(
        &mut self,
        step: usize,
        start: f64,
        end: f64,
        samples: &[BlockStepSample],
    ) -> Result<()> {
        for row in samples {
            let id = row.start.id().entity().counter();
            write!(
                self.states,
                "{step},{id},{},{start:.17e},{end:.17e}",
                row.bin
            )?;
            for v in [
                row.start.position(),
                row.start.canonical_momentum(),
                row.start_force,
                row.start_mesh_force,
                row.after_opening,
                row.before_closing,
                row.end.position(),
                row.end.canonical_momentum(),
                row.end_force,
                row.end_mesh_force,
            ] {
                for x in v {
                    write!(self.states, ",{x:.17e}")?;
                }
            }
            writeln!(self.states)?;
            for (bin, [x, y, z]) in row.short_impulses.iter().enumerate() {
                writeln!(
                    self.impulses,
                    "{step},{id},{bin},{x:.17e},{y:.17e},{z:.17e}"
                )?;
            }
        }
        Ok(())
    }

    pub fn finish(mut self) -> Result<()> {
        self.states.flush()?;
        self.impulses.flush()?;
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn trace_option_is_explicit_and_requires_block_steps() {
        let args = |s: &str| s.split_whitespace().map(str::to_owned).collect::<Vec<_>>();
        let normal = args("input.csv 100 512");
        assert_eq!(options(true, &normal).unwrap(), (vec![], normal.as_slice()));
        let valid = args("--trace-ids 31,9 input.csv");
        let (ids, tail) = options(true, &valid).unwrap();
        assert_eq!(ids[0].entity(), EntityId::new(1, 31));
        assert_eq!(ids[1].entity(), EntityId::new(1, 9));
        assert_eq!(tail, ["input.csv"]);
        assert!(options(false, &valid).is_err());
        for invalid in [
            "--trace-ids",
            "--trace-ids 2,",
            "--trace-ids -1",
            "--trace-ids 2,x",
        ] {
            assert!(options(true, &args(invalid)).is_err());
        }
    }

    #[test]
    fn sparse_box_keeps_the_native_files_and_orders_samples() {
        let dir = std::env::temp_dir().join(format!("trace-{}", std::process::id()));
        std::fs::create_dir(&dir).unwrap();
        let initial = dir.join("initial");
        let epochs = dir.join("epochs");
        let mass = cosmology::FlatLambdaCdm::new(1., 0.3, 1.)
            .unwrap()
            .mean_density_today()
            / 3.;
        std::fs::write(
            &initial,
            format!("id,mass,x,y,z,vx,vy,vz\n41,{mass},0.01,0,0,0,0,0\n9,{mass},0.99,0,0,0,0,0\n77,{mass},0.5,0.5,0.5,0,0,0\n"),
        ).unwrap();
        std::fs::write(&epochs, "1.001\n1.002\n").unwrap();
        let plain = dir.join("plain");
        let traced = dir.join("traced");
        for (target, option) in [(&plain, ""), (&traced, "--trace-ids 77,9")] {
            let mut args = vec![
                "--gaussian-split-tsc",
                "0.01",
                "--block-step",
                "0.001",
                "12",
            ];
            args.extend(option.split_whitespace());
            args.extend([
                initial.to_str().unwrap(),
                "1",
                "32",
                "0.3",
                "1",
                "1",
                "1",
                "0.01",
                epochs.to_str().unwrap(),
                target.to_str().unwrap(),
            ]);
            super::super::run(&args.into_iter().map(str::to_owned).collect::<Vec<_>>()).unwrap();
        }
        assert_eq!(std::fs::read_dir(&plain).unwrap().count(), 6);
        for entry in std::fs::read_dir(&plain).unwrap() {
            let file = entry.unwrap();
            assert_eq!(
                std::fs::read(file.path()).unwrap(),
                std::fs::read(traced.join(file.file_name())).unwrap()
            );
        }
        let trace = std::fs::read_to_string(traced.join("block_trace.csv")).unwrap();
        let keys = trace
            .lines()
            .skip(1)
            .map(|row| {
                assert_eq!(row.split(',').count(), 35);
                row.split(',').take(2).collect::<Vec<_>>()
            })
            .collect::<Vec<_>>();
        assert_eq!(keys, [["1", "9"], ["1", "77"], ["2", "9"], ["2", "77"]]);
        let impulses = std::fs::read_to_string(traced.join("block_impulses.csv")).unwrap();
        assert!(impulses.lines().count() >= 5);
        std::fs::remove_dir_all(dir).unwrap();
    }
}
