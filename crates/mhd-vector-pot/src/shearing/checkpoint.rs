//! Step-boundary persistence. The image phase and mesh are functions of
//! the stored absolute time. Only the same source and executable can resume.
use super::{CellState3, Config, Exchange, OrbitalShear3, ShearingBox, Snapshot};
use crate::general::{Simulation, checkpoint::executable_fingerprint};
use mhd_io::{Decoder, Encoder, seal, unseal};

const FORMAT: u64 = 0x5348_4541_5200_0001;

impl ShearingBox {
    pub fn checkpoint(&self) -> Result<Vec<u8>, String> {
        let s = &self.snapshot;
        let c = s.config;
        let mut w = Encoder::new();
        w.bytes(&Simulation::restart_fingerprint());
        w.bytes(&executable_fingerprint()?);
        for n in c.cells {
            w.usize(n);
        }
        w.floats(&c.lengths);
        w.floats(&[c.orbit.rate, c.orbit.shear, c.gamma, c.vertical_speed]);
        w.floats(&c.mean);
        w.float(s.time);
        w.floats(&s.initial);
        w.floats(&s.exchange.seam);
        w.floats(&s.exchange.orbit);
        w.usize(s.state.len());
        for cell in &s.state {
            w.floats(&cell.conserved);
            w.floats(&cell.potential);
            w.float(cell.phi);
        }
        Ok(seal(FORMAT, &w.finish()))
    }

    pub fn restart(bytes: &[u8]) -> Result<Self, String> {
        let mut r = Decoder::new(unseal(bytes, FORMAT)?);
        if r.bytes()? != Simulation::restart_fingerprint()
            || r.bytes()? != executable_fingerprint()?
        {
            return Err("shearing checkpoint requires the original build".into());
        }
        let cells = [r.usize()?, r.usize()?, r.usize()?];
        let lengths = r.floats()?;
        let [rate, shear, gamma, vertical_speed] = r.floats()?;
        let config = Config {
            cells,
            lengths,
            orbit: OrbitalShear3 { rate, shear },
            gamma,
            vertical_speed,
            mean: r.floats()?,
        };
        let time = r.float()?;
        config.mesh(time)?;
        let initial = r.floats()?;
        let exchange = Exchange {
            seam: r.floats()?,
            orbit: r.floats()?,
        };
        let n = r.count(9 * 8)?;
        if n != cells.into_iter().product::<usize>() {
            return Err("shearing cell count differs".into());
        }
        let mut state = Vec::with_capacity(n);
        for _ in 0..n {
            state.push(CellState3 {
                conserved: r.floats()?,
                potential: r.floats()?,
                phi: r.float()?,
            });
        }
        r.finish()?;
        Self::restore(Snapshot {
            config,
            time,
            state,
            initial,
            exchange,
        })
    }
}
