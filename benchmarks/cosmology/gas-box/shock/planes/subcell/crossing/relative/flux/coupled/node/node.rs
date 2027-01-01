// Included only in the temporary collision example test build on REANA.
#[cfg(test)]
mod node {
    use super::*;
    use std::collections::BTreeMap;
    use std::fs::{File, read_to_string};

    #[derive(Copy, Clone)]
    struct Split {
        parent: usize,
        work: f64,
        low: f64,
        high: f64,
    }

    struct Mesh {
        old: State,
        mass: Vec<f64>,
        initial: Vec<f64>,
        pairs: Vec<(usize, Split)>,
    }

    impl Mesh {
        fn new(old: &State, m: f64, guess: &[f64], layers: &[Split]) -> Result<Self> {
            let n = old.x.len();
            let mut active = vec![None; n];
            for &r in layers {
                if !(r.parent < n
                    && active[r.parent].is_none()
                    && r.work >= 0.
                    && r.work.is_finite()
                    && r.low > 0.
                    && r.high >= r.low
                    && r.high.is_finite())
                {
                    return Err("invalid or duplicate split".into());
                }
                active[r.parent] = Some(r);
            }
            let mut mesh = Self {
                old: State {
                    x: vec![],
                    q: vec![],
                    internal: vec![],
                },
                mass: vec![],
                initial: vec![],
                pairs: vec![],
            };
            for (i, request) in active.into_iter().enumerate() {
                let j = next(i, n);
                let ratio = if request.is_some() { 0.5 } else { 1. };
                mesh.mass.push(m * ratio);
                mesh.old.x.push(old.x[i]);
                mesh.old.q.push(old.q[i]);
                mesh.old.internal.push(old.internal[i] * ratio);
                mesh.initial.push(guess[i]);
                if let Some(r) = request {
                    mesh.pairs.push((mesh.mass.len() - 1, r));
                    mesh.mass.push(m * 0.5);
                    mesh.old.x.push(old.x[i] + 0.5 * width(&old.x, i));
                    mesh.old.q.push(0.5 * (old.q[i] + old.q[j]));
                    mesh.old.internal.push(old.internal[i] * 0.5);
                    mesh.initial.push(0.5 * (guess[i] + guess[j]));
                }
            }
            Ok(mesh)
        }

        fn inertia(&self) -> Result<Inertia> {
            let masses: Vec<_> = self.mass.iter().map(|&gas| Pair { gas, dm: 0. }).collect();
            Inertia::new(&masses)
        }

        fn path(&self, q: &[f64], dt: f64) -> Result<Path> {
            let n = self.mass.len();
            let x: Vec<_> = (0..n)
                .map(|i| self.old.x[i] + 0.5 * dt * (q[i] + self.old.q[i]))
                .collect();
            let widths = |i| (width(&self.old.x, i), width(&x, i));
            let speeds = strain::closing_speeds(n, widths, |i| q[i] + self.old.q[i])?;
            let loads = (0..n)
                .map(|i| {
                    let (a, b) = widths(i);
                    stress_with_speed(self.mass[i], speeds[i], self.old.internal[i], a, b)
                })
                .collect::<Result<_>>()?;
            Ok(Path { x, loads })
        }

        fn constrain(&self, path: &mut Path) -> Result<Option<&'static str>> {
            for &(i, request) in &self.pairs {
                let d = [i, i + 1].map(|j| width(&self.old.x, j) - width(&path.x, j));
                if d[0] <= 0. || d[1] <= 0. {
                    return Ok(Some("expansion"));
                }
                // A common increment gives no extra force at the midpoint.
                let extra = if request.work > 0. {
                    let current = path.loads[i].pressure * d[0] + path.loads[i + 1].pressure * d[1];
                    (request.work - current) / (d[0] + d[1])
                } else {
                    0.
                };
                for (j, change) in [(i, d[0]), (i + 1, d[1])] {
                    let pressure = path.loads[j].pressure + extra;
                    if !(pressure > 0. && pressure.is_finite()) {
                        return Err("nonpositive split pressure".into());
                    }
                    if pressure < request.low || pressure > request.high {
                        return Ok(Some("bracket"));
                    }
                    let floor = secant(
                        self.old.internal[j],
                        width(&self.old.x, j),
                        width(&path.x, j),
                    )?;
                    if pressure < floor {
                        return Ok(Some("floor"));
                    }
                    if request.work > 0. {
                        let ratio = path.loads[j].ratio;
                        let heat = (pressure - floor) * change * (1. + ratio) / (2. * ratio);
                        if !(heat >= 0. && heat.is_finite()) {
                            return Err("nonfinite split heat".into());
                        }
                        path.loads[j] = Stress {
                            pressure,
                            ratio,
                            heat,
                        };
                    }
                }
            }
            Ok(None)
        }
    }

    struct Trial {
        q: Vec<f64>,
        path: Path,
        iterations: usize,
        delta: f64,
    }

    enum Outcome {
        Accepted(Trial),
        Rejected(&'static str),
    }

    fn solve(mesh: &Mesh, inertia: &Inertia, dt: f64) -> Result<Outcome> {
        let mut q = mesh.initial.clone();
        for iterations in 1..=32 {
            let mut path = mesh.path(&q, dt)?;
            if let Some(why) = mesh.constrain(&mut path)? {
                return Ok(Outcome::Rejected(why));
            }
            let force = (0..q.len()).map(|i| path.impulse(i, dt)).collect();
            let shift = inertia.solve(force);
            let mut delta = 0_f64;
            for (i, v) in q.iter_mut().enumerate() {
                let value = mesh.old.q[i] + shift[i];
                if !value.is_finite() {
                    return Err("invalid internal node velocity".into());
                }
                delta = delta.max((value - *v).abs());
                *v = value;
            }
            if delta <= 5e-13 {
                let mut path = mesh.path(&q, dt)?;
                if let Some(why) = mesh.constrain(&mut path)? {
                    return Ok(Outcome::Rejected(why));
                }
                return Ok(Outcome::Accepted(Trial {
                    q,
                    path,
                    iterations,
                    delta,
                }));
            }
        }
        Err("internal node iteration failed".into())
    }

    fn energy(mesh: &Mesh, trial: Option<&Trial>) -> f64 {
        let n = mesh.mass.len();
        let q = trial.map_or(&mesh.old.q, |t| &t.q);
        (0..n)
            .map(|i| {
                let work = trial.map_or(0., |t| {
                    t.path.loads[i].pressure * (width(&mesh.old.x, i) - width(&t.path.x, i))
                });
                mesh.old.internal[i] + work + kinetic(mesh.mass[i], q[i], q[next(i, n)])
            })
            .sum()
    }

    fn fixture(parent: usize) -> Split {
        Split {
            parent,
            work: 0.,
            low: 0.01,
            high: 10.,
        }
    }

    #[test]
    fn exact() -> Result<()> {
        let old = State::new(64);
        let mesh = Mesh::new(
            &old,
            1. / 64.,
            &old.q,
            &[fixture(31), fixture(32), fixture(63)],
        )?;
        assert_eq!(mesh.mass.len(), 67);
        assert_eq!(mesh.mass.iter().sum::<f64>(), 1.);
        assert!((energy(&mesh, None) - old.energy(1. / 64.)).abs() <= 1e-12);
        for (i, r) in mesh.pairs {
            let (l, c, h) = (
                mesh.old.q[i],
                mesh.old.q[i + 1],
                mesh.old.q[next(i + 1, 67)],
            );
            assert_eq!(2. * c, l + h);
            assert_eq!(
                mesh.old.internal[i] + mesh.old.internal[i + 1],
                old.internal[r.parent]
            );
            assert_eq!(
                width(&mesh.old.x, i) + width(&mesh.old.x, i + 1),
                width(&old.x, r.parent)
            );
        }
        Ok(())
    }

    #[test]
    fn reject() -> Result<()> {
        let old = State::new(64);
        let r = fixture(31);
        let make = |layers: &[Split]| Mesh::new(&old, 1. / 64., &old.q, layers);
        assert!(make(&[r, r]).is_err());
        assert!(
            make(&[Split {
                work: f64::NAN,
                ..r
            }])
            .is_err()
        );
        for (s, reason) in [
            (fixture(0), "expansion"),
            (Split { low: 5., ..r }, "bracket"),
            (Split { work: 1e-5, ..r }, "floor"),
        ] {
            let mesh = make(&[s])?;
            let out = solve(&mesh, &mesh.inertia()?, 1. / 8192.)?;
            assert!(matches!(out,Outcome::Rejected(label) if label == reason));
        }
        Ok(())
    }

    fn response(boost: f64) -> Result<Trial> {
        let mut old = State::new(64);
        for v in &mut old.q {
            *v += boost;
        }
        let layers = [31, 32].map(|parent| Split {
            work: 0.00015,
            ..fixture(parent)
        });
        let mesh = Mesh::new(&old, 1. / 64., &old.q, &layers)?;
        let Outcome::Accepted(trial) = solve(&mesh, &mesh.inertia()?, 1. / 8192.)? else {
            return Err("manufactured request was rejected".into());
        };
        assert!((energy(&mesh, Some(&trial)) - old.energy(1. / 64.)).abs() <= 1e-12);
        let q = &trial.q;
        assert!((q[32] - 0.5 * (q[31] + q[33])).abs() > 1e-10);
        for (i, r) in mesh.pairs {
            let gain: f64 = [i, i + 1]
                .iter()
                .map(|&j| {
                    trial.path.loads[j].pressure * (width(&mesh.old.x, j) - width(&trial.path.x, j))
                })
                .sum();
            assert!((gain - r.work).abs() <= 1e-14);
        }
        Ok(trial)
    }

    #[test]
    fn translated() -> Result<()> {
        let base = response(0.)?;
        for boost in [-3., 5.] {
            let trial = response(boost)?;
            for i in 0..base.q.len() {
                assert!((trial.path.x[i] - base.path.x[i] - boost / 8192.).abs() <= 1e-12);
                assert!((trial.q[i] - base.q[i] - boost).abs() <= 1e-12);
                assert!(
                    (trial.path.loads[i].pressure - base.path.loads[i].pressure).abs() <= 1e-12
                );
            }
        }
        Ok(())
    }

    #[test]
    fn one_step() -> Result<()> {
        let data = read_to_string("node.in")?;
        let mut words = data.split_whitespace();
        let mut read = || words.next().ok_or("short input");
        let (n, rate) = schedule(&[read()?.into(), read()?.into()])?;
        let count = read()?.parse::<usize>()?;
        let grid = Grid::new(&State::new(n), n * rate, Law::StrainVelocity)?;
        let mut out = BufWriter::new(File::create("node.out")?);
        let mut matrices = BTreeMap::new();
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
            let mut layers = Vec::new();
            for _ in 0..active {
                layers.push(Split {
                    parent: read()?.parse()?,
                    work: read()?.parse()?,
                    low: read()?.parse()?,
                    high: read()?.parse()?,
                });
            }
            let (q, _, _) = grid.solve(&state)?;
            let mesh = Mesh::new(&state, grid.mass, &q, &layers)?;
            if (energy(&mesh, None) - state.energy(grid.mass)).abs() > 1e-12 {
                return Err("split initial energy".into());
            }
            let key: Vec<_> = mesh.pairs.iter().map(|(_, r)| r.parent).collect();
            let inertia = match matrices.entry(key) {
                std::collections::btree_map::Entry::Vacant(slot) => slot.insert(mesh.inertia()?),
                std::collections::btree_map::Entry::Occupied(slot) => slot.into_mut(),
            };
            let trial = match solve(&mesh, inertia, grid.dt)? {
                Outcome::Rejected(why) => {
                    writeln!(out, "STEP {step} {why}")?;
                    continue;
                }
                Outcome::Accepted(t) => t,
            };
            writeln!(
                out,
                "STEP {step} solved {} {:.17e}",
                trial.iterations, trial.delta
            )?;
            for (i, s) in trial.path.loads.iter().enumerate() {
                let e = mesh.old.internal[i]
                    - s.pressure * (width(&trial.path.x, i) - width(&mesh.old.x, i));
                if !(e > 0. && e.is_finite()) {
                    return Err("invalid split energy".into());
                }
                writeln!(
                    out,
                    "CELL {i} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e} {e:.17e} {:.17e} {:.17e} {:.17e}",
                    mesh.mass[i],
                    mesh.old.x[i],
                    mesh.old.q[i],
                    mesh.old.internal[i],
                    trial.path.x[i],
                    trial.q[i],
                    s.pressure,
                    s.heat,
                    s.ratio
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
