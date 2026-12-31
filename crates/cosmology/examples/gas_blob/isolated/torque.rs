//! Two stage samples of momentum transport keyed exactly as in the surface file.
use super::*;
use std::{collections::BTreeSet, io::ErrorKind, path::Path};

const USAGE: &str =
    "expected --torque guide|zero plus|minus 8|16 32|64 --surface FILE --work FILE --momentum FILE";

pub(super) fn parse(args: &[String]) -> Result<(Options<'_>, &str)> {
    let [seed, spin, side, steps, sf, surface, wf, work, mf, momentum] = args else {
        return Err(USAGE.into());
    };
    if sf != "--surface"
        || wf != "--work"
        || mf != "--momentum"
        || [surface, work, momentum]
            .iter()
            .any(|s| s.is_empty() || s.starts_with("--"))
        || surface == work
        || work == momentum
        || surface == momentum
    {
        return Err(USAGE.into());
    }
    let mut opts = options(Rule::Kinetic, seed, spin, side, surface, work).map_err(|_| USAGE)?;
    opts.grid.steps = match steps.as_str() {
        "32" => 32,
        "64" => 64,
        _ => return Err(USAGE.into()),
    };
    Ok((opts, momentum))
}

/// Check all destinations before creating any files. Each writer also uses
/// create_new, including when a destination appears after this preflight.
pub(super) fn check_paths<const N: usize>(paths: [&str; N]) -> Result<()> {
    let mut seen = BTreeSet::new();
    for path in paths.map(Path::new) {
        let parent = path
            .parent()
            .filter(|p| !p.as_os_str().is_empty())
            .unwrap_or(Path::new("."));
        let dest = parent.canonicalize()?.join(path.file_name().ok_or(USAGE)?);
        if !seen.insert(dest) {
            return Err("duplicate isolated output path".into());
        }
        match path.symlink_metadata() {
            Err(e) if e.kind() == ErrorKind::NotFound => (),
            Err(e) => return Err(e.into()),
            Ok(_) => return Err(format!("output already exists: {}", path.display()).into()),
        }
    }
    Ok(())
}

pub(super) fn create(path: &str, label: &str, grid: Grid) -> Result<BufWriter<File>> {
    let mut out = BufWriter::new(File::create_new(path)?);
    writeln!(
        out,
        "TORQUE_V1 {label} {} {} {} {EPS}",
        grid.side,
        grid.steps,
        grid.dt()
    )?;
    Ok(out)
}

/// All terms are area-weighted rates out of lo. Both stages carry weight
/// dt/2. The companion surface writer verifies the fixed-grid GCL is zero.
pub(super) fn faces(
    out: &mut impl Write,
    step: usize,
    ledger: &HeunFaceLedger3,
    momentum: &HeunMomentumLedger3,
) -> Result<()> {
    if !ledger.faces().keys().eq(momentum.faces().keys()) {
        return Err("torque and surface face catalogues disagree".into());
    }
    writeln!(out, "STEP {step}")?;
    for (&key, row) in momentum.faces() {
        let FaceKey3::Interior { lo, hi, hi_image } = key else {
            return Err("wall in periodic torque record".into());
        };
        let [x, y, z] = hi_image.0;
        write!(
            out,
            "F {} {} {x} {y} {z}",
            lo.entity().counter(),
            hi.entity().counter()
        )?;
        for stage in [&row.old, &row.predictor] {
            write!(out, " {} {}", stage.branch.tag(), stage.omega)?;
            for [a, b, c] in [
                stage.advection,
                stage.gas_pressure,
                stage.magnetic_pressure,
                stage.tension,
                stage.diffusion,
            ] {
                write!(out, " {a} {b} {c}")?;
            }
        }
        writeln!(out)?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn words(line: &str) -> Vec<String> {
        line.split_whitespace().map(str::to_owned).collect()
    }

    #[test]
    fn torque_options_are_closed() -> Result<()> {
        for seed in ["guide", "zero"] {
            for spin in ["plus", "minus"] {
                for side in [8, 16] {
                    for steps in [32, 64] {
                        let args = words(&format!(
                            "{seed} {spin} {side} {steps} --surface f --work w --momentum m"
                        ));
                        let (opts, path) = parse(&args)?;
                        assert!(opts.rule == Rule::Kinetic);
                        assert_eq!(opts.seed == Seed::Guide, seed == "guide");
                        assert_eq!(opts.spin == Spin::Plus, spin == "plus");
                        assert_eq!(opts.grid, Grid { side, steps });
                        assert_eq!(steps as f64 * opts.grid.dt(), 0.125);
                        assert_eq!((opts.surface, opts.work, path), ("f", "w", "m"));
                    }
                }
            }
        }
        let line = "guide plus 8 32 --surface f --work w --momentum m";
        for bad in [
            format!("face {line}"),
            format!("{line} --work w"),
            line.replace("guide", "gas"),
            line.replace("plus", "rest"),
            line.replace("8 32", "32 32"),
            line.replace("8 32", "8 16"),
            line.replace("--momentum m", ""),
            line.replace("--momentum", "--work"),
            line.replace("--momentum m", "--momentum f"),
            line.replace("--momentum m", "--momentum w"),
            line.replace("--work w", "--work f"),
        ] {
            assert!(parse(&words(&bad)).is_err(), "{bad}");
        }
        Ok(())
    }

    #[test]
    fn torque_files_are_exclusive() -> Result<()> {
        use std::{
            fs,
            time::{SystemTime, UNIX_EPOCH},
        };
        let id = SystemTime::now().duration_since(UNIX_EPOCH)?.as_nanos();
        let dir = std::env::temp_dir().join(format!("torque-{}-{id}", std::process::id()));
        fs::create_dir(&dir)?;
        let paths =
            ["f", "w", "m", "./m"].map(|file| dir.join(file).to_string_lossy().into_owned());
        let [f, w, m, alias] = paths.each_ref().map(String::as_str);
        check_paths([f, w, m])?;
        assert!(check_paths([f, alias, m]).is_err());
        let grid = Grid {
            side: 16,
            steps: 64,
        };
        let mut writer = create(m, "kinetic guide minus", grid)?;
        writer.flush()?;
        drop(writer);
        assert!(check_paths([f, w, m]).is_err());
        assert!(create(m, "kinetic zero plus", grid).is_err());
        assert_eq!(
            fs::read_to_string(m)?,
            "TORQUE_V1 kinetic guide minus 16 64 0.001953125 0.0625\n"
        );
        fs::remove_file(m)?;
        fs::remove_dir(dir)?;
        Ok(())
    }

    #[test]
    fn torque_ledger_preserves_kinetic_step() -> Result<()> {
        let grid = Grid { side: 8, steps: 32 };
        for seed in [Seed::Guide, Seed::ZeroMhd] {
            let mut plain = spinning_gas(grid, Spin::Plus, seed)?;
            let mut observed = spinning_gas(grid, Spin::Plus, seed)?;
            let old = field(&plain, false)?;
            let mut a = Budget::new(&plain, seed, grid);
            let mut b = Budget::new(&observed, seed, grid);
            let baseline = advance(&mut plain, &mut a, &old, Rule::Kinetic, false, 0.5)?;
            let recorded = advance(&mut observed, &mut b, &old, Rule::Kinetic, true, 0.5)?;
            assert_eq!(
                plain.checkpoint_bytes(b"")?,
                observed.checkpoint_bytes(b"")?
            );
            assert_eq!(
                baseline.report.corrector.exchanges,
                recorded.report.corrector.exchanges
            );
            assert_eq!(baseline.field.acceleration, recorded.field.acceleration);
            assert!(baseline.momentum.is_none());
            let receipt = |step: &Accepted| -> Result<_> {
                let mut bytes = vec![];
                step.work.write(&mut bytes, 1, grid.dt(), &step.field)?;
                Ok(bytes)
            };
            assert_eq!(receipt(&baseline)?, receipt(&recorded)?);
            let momentum = recorded.momentum.as_ref().unwrap();
            let mut bytes = vec![];
            faces(&mut bytes, 1, &recorded.ledger, momentum)?;
            let text = std::str::from_utf8(&bytes)?;
            let mut lines = text.lines();
            assert_eq!(lines.next(), Some("STEP 1"));
            assert_eq!(momentum.faces().len(), 3 * grid.side.pow(3));
            for (&key, samples) in momentum.faces() {
                let FaceKey3::Interior { lo, hi, hi_image } = key else {
                    panic!("wall")
                };
                let expected = &baseline.ledger.faces()[&key];
                let actual = &recorded.ledger.faces()[&key];
                assert_eq!(expected.old.rate, actual.old.rate);
                assert_eq!(expected.predictor.rate, actual.predictor.rate);
                let mut cols = lines.next().unwrap().split_whitespace();
                assert_eq!(cols.next(), Some("F"));
                for id in [lo, hi] {
                    assert_eq!(cols.next().unwrap().parse::<u64>()?, id.entity().counter());
                }
                for v in hi_image.0 {
                    assert_eq!(cols.next().unwrap(), v.to_string());
                }
                for stage in [&samples.old, &samples.predictor] {
                    assert_eq!(cols.next(), Some(stage.branch.tag()));
                    let terms = [
                        stage.advection,
                        stage.gas_pressure,
                        stage.magnetic_pressure,
                        stage.tension,
                        stage.diffusion,
                    ];
                    for value in std::iter::once(stage.omega).chain(terms.into_iter().flatten()) {
                        assert_eq!(
                            cols.next().unwrap().parse::<f64>()?.to_bits(),
                            value.to_bits()
                        );
                    }
                }
                assert!(cols.next().is_none());
            }
            assert!(lines.next().is_none());
        }
        Ok(())
    }
}
