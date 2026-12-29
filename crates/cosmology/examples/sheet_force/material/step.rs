//! Implicit midpoint drift with the exact EdS drift and summed kick
//! factors. The force is averaged along the drift, and the pressure
//! uses the adiabatic energy secant plus an optional compression stress.
use super::gravity::{Field, Load, assemble};
use super::{GAMMA, Mode, Model, Pair, Result, State, epoch, next, paired, strain, width};
use cosmology::FlatLambdaCdm;
use std::io::Write;

const FOUR: &[(f64, f64)] = &[
    (0.339_981_043_584_856_26, 0.652_145_154_862_546_1),
    (0.861_136_311_594_052_6, 0.347_854_845_137_453_85),
];
const EIGHT: &[(f64, f64)] = &[
    (0.183_434_642_495_649_8, 0.362_683_783_378_362),
    (0.525_532_409_916_329, 0.313_706_645_877_887_3),
    (0.796_666_477_413_626_7, 0.222_381_034_453_374_5),
    (0.960_289_856_497_536_3, 0.101_228_536_290_376_3),
];

/// Constant linear-element mass matrix. A small dense Cholesky handles
/// the cyclic corner entries without singling out a stationary vertex.
pub(super) struct Inertia(Vec<Vec<f64>>);

impl Inertia {
    pub(super) fn new(mass: &[Pair]) -> Result<Self> {
        let n = mass.len();
        let mut a = vec![vec![0.; n]; n];
        for (i, m) in mass.iter().enumerate() {
            let j = next(i, n);
            a[i][i] += m.gas / 3.;
            a[j][j] += m.gas / 3.;
            a[i][j] += m.gas / 6.;
            a[j][i] += m.gas / 6.;
        }
        for i in 0..n {
            for j in 0..=i {
                let v = a[i][j] - a[i][..j].iter().zip(&a[j]).map(|(x, y)| x * y).sum::<f64>();
                if i == j {
                    if !(v > 0. && v.is_finite()) {
                        return Err("invalid material inertia".into());
                    }
                    a[i][j] = v.sqrt();
                } else {
                    a[i][j] = v / a[j][j];
                }
            }
        }
        Ok(Self(a))
    }

    pub(super) fn solve(&self, mut b: Vec<f64>) -> Vec<f64> {
        for (i, row) in self.0.iter().enumerate() {
            let sub = row[..i].iter().zip(&b).map(|(x, y)| x * y).sum::<f64>();
            b[i] = (b[i] - sub) / row[i];
        }
        for i in (0..b.len()).rev() {
            let sub = self
                .0
                .iter()
                .zip(&b)
                .skip(i + 1)
                .map(|(row, x)| row[i] * x)
                .sum::<f64>();
            b[i] = (b[i] - sub) / self.0[i][i];
        }
        b
    }
}

pub(super) fn secant(e: f64, h0: f64, h1: f64) -> Result<f64> {
    let dh = h1 - h0;
    let p = if dh == 0. {
        (GAMMA - 1.) * e / h0
    } else {
        -e * ((1. - GAMMA) * (dh / h0).ln_1p()).exp_m1() / dh
    };
    if !(h0 > 0. && h1 > 0. && p > 0. && p.is_finite()) {
        return Err("invalid material pressure secant".into());
    }
    Ok(p)
}

pub(super) struct Stress {
    pub pressure: f64,
    pub ratio: f64,
    pub heat: f64,
}

/// The same pressure multiplies the width change in the energy update
/// and the two opposite nodal impulses. Heat is zero during expansion.
pub(super) fn stress(mass: f64, dt: f64, e: f64, h0: f64, h1: f64) -> Result<Stress> {
    if !(dt > 0. && dt.is_finite()) {
        return Err("invalid compression interval".into());
    }
    stress_with_speed(mass, ((h0 - h1) / dt).max(0.), e, h0, h1)
}

/// Only Q uses the chosen speed. Thermal work always uses the full width change.
pub(super) fn stress_with_speed(
    mass: f64,
    compression: f64,
    e: f64,
    h0: f64,
    h1: f64,
) -> Result<Stress> {
    let reversible = secant(e, h0, h1)?;
    let ratio = (h1 / h0).powf(1. - GAMMA);
    let extra = (2. * mass / (h0 + h1)) * compression * compression;
    let pressure = reversible + (2. * ratio / (1. + ratio)) * extra;
    let heat = extra * (h0 - h1);
    if !(mass > 0.
        && compression >= 0.
        && (compression == 0. || h0 > h1)
        && pressure.is_finite()
        && ratio.is_finite()
        && heat.is_finite())
    {
        return Err("invalid compression stress".into());
    }
    Ok(Stress {
        pressure,
        ratio,
        heat,
    })
}

struct Path {
    x: Vec<Pair>,
    p: Vec<f64>,
    // Extra pressures of the paired law or closing speeds of the strain law.
    // Both depend on neighbouring layers and are kept to recover the heat.
    coupling: Vec<f64>,
    forces: Vec<Load>,
}

impl Path {
    fn impulse(&self, i: usize, d: f64, k: f64) -> Pair {
        let n = self.p.len();
        let f = assemble(&self.forces, i);
        Pair {
            gas: k * f.gas + d * (self.p[(i + n - 1) % n] - self.p[i]),
            dm: k * f.dm,
        }
    }
}

/// Test the undamped residual before changing either species. At convergence
/// both species take the entire candidate. Only the gas trial is relaxed.
pub(super) fn update_trial(mode: Mode, q: &mut [Pair], candidate: &[Pair]) -> Result<f64> {
    if q.is_empty() || q.len() != candidate.len() {
        return Err("material trial size".into());
    }
    let mut delta = 0_f64;
    for (&v, &new) in q.iter().zip(candidate) {
        let residual = new.add_scaled(-1., v);
        if !residual.gas.is_finite() || !residual.dm.is_finite() {
            return Err("nonfinite material velocity".into());
        }
        delta = delta.max(residual.max_abs());
    }
    for (v, &new) in q.iter_mut().zip(candidate) {
        if matches!(
            mode,
            Mode::Relaxed | Mode::Paired | Mode::Strain | Mode::Mixed
        ) && delta > 5e-13
        {
            v.gas += 0.8 * (new.gas - v.gas);
            v.dm = new.dm;
        } else {
            *v = new;
        }
    }
    Ok(delta)
}

/// One prior gas residual and its relaxed image. A convex combination
/// minimizes the predicted squared residual along this segment. Particle
/// candidates and the full convergence test are untouched.
#[derive(Default)]
pub(super) struct Mixer {
    previous: Vec<(f64, f64)>,
}

impl Mixer {
    pub(super) fn update(&mut self, q: &mut [Pair], candidate: &[Pair]) -> Result<f64> {
        let residual = q
            .iter()
            .zip(candidate)
            .map(|(a, b)| b.gas - a.gas)
            .collect::<Vec<_>>();
        let delta = update_trial(Mode::Mixed, q, candidate)?;
        if delta <= 5e-13 {
            return Ok(delta);
        }
        let mut dot = 0.;
        let mut norm = 0.;
        for (&r, &(old, _)) in residual.iter().zip(&self.previous) {
            dot += r * (r - old);
            norm += (r - old).powi(2);
        }
        let weight = if norm > 0. {
            (dot / norm).clamp(0., 1.)
        } else {
            0.
        };
        let images = residual
            .into_iter()
            .zip(q.iter())
            .map(|(r, v)| (r, v.gas))
            .collect();
        for (v, &(_, old)) in q.iter_mut().zip(&self.previous) {
            v.gas += weight * (old - v.gas);
        }
        self.previous = images;
        Ok(delta)
    }
}

impl Model {
    /// The dissipative laws. The reversible run has no heat and never calls this.
    fn stress(
        &self,
        i: usize,
        d: f64,
        e: f64,
        (h0, h1): (f64, f64),
        coupling: &[f64],
    ) -> Result<Stress> {
        let mass = self.mass[i].gas;
        match self.mode {
            Mode::Paired => paired::stress(e, h0, h1, coupling[i]),
            Mode::Strain | Mode::Mixed => stress_with_speed(mass, coupling[i], e, h0, h1),
            _ => stress(mass, d, e, h0, h1),
        }
    }

    fn path(&self, old: &State, q: &[Pair], d: f64) -> Result<Path> {
        let x: Vec<_> = q
            .iter()
            .enumerate()
            .map(|(i, &v)| old.x[i].add_scaled(0.5 * d, v.add_scaled(1., old.q[i])))
            .collect();
        self.mode.validate(&x)?;
        let coupling = match self.mode {
            Mode::Paired => paired::pressures(&self.mass, &old.x, &x, d)?,
            Mode::Strain | Mode::Mixed => strain::closing_speeds(
                q.len(),
                |i| (width(&old.x, i).gas, width(&x, i).gas),
                |i| q[i].gas + old.q[i].gas,
            )?,
            _ => Vec::new(),
        };
        let p = old
            .internal
            .iter()
            .enumerate()
            .map(|(i, &e)| {
                let (h0, h1) = (width(&old.x, i).gas, width(&x, i).gas);
                match self.mode {
                    Mode::Smooth => secant(e, h0, h1),
                    _ => Ok(self.stress(i, d, e, (h0, h1), &coupling)?.pressure),
                }
            })
            .collect::<Result<Vec<_>>>()?;
        let forces = self.average(&old.x, &x, EIGHT)?;
        Ok(Path {
            x,
            p,
            coupling,
            forces,
        })
    }

    fn solve(&self, old: &State, d: f64, k: f64) -> Result<(Vec<Pair>, usize, f64)> {
        let mut q = old.q.clone();
        let n = q.len();
        let mut trials = String::new();
        let mut mixer = Mixer::default();
        for iteration in 1..=32 {
            let path = self.path(old, &q, d)?;
            let impulse: Vec<_> = (0..n).map(|i| path.impulse(i, d, k)).collect();
            let gas = self.inertia.solve(impulse.iter().map(|v| v.gas).collect());
            let candidate: Vec<_> = (0..n)
                .map(|i| Pair {
                    gas: old.q[i].gas + gas[i],
                    dm: old.q[i].dm + impulse[i].dm / self.mass[i].dm,
                })
                .collect();
            // Preserve the established short solves. Seed on trial 15,
            // so the first mixing opportunity is trial 16.
            let delta = if self.mode == Mode::Mixed && iteration >= 15 {
                mixer.update(&mut q, &candidate)?
            } else {
                update_trial(self.mode, &mut q, &candidate)?
            };
            if delta <= 5e-13 {
                return Ok((q, iteration, delta));
            }
            trials += &format!("\nTRIAL {iteration} {delta:.17e}");
        }
        Err(format!("material Picard solve failed to converge in 32 iterations{trials}\n").into())
    }

    pub(super) fn advance(
        &self,
        old: &State,
        opening: &Field,
        j: usize,
        clock: usize,
        out: &mut impl Write,
    ) -> Result<(State, Field)> {
        let (a, b) = (epoch(j - 1, clock), epoch(j, clock));
        let (before, d, after) = FlatLambdaCdm::new(1., 1., 1.)?.step_factors(a, b)?;
        let k = before + after;
        let (q, iterations, delta) = self.solve(old, d, k)?;
        // Re-evaluate the loads on the accepted drift. No impulse or energy
        // is changed during the independent balance checks below.
        let path = self.path(old, &q, d)?;
        let low = self.average(&old.x, &path.x, FOUR)?;
        let closing = self.field(&path.x)?;
        let du = closing.binding - opening.binding;
        let mut chain = du;
        let mut quadrature = 0_f64;
        let mut drift = 0_f64;
        let mut impulse = 0_f64;
        let n = self.mass.len();
        let mut internal = Vec::with_capacity(n);
        let dq = |i: usize| q[i].add_scaled(-1., old.q[i]);
        for (i, coarse) in low.iter().enumerate() {
            let fine = path.forces[i];
            quadrature = quadrature
                .max((fine.left - coarse.left).abs())
                .max((fine.right - coarse.right).abs())
                .max((fine.dm - coarse.dm).abs());
            let dx = path.x[i].add_scaled(-1., old.x[i]);
            let f = assemble(&path.forces, i);
            chain += dx.gas * f.gas + dx.dm * f.dm;
            drift = drift.max(
                dx.add_scaled(-0.5 * d, q[i].add_scaled(1., old.q[i]))
                    .max_abs(),
            );
            let prev = (i + n - 1) % n;
            let change = Pair {
                gas: self.mass[prev].gas * (dq(prev).gas + 2. * dq(i).gas) / 6.
                    + self.mass[i].gas * (2. * dq(i).gas + dq(next(i, n)).gas) / 6.,
                dm: self.mass[i].dm * dq(i).dm,
            };
            impulse = impulse.max(change.add_scaled(-1., path.impulse(i, d, k)).max_abs());
            let dh = width(&path.x, i).gas - width(&old.x, i).gas;
            let e = old.internal[i] - path.p[i] * dh;
            if !(e > 0. && e.is_finite()) {
                return Err("invalid material internal energy".into());
            }
            if self.mode != Mode::Smooth {
                let (h0, h1) = (width(&old.x, i).gas, width(&path.x, i).gas);
                let e0 = old.internal[i];
                let s = self.stress(i, d, e0, (h0, h1), &path.coupling)?;
                let error = e - s.ratio * e0 - 2. * s.ratio * s.heat / (1. + s.ratio);
                let measured = (e / e0) * (h1 / h0).powf(GAMMA - 1.);
                let predicted = 1. + 2. * s.heat / ((1. + s.ratio) * e0);
                if !(error.abs() <= 1e-14
                    && measured >= 1. - 1e-10
                    && (measured - predicted).abs() <= 1e-10)
                {
                    return Err("material heating or entropy check failed".into());
                }
            }
            internal.push(e);
        }
        let state = State {
            x: path.x,
            q,
            internal,
        };
        let t0 = old.totals(self);
        let t1 = state.totals(self);
        let de = (t1.gas - t0.gas) + (t1.dm - t0.dm) + (t1.internal - t0.internal);
        let mech = de + (k / d) * du;
        // Retain the original trapezoidal expansion accounting as well.
        // Its coefficient differs from K/D = sqrt(ab) even for exact work.
        let expansion = de + 0.5 * (a + b) * du;
        writeln!(
            out,
            "STEP {j} {a:.17e} {b:.17e} {before:.17e} {d:.17e} {after:.17e} {iterations} {delta:.17e} {quadrature:.17e} {drift:.17e} {impulse:.17e} {chain:.17e} {mech:.17e} {expansion:.17e}"
        )?;
        for (i, f) in path.forces.iter().enumerate() {
            writeln!(
                out,
                "LOAD {i} {:.17e} {:.17e} {:.17e} {:.17e}",
                path.p[i], f.left, f.right, f.dm
            )?;
        }
        if !expansion.is_finite()
            || [quadrature, drift, impulse, chain, mech]
                .iter()
                .any(|v| !v.is_finite() || v.abs() > 1e-11)
        {
            return Err("material quadrature, kinematics or work check failed".into());
        }
        Ok((state, closing))
    }
}
