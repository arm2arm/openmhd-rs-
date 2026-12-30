//! Only a completed synchronized boundary may be restored. Expansion phase,
//! background, particle order and both work sums share the native gas digest.
use super::*;
use mhd_io::{Decoder, Encoder};
use std::fmt::Write as _;

pub(super) fn tag(case: Case) -> &'static str {
    if case.warm() {
        "c2-expanding-warm-synchronized-v1"
    } else {
        "c2-expanding-guide-synchronized-v1"
    }
}

pub(super) fn digest(bytes: &[u8]) -> String {
    let mut s = String::new();
    for byte in mhd_io::digest(&[bytes]) {
        write!(s, "{byte:02x}").unwrap();
    }
    s
}

fn controls(case: Case, grid: Grid) -> [f64; 12] {
    // H0, Ωm, G, box length, θ, ε, baryon fraction, γ, P*, Bc_y, start and end.
    [
        1.,
        1.,
        1.,
        1.,
        0.,
        grid.softening(),
        FB,
        GAMMA,
        PRESSURE,
        case.guide(),
        START,
        END,
    ]
}

impl State {
    pub(super) fn checkpoint(&self) -> Result<Vec<u8>> {
        let mut data = Encoder::new();
        clock::validate(self.clock, self.grid)?;
        if let Some(policy) = self.clock {
            data.string("c2-dark-short-v1");
            data.string(&clock::header(policy));
        }
        data.string(self.grid.restart_tag(self.case));
        data.string(self.case.name());
        data.usize(self.case.side());
        data.usize(self.case.pm());
        data.usize(self.case.steps());
        data.floats(&controls(self.case, self.grid));
        if self.case.warm() {
            data.float(AMPLITUDE);
        }
        data.usize(self.j);
        data.floats(&[self.case.epoch(self.j), self.magnetic, self.gravity]);
        data.usize(self.dm.len());
        for p in &self.dm {
            data.u64(p.id().entity().namespace());
            data.u64(p.id().entity().counter());
            data.float(p.mass());
            data.floats(&p.position());
            data.floats(&p.canonical_momentum());
        }
        self.gas.checkpoint_bytes(&data.finish())
    }

    pub(super) fn restore(case: Case, grid: Grid, bytes: &[u8]) -> Result<Self> {
        Self::restore_clock(case, grid, None, bytes)
    }

    pub(super) fn restore_clock(
        case: Case,
        grid: Grid,
        clock: Option<cosmology::ShortClock>,
        bytes: &[u8],
    ) -> Result<Self> {
        clock::validate(clock, grid)?;
        let (gas, metadata) = PeriodicMhd3::from_checkpoint(bytes)?;
        let mut data = Decoder::new(&metadata);
        if let Some(policy) = clock
            && (data.string()? != "c2-dark-short-v1" || data.string()? != clock::header(policy))
        {
            return Err("incompatible dark short clock".into());
        }
        if data.string()? != grid.restart_tag(case)
            || data.string()? != case.name()
            || data.usize()? != case.side()
            || data.usize()? != case.pm()
            || data.usize()? != case.steps()
            || data.floats()? != controls(case, grid)
            || (case.warm() && data.float()? != AMPLITUDE)
        {
            return Err("incompatible expanding guide checkpoint".into());
        }
        let j = data.usize()?;
        let [a, magnetic, gravity] = data.floats()?;
        if j > case.steps()
            || case.epoch(j) != a
            || !magnetic.is_finite()
            || !gravity.is_finite()
            || gas.cells().len() != case.cells()
            || gas.face_reconstruction() != grid.face()
            || gas.induction_correction() != InductionCorrection3::MeshScaledResidual
        {
            return Err("invalid saved clock, work, or gas policy".into());
        }
        let mut time = 0.;
        for i in 0..j {
            time += case.clock(i)?.1;
        }
        if gas.time() != time || data.count(72)? != case.cells() {
            return Err("desynchronized guide checkpoint".into());
        }
        let mut dm = Vec::with_capacity(case.cells());
        for i in 0..case.cells() {
            let id = EntityId::new(data.u64()?, data.u64()?);
            let mass = data.float()?;
            let x = data.floats()?;
            if id != EntityId::new(2, i as u64)
                || mass != case.point_mass()
                || x.iter().any(|v| !(0.0..1.0).contains(v))
            {
                return Err("wrong restored particle identity, mass or position".into());
            }
            dm.push(Point::from_canonical_momentum(
                ParticleId::new(id),
                mass,
                x,
                data.floats()?,
            )?);
        }
        data.finish()?;
        Ok(Self {
            case,
            grid,
            clock,
            gas,
            dm,
            j,
            magnetic,
            gravity,
        })
    }
}
