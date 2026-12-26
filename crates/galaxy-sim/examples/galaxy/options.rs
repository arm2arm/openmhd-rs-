//! Trailing feedback options shared by the serial and MPI examples.

use galaxy_sim::system::wind::Wind;
use std::error::Error;

pub struct Options<'a> {
    pub positional: &'a [String],
    pub wind: Option<Wind>,
    /// Whether the explicit --sfr flag was supplied.
    pub sfr: bool,
}

pub fn parse(args: &[String]) -> Result<Options<'_>, Box<dyn Error>> {
    let first = args
        .iter()
        .position(|s| s.starts_with("--"))
        .unwrap_or(args.len());
    let (positional, flags) = args.split_at(first);
    let mut flags = flags.iter();
    let (mut fraction, mut loading, mut sfr) = (None, None, false);
    while let Some(flag) = flags.next() {
        let value = match flag.as_str() {
            "--sfr" if !sfr => {
                sfr = true;
                continue;
            }
            "--wind-fraction" if fraction.is_none() => &mut fraction,
            "--wind-loading" if loading.is_none() => &mut loading,
            _ => return Err(format!("unknown or repeated option {flag}").into()),
        };
        *value = Some(flags.next().ok_or("missing wind option value")?.parse()?);
    }
    let wind = match (fraction, loading) {
        (None, None) => None,
        (Some(f), Some(eta)) => Some(Wind::new(f, eta)?),
        _ => return Err("supply both --wind-fraction and --wind-loading".into()),
    };
    Ok(Options {
        positional,
        wind,
        sfr,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn wind_flags_are_required_together_and_preserve_positional_arguments() {
        let args = ["0", "7", "--wind-loading", "2", "--wind-fraction", "0.1"].map(String::from);
        let options = parse(&args).unwrap();
        assert_eq!(options.positional, &args[..2]);
        assert_eq!(options.wind, Some(Wind::new(0.1, 2.0).unwrap()));
        assert!(!options.sfr);
        let old = parse(&args[..2]).unwrap();
        assert!(old.wind.is_none() && !old.sfr);
        assert!(parse(&args[..4]).is_err());
        assert!(parse(&args[4..]).is_err());
        assert!(parse(&args[..5]).is_err());
        assert!(parse(&["--wind-loading", "1", "--wind-loading", "2"].map(String::from)).is_err());
        let diagnostic = ["--sfr".to_owned()];
        let only = parse(&diagnostic).unwrap();
        assert!(only.sfr && only.wind.is_none());
    }
}
