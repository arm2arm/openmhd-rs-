//! Optional checkpoint switches follow --delay-crossings and precede tracing.
use super::Result;

#[derive(Default)]
pub struct Options<'a> {
    pub save: bool,
    pub resume: Option<&'a str>,
}

pub fn options(delay: bool, mut args: &[String]) -> Result<(Options<'_>, &[String])> {
    let mut checkpoint = Options::default();
    while let [flag, rest @ ..] = args {
        match flag.as_str() {
            "--save-clock" if delay && !checkpoint.save => {
                checkpoint.save = true;
                args = rest;
            }
            "--resume-clock" if delay && checkpoint.resume.is_none() => {
                let (path, tail) = rest.split_first().ok_or("missing clock checkpoint path")?;
                if path.is_empty() || path.starts_with("--") {
                    return Err("invalid clock checkpoint path".into());
                }
                checkpoint.resume = Some(path);
                args = tail;
            }
            "--resume-clock" | "--save-clock" => {
                return Err("clock switches require --delay-crossings and cannot repeat".into());
            }
            _ => break,
        }
    }
    Ok((checkpoint, args))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_explicit_clock_switches() {
        let args = |s: &str| s.split_whitespace().map(str::to_owned).collect::<Vec<_>>();
        let normal = args("input.csv 100 512");
        let (opts, tail) = options(true, &normal).unwrap();
        assert!(!opts.save && opts.resume.is_none());
        assert_eq!(tail, normal);
        let full = args("--save-clock --resume-clock clock.bin --trace-ids 3");
        let (opts, tail) = options(true, &full).unwrap();
        assert!(opts.save);
        assert_eq!(opts.resume, Some("clock.bin"));
        assert_eq!(tail, ["--trace-ids", "3"]);
        assert!(options(false, &full).is_err());
        for cmd in [
            "--resume-clock",
            "--resume-clock --save-clock",
            "--save-clock --save-clock",
            "--resume-clock a --resume-clock b",
        ] {
            assert!(options(true, &args(cmd)).is_err());
        }
    }
}

#[test]
fn tree_example_writes_only_requested_files() {
    use std::fs;
    let dir = std::env::temp_dir().join(format!("tree-clock-{}", std::process::id()));
    fs::create_dir(&dir).unwrap();
    let initial = dir.join("initial");
    let epochs = dir.join("epochs");
    let mass = cosmology::FlatLambdaCdm::new(1., 0.3, 1.)
        .unwrap()
        .mean_density_today()
        / 2.;
    fs::write(
        &initial,
        format!("id,mass,x,y,z,vx,vy,vz\n41,{mass},0.01,0,0,0,0,0\n9,{mass},0.99,0,0,0,0,0\n"),
    )
    .unwrap();
    fs::write(&epochs, "1.0001\n").unwrap();
    for (mode, option) in [("plain", ""), ("held", "--delay-crossings --save-clock")] {
        let mut args = "--treepm-quadrupole 0.01 0.3 --tree-lanes 4 --block-step 0.01 12"
            .split_whitespace()
            .chain(option.split_whitespace())
            .map(str::to_owned)
            .collect::<Vec<_>>();
        let target = dir.join(mode);
        args.extend(
            [
                initial.to_str().unwrap(),
                "1",
                "32",
                "0.3",
                "1",
                "1",
                "1",
                "0.001",
                epochs.to_str().unwrap(),
                target.to_str().unwrap(),
            ]
            .map(str::to_owned),
        );
        super::run(&args).unwrap();
        for name in ["crossings.csv", "clock-0001.bin", "tree_kicks.csv"] {
            assert_eq!(target.join(name).exists(), mode == "held");
        }
    }
    for file in ["particles-0001.csv", "block_timesteps.csv"] {
        assert_eq!(
            fs::read(dir.join("plain").join(file)).unwrap(),
            fs::read(dir.join("held").join(file)).unwrap()
        );
    }
    fs::remove_dir_all(dir).unwrap();
}
