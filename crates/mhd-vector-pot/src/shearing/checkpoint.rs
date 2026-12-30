//! Step-boundary persistence. The image phase and mesh are functions of
//! the stored absolute time. Only the same source and executable can resume.
use super::{
    CellState3, Config, Disc, Exchange, Floor, Gravity, OrbitalShear3, ShearingBox, Snapshot,
    Transport,
};
use crate::general::{Simulation, checkpoint::executable_fingerprint};
use mhd_io::{Decoder, Encoder, seal, unseal};

const FORMAT: u64 = 0x5348_4541_5200_0004;
const TRANSPORT_FORMAT: u64 = 0x5348_4541_5200_0005;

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
        match s.disc.gravity {
            Gravity::None => w.usize(0),
            Gravity::Sheet(g) => {
                w.usize(1);
                w.float(g);
            }
            Gravity::Periodic(g) => {
                w.usize(2);
                w.float(g);
            }
            Gravity::Stratified { g, nu } => {
                w.usize(3);
                w.floats(&[g, nu, s.exchange.wall]);
                let floor = s.floor.map_or([0.; 2], |f| [f.density, f.temperature]);
                w.floats(&floor);
                w.floats(&s.exchange.lifted);
                w.floats(&[s.exchange.lift_energy, s.exchange.moved]);
            }
        }
        w.float(s.disc.beta.unwrap_or(0.));
        w.usize(usize::from(s.disc.regularize));
        w.float(s.initial_potential);
        w.float(s.time);
        w.floats(&s.initial);
        w.floats(&s.exchange.seam);
        w.floats(&s.exchange.orbit);
        w.floats(&s.exchange.gravity);
        w.floats(&[
            s.exchange.background_work,
            s.exchange.shear_work,
            s.exchange.cooled,
        ]);
        let format = if s.transport == Transport::default() {
            FORMAT
        } else {
            w.floats(&[
                s.transport.resistivity,
                s.transport.viscosity,
                s.transport.conductivity,
                s.exchange.ohmic_heat,
                s.exchange.viscous_heat,
            ]);
            TRANSPORT_FORMAT
        };
        w.usize(s.state.len());
        for cell in &s.state {
            w.floats(&cell.conserved);
            w.floats(&cell.potential);
            w.float(cell.phi);
        }
        Ok(seal(format, &w.finish()))
    }

    pub fn restart(bytes: &[u8]) -> Result<Self, String> {
        let (data, has_transport) = match unseal(bytes, FORMAT) {
            Ok(data) => (data, false),
            Err(_) => (unseal(bytes, TRANSPORT_FORMAT)?, true),
        };
        let mut r = Decoder::new(data);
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
        let (mut wall, mut floor, mut lifted, mut lift) = (0., None, [0.; 5], [0.; 2]);
        let gravity = match r.usize()? {
            0 => Gravity::None,
            1 => Gravity::Sheet(r.float()?),
            2 => Gravity::Periodic(r.float()?),
            3 => {
                let [g, nu, impulse] = r.floats()?;
                wall = impulse;
                let [density, temperature] = r.floats()?;
                floor = (density > 0.).then_some(Floor {
                    density,
                    temperature,
                });
                lifted = r.floats()?;
                lift = r.floats()?;
                Gravity::Stratified { g, nu }
            }
            _ => return Err("unknown disc gravity".into()),
        };
        let beta = r.float()?;
        let regularize = match r.usize()? {
            0 => false,
            1 => true,
            _ => return Err("invalid disc regularization".into()),
        };
        let disc = Disc {
            gravity,
            beta: (beta != 0.).then_some(beta),
            regularize,
        };
        let initial_potential = r.float()?;
        let time = r.float()?;
        config.lattice(time)?;
        let initial = r.floats()?;
        let mut exchange = Exchange {
            wall,
            lifted,
            lift_energy: lift[0],
            moved: lift[1],
            seam: r.floats()?,
            orbit: r.floats()?,
            gravity: r.floats()?,
            background_work: r.float()?,
            shear_work: r.float()?,
            cooled: r.float()?,
            ..Exchange::default()
        };
        let transport = if has_transport {
            let [resistivity, viscosity, conductivity, ohmic, viscous] = r.floats()?;
            exchange.ohmic_heat = ohmic;
            exchange.viscous_heat = viscous;
            let transport = Transport {
                resistivity,
                viscosity,
                conductivity,
            };
            if transport == Transport::default() {
                return Err("empty shearing transport extension".into());
            }
            transport
        } else {
            Transport::default()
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
            disc,
            transport,
            floor,
            initial_potential,
            time,
            state,
            initial,
            exchange,
        })
    }
}
