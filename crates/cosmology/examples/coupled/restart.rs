//! The native gas checkpoint seals both payloads in the same digest.
use super::{EntityId, FB, GAMMA, ParticleId, PeriodicMhd3, Point, Result, Setup, State};
use mhd_io::{Decoder, Encoder};

impl Setup {
    fn protocol(self) -> &'static str {
        if self.paired_impulse {
            "c2-layer-paired-impulse-v1"
        } else if self.face_work {
            "c2-fixed-face-work-v1"
        } else {
            "c2-fixed-treepm-v1"
        }
    }
}

impl State {
    pub(super) fn checkpoint(&self, setup: Setup) -> Result<Vec<u8>> {
        let mut data = Encoder::new();
        data.string(setup.protocol());
        data.string(&format!("{:?}", setup.case));
        data.usize(setup.side);
        data.usize(setup.pm);
        data.usize(setup.steps);
        data.floats(&[setup.theta, FB, GAMMA, setup.softening]);
        data.usize(self.step);
        data.float(setup.a(self.step));
        data.usize(self.dm.len());
        for p in &self.dm {
            data.u64(p.id().entity().namespace());
            data.u64(p.id().entity().counter());
            data.float(p.mass());
            data.floats(&p.position());
            data.floats(&p.canonical_momentum());
        }
        self.gas.checkpoint_bytes(&data.finish())
    }

    pub(crate) fn restore(setup: Setup, bytes: &[u8]) -> Result<Self> {
        let (gas, data) = PeriodicMhd3::from_checkpoint(bytes)?;
        let mut d = Decoder::new(&data);
        if d.string()? != setup.protocol()
            || d.string()? != format!("{:?}", setup.case)
            || d.usize()? != setup.side
            || d.usize()? != setup.pm
            || d.usize()? != setup.steps
            || d.floats::<4>()? != [setup.theta, FB, GAMMA, setup.softening]
        {
            return Err("wrong coupled checkpoint protocol".into());
        }
        let step = d.usize()?;
        if step > setup.steps
            || d.float()? != setup.a(step)
            || gas.face_reconstruction() != setup.face
        {
            return Err("wrong coupled clock or reconstruction".into());
        }
        let mut time = 0.;
        for j in 0..step {
            time += setup.factors(j)?.1;
        }
        let n = d.count(72)?;
        if time != gas.time() || n != setup.side.pow(3) || n != gas.cells().len() {
            return Err("inconsistent gas and dark matter checkpoint".into());
        }
        let mass = (1. - FB)
            * setup
                .case
                .background()?
                .map_or(1., |bg| bg.mean_density_today())
            / n as f64;
        let mut dm = Vec::with_capacity(n);
        for i in 0..n {
            let id = EntityId::new(d.u64()?, d.u64()?);
            let m = d.float()?;
            let x = d.floats()?;
            if id != EntityId::new(2, i as u64)
                || m != mass
                || x.iter().any(|v| !(0.0..1.0).contains(v))
            {
                return Err("invalid dark matter inventory".into());
            }
            dm.push(Point::from_canonical_momentum(
                ParticleId::new(id),
                m,
                x,
                d.floats()?,
            )?);
        }
        d.finish()?;
        Ok(Self { gas, dm, step })
    }
}

/// Output policy is independent of the sealed physical clock. A short
/// allocation may stop early without stretching or rescaling the steps.
pub(super) struct Plan<'a> {
    every: Option<std::num::NonZeroUsize>,
    stop: Option<usize>,
    pub(super) resume: Option<&'a str>,
}

impl<'a> Plan<'a> {
    pub(super) fn parse(mut args: &'a [String], total: usize) -> Result<Self> {
        let mut plan = Self {
            every: None,
            stop: None,
            resume: None,
        };
        while !args.is_empty() {
            match args {
                [flag, value, rest @ ..]
                    if flag == "--checkpoint-steps" && plan.every.is_none() =>
                {
                    plan.every = Some(value.parse()?);
                    args = rest;
                }
                [flag, value, rest @ ..] if flag == "--stop-at-step" && plan.stop.is_none() => {
                    let step = value.parse()?;
                    if !(1..=total).contains(&step) {
                        return Err("stop must be within the original integration".into());
                    }
                    plan.stop = Some(step);
                    args = rest;
                }
                [flag, path] if flag == "resume" && !path.is_empty() => {
                    plan.resume = Some(path);
                    break;
                }
                _ => return Err("invalid or duplicate coupled restart option".into()),
            }
        }
        Ok(plan)
    }

    pub(super) fn target(&self, start: usize, total: usize) -> Result<usize> {
        if self.stop.is_some_and(|s| s <= start) {
            return Err("requested stop must advance the restored step".into());
        }
        Ok(self.stop.unwrap_or(total))
    }

    pub(super) fn paths(&self, step: usize, total: usize) -> [Option<&'static str>; 2] {
        let regular = if step == total {
            Some("end.chk")
        } else if step == total / 2 {
            Some("middle.chk")
        } else {
            None
        };
        let rolling =
            step < total && (self.stop == Some(step) || self.every.is_some_and(|k| step % k == 0));
        [regular, rolling.then_some("restart.chk")]
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::coupled::{Serial, run_in};
    use std::fs;

    #[test]
    fn stop_is_absolute_and_cadence_does_not_change_the_clock() -> Result<()> {
        for input in [
            "--checkpoint-steps 0",
            "--checkpoint-steps",
            "--stop-at-step 0",
            "--stop-at-step 9",
            "--checkpoint-steps 2 --checkpoint-steps 3",
            "--stop-at-step 1 --stop-at-step 2",
            "resume",
            "resume a b",
        ] {
            let args = input
                .split_whitespace()
                .map(str::to_owned)
                .collect::<Vec<_>>();
            assert!(Plan::parse(&args, 8).is_err());
        }
        let args = [
            "--stop-at-step",
            "4",
            "--checkpoint-steps",
            "2",
            "resume",
            "previous.chk",
        ]
        .map(str::to_owned);
        let plan = Plan::parse(&args, 8)?;
        assert_eq!(plan.resume, Some("previous.chk"));
        assert_eq!(plan.target(3, 8)?, 4);
        assert!(plan.target(4, 8).is_err() && plan.target(5, 8).is_err());
        assert_eq!(plan.paths(3, 8), [None, None]);
        assert_eq!(plan.paths(4, 8), [Some("middle.chk"), Some("restart.chk")]);
        assert_eq!(plan.paths(8, 8), [Some("end.chk"), None]);
        let default = Plan::parse(&[], 1)?;
        assert_eq!(default.target(1, 1)?, 1);
        assert_eq!(default.paths(1, 1), [Some("end.chk"), None]);
        Ok(())
    }

    #[test]
    fn resume_between_scheduled_outputs_matches_the_uninterrupted_run() -> Result<()> {
        let dir = std::env::temp_dir().join(format!("openmhd-coupled-{}", std::process::id()));
        fs::create_dir(&dir)?;
        let full = dir.join("full");
        let split = dir.join("split");
        let base = ["mode", "4", "32", "8", "0", "--face-work"].map(str::to_owned);
        let (setup, _) = Setup::parse(&base)?;
        let mut reference = Vec::new();
        run_in(&base, &Serial, &full, &mut reference)?;
        assert!(!full.join("restart.chk").exists());

        let mut args = base.to_vec();
        args.extend(["--checkpoint-steps", "2", "--stop-at-step", "3"].map(str::to_owned));
        let mut prefix = Vec::new();
        run_in(&args, &Serial, &split, &mut prefix)?;
        assert!(reference.starts_with(&prefix));
        assert!(!split.join("end.chk").exists() && !split.join("middle.chk").exists());
        let rolling = split.join("restart.chk");
        assert_eq!(State::restore(setup, &fs::read(&rolling)?)?.step, 3);

        let mut resumed = base.to_vec();
        resumed.extend(["--checkpoint-steps", "3", "resume"].map(str::to_owned));
        resumed.push(
            rolling
                .to_str()
                .ok_or("temporary path encoding")?
                .to_owned(),
        );
        let mut suffix = Vec::new();
        run_in(&resumed, &Serial, &split, &mut suffix)?;
        let lines = String::from_utf8(suffix)?;
        let original = String::from_utf8(reference)?;
        assert_eq!(lines.lines().count(), 7);
        assert!(lines.lines().skip(2).eq(original.lines().skip(5)));
        assert_eq!(State::restore(setup, &fs::read(&rolling)?)?.step, 6);
        for file in ["middle.chk", "end.chk"] {
            assert_eq!(fs::read(full.join(file))?, fs::read(split.join(file))?);
        }
        fs::remove_dir_all(&dir)?;
        Ok(())
    }
}
