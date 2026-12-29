//! Two colliding gas streams. The nonexpanding control and the coupled
//! stream share a pressure operator. Smooth runs keep the original secant.
#[cfg(test)]
use super::step::secant;
use super::step::{Inertia, Stress, stress, stress_with_speed};
use super::{GAMMA, Pair, Result, kinetic, next, strain};
use std::io::{BufWriter, Write, stdout};

const PRESSURE: f64 = 3. / 5.;
const SPEED: f64 = 9. / 8.;

#[derive(Clone, Copy)]
pub(crate) enum Law {
    Local,
    Strain,
    /// The strain law with closing speeds from the velocities of the trial.
    StrainVelocity,
}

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

struct Path {
    x: Vec<f64>,
    loads: Vec<Stress>,
}

impl Path {
    fn new(old: &State, q: &[f64], mass: f64, dt: f64, law: Law) -> Result<Self> {
        let x: Vec<_> = q
            .iter()
            .enumerate()
            .map(|(i, &v)| old.x[i] + 0.5 * dt * (v + old.q[i]))
            .collect();
        let widths = |i| (width(&old.x, i), width(&x, i));
        let speeds = match law {
            Law::Local => None,
            Law::Strain => Some(strain::speeds(q.len(), dt, widths)?),
            Law::StrainVelocity => Some(strain::from_velocity(q.len(), |i| {
                let (h0, h1) = widths(i);
                let j = next(i, q.len());
                let closing = 0.5 * ((q[i] + old.q[i]) - (q[j] + old.q[j]));
                // Heat uses the stored widths, so a layer whose width did not
                // shrink cannot carry a compression left by rounding.
                (h0, h1, if h0 > h1 { closing } else { 0. })
            })?),
        };
        let loads = old
            .internal
            .iter()
            .enumerate()
            .map(|(i, &e)| {
                let (h0, h1) = widths(i);
                match &speeds {
                    None => stress(mass, dt, e, h0, h1),
                    Some(w) => stress_with_speed(mass, w[i], e, h0, h1),
                }
            })
            .collect::<Result<_>>()?;
        Ok(Self { x, loads })
    }

    fn impulse(&self, i: usize, dt: f64) -> f64 {
        let n = self.loads.len();
        dt * (self.loads[(i + n - 1) % n].pressure - self.loads[i].pressure)
    }
}

struct Grid {
    law: Law,
    inertia: Inertia,
    mass: f64,
    dt: f64,
    energy: f64,
}

impl Grid {
    fn new(state: &State, steps: usize, law: Law) -> Result<Self> {
        let n = state.q.len();
        let mass = 1. / n as f64;
        Ok(Self {
            law,
            inertia: Inertia::new(&vec![Pair { gas: mass, dm: 0. }; n])?,
            mass,
            dt: 0.125 / steps as f64,
            energy: state.energy(mass),
        })
    }

    fn solve(&self, old: &State) -> Result<(Vec<f64>, usize, f64)> {
        let mut q = old.q.clone();
        let mut trials = String::new();
        for iteration in 1..=32 {
            let path = Path::new(old, &q, self.mass, self.dt, self.law)?;
            let impulse = (0..q.len()).map(|i| path.impulse(i, self.dt)).collect();
            let delta = self.inertia.solve(impulse);
            let (mut change, mut node) = (0_f64, 0);
            for (i, v) in q.iter_mut().enumerate() {
                let new = old.q[i] + delta[i];
                if !new.is_finite() {
                    return Err("nonfinite collision velocity".into());
                }
                if (new - *v).abs() > change {
                    (change, node) = ((new - *v).abs(), i);
                }
                *v = new;
            }
            if change <= 5e-13 {
                return Ok((q, iteration, change));
            }
            trials += &format!("\nTRIAL {iteration} {change:.17e} {node}");
        }
        Err(format!("collision Picard iteration failed to converge{trials}\n").into())
    }

    fn advance(&self, old: &State, step: usize, out: &mut impl Write) -> Result<State> {
        let (q, iterations, change) = self.solve(old)?;
        let (m, dt, n) = (self.mass, self.dt, q.len());
        let path = Path::new(old, &q, m, dt, self.law)?;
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

fn evolve(n: usize, rate: usize, law: Law, out: &mut impl Write) -> Result<()> {
    let steps = n * rate;
    let mut state = State::new(n);
    let grid = Grid::new(&state, steps, law)?;
    let header = match law {
        Law::Local => "COLLISION_V1",
        Law::Strain => "STRAIN_COLLISION_V1",
        Law::StrainVelocity => "STRAIN_VELOCITY_COLLISION_V1",
    };
    writeln!(out, "{header} {n} {rate} {steps}")?;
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

pub(crate) fn run(args: &[String], law: Law) -> Result<()> {
    let (n, rate) = schedule(args)?;
    evolve(n, rate, law, &mut BufWriter::new(stdout().lock()))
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
                for (i, &pair) in saved.as_chunks::<2>().0.iter().enumerate() {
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
        let path = Path::new(&s, &s.q, 1. / 64., dt, Law::Local)?;
        let sum: f64 = (0..64).map(|i| path.impulse(i, dt)).sum();
        assert!(sum.abs() < 1e-14);
        assert!(path.loads[31].heat > 0. && path.loads[32].heat > 0.);
        assert_eq!(path.loads[0].heat, 0.);
        assert_eq!(path.loads[63].heat, 0.);
        Ok(())
    }

    #[test]
    fn collision_first_step_energy_and_boost() -> Result<()> {
        energy_and_boost(Law::Local)
    }

    #[test]
    fn strain_first_step_energy_and_boost() -> Result<()> {
        energy_and_boost(Law::Strain)
    }

    #[test]
    fn strain_velocity_first_step_energy_and_boost() -> Result<()> {
        energy_and_boost(Law::StrainVelocity)
    }

    #[test]
    fn closing_velocities_do_not_amplify_position_rounding() -> Result<()> {
        // Two late trials with velocities 1e-13 apart on 64 position patterns.
        // Every second layer closes. A stored position that rounds the other way
        // changes the quotient of width change and time step by 3.6e-12.
        let (n, steps) = (256, 4096);
        let mut s = State::new(n);
        for (i, q) in s.q.iter_mut().enumerate() {
            *q = if i % 2 == 0 { SPEED } else { -SPEED };
        }
        let grid = Grid::new(&s, steps, Law::StrainVelocity)?;
        let nudged: Vec<_> = s.q.iter().map(|v| v * (1. + 1e-13)).collect();
        let largest = |a: &Path, b: &Path| {
            let pairs = a.loads.iter().zip(&b.loads);
            pairs.fold(0., |m, (a, b)| f64::max(m, (a.pressure - b.pressure).abs()))
        };
        let (mut positions, mut velocities, mut between) = (0_f64, 0_f64, 0_f64);
        for pattern in 0..64 {
            for (i, x) in s.x.iter_mut().enumerate() {
                *x = i as f64 / n as f64 + 1e-4 * ((i + 7 * pattern) as f64).sin();
            }
            let path = |q: &[f64], law| Path::new(&s, q, grid.mass, grid.dt, law);
            let old = path(&s.q, Law::Strain)?;
            let new = path(&s.q, Law::StrainVelocity)?;
            positions = positions.max(largest(&old, &path(&nudged, Law::Strain)?));
            velocities = velocities.max(largest(&new, &path(&nudged, Law::StrainVelocity)?));
            between = between.max(largest(&old, &new));
        }
        assert!(positions > 1e-11, "{positions:e}");
        assert!(velocities < 1e-12, "{velocities:e}");
        // Both forms agree except for that rounding.
        assert!(between < 1e-10, "{between:e}");
        Ok(())
    }

    fn energy_and_boost(law: Law) -> Result<()> {
        let mut s = State::new(64);
        let grid = Grid::new(&s, 1024, law)?;
        let a = grid.advance(&s, 1, &mut std::io::sink())?;
        assert!((a.energy(grid.mass) - grid.energy).abs() < 1e-11);
        let boost = 0.5;
        for v in &mut s.q {
            *v += boost;
        }
        // The global zero-momentum check is specific to the unboosted box.
        let (q, _, _) = grid.solve(&s)?;
        let path = Path::new(&s, &q, grid.mass, grid.dt, law)?;
        for (i, &v) in q.iter().enumerate() {
            assert!((v - boost - a.q[i]).abs() < 1e-11);
            assert!((path.x[i] - grid.dt * boost - a.x[i]).abs() < 1e-14);
        }
        Ok(())
    }
}
