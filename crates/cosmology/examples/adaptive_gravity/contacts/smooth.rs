//! Smooth, regular gas and a live particle mode on the same periodic grid.
use super::{AdaptiveSteps3, H, LIMITS, Particle, PeriodicMhd3, Result};
use cosmology::{EntityId, FaceMomentum, ParticleId};
use mhd_core::{IdealGas, Primitive};
use mhd_vector_pot::moving3::{CellState3, MeshMotion3, Model3, local_steps::MovingSteps3};
use moving_mesh::three_d::{Boundary3, Domain3, Generator3, Image3, LloydConfig3, fit::SampleKey3};
use std::f64::consts::{PI, TAU};

#[derive(Clone, Copy, PartialEq, Eq)]
enum Pattern {
    Longitudinal,
    CrossedGas,
    CrossedMagnetic,
}

#[derive(Clone, Copy)]
pub(super) struct Smooth {
    pub(super) rule: Option<FaceMomentum>,
    pub(super) gas_side: usize,
    pub(super) force_side: usize,
    pub(super) dm_side: usize,
    /// Registered hydro windows per force interval, or the legacy CFL schedule.
    pub(super) windows: Option<usize>,
    /// Halve local caps without reopening the affine path at mid-interval.
    pub(super) hold: bool,
    pattern: Pattern,
    motion: MeshMotion3,
    speed: f64,
}

impl Smooth {
    pub(super) fn parse(case: &str) -> Result<Self> {
        let (pattern, case) = if let Some(case) = case.strip_prefix("cross-") {
            (Pattern::CrossedGas, case)
        } else if let Some(case) = case.strip_prefix("crossb-") {
            (Pattern::CrossedMagnetic, case)
        } else {
            (Pattern::Longitudinal, case)
        };
        let hold = case.ends_with("-hold2");
        let (name, windows) = if let Some(name) = case.strip_suffix("-hold2") {
            (name, Some(1))
        } else if let Some(name) = case.strip_suffix("-sub2") {
            (name, Some(2))
        } else if let Some(name) = case.strip_suffix("-sub1") {
            (name, Some(1))
        } else {
            (case, None)
        };
        let (motion, force) = name.split_once('-').ok_or("expected motion-force")?;
        // Keep the original names (including their checkpoint bytes) for 4³.
        // Each extended case fixes the particle lattice independently of PM.
        let (force, gas_side, force_side, dm_side) = match force.split_once('-') {
            None if windows.is_none() => (force, 4, 4, 4),
            Some((f, "g4p8")) => (f, 4, 8, 8),
            Some((f, "g4p16")) => (f, 4, 16, 8),
            Some((f, "g8p8")) => (f, 8, 8, 8),
            Some((f, "g8p16")) => (f, 8, 16, 8),
            Some((f, "g8p8d16")) if windows.is_some() => (f, 8, 8, 16),
            Some((f, "g8p16d16")) if windows.is_some() => (f, 8, 16, 16),
            _ => return Err("unregistered smooth grids".into()),
        };
        if pattern != Pattern::Longitudinal
            && (windows.is_none() || !matches!(motion, "fluid" | "advect"))
        {
            return Err("crossed waves require a registered plane schedule".into());
        }
        if (pattern != Pattern::Longitudinal || windows == Some(1) || motion == "advect")
            && (gas_side != 8
                || force_side != 16
                || force != "spectral"
                || !matches!(motion, "fluid" | "advect" | "drift"))
        {
            return Err("unregistered fixed-cadence comparison".into());
        }
        let (speed, motion) = match motion {
            "fixed" => (0., MeshMotion3::Prescribed),
            "drift" => (0.125, MeshMotion3::Prescribed),
            // Same initial staging as drift. Reselect the plane speeds from
            // the kicked gas at the opening of each mixed hydro window.
            "fluid" | "advect" if windows.is_some() && force == "spectral" => (
                0.125,
                MeshMotion3::Planes(LloydConfig3 {
                    iterations: if motion == "fluid" { 1 } else { 0 },
                    sound_speed_fraction: Some(0.1),
                }),
            ),
            _ => return Err("unregistered smooth motion".into()),
        };
        let rule = match force {
            "spectral" => None,
            "constant" => Some(FaceMomentum::Constant),
            "linear" => Some(FaceMomentum::Linear),
            _ => return Err("unregistered smooth force".into()),
        };
        Ok(Self {
            pattern,
            speed,
            motion,
            hold,
            windows,
            rule,
            gas_side,
            force_side,
            dm_side,
        })
    }

    pub(super) fn planes(self) -> bool {
        matches!(self.motion, MeshMotion3::Planes(_))
    }

    pub(super) fn ticks_per_path(self) -> usize {
        if self.hold { 8 } else { 4 }
    }

    pub(super) fn initial(self, h: f64) -> Result<(AdaptiveSteps3, Vec<Particle>)> {
        self.initialize(h, false)
    }

    pub(super) fn induction(
        side: usize,
        motion: &str,
        fast: bool,
        subdivisions: usize,
    ) -> Result<(AdaptiveSteps3, Vec<Particle>)> {
        if !matches!(side, 8 | 16 | 32) {
            return Err("unregistered induction resolution".into());
        }
        if !matches!(subdivisions, 1 | 4 | 8 | 16) {
            return Err("unregistered induction subdivisions".into());
        }
        let mut case = Self::parse("crossb-fluid-spectral-g8p16-sub1")?;
        match motion {
            "fixed" => {
                case.speed = 0.;
                case.motion = MeshMotion3::Prescribed;
            }
            "advect" => case = Self::parse("crossb-advect-spectral-g8p16-sub1")?,
            "fluid" => {}
            _ => return Err("expected fixed, advect or fluid".into()),
        }
        // Change only the gas resolution. Preserve the 8³ particle sample,
        // 16³ force grid, physical interval and plane update cadence.
        case.gas_side = side;
        case.windows = Some(subdivisions);
        case.initialize(H / 2., fast)
    }

    fn initialize(self, h: f64, fast: bool) -> Result<(AdaptiveSteps3, Vec<Particle>)> {
        // Compare H with two gas windows against H/2 with one. Both
        // keep the gas caps and plane velocity refresh at identical times.
        let uncorrected = matches!(
            self.motion,
            MeshMotion3::Planes(LloydConfig3 { iterations: 0, .. })
        );
        if (self.windows == Some(1) || uncorrected) && h != H / 2. {
            return Err("timing control requires the H/2 force interval".into());
        }
        let path = h / self.windows.unwrap_or(1) as f64;
        let h = if self.hold { 0.5 * path } else { path };
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let field = match self.pattern {
            Pattern::CrossedGas => [0.; 3],
            _ => [0.25, 0., 0.],
        };
        let eos = IdealGas::new(5. / 3.)?;
        let mut sites = Vec::new();
        let mut particles = Vec::new();
        let mut caps = Vec::new();
        let node =
            |i: usize, n: usize| [i % n, i / n % n, i / (n * n)].map(|x| x as f64 / n as f64);
        let count = self.dm_side.pow(3);
        for i in 0..count {
            let node = node(i, self.dm_side);
            let density = if self.pattern == Pattern::Longitudinal {
                1. + 0.25 * (TAU * node[0]).cos()
            } else {
                let [x, y, z] = node;
                1. + 0.12 * (TAU * (x + y)).cos()
                    + 0.08 * (TAU * (y - z)).sin()
                    + 0.05 * (TAU * z).cos()
            };
            particles.push(Particle::from_canonical_momentum(
                ParticleId::new(EntityId::new(98, i as u64)),
                density / count as f64,
                node,
                [0.; 3],
            )?);
        }
        let n = self.gas_side;
        let half = 0.5 / n as f64;
        let phase = PI / n as f64;
        for i in 0..n.pow(3) {
            sites.push(Generator3 {
                id: SampleKey3::from_words(7, i as u64, Image3::ZERO).owner,
                position: node(i, n).map(|x| x + half),
                winding: Image3::ZERO,
            });
            caps.push(if !fast && i % 2 == 0 { h } else { 0.5 * h });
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
                let wave = (TAU * x).sin() * phase.sin() / phase;
                let (density, velocity) = if self.pattern == Pattern::Longitudinal {
                    (1. + 0.12 * wave, [0.125 - 0.06 * wave, 0., 0.])
                } else {
                    let y = c.generator.position[1] + c.centroid_offset[1];
                    let z = c.generator.position[2] + c.centroid_offset[2];
                    let sinc = phase.sin() / phase;
                    // Integrate each primitive Fourier mode on the initial cube.
                    // The oblique mode couples axes while the plane means drive
                    // independent, nonuniform x, y and z motions.
                    let tilted = (TAU * (x - y + z)).sin() * sinc.powi(3);
                    let rho = 1. + 0.08 * wave + 0.04 * tilted;
                    let vy = 0.04 * (TAU * y).cos() * sinc;
                    let vz = -0.02 * (TAU * z).sin() * sinc;
                    (rho, [0.125 - 0.06 * wave, vy, vz])
                };
                let gas = Primitive {
                    density,
                    pressure: 1.,
                    velocity,
                    magnetic: field,
                };
                Ok(CellState3 {
                    conserved: eos.conservative(gas)?.map(|x| x * c.volume),
                    potential: [0.; 3],
                    phi: 0.,
                })
            },
        )?;
        let gas = MovingSteps3::new(state, self.motion, 2. * H, path, LIMITS.max_owner_images)?
            .with_cell_step_caps(caps)?;
        Ok((AdaptiveSteps3::new(gas, 8, 17)?, particles))
    }
}
