//! Shared trajectory and independent two-sample face replay for the
//! hydrodynamic and particle-mesh changing-contact experiments.
use mhd_core::{IdealGas, Primitive};
use mhd_vector_pot::moving3::{
    event::{CertifiedEventLimits3, EventStep3},
    local_steps::MovingSteps3,
    *,
};
use moving_mesh::three_d::{fit::SampleKey3, kinetic::contact::topology::FaceTopologyLimits3, *};
use std::collections::BTreeMap;

pub(super) const H: f64 = 1. / 256.;
const SPEED: f64 = 0.125;
const MEAN: Vec3 = [0.25, -0.125, 0.5];
pub(super) const LIMITS: CertifiedEventLimits3 = CertifiedEventLimits3 {
    max_owner_images: 100_000,
    topology: FaceTopologyLimits3 {
        fraction_bits: 60,
        max_minors: 120_000,
        max_root_occurrences: 100_000,
        max_basis_checks: 50_000_000,
    },
    max_candidate_clouds: 128,
};

pub(super) fn start(path: &str, field: &str, boost: Vec3) -> Result<MovingSteps3> {
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary: Boundary3::Periodic,
    };
    let phase = match path {
        "birth" => 0.,
        "death" => 1.,
        "cross" | "shear" => 0.375,
        "offset" | "fluid" | "lloyd" | "jitter" | "chain" => 0.375 + 1. / 2048.,
        "smooth" => 0.,
        _ => return Err("unknown path".into()),
    };
    let mut sites = Vec::new();
    let mut speeds = BTreeMap::new();
    let mut caps = Vec::new();
    let mut seed = 0x3271_a6bd_u32;
    for i in 0..27 {
        let id = SampleKey3::from_words(7, i as u64, Image3::ZERO).owner;
        let mut p = [i % 3, i / 3 % 3, i / 9].map(|j| [0.125, 0.4375, 0.8125][j]);
        if path == "jitter" {
            for x in &mut p {
                seed = seed.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
                *x += (f64::from(seed >> 16) - 32768.) / 134_217_728.;
            }
        }
        let selected = if path == "shear" {
            i / 3 % 3 == 1
        } else {
            i == 13 && path != "smooth"
        };
        let mut w = boost;
        if selected {
            p[0] -= phase * H * SPEED;
            w[0] += SPEED;
        }
        sites.push(Generator3 {
            id,
            position: p,
            winding: Image3::ZERO,
        });
        speeds.insert(id, w);
        caps.push(if i % 3 == 1 { H / 2. } else { H });
    }
    let eos = IdealGas::new(5. / 3.)?;
    let v = std::array::from_fn(|k| [0.125, -0.0625, 0.25][k] + boost[k]);
    let motion = if matches!(path, "fluid" | "lloyd" | "jitter") {
        if field != "wave" {
            return Err("fluid test requires nonuniform gas".into());
        }
        MeshMotion3::Fluid(LloydConfig3 {
            iterations: usize::from(path != "fluid"),
            sound_speed_fraction: Some(0.01),
        })
    } else {
        MeshMotion3::Prescribed
    };
    let centre = sites[13].id;
    let sim = PeriodicMhd3::from_conserved_integrals_with_methods(
        domain,
        &sites,
        speeds,
        Model3 {
            eos,
            mean_field: MEAN,
            reference_velocity: v,
            field_scale: 1.,
        },
        CoupledMethods3 {
            magnetic: MagneticReconstruction3::PeriodicMetric,
            ..CoupledMethods3::default()
        },
        |geometry, owner| {
            let c = geometry.cell(owner)?;
            let p = c.generator.position;
            let a = if field == "wave" {
                (std::f64::consts::TAU * p[1]).sin()
            } else {
                0.
            };
            let gas = Primitive {
                velocity: if matches!(motion, MeshMotion3::Fluid(_)) {
                    [
                        boost[0] + if c.generator.id == centre { SPEED } else { 0. },
                        boost[1],
                        boost[2],
                    ]
                } else {
                    [v[0] + 0.01 * a, v[1], v[2]]
                },
                density: 1. + 0.03 * a,
                pressure: 1. + 0.02 * a,
                magnetic: MEAN,
            };
            Ok(CellState3 {
                conserved: eos.conservative(gas)?.map(|x| x * c.volume),
                potential: [0., 0., 0.001 * a],
                phi: 0.0001 * a,
            })
        },
    )?;
    let end = if path == "chain" { 2. * H } else { H };
    MovingSteps3::new(sim, motion, end, H, LIMITS.max_owner_images)?.with_cell_step_caps(caps)
}

#[derive(Default)]
pub(super) struct Audit {
    pub(super) intervals: usize,
    pub(super) births: usize,
    pub(super) deaths: usize,
    pub(super) commits: usize,
    pub(super) mixed: usize,
    pub(super) deferred: usize,
    pub(super) deferred_contacts: usize,
    pub(super) max_error: f64,
    pub(super) max_uniform: f64,
    prev: Vec<[f64; 5]>,
    pub(super) pending: Vec<[f64; 5]>,
    tick: u32,
}

impl Audit {
    pub(super) fn new(prev: Vec<[f64; 5]>) -> Self {
        Self {
            pending: vec![[0.; 5]; prev.len()],
            prev,
            ..Self::default()
        }
    }

    pub(super) fn observe(
        &mut self,
        step: &EventStep3,
        state: &PeriodicMhd3,
        uniform: bool,
        boost: Vec3,
    ) -> Result<()> {
        let clocks = step.clocks.as_ref();
        if self.tick != step.interval.begin.tick {
            return Err("history gap".into());
        }
        self.tick = step.interval.end.tick;
        self.intervals += 1;
        if let Some(clocks) = clocks {
            self.mixed += clocks.mixed_faces;
        }
        let ids: BTreeMap<_, _> = state
            .geometry()
            .cells()
            .iter()
            .enumerate()
            .map(|(i, c)| (c.generator.id, i))
            .collect();
        for (face, r) in step.ledger.faces() {
            let FaceKey3::Interior { lo, hi, .. } = face else {
                return Err("wall".into());
            };
            self.births += usize::from(r.old.area == 0. && r.predictor.area > 0.);
            self.deaths += usize::from(r.old.area > 0. && r.predictor.area == 0.);
            if lo == hi {
                continue;
            }
            if (r.old.area == 0.) != (r.predictor.area == 0.)
                && clocks.is_some_and(|clocks| {
                    [ids[lo], ids[hi]]
                        .iter()
                        .any(|&i| !clocks.committed[i] && clocks.pending[i] != [0.; 5])
                })
            {
                self.deferred_contacts += 1;
            }
            // Independently integrate physical face rates and their geometric
            // correction. Never use the solver's cell increment as the oracle.
            for k in 0..5 {
                let x = step.interval.endpoint_weight * (r.old.rate[k] + r.predictor.rate[k])
                    + r.gcl_exchange[k];
                self.pending[ids[lo]][k] -= x;
                self.pending[ids[hi]][k] += x;
            }
        }
        let scales = state.conservation_scales();
        for (i, c) in state.cells().iter().enumerate() {
            let committed = clocks.is_none_or(|c| c.committed[i]);
            let pending = clocks.map_or([0.; 5], |c| c.pending[i]);
            for (k, scale) in scales.into_iter().enumerate() {
                let expected = self.prev[i][k] + self.pending[i][k];
                let error = (expected - c.conserved[k]).abs() / scale;
                if !error.is_finite() || error > 1e-10 {
                    return Err("face replay differs from gas".into());
                }
                self.max_error = self.max_error.max(error);
                let wanted = if committed { 0. } else { self.pending[i][k] };
                if (pending[k] - wanted).abs() > 1e-10 * scale {
                    return Err("pending replay".into());
                }
            }
            if committed {
                self.commits += 1;
                self.prev[i] = c.conserved;
                self.pending[i] = [0.; 5];
            } else if pending != [0.; 5] {
                self.deferred += 1;
            }
            if uniform {
                let q = state.primitives()[i];
                self.max_uniform = self
                    .max_uniform
                    .max((q.density - 1.).abs())
                    .max((q.pressure - 1.).abs());
                for k in 0..3 {
                    self.max_uniform = self
                        .max_uniform
                        .max((q.magnetic[k] - MEAN[k]).abs())
                        .max((q.velocity[k] - boost[k] - [0.125, -0.0625, 0.25][k]).abs());
                }
            }
        }
        if self.intervals % 256 == 0 {
            eprintln!(
                "at {} births={} deaths={}",
                self.intervals, self.births, self.deaths
            );
        }
        Ok(())
    }
}
