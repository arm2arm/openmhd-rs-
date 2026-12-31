//! Fixed-cell probe for #492. Fit the total kinetic work to the accepted
//! mass exchanges, explicitly measuring the change in the closing force.
use super::*;

const USAGE: &str =
    "expected --projected guide|zero plus|minus 8|16|32 32|64 --surface FILE --work FILE";

pub(super) const FINE_LANES: NonZeroUsize = NonZeroUsize::new(32).unwrap();

pub(super) fn parse(args: &[String]) -> Result<Options<'_>> {
    let [seed, spin, side, steps, sf, surface, wf, work] = args else {
        return Err(USAGE.into());
    };
    if sf != "--surface"
        || wf != "--work"
        || surface == work
        || [surface, work]
            .iter()
            .any(|s| s.is_empty() || s.starts_with("--"))
    {
        return Err(USAGE.into());
    }
    let mut opts = options(Rule::Projected, seed, spin, side, surface, work).map_err(|_| USAGE)?;
    opts.grid.steps = match steps.as_str() {
        "32" => 32,
        "64" => 64,
        _ => return Err(USAGE.into()),
    };
    Ok(opts)
}

/// Positive root of A x² + B x = C on the contracting branch. Normalize
/// first and rationalize the numerator to avoid subtracting nearly equal
/// terms. A kick outside the registered domain is an error, never clipped.
fn multiplier(a: f64, b: f64, c: f64) -> Result<f64> {
    if ![a, b, c].iter().all(|v| v.is_finite()) || a <= 0. || b < 0. || c <= 0. {
        return Err("unsupported projected work or contraction".into());
    }
    let norm = a.max(b).max(c);
    let (a, b, c) = (a / norm, b / norm, c / norm);
    let x = 2. * c / (b + (b * b + 4. * a * c).sqrt());
    if !x.is_finite() || x <= 0. || x > 2. {
        return Err("projected impulse out of range".into());
    }
    Ok(x)
}

pub(super) fn closing(
    cells: &[CellState3],
    acceleration: &[Vec3],
    h: f64,
    target: f64,
) -> Result<(f64, Vec<Vec3>)> {
    if cells.len() != acceleration.len() || !h.is_finite() || h <= 0. {
        return Err("invalid projected kick inventory or clock".into());
    }
    let (mut a, mut b) = (0., 0.);
    for (cell, &g) in cells.iter().zip(acceleration) {
        let [m, px, py, pz, _] = cell.conserved;
        if !m.is_finite() || m <= 0. {
            return Err("invalid projected mass".into());
        }
        let dv = g.map(|v| h * v);
        a += 0.5 * m * dot(dv, dv);
        b += dot([px, py, pz], dv);
    }
    let scale = multiplier(a, b, target)?;
    let scaled = acceleration.iter().map(|g| g.map(|v| scale * v)).collect();
    Ok((scale, scaled))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn projected_root_keeps_small_work_and_identity() -> Result<()> {
        for (a, b, c, expected) in [
            (1., 0., 0.25, 0.5),
            (1., 3., 4., 1.),
            (1., 0., 4., 2.),
            (1., 1., 1e-20, 1e-20),
            (1e300, 3e300, 4e300, 1.),
        ] {
            let x = multiplier(a, b, c)?;
            assert!((x / expected - 1.).abs() < 1e-14);
            assert!(((a * x + b) * x / c - 1.).abs() < 1e-14);
        }
        Ok(())
    }

    #[test]
    fn projected_root_rejects_unsupported_work() {
        for (a, b, c) in [
            (0., 1., 1.),
            (-1., 1., 1.),
            (1., -1., 1.),
            (1., 0., 0.),
            (1., 1., -1.),
            (1., 0., 4.1),
            (f64::NAN, 0., 1.),
            (1., f64::INFINITY, 1.),
            (1., 1., f64::NEG_INFINITY),
        ] {
            assert!(multiplier(a, b, c).is_err());
        }
    }

    #[test]
    fn projected_options_keep_legacy_work_separate() -> Result<()> {
        let words = |line: &str| {
            line.split_whitespace()
                .map(str::to_string)
                .collect::<Vec<_>>()
        };
        let args = words("zero minus 16 64 --surface f --work w");
        let opts = parse(&args)?;
        assert!(
            opts.rule == Rule::Projected && opts.seed == Seed::ZeroMhd && opts.spin == Spin::Minus
        );
        assert_eq!(
            opts.grid,
            Grid {
                side: 16,
                steps: 64
            }
        );
        for line in [
            "guide plus 8 16 --surface f --work w",
            "guide plus 8 32 --surface f --work f",
            "guide plus 8 32 --surface f --work --out",
            "guide plus 8 32 --surface f --work w --momentum m",
        ] {
            assert!(parse(&words(line)).is_err());
        }
        assert!(
            super::super::parse(&words("projected guide plus 8 --surface f --work w")).is_err()
        );
        Ok(())
    }

    #[test]
    fn projected_fine_lanes_preserve_direct_pairs() -> Result<()> {
        let args = "guide plus 32 32 --surface f --work w"
            .split_whitespace()
            .map(str::to_string)
            .collect::<Vec<_>>();
        let opts = parse(&args)?;
        assert_eq!(
            opts.grid,
            Grid {
                side: 32,
                steps: 32
            }
        );
        assert!(opts.rule == Rule::Projected);
        let gas = spinning_gas(Grid { side: 8, steps: 32 }, Spin::Plus, Seed::Guide)?;
        let points = particles(&gas, false)?;
        let serial = pairs(&points)?;
        let fine = pairs_with_lanes(&points, FINE_LANES)?;
        assert_eq!(fine.exact_pairs, serial.exact_pairs);
        assert!((fine.energy - serial.energy).abs() < 1e-10);
        for i in 0..points.len() {
            assert!((fine.potential[i] - serial.potential[i]).abs() < 1e-10);
            for k in 0..3 {
                assert!((fine.acceleration[i][k] - serial.acceleration[i][k]).abs() < 1e-10);
            }
        }
        Ok(())
    }

    #[test]
    fn projected_impulse_keeps_the_raw_field_and_matches_pair_energy() -> Result<()> {
        let grid = Grid { side: 8, steps: 32 };
        let mut gas = spinning_gas(grid, Spin::Plus, Seed::Guide)?;
        let mut budget = Budget::new(&gas, Seed::Guide, grid);
        let old = field(&gas, false)?;
        let step = advance(&mut gas, &mut budget, &old, Rule::Projected, false, 0.5)?;
        let scale = step.multiplier.ok_or("missing scale")?;
        assert!(scale > 0. && scale <= 2.);
        assert_eq!(field(&gas, false)?.acceleration, step.field.acceleration);
        let work = step.work.opening.iter().sum::<f64>() + step.work.closing.iter().sum::<f64>();
        assert!((work - step.work.face.iter().sum::<f64>()).abs() < 1e-14);
        let state = totals(gas.cells());
        assert!((state[4] - budget.initial[4] + step.field.energy - old.energy).abs() < 1e-10);
        for (p, initial) in state[1..4].iter().zip(&budget.initial[1..4]) {
            assert!((p - initial).abs() < 1e-14);
        }
        Ok(())
    }
}
