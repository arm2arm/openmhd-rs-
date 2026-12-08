//! Finite-step periodic M2c reference, with independent analytic cell averages.
//! Arguments: field motion step-count boost-index planes-per-axis [threads].
use mhd_core::{IdealGas, dot};
use mhd_vector_pot::{moving3::*, operators3::independent_divergence};
use moving_mesh::three_d::{
    fit::{FitOrder3, SampleKey3},
    operator_mesh::OperatorMesh3,
    *,
};
use std::f64::consts::{PI, TAU};
use std::path::Path;
#[path = "m2c_smooth/temporal.rs"]
mod temporal;

const END: f64 = 1. / 32.;
const AMPLITUDE: f64 = 0.05;
const GAUGE_AMPLITUDE: f64 = 1. / 64.;
#[derive(Clone, Copy, PartialEq)]
enum Field {
    Uniform,
    ForceFree,
    Alfven,
    LowBeta,
    StationaryHelix,
    GaugeControl,
    GaugeGradient,
}
impl Field {
    fn is_gauge(self) -> bool {
        matches!(self, Self::GaugeControl | Self::GaugeGradient)
    }
}
#[derive(Clone, Copy)]
enum Motion {
    Fixed,
    Comoving,
    Deforming,
}
#[derive(Clone, Copy)]
struct Case {
    field: Field,
    motion: Motion,
    n: usize,
    boost: Vec3,
}
impl Case {
    fn checkpoint_context(self, steps: usize, completed: usize) -> Vec<u8> {
        let mut w = mhd_io::Encoder::new();
        w.string("m2c-smooth-step-v1");
        w.u64(self.field as u64);
        w.u64(self.motion as u64);
        w.floats(&self.boost);
        w.usize(self.n);
        w.float(END);
        w.usize(steps);
        w.usize(completed);
        w.finish()
    }
    fn base_velocity(self) -> Vec3 {
        if self.field == Field::StationaryHelix {
            [0.; 3]
        } else {
            [1., 0.5, -0.25]
        }
    }
    fn gas_velocity(self) -> Vec3 {
        sum(self.base_velocity(), self.boost)
    }
    fn guide(self) -> f64 {
        if matches!(self.field, Field::ForceFree | Field::StationaryHelix) {
            0.
        } else {
            0.5
        }
    }
    fn amplitude(self) -> f64 {
        if self.field == Field::Uniform || self.field.is_gauge() {
            0.
        } else {
            AMPLITUDE
        }
    }
    fn mean(self) -> Vec3 {
        [self.guide() / 3.0_f64.sqrt(); 3]
    }
    fn pressure(self) -> f64 {
        if self.field == Field::LowBeta {
            0.005 * (self.guide().powi(2) + self.amplitude().powi(2))
        } else {
            1.
        }
    }
    fn plane(self, axis: usize, j: usize) -> (f64, f64) {
        if self.n > 8 {
            let r = self.n / 8;
            let base = Self { n: 8, ..self };
            let parent = j / r;
            let fraction = (j % r) as f64 / r as f64;
            let (x0, w0) = base.plane(axis, parent);
            let (x1, w1) = base.plane(axis, (parent + 1) % 8);
            return (
                x0 + fraction * (x1 + f64::from(parent == 7) - x0),
                w0 + fraction * (w1 - w0),
            );
        }
        let t = if self.field.is_gauge() && matches!(self.motion, Motion::Comoving) {
            (j as f64 + 0.5) / self.n as f64
        } else {
            match self.n {
                3 => [0.125, 0.4375, 0.8125][j],
                _ => (j as f64 + 0.5 + [-0.125, 0., 0.125, 0.][(j + axis) % 4]) / self.n as f64,
            }
        };
        let w = match self.motion {
            Motion::Fixed => 0.,
            Motion::Comoving => self.base_velocity()[axis],
            Motion::Deforming => {
                [-0.125, 0.25, -0.0625][axis] + [-0.5, 0.375, 0.125, 0.][(j + axis) % self.n % 4]
            }
        };
        (t, w + self.boost[axis])
    }
    fn indices(self, id: usize) -> [usize; 3] {
        [id % self.n, (id / self.n) % self.n, id / (self.n * self.n)]
    }
    /// In a product lattice the exact Voronoi interval ends halfway to the adjacent planes.
    fn center_width(self, id: usize, t: f64) -> (Vec3, Vec3) {
        let mut center = [0.; 3];
        let mut width = [0.; 3];
        let idx = self.indices(id);
        for k in 0..3 {
            let j = idx[k];
            let at = |p: usize| {
                let (r, w) = self.plane(k, p);
                r + t * w
            };
            let left = 0.5 * (at(j) + at((j + self.n - 1) % self.n) - f64::from(j == 0));
            let right = 0.5 * (at(j) + at((j + 1) % self.n) + f64::from(j + 1 == self.n));
            center[k] = 0.5 * (left + right);
            width[k] = right - left;
        }
        (center, width)
    }
    fn initial_gauge_gradient(self, center: Vec3) -> Vec3 {
        let wave = if matches!(self.motion, Motion::Comoving) {
            [1., 1., 1.]
        } else {
            [1., 1., 2.]
        };
        let amplitude = GAUGE_AMPLITUDE * (TAU * dot(wave, center)).cos() / dot(wave, wave).sqrt();
        wave.map(|k| amplitude * k)
    }
    fn analytic(self, id: usize, t: f64) -> (CellState3, Vec3, Vec3, Vec3) {
        let (center, width) = self.center_width(id, t);
        let flow = self.gas_velocity();
        let volume = width.iter().product::<f64>();
        // Both circular modes have k=(1,1,m). The lab-stationary run has
        // a different vertical harmonic and the same deforming mesh path.
        let m: f64 = if self.field == Field::StationaryHelix {
            2.
        } else {
            1.
        };
        let wave = [1., 1., m];
        let wave_norm = (2. + m * m).sqrt();
        let phase = TAU
            * ((0..3)
                .map(|k| wave[k] * (center[k] - flow[k] * t))
                .sum::<f64>()
                - wave_norm * self.guide() * t);
        let (s, c) = phase.sin_cos();
        let e = [1. / 2.0_f64.sqrt(), -1. / 2.0_f64.sqrt(), 0.];
        let perpendicular_norm = (2. * (2. + m * m)).sqrt();
        let f = [m, m, -2.].map(|v| v / perpendicular_norm);
        let b: Vec3 = std::array::from_fn(|k| self.amplitude() * (c * e[k] + s * f[k]));
        let form = width
            .into_iter()
            .zip(wave)
            .map(|(h, k)| {
                let arg = PI * h * k;
                arg.sin() / arg
            })
            .product::<f64>();
        let bbar = b.map(|x| form * x);
        let v_wave = matches!(self.field, Field::Alfven | Field::LowBeta);
        let mean_v = if v_wave {
            std::array::from_fn(|k| flow[k] - bbar[k])
        } else {
            flow
        };
        let kinetic = 0.5 * dot(flow, flow)
            + if v_wave {
                0.5 * self.amplitude().powi(2) - dot(flow, bbar)
            } else {
                0.
            };
        let energy = 1.5 * self.pressure()
            + kinetic
            + 0.5 * (self.guide().powi(2) + self.amplitude().powi(2));
        let state = CellState3 {
            conserved: [1., mean_v[0], mean_v[1], mean_v[2], energy].map(|x| x * volume),
            potential: b.map(|v| -v / (TAU * wave_norm)),
            phi: 0.,
        };
        (state, sum(self.mean(), bbar), center, width)
    }
}
fn sum(a: Vec3, b: Vec3) -> Vec3 {
    std::array::from_fn(|k| a[k] + b[k])
}
fn row(label: &str, values: impl IntoIterator<Item = f64>) {
    print!("{label}");
    for v in values {
        print!(" {v:.17e}");
    }
    println!();
}
fn snapshot(label: &str, sim: &PeriodicMhd3, case: Case) -> Result<()> {
    let g = sim.geometry();
    let mesh = OperatorMesh3::from_validated(g)?;
    let linear = (0..g.cells().len())
        .map(|i| mesh.fit(i, FitOrder3::Linear))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let d = independent_divergence(&mesh, sim.field(), &linear)?;
    for (i, c) in g.cells().iter().enumerate() {
        let id = c.generator.id.entity().counter() as usize;
        let s = sim.cells()[i];
        let (ref_q, ref_b, ref_c, width) = case.analytic(id, sim.time());
        let center: Vec3 = std::array::from_fn(|k| {
            c.generator.position[k] + c.centroid_offset[k] + (c.generator.winding.0[k] as f64)
        });
        row(
            label,
            [id as f64, c.volume]
                .into_iter()
                .chain(center)
                .chain(s.conserved)
                .chain(s.potential)
                .chain([s.phi])
                .chain(sim.field()[i])
                .chain([sim.primitives()[i].density, sim.primitives()[i].pressure])
                .chain(ref_q.conserved)
                .chain(ref_b)
                .chain(ref_c)
                .chain(width)
                .chain([d.cell_ls[i], d.face_mean[i], d.face_limited[i]]),
        );
    }
    Ok(())
}
fn initialize(case: Case) -> Result<PeriodicMhd3> {
    let mut sites = Vec::new();
    let mut motion = std::collections::BTreeMap::new();
    for j in 0..case.n.pow(3) {
        let id = SampleKey3::from_words(0x4d3243, j as u64, Image3::ZERO).owner;
        let idx = case.indices(j);
        let planes: [_; 3] = std::array::from_fn(|k| case.plane(k, idx[k]));
        sites.push(Generator3 {
            id,
            position: planes.map(|(x, _)| x - x.floor()),
            winding: Image3(planes.map(|(x, _)| x.floor() as i64)),
        });
        motion.insert(id, planes.map(|(_, v)| v));
    }
    let model = Model3 {
        eos: IdealGas::new(5. / 3.)?,
        mean_field: case.mean(),
        reference_velocity: case.gas_velocity(),
        field_scale: case.guide() + AMPLITUDE,
    };
    PeriodicMhd3::new(
        Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        },
        &sites,
        motion,
        model,
        |c| {
            let id = c.generator.id.entity().counter() as usize;
            let mut state = case.analytic(id, 0.).0;
            if case.field == Field::GaugeGradient {
                let center = std::array::from_fn(|k| {
                    c.generator.position[k] + c.centroid_offset[k] + c.generator.winding.0[k] as f64
                });
                state.potential = case.initial_gauge_gradient(center);
            }
            Ok(state)
        },
    )
}

#[derive(Clone, Copy)]
enum Segment<'a> {
    Full,
    OriginAudit,
    Write(usize, &'a Path),
    Resume(usize, &'a Path),
    Temporal(temporal::Method),
}

fn gauge_bulk(geometry: &ValidatedGeometry3, state: &[CellState3]) -> [f64; 6] {
    // Reconstruct velocity from the extensive momentum and mass directly.
    // Compensated sums are independent of the stage closure's primitive reduction.
    let mut total = [0.; 7];
    let mut correction = [0.; 7];
    for (cell, state) in geometry.cells().iter().zip(state) {
        let weighted: Vec3 =
            std::array::from_fn(|k| cell.volume * (state.conserved[1 + k] / state.conserved[0]));
        for (k, term) in std::iter::once(cell.volume)
            .chain(weighted)
            .chain(weighted.map(f64::abs))
            .enumerate()
        {
            let corrected = term - correction[k];
            let sum = total[k] + corrected;
            correction[k] = (sum - total[k]) - corrected;
            total[k] = sum;
        }
    }
    std::array::from_fn(|k| total[1 + k] / total[0])
}

fn origin_words(origin: AuxiliaryOrigin3) -> impl Iterator<Item = f64> {
    origin
        .position
        .into_iter()
        .chain(origin.winding.0.map(|turns| turns as f64))
}

fn gauge_origin_step(sim: &mut PeriodicMhd3, dt: f64, step: usize) -> Result<StepReport3> {
    let old = sim.origin();
    let old_bulk = gauge_bulk(sim.geometry(), sim.cells());
    let (report, predictor) = sim.step_with_predictor(dt)?;
    let predictor_bulk = gauge_bulk(sim.geometry(), &predictor.cells);
    row(
        "ORIGIN",
        [step as f64]
            .into_iter()
            .chain(origin_words(old))
            .chain(origin_words(predictor.origin))
            .chain(origin_words(sim.origin()))
            .chain(old_bulk)
            .chain(predictor_bulk),
    );
    Ok(report)
}

fn run(case: Case, steps: usize, segment: Segment<'_>) -> Result<()> {
    if let Segment::Temporal(method) = segment {
        return temporal::run(case, steps, method);
    }
    if !(1..=8192).contains(&steps) || !matches!(case.n, 3..=8 | 16 | 32) {
        return Err("expected 1..8192 steps and 3..8, 16 or 32 planes".into());
    }
    if matches!(segment, Segment::OriginAudit) && !case.field.is_gauge() {
        return Err("the auxiliary-origin audit requires a gauge fixture".into());
    }
    if let Segment::Write(j, _) | Segment::Resume(j, _) = segment {
        if !(1..steps).contains(&j) {
            return Err("checkpoint step must be inside the run".into());
        }
    }
    let dt = END / steps as f64;
    let (mut sim, start) = if let Segment::Resume(j, path) = segment {
        let (state, context) = PeriodicMhd3::read_checkpoint(path)?;
        let expected_time = (0..j).fold(0., |t, _| t + dt);
        if context != case.checkpoint_context(steps, j) || state.time() != expected_time {
            return Err("checkpoint does not match the requested benchmark and step".into());
        }
        (state, j)
    } else {
        let state = initialize(case)?;
        snapshot("INITIAL", &state, case)?;
        (state, 0)
    };
    let end = if let Segment::Write(j, _) = segment {
        j
    } else {
        steps
    };
    for j in start..end {
        let limit = sim.timestep_limit();
        let step = if matches!(segment, Segment::OriginAudit) {
            gauge_origin_step(&mut sim, dt, j)?
        } else {
            sim.step(dt)?
        };
        for (stage, report) in [step.predictor, step.corrector].into_iter().enumerate() {
            let signed: Vec3 =
                std::array::from_fn(|k| report.magnetic_transfers.iter().map(|v| v[k]).sum());
            let absolute: Vec3 =
                std::array::from_fn(|k| report.magnetic_transfers.iter().map(|v| v[k].abs()).sum());
            row(
                "STAGE",
                [
                    j as f64,
                    stage as f64,
                    sim.time(),
                    limit,
                    report.max_gcl_residual,
                    report.solve.iterations as f64,
                    report.solve.rhs_norm,
                    report.solve.true_residual,
                    report.min_density,
                    report.min_pressure,
                    report.auxiliary_intervals as f64,
                ]
                .into_iter()
                .chain(report.mean_field)
                .chain(signed)
                .chain(absolute),
            );
            if j + 1 == steps {
                for (i, (transfers, target)) in report
                    .magnetic_transfers
                    .iter()
                    .zip(&report.target_field)
                    .enumerate()
                {
                    row(
                        "CELL_LEDGER",
                        [stage as f64, i as f64]
                            .into_iter()
                            .chain(*transfers)
                            .chain(*target),
                    );
                }
            }
        }
    }
    if let Segment::Write(j, path) = segment {
        sim.write_checkpoint(path, &case.checkpoint_context(steps, j))?;
        return Ok(());
    }
    snapshot("FINAL", &sim, case)?;
    row(
        "GAUGE",
        sim.gauge_offset()
            .into_iter()
            .chain(sim.origin().position)
            .chain(sim.origin().winding.0.map(|v| v as f64)),
    );
    Ok(())
}
fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let (args,segment)=match args.len() {
        6|7 if args.last().is_some_and(|last| last == "--origin-audit") => {
            (&args[..args.len()-1], Segment::OriginAudit)
        }
        5|6 => (args.as_slice(), Segment::Full),
        7|8 if args[args.len()-2] == "--temporal" => {
            let (case, tail) = args.split_at(args.len()-2);
            (case,Segment::Temporal(temporal::Method::parse(&tail[1])?))
        }
        8|9 => {
            let (case,tail)=args.split_at(args.len()-3);
            let j=tail[1].parse()?;
            let path=Path::new(&tail[2]);
            let mode=match tail[0].as_str() {
                "--save-after"=>Segment::Write(j,path),
                "--resume-after"=>Segment::Resume(j,path),
                _=>return Err("unknown checkpoint operation".into()),
            };
            (case,mode)
        }
        _=>return Err("usage: m2c-smooth-step FIELD MOTION STEPS BOOST N [THREADS] [--save-after|--resume-after STEP FILE | --temporal heun|rk4|endpoint-v1 | --origin-audit]".into()),
    };
    let field = match args[0].as_str() {
        "uniform" => Field::Uniform,
        "advection" => Field::ForceFree,
        "stationary" => Field::StationaryHelix,
        "alfven" => Field::Alfven,
        "low-beta" => Field::LowBeta,
        "gauge-control" => Field::GaugeControl,
        "gauge-gradient" => Field::GaugeGradient,
        _ => return Err("unknown field".into()),
    };
    let motion = match args[1].as_str() {
        "fixed" => Motion::Fixed,
        "comoving" => Motion::Comoving,
        "deforming" => Motion::Deforming,
        _ => return Err("unknown motion".into()),
    };
    let boost = match args[3].as_str() {
        "0" => [0.; 3],
        "1" => [2., -1., 0.5],
        "2" => [10., 7., -3.],
        _ => return Err("unknown boost".into()),
    };
    let steps = args[2].parse()?;
    let n = args[4].parse()?;
    let threads = args.get(5).map(|s| s.parse()).transpose()?.unwrap_or(1);
    moving_mesh::parallel::with_threads(threads, || {
        run(
            Case {
                field,
                motion,
                n,
                boost,
            },
            steps,
            segment,
        )
    })??;
    Ok(())
}
