//! Synchronized gas, cross and dark PM forces around dyadic dark short kicks.
use super::*;
use cosmology::{ShortClock, ShortLevel};

#[cfg(test)]
#[path = "clock/tests.rs"]
mod tests;

pub(super) fn parse(args: &[String]) -> Result<(Option<ShortClock>, Grid, Case)> {
    let (clock, rest) = match args {
        [flag, eta, maximum, rest @ ..] if flag == "--dark-adaptive" => (
            Some(ShortClock::Adaptive {
                eta: eta.parse()?,
                maximum_bin: maximum.parse()?,
            }),
            rest,
        ),
        [flag, bin, rest @ ..] if flag == "--dark-uniform" => {
            (Some(ShortClock::Uniform(bin.parse()?)), rest)
        }
        _ => (None, args),
    };
    let (grid, case) = Grid::parse(rest)?;
    validate(clock, grid)?;
    Ok((clock, grid, case))
}

pub(super) fn validate(clock: Option<ShortClock>, grid: Grid) -> Result<()> {
    if let Some(policy) = clock {
        policy.validate()?;
        if !grid.volume() {
            return Err("dark short clocks require volume gravity".into());
        }
    }
    Ok(())
}

pub(super) fn header(policy: ShortClock) -> String {
    match policy {
        ShortClock::Adaptive { eta, maximum_bin } => format!("adaptive {eta:.17e} {maximum_bin}"),
        ShortClock::Uniform(bin) => format!("uniform {bin}"),
    }
}

pub(super) struct Step {
    pub bins: Vec<u8>,
    pub levels: Vec<ShortLevel>,
    norms: Vec<f64>,
    pub kinetic: f64,
    pub error: f64,
    pub outer: f64,
}

impl Step {
    pub fn record(&self, j: usize) -> Result<Vec<u8>> {
        let mut out = Vec::new();
        observe::line(
            &mut out,
            "SHORT",
            j,
            &[self.outer, self.kinetic, self.error],
        )?;
        write!(out, "RATES {j} ")?;
        for bin in &self.bins {
            write!(out, "{bin:02x}")?;
        }
        writeln!(out)?;
        observe::line(&mut out, "FORCES", j, &self.norms)?;
        for (i, k) in self.levels.iter().enumerate() {
            writeln!(
                out,
                "LEVEL {j} {i} {} {} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e}",
                k.particles,
                k.pair_kicks,
                k.kinetic,
                k.force_work,
                k.absolute_work,
                k.discrepancy,
                k.net_force,
                k.impulse_error
            )?;
        }
        Ok(out)
    }
}

impl Field {
    pub(super) fn parent(&self, clock: Option<ShortClock>) -> Result<&[Vec3]> {
        match (clock, self.slow.as_deref()) {
            (None, None) => Ok(&self.acceleration),
            (Some(_), Some(g)) if g.len() == self.acceleration.len() => Ok(g),
            _ => Err("dark clock and force split disagree".into()),
        }
    }
}

pub(super) type Advance = (Field, [f64; 21], Option<Step>);

impl State {
    pub(super) fn interval(&mut self, mesh: &ParticleMesh, old: &Field) -> Result<Advance> {
        let Some(clock) = self.clock else {
            return self.advance(mesh, old).map(|(f, d)| (f, d, None));
        };
        // Failure can occur after a live moving-mesh step. Save the synchronized
        // parent before mutating it. Successful steps always keep the live state.
        let saved = self.checkpoint()?;
        match self.advance_inner(mesh, old) {
            Ok(output) => Ok(output),
            Err(error) => {
                *self = Self::restore_clock(self.case, self.grid, Some(clock), &saved)?;
                Err(error)
            }
        }
    }

    pub(super) fn drift_dark(
        &mut self,
        mesh: &ParticleMesh,
        old: &Field,
        dt: f64,
    ) -> Result<Option<Step>> {
        let Some(clock) = self.clock else {
            for p in &mut self.dm {
                let q = p.canonical_momentum();
                let x = plus(p.position(), q.map(|v| dt * v)).map(wrap);
                *p = Point::from_canonical_momentum(p.id(), p.mass(), x, q)?;
            }
            return Ok(None);
        };
        let forces = &old.acceleration[self.case.cells()..];
        let advance = mesh.advance_short_blocks(
            FlatLambdaCdm::new(1., 1., 1.)?,
            [self.case.epoch(self.j), self.case.epoch(self.j + 1)],
            &self.dm,
            forces,
            clock,
        )?;
        let kinetic = advance.levels.iter().map(|k| k.kinetic).sum::<f64>();
        let error = advance.levels.iter().map(|k| k.discrepancy).sum::<f64>();
        self.gravity += kinetic;
        self.dm = advance.particles;
        Ok(Some(Step {
            bins: advance.particle_bins,
            levels: advance.levels,
            norms: forces
                .iter()
                .map(|g| g[0].hypot(g[1]).hypot(g[2]))
                .collect(),
            kinetic,
            error,
            outer: 0.,
        }))
    }
}
