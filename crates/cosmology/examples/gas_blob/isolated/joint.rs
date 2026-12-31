//! Variable opposing seam-impulse fraction with the centered closing projection.
use super::*;

pub(crate) fn run(args: &[String]) -> Result<()> {
    let [seed, spin, n, fraction] = args else {
        return Err("expected --joint-seam guide|zero plus|minus 8|16 FRACTION".into());
    };
    let fraction = parse_fraction(fraction)?;
    let mut opts = options(Rule::Joint, seed, spin, n, "record.faces", "work.txt")?;
    opts.fraction = fraction;
    torque::check_paths([opts.surface, opts.work])?;
    evolve(opts, &format!("joint {seed} {spin}"), None)
}

fn parse_fraction(value: &str) -> Result<f64> {
    let fraction: f64 = value
        .parse()
        .map_err(|_| "invalid joint opening fraction".to_string())?;
    if !fraction.is_finite() || !(0.0..=1.0).contains(&fraction) {
        return Err("joint opening fraction must lie in [0, 1]".into());
    }
    Ok(fraction)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn joint_fraction_is_bounded() -> Result<()> {
        for (text, value) in [("0", 0.), ("0.375", 0.375), ("0.5", 0.5), ("1", 1.)] {
            assert_eq!(parse_fraction(text)?, value);
        }
        for text in ["", "-0.0625", "1.0001", "NaN", "inf", "half"] {
            assert!(parse_fraction(text).is_err(), "{text}");
        }
        let args = |line: &str| {
            line.split_whitespace()
                .map(str::to_string)
                .collect::<Vec<_>>()
        };
        assert!(run(&args("guide plus 8")).is_err());
        assert!(run(&args("guide plus 8 0.375 1")).is_err());
        assert!(run(&args("guide plus 32 0.5")).is_err());
        assert!(run(&args("guide rest 8 0.5")).is_err());
        assert!(run(&args("guide plus 8 1.5")).is_err());
        Ok(())
    }

    #[test]
    fn joint_step_balances_work_and_entropy() -> Result<()> {
        let grid = Grid { side: 8, steps: 32 };
        let mut gas = spinning_gas(grid, Spin::Plus, Seed::Guide)?;
        let mut budget = Budget::new(&gas, Seed::Guide, grid);
        let start = field(&gas, false)?;
        let mut check = live::Guard::new(&gas, start.energy);
        let step = advance(&mut gas, &mut budget, &start, Rule::Joint, false, 0.375)?;
        check.accept(&gas, &budget, &step)?;
        let work = step.work.opening.iter().sum::<f64>() + step.work.closing.iter().sum::<f64>()
            - step.work.face.iter().sum::<f64>();
        assert!(work.abs() < live::LIMIT);
        assert!(step.multiplier.is_some());
        Ok(())
    }
}
