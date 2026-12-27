//! Two colliding gas streams. Only this nonexpanding control has a
//! dissipative stress. The smooth EdS runs keep their original secant.
use super::step::{Inertia, secant};
use super::{GAMMA, Pair, Result, kinetic, next};
use std::io::{BufWriter, Write, stdout};

const PRESSURE: f64 = 3. / 5.;
const SPEED: f64 = 9. / 8.;

fn schedule(args: &[String]) -> Result<(usize, usize)> {
    let [side, rate] = args else {
        return Err("expected collision N RATE".into());
    };
    let (n, rate) = (side.parse()?, rate.parse()?);
    if !matches!(n, 64 | 128 | 256) || !matches!(rate, 16 | 32) {
        return Err("unregistered collision grid or rate".into());
    }
    Ok((n, rate))
}

struct State {
    x: Vec<f64>,
    q: Vec<f64>,
    internal: Vec<f64>,
}

fn width(x: &[f64], i: usize) -> f64 {
    let j = next(i, x.len());
    x[j] + if j == 0 { 1. } else { 0. } - x[i]
}

impl State {
    fn new(n: usize) -> Self {
        let mass = 1. / n as f64;
        let velocity = |i| {
            if i == 0 || i == n / 2 {
                0.
            } else if i < n / 2 {
                SPEED
            } else {
                -SPEED
            }
        };
        Self {
            x: (0..n).map(|i| i as f64 * mass).collect(),
            q: (0..n).map(velocity).collect(),
            internal: vec![mass * PRESSURE / (GAMMA - 1.); n],
        }
    }

    fn frame(&self, out: &mut impl Write, j: usize) -> Result<()> {
        writeln!(out, "FRAME {j}")?;
        for (i, &e) in self.internal.iter().enumerate() {
            writeln!(
                out,
                "CELL {i} {:.17e} {:.17e} {e:.17e}",
                self.x[i], self.q[i]
            )?;
        }
        Ok(())
    }

    fn energy(&self, mass: f64) -> f64 {
        self.q
            .iter()
            .enumerate()
            .map(|(i, &l)| kinetic(mass, l, self.q[next(i, self.q.len())]) + self.internal[i])
            .sum()
    }
}

struct Stress {
    pressure: f64,
    ratio: f64,
    heat: f64,
}

/// The same pressure multiplies the width change in the energy update
/// and the two opposite nodal impulses. Heat is zero during expansion.
fn stress(mass: f64, dt: f64, e: f64, h0: f64, h1: f64) -> Result<Stress> {
    let reversible = secant(e, h0, h1)?;
    let ratio = (h1 / h0).powf(1. - GAMMA);
    let compression = ((h0 - h1) / dt).max(0.);
    let extra = (2. * mass / (h0 + h1)) * compression * compression;
    let pressure = reversible + (2. * ratio / (1. + ratio)) * extra;
    let heat = extra * (h0 - h1);
    if !(mass > 0. && dt > 0. && pressure.is_finite() && ratio.is_finite() && heat.is_finite()) {
        return Err("invalid collision stress".into());
    }
    Ok(Stress {
        pressure,
        ratio,
        heat,
    })
}

struct Path {
    x: Vec<f64>,
    loads: Vec<Stress>,
}

impl Path {
    fn new(old: &State, q: &[f64], mass: f64, dt: f64) -> Result<Self> {
        let x: Vec<_> = q
            .iter()
            .enumerate()
            .map(|(i, &v)| old.x[i] + 0.5 * dt * (v + old.q[i]))
            .collect();
        let loads = old
            .internal
            .iter()
            .enumerate()
            .map(|(i, &e)| stress(mass, dt, e, width(&old.x, i), width(&x, i)))
            .collect::<Result<_>>()?;
        Ok(Self { x, loads })
    }

    fn impulse(&self, i: usize, dt: f64) -> f64 {
        let n = self.loads.len();
        dt * (self.loads[(i + n - 1) % n].pressure - self.loads[i].pressure)
    }
}

struct Grid {
    inertia: Inertia,
    mass: f64,
    dt: f64,
    energy: f64,
}

impl Grid {
    fn new(state: &State, steps: usize) -> Result<Self> {
        let n = state.q.len();
        let mass = 1. / n as f64;
        Ok(Self {
            inertia: Inertia::new(&vec![Pair { gas: mass, dm: 0. }; n])?,
            mass,
            dt: 0.125 / steps as f64,
            energy: state.energy(mass),
        })
    }

    fn solve(&self, old: &State) -> Result<(Vec<f64>, usize, f64)> {
        let mut q = old.q.clone();
        for iteration in 1..=32 {
            let path = Path::new(old, &q, self.mass, self.dt)?;
            let impulse = (0..q.len()).map(|i| path.impulse(i, self.dt)).collect();
            let delta = self.inertia.solve(impulse);
            let mut change = 0_f64;
            for (i, v) in q.iter_mut().enumerate() {
                let new = old.q[i] + delta[i];
                if !new.is_finite() {
                    return Err("nonfinite collision velocity".into());
                }
                change = change.max((new - *v).abs());
                *v = new;
            }
            if change <= 5e-13 {
                return Ok((q, iteration, change));
            }
        }
        Err("collision Picard iteration failed to converge".into())
    }

    fn advance(&self, old: &State, step: usize, out: &mut impl Write) -> Result<State> {
        let (q, iterations, change) = self.solve(old)?;
        let (m, dt, n) = (self.mass, self.dt, q.len());
        let path = Path::new(old, &q, m, dt)?;
        let mut internal = Vec::with_capacity(n);
        let mut minima = [f64::INFINITY; 3];
        let mut maxima = [0_f64; 4];
        let (mut momentum, mut ke, mut heat, mut entropy) = (0., 0., 0., 0.);
        let dq = |i: usize| q[i] - old.q[i];
        for (i, s) in path.loads.iter().enumerate() {
            let j = next(i, n);
            let (h0, h) = (width(&old.x, i), width(&path.x, i));
            let e0 = old.internal[i];
            let e = e0 - s.pressure * (h - h0);
            let p = (GAMMA - 1.) * e / h;
            let k = p / (m / h).powf(GAMMA);
            let k0 = (GAMMA - 1.) * e0 / h0 / (m / h0).powf(GAMMA);
            let ratio = k / k0;
            if !(e > 0. && p > 0. && k > 0. && ratio.is_finite() && p.is_finite()) {
                return Err("invalid post-step collision state".into());
            }
            let drift = path.x[i] - old.x[i] - 0.5 * dt * (q[i] + old.q[i]);
            let inertia = m * (dq((i + n - 1) % n) + 4. * dq(i) + dq(j)) / 6.;
            let work = e - s.ratio * e0 - 2. * s.ratio * s.heat / (1. + s.ratio);
            let target = 1. + 2. * s.heat / ((1. + s.ratio) * e0);
            for (top, a) in
                maxima
                    .iter_mut()
                    .zip([drift, inertia - path.impulse(i, dt), work, ratio - target])
            {
                if !a.is_finite() {
                    return Err("nonfinite collision diagnostic".into());
                }
                *top = top.max(a.abs());
            }
            for (bottom, v) in minima.iter_mut().zip([h, p, ratio]) {
                *bottom = bottom.min(v);
            }
            momentum += 0.5 * m * (q[i] + q[j]);
            ke += kinetic(m, q[i], q[j]);
            heat += s.heat;
            entropy += m * (k / PRESSURE).ln();
            internal.push(e);
        }
        let total: f64 = internal.iter().sum();
        let [h, p, ratio] = minima;
        let [drift, impulse, work, error] = maxima;
        writeln!(
            out,
            "STEP {step} {iterations} {change:.17e} {h:.17e} {p:.17e} {drift:.17e} {impulse:.17e} {work:.17e} {ratio:.17e} {error:.17e} {momentum:.17e} {ke:.17e} {total:.17e} {heat:.17e} {entropy:.17e}"
        )?;
        if ![momentum, ke, total, heat, entropy]
            .iter()
            .all(|v| v.is_finite())
            || momentum.abs() > 1e-11
            || (ke + total - self.energy).abs() > 1e-11
            || drift > 1e-11
            || impulse > 1e-11
            || work > 1e-14
            || ratio < 1. - 1e-10
            || error > 1e-10
        {
            return Err("collision balance or entropy check failed".into());
        }
        Ok(State {
            x: path.x,
            q,
            internal,
        })
    }
}

fn capture(step: usize, steps: usize) -> bool {
    let stride = steps / 32;
    step == 1 || step.is_multiple_of(stride) || (step + 1).is_multiple_of(stride)
}

fn evolve(n: usize, rate: usize, out: &mut impl Write) -> Result<()> {
    let steps = n * rate;
    let mut state = State::new(n);
    let grid = Grid::new(&state, steps)?;
    writeln!(out, "COLLISION_V1 {n} {rate} {steps}")?;
    state.frame(out, 0)?;
    for step in 1..=steps {
        state = grid.advance(&state, step, out)?;
        if capture(step, steps) {
            state.frame(out, step)?;
        }
    }
    writeln!(out, "END {steps}")?;
    out.flush()?;
    Ok(())
}

pub(crate) fn run(args: &[String]) -> Result<()> {
    let (n, rate) = schedule(args)?;
    evolve(n, rate, &mut BufWriter::new(stdout().lock()))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn collision_grid_and_frame_inventory() -> Result<()> {
        for n in [64, 128, 256] {
            for rate in [16, 32] {
                assert_eq!(schedule(&[n.to_string(), rate.to_string()])?, (n, rate));
                let steps = n * rate;
                let saved: Vec<_> = (0..=steps).filter(|&j| capture(j, steps)).collect();
                assert_eq!(saved.len(), 66);
                for (i, pair) in saved.chunks_exact(2).enumerate() {
                    let end = if i == 0 { 1 } else { i * (steps / 32) };
                    assert_eq!(pair, [end - 1, end]);
                }
            }
        }
        for args in ["32 16", "512 32", "128 0", "64 8", "128", "256 16 1"] {
            let v: Vec<_> = args.split_whitespace().map(str::to_string).collect();
            assert!(schedule(&v).is_err());
        }
        Ok(())
    }

    #[test]
    fn discrete_collision_kinetic_deficit() {
        for n in [64, 128, 256] {
            let s = State::new(n);
            let m = 1. / n as f64;
            let exact = PRESSURE / (GAMMA - 1.) + SPEED * SPEED / 2.;
            assert!((s.energy(m) - (exact - 27. * m / 16.)).abs() < 1e-14);
            assert_eq!(s.q[0], 0.);
            assert_eq!(s.q[n / 2], 0.);
            for i in 0..n {
                assert_eq!(width(&s.x, i), m);
                assert_eq!(s.q[i], -s.q[(n - i) % n]);
            }
        }
    }

    #[test]
    fn no_artificial_heat_for_expansion_or_rest() -> Result<()> {
        for h in [0.2, 0.3, 0.91] {
            let s = stress(0.125, 0.01, 0.3, 0.2, h)?;
            assert_eq!(s.heat, 0.);
            assert_eq!(s.pressure, secant(0.3, 0.2, h)?);
        }
        assert!(stress(1., 0.01, 0.3, 0.2, 0.).is_err());
        assert!(stress(1., 0., 0.3, 0.2, 0.1).is_err());
        Ok(())
    }

    #[test]
    fn compression_has_the_predicted_entropy_increment() -> Result<()> {
        let (m, dt, e, h0) = (0.25, 0.125, 0.4, 0.25);
        for h in [0.249999999999, 0.24, 0.15, 0.0625] {
            let s = stress(m, dt, e, h0, h)?;
            let heat = 2. * m * (h0 - h).powi(3) / ((h0 + h) * dt * dt);
            assert!((s.heat - heat).abs() < 1e-14 && s.heat > 0.);
            let closing = e - s.pressure * (h - h0);
            let ratio = closing * (h / h0).powf(GAMMA - 1.) / e;
            assert!(ratio >= 1. - 1e-14);
            assert!((ratio - 1. - 2. * heat / ((1. + s.ratio) * e)).abs() < 1e-14);
        }
        Ok(())
    }

    #[test]
    fn collision_impulses_cancel_pairwise() -> Result<()> {
        let s = State::new(64);
        let dt = 0.125 / 1024.;
        let path = Path::new(&s, &s.q, 1. / 64., dt)?;
        let sum: f64 = (0..64).map(|i| path.impulse(i, dt)).sum();
        assert!(sum.abs() < 1e-14);
        assert!(path.loads[31].heat > 0. && path.loads[32].heat > 0.);
        assert_eq!(path.loads[0].heat, 0.);
        assert_eq!(path.loads[63].heat, 0.);
        Ok(())
    }

    #[test]
    fn collision_first_step_energy_and_boost() -> Result<()> {
        let mut s = State::new(64);
        let grid = Grid::new(&s, 1024)?;
        let a = grid.advance(&s, 1, &mut std::io::sink())?;
        assert!((a.energy(grid.mass) - grid.energy).abs() < 1e-11);
        let boost = 0.5;
        for v in &mut s.q {
            *v += boost;
        }
        // The global zero-momentum check is specific to the unboosted box.
        let (q, _, _) = grid.solve(&s)?;
        let path = Path::new(&s, &q, grid.mass, grid.dt)?;
        for (i, &v) in q.iter().enumerate() {
            assert!((v - boost - a.q[i]).abs() < 1e-11);
            assert!((path.x[i] - grid.dt * boost - a.x[i]).abs() < 1e-14);
        }
        Ok(())
    }
}
