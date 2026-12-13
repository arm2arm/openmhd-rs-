//! Prescribed translation of the common gravity grid. The signed boost
//! acts on the actual state. Only the force assignment changes chart.
use super::{Result, fixture};
use cosmology::Vec3;
use mhd_io::{Decoder, Encoder, seal, unseal};
use std::io::Write;

const LAW: &[u8] = b"uniform-grid-v1";

#[derive(Clone, Copy, PartialEq, Debug)]
pub(super) struct Grid {
    velocity: Vec3,
    pub fit_time: f64,
}

impl Grid {
    pub fn new(velocity: Vec3) -> Self {
        Self {
            velocity,
            fit_time: 0.,
        }
    }

    pub fn at(self, t: f64) -> Vec3 {
        self.velocity.map(|u| u * t)
    }

    pub fn fit_origin(self) -> Vec3 {
        self.at(self.fit_time)
    }

    pub fn record(self, out: &mut impl Write, time: f64) -> Result<()> {
        write!(out, "GRID {}", self.fit_time)?;
        for v in self
            .velocity
            .into_iter()
            .chain(self.fit_origin())
            .chain(self.at(time))
        {
            write!(out, " {v}")?;
        }
        writeln!(out)?;
        Ok(())
    }
}

pub(super) fn encode(frame: Option<Grid>, time: f64, state: Vec<u8>) -> Vec<u8> {
    let Some(grid) = frame else { return state };
    let mut w = Encoder::new();
    w.bytes(LAW);
    w.floats(&grid.velocity);
    w.float(grid.fit_time);
    w.floats(&grid.fit_origin());
    w.float(time);
    w.floats(&grid.at(time));
    w.bytes(&state);
    seal(1, &w.finish())
}

/// Only the registered mixed-clock checkpoints immediately following one
/// gravity step since an edit are eligible for a mid-trajectory restart.
pub(super) fn decode(
    expected_velocity: Option<Vec3>,
    time: f64,
    saved: &[u8],
) -> Result<(Option<Grid>, &[u8])> {
    let Some(velocity) = expected_velocity else {
        return Ok((None, saved));
    };
    let mut r = Decoder::new(unseal(saved, 1)?);
    if r.bytes()? != LAW {
        return Err("wrong gravity grid law".into());
    }
    let grid = Grid {
        velocity: r.floats()?,
        fit_time: r.float()?,
    };
    if !time.is_finite()
        || time < fixture::DT
        || grid.velocity != velocity
        || velocity.iter().any(|u| !u.is_finite())
        || grid.fit_time != time - fixture::DT
        || r.floats::<3>()? != grid.fit_origin()
        || r.float()? != time
        || r.floats::<3>()? != grid.at(time)
    {
        return Err("inconsistent gravitational frame or epoch".into());
    }
    let state = r.bytes()?;
    r.finish()?;
    Ok((Some(grid), state))
}

#[test]
fn moving_grid_restart_binds_velocity_fit_and_epoch() -> Result<()> {
    let dt = fixture::DT;
    let u = [1., -0.5, 0.25];
    let grid = Grid {
        velocity: u,
        fit_time: dt,
    };
    let mut data = encode(Some(grid), 2. * dt, b"inner".to_vec());
    let (a, b) = decode(Some(u), 2. * dt, &data)?;
    assert_eq!(a, Some(grid));
    assert_eq!(b, b"inner");
    assert!(decode(Some([0.; 3]), 2. * dt, &data).is_err());
    assert!(decode(Some(u), 3. * dt, &data).is_err());
    let wrong = encode(Some(Grid::new(u)), 2. * dt, vec![]);
    assert!(decode(Some(u), 2. * dt, &wrong).is_err());
    data[48] ^= 1;
    assert!(decode(Some(u), 2. * dt, &data).is_err());
    Ok(())
}

#[test]
fn moving_and_laboratory_gravity_restarts_are_distinct() -> Result<()> {
    use super::{CicOrigin, transport};
    let gas = fixture::setup(4, "mixed", [0.; 3])?;
    let origin = CicOrigin::new(gas.synchronized().geometry())?;
    let old = transport::encode(Some(&origin), b"payload".to_vec());
    let dt = fixture::DT;
    let saved = encode(Some(Grid::new([0.; 3])), dt, old.clone());
    assert!(decode(Some([0.; 3]), dt, &old).is_err());
    assert!(transport::decode(true, &saved).is_err());
    assert_eq!(encode(None, dt, old.clone()), old);
    assert_eq!(decode(Some([0.; 3]), dt, &saved)?.1, old);
    Ok(())
}
