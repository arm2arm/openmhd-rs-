//! The native gas checkpoint seals both payloads in the same digest.
use super::{
    EntityId, FB, FaceReconstruction3, GAMMA, ParticleId, PeriodicMhd3, Point, Result, Setup, State,
};
use mhd_io::{Decoder, Encoder};

impl Setup {
    fn protocol(self) -> &'static str {
        if self.face_work {
            "c2-fixed-face-work-v1"
        } else {
            "c2-fixed-treepm-v1"
        }
    }
}

impl State {
    pub(super) fn checkpoint(&self, setup: Setup) -> Result<Vec<u8>> {
        let mut data = Encoder::new();
        data.string(setup.protocol());
        data.string(&format!("{:?}", setup.case));
        data.usize(setup.side);
        data.usize(setup.pm);
        data.usize(setup.steps);
        data.floats(&[setup.theta, FB, GAMMA, setup.softening]);
        data.usize(self.step);
        data.float(setup.a(self.step));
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

    pub(crate) fn restore(setup: Setup, bytes: &[u8]) -> Result<Self> {
        let (gas, data) = PeriodicMhd3::from_checkpoint(bytes)?;
        let mut d = Decoder::new(&data);
        if d.string()? != setup.protocol()
            || d.string()? != format!("{:?}", setup.case)
            || d.usize()? != setup.side
            || d.usize()? != setup.pm
            || d.usize()? != setup.steps
            || d.floats::<4>()? != [setup.theta, FB, GAMMA, setup.softening]
        {
            return Err("wrong coupled checkpoint protocol".into());
        }
        let step = d.usize()?;
        if step > setup.steps
            || d.float()? != setup.a(step)
            || gas.face_reconstruction() != FaceReconstruction3::CartesianDriftHlld
        {
            return Err("wrong coupled clock or reconstruction".into());
        }
        let mut time = 0.;
        for j in 0..step {
            time += setup.factors(j)?.1;
        }
        let n = d.count(72)?;
        if time != gas.time() || n != setup.side.pow(3) || n != gas.cells().len() {
            return Err("inconsistent gas and dark matter checkpoint".into());
        }
        let mass = (1. - FB)
            * setup
                .case
                .background()?
                .map_or(1., |bg| bg.mean_density_today())
            / n as f64;
        let mut dm = Vec::with_capacity(n);
        for i in 0..n {
            let id = EntityId::new(d.u64()?, d.u64()?);
            let m = d.float()?;
            let x = d.floats()?;
            if id != EntityId::new(2, i as u64)
                || m != mass
                || x.iter().any(|v| !(0.0..1.0).contains(v))
            {
                return Err("invalid dark matter inventory".into());
            }
            dm.push(Point::from_canonical_momentum(
                ParticleId::new(id),
                m,
                x,
                d.floats()?,
            )?);
        }
        d.finish()?;
        Ok(Self { gas, dm, step })
    }
}
