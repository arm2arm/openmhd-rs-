//! Smooth, regular gas and a live particle mode on the same periodic grid.
use super::{AdaptiveSteps3, H, LIMITS, Particle, PeriodicMhd3, Result};
use cosmology::{EntityId, FaceMomentum, ParticleId};
use mhd_core::{IdealGas, Primitive};
use mhd_vector_pot::moving3::{CellState3, MeshMotion3, Model3, local_steps::MovingSteps3};
use moving_mesh::three_d::{Boundary3, Domain3, Generator3, Image3, fit::SampleKey3};
use std::f64::consts::{PI, TAU};

#[derive(Clone, Copy)]
pub(super) struct Smooth {
    pub(super) rule: Option<FaceMomentum>,
    speed: f64,
}

impl Smooth {
    pub(super) fn parse(case: &str) -> Result<Self> {
        let (motion, force) = case.split_once('-').ok_or("expected motion-force")?;
        let speed = match motion {
            "fixed" => 0.,
            "drift" => 0.125,
            _ => return Err("unregistered smooth motion".into()),
        };
        let rule = match force {
            "spectral" => None,
            "constant" => Some(FaceMomentum::Constant),
            "linear" => Some(FaceMomentum::Linear),
            _ => return Err("unregistered smooth force".into()),
        };
        Ok(Self { speed, rule })
    }

    pub(super) fn initial(self, h: f64) -> Result<(AdaptiveSteps3, Vec<Particle>)> {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let field = [0.25, 0., 0.];
        let eos = IdealGas::new(5. / 3.)?;
        let mut sites = Vec::new();
        let mut particles = Vec::new();
        let mut caps = Vec::new();
        for i in 0..64 {
            let node = [i % 4, i / 4 % 4, i / 16].map(|x| x as f64 / 4.);
            particles.push(Particle::from_canonical_momentum(
                ParticleId::new(EntityId::new(98, i)),
                (1. + 0.25 * (TAU * node[0]).cos()) / 64.,
                node,
                [0.; 3],
            )?);
            sites.push(Generator3 {
                id: SampleKey3::from_words(7, i, Image3::ZERO).owner,
                position: node.map(|x| x + 0.125),
                winding: Image3::ZERO,
            });
            caps.push(if i % 2 == 0 { h } else { 0.5 * h });
        }
        let speeds = sites.iter().map(|g| (g.id, [self.speed, 0., 0.])).collect();
        let state = PeriodicMhd3::new(
            domain,
            &sites,
            speeds,
            Model3 {
                eos,
                mean_field: field,
                reference_velocity: [0.125, 0., 0.],
                field_scale: 1.,
            },
            |c| {
                let x = c.generator.position[0] + c.centroid_offset[0];
                let wave = (TAU * x).sin() * (PI / 4.).sin() / (PI / 4.);
                let gas = Primitive {
                    density: 1. + 0.12 * wave,
                    pressure: 1.,
                    velocity: [0.125 - 0.06 * wave, 0., 0.],
                    magnetic: field,
                };
                Ok(CellState3 {
                    conserved: eos.conservative(gas)?.map(|x| x * c.volume),
                    potential: [0.; 3],
                    phi: 0.,
                })
            },
        )?;
        let gas = MovingSteps3::new(
            state,
            MeshMotion3::Prescribed,
            2. * H,
            h,
            LIMITS.max_owner_images,
        )?
        .with_cell_step_caps(caps)?;
        Ok((AdaptiveSteps3::new(gas, 8, 17)?, particles))
    }
}
