// Loaded only in the temporary collision test build on REANA.
#[cfg(test)]
mod coupled {
    use super::*;
    use std::fs::{File, read_to_string};

    #[derive(Copy, Clone)]
    struct Request {
        index: usize,
        work: f64,
        low: f64,
        high: f64,
    }

    struct Endpoint {
        state: State,
        loads: Vec<Stress>,
        iterations: usize,
        residual: f64,
    }

    fn endpoint(
        old: &State,
        q: Vec<f64>,
        path: Path,
        iterations: usize,
        residual: f64,
    ) -> Result<Endpoint> {
        let internal: Vec<_> = path
            .loads
            .iter()
            .enumerate()
            .map(|(i, s)| {
                let dh = width(&path.x, i) - width(&old.x, i);
                old.internal[i] - s.pressure * dh
            })
            .collect();
        if internal.iter().any(|e| !e.is_finite() || *e <= 0.) {
            return Err("invalid thermal energy".into());
        }
        let state = State {
            x: path.x,
            q,
            internal,
        };
        Ok(Endpoint {
            state,
            loads: path.loads,
            iterations,
            residual,
        })
    }

    fn provisional(grid: &Grid, old: &State) -> Result<Endpoint> {
        let (q, iterations, residual) = grid.solve(old)?;
        let path = Path::new(old, &q, grid.mass, grid.dt, grid.law)?;
        endpoint(old, q, path, iterations, residual)
    }

    // Request a total thermal increment. Derive a pressure for the current
    // geometry and recompute the dissipative term with the native secant.
    fn apply(path: &mut Path, old: &State, changes: &[Request]) -> Result<Option<&'static str>> {
        for &Request {
            index: i,
            work,
            low,
            high,
        } in changes
        {
            let a = width(&old.x, i);
            let b = width(&path.x, i);
            if b >= a {
                return Ok(Some("expansion"));
            }
            let pressure = work / (a - b);
            if !(pressure > 0. && pressure.is_finite()) {
                return Err("nonpositive requested load".into());
            }
            if pressure < low || pressure > high {
                return Ok(Some("bracket"));
            }
            let floor = secant(old.internal[i], a, b)?;
            if pressure < floor {
                return Ok(Some("floor"));
            }
            let ratio = path.loads[i].ratio;
            let heat = (pressure - floor) * (a - b) * (1. + ratio) / (2. * ratio);
            if !(heat >= 0. && heat.is_finite()) {
                return Err("invalid shock heating".into());
            }
            path.loads[i] = Stress {
                pressure,
                ratio,
                heat,
            };
        }
        Ok(None)
    }

    // The full cyclic matrix couples the updated force to every other node.
    // Always replace the whole trial or none of it. Never write into old.
    fn solve(grid: &Grid, old: &State, requests: &[Request]) -> Result<(Endpoint, &'static str)> {
        let n = old.q.len();
        let mut active = vec![false; n];
        for r in requests {
            if !(r.index < n
                && !active[r.index]
                && r.work > 0.
                && r.work.is_finite()
                && r.low > 0.
                && r.high >= r.low
                && r.high.is_finite())
            {
                return Err("invalid or duplicate request".into());
            }
            active[r.index] = true;
        }
        let base = provisional(grid, old)?;
        if requests.is_empty() {
            return Ok((base, "native"));
        }
        let mut q = base.state.q.clone();
        let path = |v: &[f64]| Path::new(old, v, grid.mass, grid.dt, grid.law);
        for iteration in 1..=32 {
            let mut trial = path(&q)?;
            if let Some(reason) = apply(&mut trial, old, requests)? {
                return Ok((base, reason));
            }
            let impulse = (0..n).map(|i| trial.impulse(i, grid.dt)).collect();
            let delta = grid.inertia.solve(impulse);
            let mut residual = 0_f64;
            for (i, v) in q.iter_mut().enumerate() {
                let candidate = old.q[i] + delta[i];
                if !candidate.is_finite() {
                    return Err("invalid coupled velocity".into());
                }
                residual = residual.max((candidate - *v).abs());
                *v = candidate;
            }
            if residual <= 5e-13 {
                let mut final_path = path(&q)?;
                if let Some(reason) = apply(&mut final_path, old, requests)? {
                    return Ok((base, reason));
                }
                return Ok((
                    endpoint(old, q, final_path, iteration, residual)?,
                    "coupled",
                ));
            }
        }
        Err("coupled Picard iteration failed".into())
    }

    #[test]
    fn native() -> Result<()> {
        let old = State::new(64);
        let grid = Grid::new(&old, 1024, Law::StrainVelocity)?;
        let expected = grid.advance(&old, 1, &mut std::io::sink())?;
        let (out, status) = solve(&grid, &old, &[])?;
        assert_eq!(status, "native");
        assert_eq!(out.state.x, expected.x);
        assert_eq!(out.state.q, expected.q);
        assert_eq!(out.state.internal, expected.internal);
        Ok(())
    }

    fn perturbed(boost: f64) -> Result<Endpoint> {
        let mut old = State::new(64);
        for q in &mut old.q {
            *q += boost;
        }
        let grid = Grid::new(&old, 1024, Law::StrainVelocity)?;
        let base = provisional(&grid, &old)?;
        let requests = [31, 32].map(|index| Request {
            index,
            work: 1.01 * (base.state.internal[index] - old.internal[index]),
            low: 0.1,
            high: 10.,
        });
        let (out, status) = solve(&grid, &old, &requests)?;
        assert_eq!(status, "coupled");
        assert!((out.state.q[31] - base.state.q[31]).abs() > 1e-10);
        assert!((out.state.energy(grid.mass) - grid.energy).abs() <= 1e-12);
        for r in requests {
            let change = out.state.internal[r.index] - old.internal[r.index];
            assert!((change - r.work).abs() <= 1e-14);
            assert!(out.loads[r.index].heat > 0.);
        }
        Ok(out)
    }

    #[test]
    fn translated() -> Result<()> {
        let original = perturbed(0.)?;
        for boost in [-3., 5.] {
            let moved = perturbed(boost)?;
            for i in 0..64 {
                let a = &moved.state;
                let b = &original.state;
                assert!((a.x[i] - b.x[i] - boost / 8192.).abs() <= 1e-12);
                assert!((a.q[i] - b.q[i] - boost).abs() <= 1e-12);
                assert!((a.internal[i] - b.internal[i]).abs() <= 1e-12);
            }
        }
        Ok(())
    }

    #[test]
    fn reject() -> Result<()> {
        let old = State::new(64);
        let grid = Grid::new(&old, 1024, Law::StrainVelocity)?;
        let base = provisional(&grid, &old)?;
        let good = Request {
            index: 31,
            work: base.state.internal[31] - old.internal[31],
            low: 0.01,
            high: 10.,
        };
        assert!(solve(&grid, &old, &[good, good]).is_err());
        assert!(
            solve(
                &grid,
                &old,
                &[Request {
                    work: f64::NAN,
                    ..good
                }]
            )
            .is_err()
        );
        for (request, label) in [
            (Request { index: 0, ..good }, "expansion"),
            (
                Request {
                    index: 32,
                    low: 5.,
                    ..good
                },
                "bracket",
            ),
            (
                Request {
                    index: 32,
                    work: 0.1 * good.work,
                    ..good
                },
                "floor",
            ),
        ] {
            let (out, status) = solve(&grid, &old, &[good, request])?;
            assert_eq!(status, label);
            assert_eq!(out.state.x, base.state.x);
            assert_eq!(out.state.q, base.state.q);
            assert_eq!(out.state.internal, base.state.internal);
        }
        Ok(())
    }

    // Batch interface. The old state is read afresh for every independent
    // step. There is deliberately no command to continue from a trial.
    #[test]
    fn one_step() -> Result<()> {
        let data = read_to_string("input")?;
        let mut words = data.split_whitespace();
        let mut read = || words.next().ok_or("short input");
        let (n, rate) = schedule(&[read()?.into(), read()?.into()])?;
        let count = read()?.parse::<usize>()?;
        let grid = Grid::new(&State::new(n), n * rate, Law::StrainVelocity)?;
        let mut out = BufWriter::new(File::create("output")?);
        for _ in 0..count {
            let step = read()?.parse::<usize>()?;
            let active = read()?.parse::<usize>()?;
            let mut state = State::new(n);
            for i in 0..n {
                state.x[i] = read()?.parse()?;
                state.q[i] = read()?.parse()?;
                state.internal[i] = read()?.parse()?;
            }
            if (state.energy(grid.mass) - grid.energy).abs() > 1e-11 {
                return Err("old energy".into());
            }
            let mut changes = Vec::new();
            for _ in 0..active {
                changes.push(Request {
                    index: read()?.parse()?,
                    work: read()?.parse()?,
                    low: read()?.parse()?,
                    high: read()?.parse()?,
                });
            }
            let (solution, status) = solve(&grid, &state, &changes)?;
            writeln!(
                out,
                "STEP {step} {status} {} {:.17e}",
                solution.iterations, solution.residual
            )?;
            for (i, s) in solution.loads.iter().enumerate() {
                let t = &solution.state;
                writeln!(
                    out,
                    "CELL {i} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e}",
                    t.x[i], t.q[i], t.internal[i], s.pressure, s.heat
                )?;
            }
        }
        if read().is_ok() {
            return Err("input trailer".into());
        }
        out.flush()?;
        Ok(())
    }
}
