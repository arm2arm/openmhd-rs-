//! Optional live gas quadrature. Only the acceleration changes. All scalar
//! binding and face-potential diagnostics retain the integrated volume law.
use super::*;
use sites::{Sampled, Sites};

#[derive(Clone, Copy, Debug, PartialEq)]
pub(super) enum Policy {
    Integrated,
    Fresh(u32),
    Retained(u32),
}

impl Policy {
    pub fn parse(args: &[&str]) -> Result<(Setup, Self)> {
        let [regime, policy, level @ ("0" | "1" | "2")] = args else {
            return Err("expected sites static|expanding integrated|fresh|retained 0|1|2".into());
        };
        let level = level.parse()?;
        let choice = match *policy {
            "integrated" if level == 0 => Self::Integrated,
            "fresh" => Self::Fresh(level),
            "retained" => Self::Retained(level),
            _ => return Err("unsupported quadrature policy or level".into()),
        };
        let setup = Setup::parse(&[regime, "offset", "30", "4", "--restart", "--refine"])?;
        Ok((setup, choice))
    }

    pub fn label(self) -> (&'static str, u32) {
        match self {
            Self::Integrated => ("integrated", 0),
            Self::Fresh(n) => ("fresh", n),
            Self::Retained(n) => ("retained", n),
        }
    }
}

#[derive(Default)]
pub(super) struct Sampling {
    live: bool,
    rows: Vec<(Policy, Sites)>,
}

impl Sampling {
    pub fn new(choice: Option<Policy>, initial: &State) -> Result<Self> {
        check(initial.step == 0, "site offsets require the original mesh")?;
        let live = matches!(choice, Some(Policy::Fresh(_) | Policy::Retained(_)));
        let policies = match choice {
            None => Vec::new(),
            Some(Policy::Integrated) => (0..=2)
                .map(Policy::Fresh)
                .chain((0..=2).map(Policy::Retained))
                .collect(),
            Some(one) => vec![one],
        };
        let mut rows = Vec::new();
        for p in policies {
            let rule = Sites::new(
                initial.gas.synchronized(),
                p.label().1,
                matches!(p, Policy::Retained(_)),
            )?;
            rows.push((p, rule));
        }
        Ok(Self { live, rows })
    }

    pub fn advance(&self, run: &mut State, pm: &ParticleMesh) -> Result<(Step, String)> {
        let mut log = String::new();
        let i = run.step + 1;
        let mut first = true;
        let step = run.advance(|gas, dm| {
            let mut base = Force::base(pm, gas, dm)?;
            if self.rows.is_empty() {
                return Ok(base);
            }
            let side = if first { "open" } else { "close" };
            first = false;
            writeln!(log, "REFERENCE i={i} side={side}")?;
            base.write(&mut log, i, "base")?;
            let fine = Force::solve(pm, gas, dm, 1)?.ok_or("short reference exceeds budget")?;
            fine.refinement(&base, i, &mut log)?;
            check_reference(&base, &fine)?;
            for (policy, rule) in &self.rows {
                let sampled = rule.evaluate(pm, gas, dm, &base)?;
                record(&mut log, *policy, &sampled)?;
                if self.live {
                    apply(&mut base, gas, dm, sampled)?;
                }
            }
            Ok(base)
        })?;
        Ok((step, log))
    }
}

fn check_reference(base: &Force, fine: &Force) -> Result<()> {
    let a = &base.value.acceleration;
    let b = &fine.value.acceleration;
    check(
        (base.value.energy() - fine.value.energy()).abs() <= 2e-9
            && a.gas
                .iter()
                .chain(&a.particles)
                .zip(b.gas.iter().chain(&b.particles))
                .all(|(g, h)| norm(from_fn(|k| g[k] - h[k])) <= 2e-9),
        "unresolved short force or binding",
    )
}

fn record(log: &mut String, policy: Policy, sample: &Sampled) -> Result<()> {
    let (label, level) = policy.label();
    check(
        sample.count == 2592 * 8_usize.pow(level)
            && (1..=64 * 1024 * 1024).contains(&sample.payload_bytes)
            && sample.gas.len() == N
            && sample.dm.len() == N,
        "sample inventory or payload",
    )?;
    writeln!(
        log,
        "SITE policy={label} level={level} count={} payload={} sha={}",
        sample.count, sample.payload_bytes, sample.digest
    )?;
    for (species, field) in [("gas", &sample.gas), ("dm", &sample.dm)] {
        for (id, a) in field.iter().enumerate() {
            measure::row(log, &format!("ACC species={species} id={id}"), "x y z", a)?;
        }
    }
    Ok(())
}

fn apply(base: &mut Force, gas: &PeriodicMhd3, dm: &[Point], sample: Sampled) -> Result<()> {
    // All masses and positions are still at the corresponding kick boundary.
    // Keep the *integrated* scalar record separate from this sampled force.
    let g = &sample.gas;
    let p = &sample.dm;
    check(g.len() == N && p.len() == N, "sampled force inventory")?;
    let fg: Vec3 = from_fn(|k| {
        gas.cells()
            .iter()
            .zip(g)
            .map(|(c, a)| c.conserved[0] * a[k])
            .sum()
    });
    let fd: Vec3 = from_fn(|k| dm.iter().zip(p).map(|(c, a)| c.mass() * a[k]).sum());
    check(
        g.iter().chain(p).flatten().all(|x| x.is_finite())
            && norm(from_fn(|k| fg[k] + fd[k])) <= 2e-11,
        "invalid sampled force",
    )?;
    base.gas = fg;
    base.dm = fd;
    base.a_max = g.iter().chain(p).map(|a| norm(*a)).fold(0., f64::max);
    base.value.acceleration.gas = sample.gas;
    base.value.acceleration.particles = sample.dm;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn policy_matrix() -> Result<()> {
        for regime in ["static", "expanding"] {
            for policy in ["integrated", "fresh", "retained"] {
                for level in ["0", "1", "2"] {
                    let result = Policy::parse(&[regime, policy, level]);
                    if policy == "integrated" && level != "0" {
                        assert!(result.is_err());
                    } else {
                        let (s, p) = result?;
                        assert!(s.restart && s.refine && s.offset);
                        assert_eq!((s.pm, s.steps, s.expanding), (30, 4, regime == "expanding"));
                        assert_eq!(p.label(), (policy, level.parse()?));
                    }
                }
            }
        }
        for args in [
            ["eds", "fresh", "0"],
            ["static", "extra", "0"],
            ["static", "retained", "3"],
        ] {
            assert!(Policy::parse(&args).is_err());
        }
        Ok(())
    }

    #[test]
    fn sampled_exchange_is_atomic() -> Result<()> {
        let (setup, policy) = Policy::parse(&["expanding", "fresh", "0"])?;
        let mut sim = State::new(setup)?;
        let before = sim.save()?;
        let sites = Sites::new(sim.gas.synchronized(), policy.label().1, false)?;
        let pm = ParticleMesh::gaussian_split(30, 1., SOFTENING)?
            .with_octree(0., cosmology::Multipole::Quadrupole)?;
        let mut calls = 0;
        let result = sim.advance(|gas, dm| {
            calls += 1;
            let mut f = Force {
                value: VolumeTreePm {
                    acceleration: cosmology::VolumeForces {
                        gas: vec![[0.; 3]; N],
                        particles: vec![[0.; 3]; N],
                    },
                    gas_potential: vec![0.; N],
                    particle_potential: vec![0.; N],
                    deposited: 0.,
                    particle_diagonal: 0.,
                    short_gas: 0.,
                    short_cross: 0.,
                    short_points: 0.,
                    evaluations: 0,
                },
                nodes: 0,
                entries: 0,
                u_gas: 0.,
                gas: [0.; 3],
                dm: [0.; 3],
                half_m_phi: 0.,
                a_max: 0.,
            };
            let mut sample = sites.evaluate(&pm, gas, dm, &f)?;
            if calls == 2 {
                sample.dm[0][1] += 1.;
            }
            apply(&mut f, gas, dm, sample)?;
            Ok(f)
        });
        assert_eq!(calls, 2);
        assert!(
            result
                .err()
                .is_some_and(|e| e.to_string() == "invalid sampled force")
        );
        assert_eq!(sim.save()?, before);
        Ok(())
    }
}
