//! Experimental single-face perpendicular MHD problem (W1–W5).
//!
//! A prescribed laboratory state faces a perfectly conducting slip plane.
//! The plane translates with the box. All fields are in code units with
//! gamma = 5/3 and mu0 = 1. No mesh reconstruction or cell update occurs.
//! This entry point is independent of the interior Riemann solver.
mod bounds;
pub mod diagnostics;
mod predicates;
mod pressure;

use super::{Primitive, Vec3, cross, dot};
use bounds::Range;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Patch {
    Xm,
    Xp,
    Ym,
    Yp,
    Zm,
    Zp,
}

impl Patch {
    fn axis(self) -> usize {
        match self {
            Self::Xm | Self::Xp => 0,
            Self::Ym | Self::Yp => 1,
            Self::Zm | Self::Zp => 2,
        }
    }

    pub fn outward(self) -> Vec3 {
        let mut n = [0.0; 3];
        n[self.axis()] = match self {
            Self::Xm | Self::Ym | Self::Zm => -1.0,
            _ => 1.0,
        };
        n
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Owner {
    pub cell_id: u128,
    /// Geometry, state and time, in that order.
    pub epochs: [u64; 3],
    pub patch: Patch,
}

#[derive(Clone, Copy, Debug)]
pub struct Incident {
    pub owner: Owner,
    pub gas: Primitive,
    pub gamma: f64,
    pub mu0: f64,
    pub wall: Vec3,
    pub face: Vec3,
    pub origin: Vec3,
    pub area: f64,
    pub time: f64,
    /// Duration times the quadrature weight.
    pub dt_weight: f64,
}

#[derive(Clone, Copy, Debug)]
pub struct Limits {
    pub expansions: u16,
    pub bisections: u16,
}

impl Default for Limits {
    fn default() -> Self {
        Self {
            expansions: 128,
            bisections: 256,
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Error {
    CellMismatch,
    GeometryEpochMismatch,
    StateEpochMismatch,
    TimeEpochMismatch,
    PatchMismatch,
    UnsupportedEos,
    UnitMismatch,
    NonpositiveDensity,
    NonpositivePressure,
    NonfiniteIncident,
    InvalidGeometry,
    NormalField,
    RelativeVelocityUnresolved,
    VacuumEncounter(Probe),
    VacuumThresholdUnresolved(Probe),
    PressureUnresolved {
        stage: Stage,
        expansions: u16,
        bisections: u16,
    },
    ExchangeUnresolved,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Stage {
    Incident,
    ShockBracket,
    ShockBisection,
    FanBisection,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Probe {
    pub a: f64,
    pub vacuum: [f64; 2],
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Branch {
    Contact,
    Fan,
    Shock,
}

#[derive(Clone, Copy, Debug)]
pub struct Root {
    /// Fixed 1 at contact, t = (rho_star/rho_incident)^(1/3) in
    /// a fan or x = (r-1)/(4-r) in a shock, with r the density ratio.
    pub point: f64,
    pub bracket: [f64; 2],
    pub pressure: [f64; 2],
    pub velocity_error_bound: f64,
    pub expansions: u16,
    pub bisections: u16,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Flux {
    pub mass: f64,
    pub momentum: Vec3,
    pub energy: f64,
    pub cold: f64,
    pub metal: f64,
    pub induction: Vec3,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Ledger {
    pub impulse: Vec3,
    pub torque: Vec3,
    pub work: f64,
}

#[derive(Clone, Copy, Debug)]
pub struct Exchange {
    pub incident: Incident,
    pub branch: Branch,
    pub root: Root,
    pub probe: Option<Probe>,
    /// Star primitive. Velocity is tangential and relative to the wall.
    pub star: Primitive,
    pub traction: f64,
    pub waves: [f64; 2],
    pub cfl: f64,
    pub wall_flux: Flux,
    pub lab_flux: Flux,
    pub emf: Vec3,
    pub normal_emf: f64,
    pub gas: Ledger,
    pub support: Ledger,
}

impl Incident {
    fn validate(&self, expected: Owner) -> Result<(), Error> {
        if self.owner.cell_id != expected.cell_id {
            return Err(Error::CellMismatch);
        }
        for (i, error) in [
            Error::GeometryEpochMismatch,
            Error::StateEpochMismatch,
            Error::TimeEpochMismatch,
        ]
        .into_iter()
        .enumerate()
        {
            if self.owner.epochs[i] != expected.epochs[i] {
                return Err(error);
            }
        }
        if self.owner.patch != expected.patch {
            return Err(Error::PatchMismatch);
        }
        if self.gamma != 5.0 / 3.0 {
            return Err(Error::UnsupportedEos);
        }
        if self.mu0 != 1.0 {
            return Err(Error::UnitMismatch);
        }
        if self.gas.density <= 0.0 {
            return Err(Error::NonpositiveDensity);
        }
        if self.gas.pressure <= 0.0 {
            return Err(Error::NonpositivePressure);
        }
        if !self.area.is_finite()
            || self.area <= 0.0
            || !self.dt_weight.is_finite()
            || self.dt_weight <= 0.0
            || !self.time.is_finite()
            || !self
                .face
                .into_iter()
                .chain(self.origin)
                .chain(self.wall)
                .all(f64::is_finite)
        {
            return Err(Error::InvalidGeometry);
        }
        self.gas.validate().map_err(|_| Error::NonfiniteIncident)?;
        if self.gas.magnetic[self.owner.patch.axis()] != 0.0 {
            return Err(Error::NormalField);
        }
        Ok(())
    }
}

/// Solve exactly one prescribed face, returning a proposed pair of equal and
/// opposite ledger increments. There is no mutable owner or ledger argument.
/// The caller has to verify its own reconstruction and incident provenance.
pub fn solve(q: Incident, expected: Owner, limits: Limits) -> Result<Exchange, Error> {
    q.validate(expected)?;
    let normal = q.owner.patch.outward();
    let axis = q.owner.patch.axis();
    let mut vt = std::array::from_fn(|j| q.gas.velocity[j] - q.wall[j]);
    let a = vt[axis] * normal[axis];
    vt[axis] = 0.0;
    let state = pressure::solve(&q, a, limits)?;
    for (j, &difference) in vt.iter().enumerate() {
        if j != axis {
            // Exact subtraction residual from TwoSum(v, -W). A relative
            // velocity which lost an incident-scale term is unusable.
            let v = q.gas.velocity[j];
            let z = difference - v;
            let tail = (v - (difference - z)) + (-q.wall[j] - z);
            if !tail.is_finite() || tail.abs() > state.speed_limit {
                return Err(Error::RelativeVelocityUnresolved);
            }
        }
    }
    let star = Primitive {
        density: q.gas.density * state.ratio,
        velocity: vt,
        pressure: state.thermal,
        magnetic: q.gas.magnetic.map(|x| x * state.ratio),
    };
    star.validate().map_err(|_| Error::ExchangeUnresolved)?;
    let momentum = normal.map(|x| x * state.traction);
    let wall_flux = Flux {
        mass: 0.0,
        momentum,
        energy: 0.0,
        cold: 0.0,
        metal: 0.0,
        induction: [0.0; 3],
    };
    let lab_flux = Flux {
        energy: dot(q.wall, momentum),
        ..wall_flux
    };
    let arm = std::array::from_fn(|i| q.face[i] - q.origin[i]);
    let impulse = momentum.map(|p| -p * q.area * q.dt_weight);
    let gas = Ledger {
        impulse,
        torque: cross(arm, impulse),
        work: dot(q.wall, impulse),
    };
    let support = Ledger {
        impulse: impulse.map(|x| -x),
        torque: gas.torque.map(|x| -x),
        work: -gas.work,
    };
    // At a slip wall the lab tangential velocity is already available.
    // Subtracting and adding W can destroy it in a large joint boost.
    let mut lab_velocity = q.gas.velocity;
    lab_velocity[axis] = q.wall[axis];
    let emf = cross(lab_velocity, star.magnetic);
    let normal_emf = dot(normal, cross(vt, star.magnetic));
    if impulse[axis] == 0.0
        || !impulse
            .into_iter()
            .chain(gas.torque)
            .chain(emf)
            .chain([gas.work, lab_flux.energy, normal_emf])
            .all(f64::is_finite)
    {
        return Err(Error::ExchangeUnresolved);
    }
    Ok(Exchange {
        incident: q,
        branch: state.branch,
        root: state.root,
        probe: state.probe,
        star,
        traction: state.traction,
        waves: state.waves,
        cfl: state.cfl,
        wall_flux,
        lab_flux,
        emf,
        normal_emf,
        gas,
        support,
    })
}
