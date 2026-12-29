//! Gas moves with the two edges of each fixed-mass layer, with continuous
//! piecewise linear velocity. The collision and stream add viscosity.
use super::{FB, Layer, MEAN, PI, Result};
use std::f64::consts::TAU;
use std::io::{BufWriter, Write, stdout};

pub(super) mod collision;
mod gravity;
pub(super) mod paired;
mod step;
mod strain;
#[cfg(test)]
mod tests;

use gravity::Field;

const EPS: f64 = 1. / 16.;
const GAMMA: f64 = 5. / 3.;
const A0: f64 = 0.25;
const SOUND: f64 = 0.018;
const AMPLITUDE: f64 = A0 / 0.4;
const RHO: f64 = MEAN * FB;

fn parse(args: &[String]) -> Result<(usize, usize)> {
    let [side, clock] = args else {
        return Err("expected material N CLOCK".into());
    };
    let n = side.parse()?;
    let steps = clock.parse()?;
    if !matches!(n, 16 | 32 | 64) || !matches!(steps, 192 | 384 | 768 | 1536) {
        return Err("unsupported material grid or clock".into());
    }
    Ok((n, steps))
}

fn epoch(j: usize, clock: usize) -> f64 {
    A0 * (2.5_f64.ln() * j as f64 / clock as f64).exp()
}

/// Count on a common 192-interval reference clock. The last registered
/// boundary precedes a = 0.4. Never advance an unordered material path.
fn precursor_schedule(args: &[String]) -> Result<(usize, usize, usize)> {
    let [base @ .., end] = args else {
        return Err("expected precursor N CLOCK END".into());
    };
    let (n, clock) = parse(base)?;
    let endpoint = match end.as_str() {
        "48" => 48,
        "98" => 98,
        _ => return Err("precursor endpoint must be 48 or 98".into()),
    };
    if !matches!(clock, 192 | 384) {
        return Err("precursor clock must be 192 or 384".into());
    }
    Ok((n, clock, endpoint * (clock / 192)))
}

fn shift(u: f64) -> f64 {
    if u == 0. || u == 1. {
        0.
    } else {
        -AMPLITUDE * (TAU * (u - 0.5)).sin() / TAU
    }
}

fn label(x: f64) -> f64 {
    if x == 0. || x == 0.5 || x == 1. {
        return x;
    }
    let (mut l, mut r) = (0., 1.);
    for _ in 0..56 {
        let u = (l + r) * 0.5;
        if u + shift(u) < x {
            l = u;
        } else {
            r = u;
        }
    }
    (l + r) * 0.5
}

#[derive(Clone, Copy, Default)]
struct Pair {
    gas: f64,
    dm: f64,
}

impl Pair {
    fn add_scaled(self, scale: f64, other: Self) -> Self {
        Self {
            gas: self.gas + scale * other.gas,
            dm: self.dm + scale * other.dm,
        }
    }

    fn max_abs(self) -> f64 {
        self.gas.abs().max(self.dm.abs())
    }
}

/// Gas indices refer to left faces, except mass and internal energy which
/// belong to the interval beginning at that face. DM indices follow labels.
struct State {
    x: Vec<Pair>,
    q: Vec<Pair>,
    internal: Vec<f64>,
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Mode {
    Smooth,
    Stream,
    Relaxed,
    Paired,
    /// Only the compression beyond that of both neighbours dissipates.
    Strain,
    /// Same law with depth-one mixing on slow gas trials.
    Mixed,
}

struct Model {
    mode: Mode,
    layer: Layer,
    mass: Vec<Pair>,
    inertia: step::Inertia,
}

fn next(i: usize, n: usize) -> usize {
    (i + 1) % n
}

fn width(x: &[Pair], i: usize) -> Pair {
    let r = next(i, x.len());
    let wrap = if r == 0 { 1. } else { 0. };
    Pair {
        gas: x[r].gas + wrap - x[i].gas,
        dm: x[r].dm + wrap - x[i].dm,
    }
}

impl Mode {
    fn validate(self, x: &[Pair]) -> Result<()> {
        // Only gas widths enter the layer integrals. Collisionless points
        // keep their original labels on both sides of a crossing.
        for i in 0..x.len() {
            let h = width(x, i);
            if !(h.gas > 0. && h.gas.is_finite() && h.dm.is_finite()) {
                return Err("invalid material width or particle spacing".into());
            }
            if self == Self::Smooth && h.dm <= 0. {
                return Err("particle crossing in smooth material run".into());
            }
        }
        Ok(())
    }
}

fn kinetic(m: f64, l: f64, r: f64) -> f64 {
    m * (l * l + l * r + r * r) / 6.
}

fn initial(n: usize, out: &mut impl Write) -> Result<(Model, State)> {
    let h = 1. / n as f64;
    let mut mass = Vec::with_capacity(n);
    let mut x = Vec::with_capacity(n);
    let mut q = Vec::with_capacity(n);
    let mut internal = Vec::with_capacity(n);
    for i in 0..n {
        let at = i as f64 * h;
        let (l, r) = (label(at), label(at + h));
        let m = RHO * (r - l);
        let pressure = RHO * SOUND.powi(2) * ((r - l) / h).powf(GAMMA) / GAMMA;
        let (ql, qr) = (A0.sqrt() * shift(l), A0.sqrt() * shift(r));
        // Original crossing.rs stores the integrated momentum per mass,
        // with no resolved subcell kinetic energy. Report both conventions.
        let c = |u: f64| (TAU * (u - 0.5)).cos();
        let old = A0.sqrt() * AMPLITUDE * (c(r) - c(l)) / (TAU * TAU * (r - l));
        writeln!(
            out,
            "INITIAL {i} {l:.17e} {r:.17e} {old:.17e} {:.17e} {:.17e} {:.17e}",
            0.5 * (ql + qr),
            0.5 * m * old * old,
            kinetic(m, ql, qr)
        )?;
        mass.push(Pair {
            gas: m,
            dm: (1. - FB) * MEAN * h,
        });
        x.push(Pair {
            gas: at,
            dm: at + shift(at),
        });
        q.push(Pair {
            gas: ql,
            dm: A0.sqrt() * shift(at),
        });
        internal.push(pressure * h / (GAMMA - 1.));
    }
    let model = Model {
        mode: Mode::Smooth,
        layer: Layer::new(EPS, n),
        inertia: step::Inertia::new(&mass)?,
        mass,
    };
    Ok((model, State { x, q, internal }))
}

#[derive(Default)]
struct Totals {
    gas: f64,
    dm: f64,
    internal: f64,
    momentum: f64,
}

impl State {
    fn totals(&self, m: &Model) -> Totals {
        let mut t = Totals::default();
        for (i, mass) in m.mass.iter().enumerate() {
            let l = self.q[i];
            let r = self.q[next(i, self.q.len())].gas;
            t.gas += kinetic(mass.gas, l.gas, r);
            t.dm += 0.5 * mass.dm * l.dm * l.dm;
            t.internal += self.internal[i];
            t.momentum += 0.5 * mass.gas * (l.gas + r) + mass.dm * l.dm;
        }
        t
    }

    fn write(
        &self,
        model: &Model,
        field: &Field,
        j: usize,
        a: f64,
        out: &mut impl Write,
    ) -> Result<()> {
        let t = self.totals(model);
        if ![t.gas, t.dm, t.internal, t.momentum]
            .iter()
            .all(|v| v.is_finite())
            || t.momentum.abs() > 1e-10
        {
            return Err("invalid material state or total momentum".into());
        }
        writeln!(
            out,
            "STATE {j} {a:.17e} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e}",
            field.binding, t.gas, t.dm, t.internal, t.momentum, field.net
        )?;
        for (i, m) in model.mass.iter().enumerate() {
            let (x, q) = (self.x[i].gas, self.q[i].gas);
            let h = width(&self.x, i).gas;
            let rho = m.gas / h;
            let p = (GAMMA - 1.) * self.internal[i] / h;
            let entropy = p / rho.powf(GAMMA);
            if !(rho > 0. && p > 0. && entropy > 0. && entropy.is_finite() && p.is_finite()) {
                return Err("invalid material EOS".into());
            }
            let ke = kinetic(m.gas, q, self.q[next(i, self.q.len())].gas);
            let f = field.loads[i];
            writeln!(
                out,
                "GAS {i} {x:.17e} {q:.17e} {h:.17e} {:.17e} {rho:.17e} {p:.17e} {entropy:.17e} {:.17e} {ke:.17e} {:.17e} {:.17e} {:.17e} {:.17e}",
                m.gas, self.internal[i], field.edge[i], field.phi[i].gas, f.left, f.right
            )?;
        }
        for (i, m) in model.mass.iter().enumerate() {
            writeln!(
                out,
                "DM {i} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e}",
                self.x[i].dm, self.q[i].dm, m.dm, field.phi[i].dm, field.loads[i].dm
            )?;
        }
        Ok(())
    }
}

pub(super) fn run(args: &[String]) -> Result<()> {
    let (n, clock) = parse(args)?;
    evolve(n, clock, clock / 192, Mode::Smooth)
}

pub(super) fn precursor(args: &[String]) -> Result<()> {
    let (n, clock, count) = precursor_schedule(args)?;
    evolve(n, clock, count, Mode::Smooth)
}

fn stream_schedule(args: &[String]) -> Result<(usize, usize, usize)> {
    let [base @ .., end] = args else {
        return Err("expected stream N CLOCK END".into());
    };
    let (n, clock) = parse(base)?;
    let end: usize = end.parse()?;
    if !matches!(end, 98 | 128 | 192) || !matches!(clock, 192 | 384) {
        return Err("unregistered stream endpoint or clock".into());
    }
    Ok((n, clock, end * (clock / 192)))
}

pub(super) fn stream(args: &[String]) -> Result<()> {
    let (n, clock, count) = stream_schedule(args)?;
    evolve(n, clock, count, Mode::Stream)
}

fn relaxed_schedule(args: &[String]) -> Result<(usize, usize, usize)> {
    let (n, clock, count) = stream_schedule(args)?;
    if n != 64 || count < 128 * (clock / 192) {
        return Err("unregistered relaxed stream parameters".into());
    }
    Ok((n, clock, count))
}

pub(super) fn relaxed(args: &[String]) -> Result<()> {
    let (n, clock, count) = relaxed_schedule(args)?;
    evolve(n, clock, count, Mode::Relaxed)
}

// Keep the refined grid separate from all historical release inventories.
// The reversible control ends before the cold fold on both clocks.
fn refinement_schedule(args: &[String]) -> Result<(Mode, usize, usize)> {
    let [model, side, clock, end] = args else {
        return Err("expected refine smooth|relaxed 128 CLOCK END".into());
    };
    let mode = match (model.as_str(), end.as_str()) {
        ("smooth", "98") => Mode::Smooth,
        ("relaxed", "98" | "128" | "192") => Mode::Relaxed,
        _ => return Err("unregistered refinement mode or endpoint".into()),
    };
    if side != "128" || !matches!(clock.as_str(), "384" | "768") {
        return Err("unregistered refinement grid or clock".into());
    }
    let clock = clock.parse::<usize>()?;
    Ok((mode, clock, end.parse::<usize>()? * (clock / 192)))
}

pub(super) fn refine(args: &[String]) -> Result<()> {
    let (mode, clock, count) = refinement_schedule(args)?;
    evolve(128, clock, count, mode)
}

/// Grids and clocks that already have a reversible and a local reference.
/// The two coarsest grids end before the cold fold.
fn strain_schedule(args: &[String]) -> Result<(usize, usize, usize)> {
    let [side, clock, end] = args else {
        return Err("expected strain N CLOCK END".into());
    };
    let (n, clock, end) = (side.parse()?, clock.parse()?, end.parse()?);
    match (n, clock, end) {
        (16 | 32, 384, 98) | (64, 384, 98 | 128 | 192) | (128, 384 | 768, 98 | 128 | 192) => {
            Ok((n, clock, end * (clock / 192)))
        }
        _ => Err("unregistered strain grid, clock or endpoint".into()),
    }
}

pub(super) fn strained(args: &[String]) -> Result<()> {
    let (n, clock, count) = strain_schedule(args)?;
    evolve(n, clock, count, Mode::Strain)
}

pub(super) fn mixed(args: &[String]) -> Result<()> {
    let (n, clock, count) = strain_schedule(args)?;
    evolve(n, clock, count, Mode::Mixed)
}

fn evolve(n: usize, clock: usize, count: usize, mode: Mode) -> Result<()> {
    let mut out = BufWriter::new(stdout().lock());
    let k0 = SOUND.powi(2) / (GAMMA * RHO.powf(GAMMA - 1.));
    let tag = match mode {
        Mode::Smooth => "MATERIAL_V1",
        Mode::Stream | Mode::Relaxed => "STREAM_V1",
        Mode::Paired => "PAIRED_V1",
        Mode::Strain => "STRAIN_V1",
        Mode::Mixed => "MIXED_V1",
    };
    writeln!(
        out,
        "{tag} {n} {clock} {count} {EPS:.17e} {GAMMA:.17e} {k0:.17e}"
    )?;
    let (mut model, mut state) = initial(n, &mut out)?;
    model.mode = mode;
    let mut field = model.field(&state.x)?;
    state.write(&model, &field, 0, A0, &mut out)?;
    for j in 1..=count {
        (state, field) = model.advance(&state, &field, j, clock, &mut out)?;
        state.write(&model, &field, j, epoch(j, clock), &mut out)?;
    }
    writeln!(out, "END {count}")?;
    out.flush()?;
    Ok(())
}
