//! Independent spherical Euler reference for the softened G-COLLAPSE
//! fixture. No mesh, Riemann solver or force library from the 3D runs.
#[path = "collapse_radial/hydro.rs"]
mod hydro;
#[path = "collapse_radial/shells.rs"]
mod shells;

use hydro::{State, primitive};
use shells::{Field, Kernel, binding};
use std::io::{BufWriter, Write, stdout};

#[derive(Debug)]
struct Case {
    n: usize,
    eps: f64,
    cfl: f64,
    radius: usize,
    ambient: f64,
    end: usize,
}

fn parse(args: &[String]) -> Result<Case, String> {
    let bad = "expected N EPS CLOCK RADIUS AMBIENT END (registered radial cases only)";
    let [n, eps, clock, outer, ambient, end] = args else {
        return Err(bad.into());
    };
    let n = match n.as_str() {
        "128" => 128,
        "256" => 256,
        "512" => 512,
        "1024" if eps == "0.025" => 1024,
        "2048" if eps == "0.025" => 2048,
        _ => return Err(bad.into()),
    };
    let eps = match eps.as_str() {
        "0.1" => 0.1,
        "0.05" => 0.05,
        "0.025" => 0.025,
        _ => return Err(bad.into()),
    };
    let end = match end.as_str() {
        "20" => 20,
        "125" => 125,
        _ => return Err(bad.into()),
    };
    let (cfl, radius, ambient) = match (clock.as_str(), outer.as_str(), ambient.as_str()) {
        ("1", "2", "6") => (0.3, 2, 1e-6),
        ("2", "2", "6") if n >= 512 => (0.15, 2, 1e-6),
        ("1", "3", "6") if n >= 512 => (0.3, 3, 1e-6),
        ("1", "2", "7") if n >= 512 => (0.3, 2, 1e-7),
        _ => return Err(bad.into()),
    };
    Ok(Case {
        n,
        eps,
        cfl,
        radius,
        ambient,
        end,
    })
}

struct Rates {
    rhs: Vec<State>,
    outward: Vec<f64>,
    limit: f64,
}

fn rates(u: &[State], field: &[[f64; 2]], dr: f64) -> Result<Rates, String> {
    let (mut rhs, outward, mut limit) = hydro::rates(u, dr)?;
    for ((rate, q), f) in rhs.iter_mut().zip(u).zip(field) {
        rate[1] += q[0] * f[1];
        if f[1] != 0. {
            limit = limit.min((dr / f[1].abs()).sqrt())
        }
    }
    if !limit.is_finite() || limit <= 0. {
        return Err("invalid step bound".into());
    }
    Ok(Rates {
        rhs,
        outward,
        limit,
    })
}

struct Snapshot {
    u: Vec<State>,
    field: Field,
}

impl Snapshot {
    fn advance(&self, kernel: &Kernel, dt: f64, a: &Rates, b: &Rates) -> Self {
        let mut u: Vec<State> = self
            .u
            .iter()
            .zip(&a.rhs)
            .zip(&b.rhs)
            .map(|((q, x), y)| std::array::from_fn(|k| q[k] + (0.5 * dt) * (x[k] + y[k])))
            .collect();
        let transfers: Vec<_> = a
            .outward
            .iter()
            .zip(&b.outward)
            .map(|(x, y)| (0.5 * dt) * (x + y))
            .collect();
        let field = kernel.evaluate(&u);
        shells::deposit(&mut u, &self.field, &field, &transfers);
        Self { u, field }
    }

    fn stats(&self, dr: f64) -> Result<[f64; 6], String> {
        let mut stats = [
            0.,
            0.,
            binding(&self.u, &self.field),
            f64::INFINITY,
            f64::INFINITY,
            0.,
        ];
        for (i, &q) in self.u.iter().enumerate() {
            let [rho, v, p] = primitive(q, i, dr)?;
            stats[0] += q[0];
            stats[1] += q[2];
            stats[3] = stats[3].min(rho);
            stats[4] = stats[4].min(p);
            stats[5] = stats[5].max(v.abs());
        }
        if !stats.iter().all(|v| v.is_finite()) {
            return Err("nonfinite ledger".into());
        }
        Ok(stats)
    }

    fn frame(
        &self,
        label: usize,
        step: usize,
        dr: f64,
        w: &mut impl Write,
    ) -> Result<(), Box<dyn std::error::Error>> {
        let [m, e, b, r, p, v] = self.stats(dr)?;
        writeln!(
            w,
            "FRAME {label} {step} {m:.17e} {e:.17e} {b:.17e} {r:.17e} {p:.17e} {v:.17e}"
        )?;
        for (i, (&q, [phi, g])) in self.u.iter().zip(&self.field).enumerate() {
            let [rho, v, p] = primitive(q, i, dr)?;
            writeln!(
                w,
                "SHELL {i} {rho:.17e} {v:.17e} {p:.17e} {phi:.17e} {g:.17e}"
            )?;
        }
        w.flush()?;
        Ok(())
    }
}

fn run(case: Case, w: &mut impl Write) -> Result<(), Box<dyn std::error::Error>> {
    let Case {
        n,
        eps,
        cfl,
        radius,
        ambient,
        end,
    } = case;
    let count = n * radius;
    let dr = 1. / n as f64;
    let kernel = Kernel::new(count, dr, eps);
    let u = shells::initial(count, dr, ambient);
    let mut state = Snapshot {
        field: kernel.evaluate(&u),
        u,
    };
    writeln!(
        w,
        "RADIAL_V1 {n} {eps:.17e} {cfl:.17e} {radius} {ambient:.17e} {end}"
    )?;
    state.frame(0, 0, dr, w)?;
    let mut time = 0.;
    let mut step = 0;
    for label in [20, 50, 75, 80, 85, 100, 125] {
        let target = label as f64 / 100.;
        while time < target {
            let a = rates(&state.u, &state.field, dr)?;
            let dt = (cfl * a.limit).min(target - time);
            if time + dt <= time || step >= 500_000 {
                return Err("radial clock stalled".into());
            }
            let trial = state.advance(&kernel, dt, &a, &a);
            let [_, _, _, tr, tp, _] = trial
                .stats(dr)
                .map_err(|e| format!("predictor at {step}: {e}"))?;
            let b = rates(&trial.u, &trial.field, dr)?;
            if dt > 0.5 * b.limit {
                return Err(format!("predictor CFL at {step}").into());
            }
            state = state.advance(&kernel, dt, &a, &b);
            let [m, e, u, r, p, v] = state
                .stats(dr)
                .map_err(|e| format!("corrector at {step}: {e}"))?;
            time = if dt == target - time {
                target
            } else {
                time + dt
            };
            step += 1;
            let la = a.limit;
            let lb = b.limit;
            writeln!(
                w,
                "STEP {step} {time:.17e} {dt:.17e} {la:.17e} {lb:.17e} {tr:.17e} {tp:.17e} {m:.17e} {e:.17e} {u:.17e} {r:.17e} {p:.17e} {v:.17e}"
            )?;
        }
        state.frame(label, step, dr, w)?;
        if label == end {
            break;
        }
    }
    writeln!(w, "END {step}")?;
    w.flush()?;
    Ok(())
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    run(
        parse(&std::env::args().skip(1).collect::<Vec<_>>())?,
        &mut BufWriter::new(stdout().lock()),
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn restrict_radial_cases_to_the_registered_ladder() {
        let args = |s: &str| parse(&s.split_whitespace().map(str::to_string).collect::<Vec<_>>());
        for command in [
            "512 0.1 2 2 6 125",
            "128 0.05 1 2 6 20",
            "512 0.025 1 3 6 20",
            "512 0.05 1 2 7 125",
            "1024 0.025 2 2 6 125",
            "2048 0.025 1 2 6 20",
            "2048 0.025 2 2 6 125",
            "2048 0.025 1 3 6 125",
            "2048 0.025 1 2 7 125",
        ] {
            assert!(args(command).is_ok())
        }
        for command in [
            "128 0.05 1 2 7 20",
            "256 0.1 1 3 6 125",
            "512 0 1 2 6 20",
            "512 0.1 1 2 6 75",
            "512 0.1 2 3 6 20",
            "1024 0.05 1 2 6 125",
            "1024 0.025 2 3 6 125",
            "2048 0.05 1 2 6 125",
            "2048 0.1 1 2 6 125",
            "2048 0.025 2 3 6 20",
            "4096 0.025 1 2 6 125",
        ] {
            assert!(args(command).is_err())
        }
    }

    #[test]
    fn coupled_step_closes_the_gas_and_potential_budget() {
        let n = 128;
        let dr = 1. / n as f64;
        let k = Kernel::new(2 * n, dr, 0.05);
        let u = shells::initial(2 * n, dr, 1e-6);
        let state = Snapshot {
            field: k.evaluate(&u),
            u,
        };
        let [m0, e0, b0, ..] = state.stats(dr).unwrap();
        let a = rates(&state.u, &state.field, dr).unwrap();
        let dt = 0.3 * a.limit;
        let trial = state.advance(&k, dt, &a, &a);
        let b = rates(&trial.u, &trial.field, dr).unwrap();
        let next = state.advance(&k, dt, &a, &b);
        for s in [&trial, &next] {
            let [m, e, u, r, p, v] = s.stats(dr).unwrap();
            assert!(r > 0. && p > 0. && v > 0. && s.u[n / 2][1] < 0.);
            assert!((m - m0).abs() < 2e-14);
            assert!((e + u - e0 - b0).abs() < 2e-14);
        }
    }
}
