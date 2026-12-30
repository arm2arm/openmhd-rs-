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
