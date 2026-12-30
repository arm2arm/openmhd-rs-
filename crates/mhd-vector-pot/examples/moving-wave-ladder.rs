//! Full-period oblique waves on fixed and deforming cells with one compact
//! curl and the opt-in coarse event clock. See benchmarks/m2/deforming-ladder.
use mhd_vector_pot::{
    benchmarks::oblique3::ObliqueWave3,
    moving3::{
        CoupledMethods3, FaceReconstruction3, InductionCorrection3, MagneticReconstruction3,
        Model3, PeriodicMhd3, Result, StepReport3,
        event::{CertifiedEventLimits3, FrozenEventBranch3},
        midpoint::MeshMotionLaw3,
    },
    operators3::{independent_divergence, independent_divergences},
};
use moving_mesh::parallel::{peers, profile};
use moving_mesh::three_d::{
    Boundary3, Domain3, FaceKey3, Generator3, HalfSpaceOracle3, Image3, ValidatedGeometry3, Vec3,
    fit::{FitOrder3, SampleKey3},
    kinetic::{
        clock::DyadicClock3, contact::topology::FaceTopologyLimits3, sampled_periodic_cloud3,
    },
    operator_mesh::{CellId, OperatorMesh3},
    prescribed_motion_rates3,
    sweeps::SharedSweeps3,
};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet};
use std::f64::consts::TAU;
use std::io::Write;
use std::time::Instant;

#[path = "moving_wave_ladder/divergence.rs"]
mod divergence;
#[path = "moving_wave_ladder/gauge.rs"]
mod gauge;

const DOMAIN: Domain3 = Domain3 {
    anchor: [0.; 3],
    width: [1.; 3],
    boundary: Boundary3::Periodic,
};
/// The registered velocity of the rigid C02 meshes.
const RIGID_VELOCITY: Vec3 = [2., -1., 0.5];
/// The candidate count bounds work, not accuracy. A macro interval spans many
/// more contacts than one capped window.
const LIMITS: CertifiedEventLimits3 = CertifiedEventLimits3 {
    max_owner_images: 100_000,
    topology: FaceTopologyLimits3 {
        fraction_bits: 60,
        max_minors: 120_000,
        max_root_occurrences: 100_000,
        max_basis_checks: 50_000_000,
    },
    max_candidate_clouds: 16_384,
};

struct Case {
    wave: ObliqueWave3,
    n: usize,
    jitter: bool,
    deforming: bool,
    /// Deform on uniform intervals without locating contacts.
    sampled: bool,
    /// Take new site velocities from the computed flow in every macro interval.
    flow: bool,
    /// Joint velocity of the fluid and the mesh relative to the original
    /// frame. Rigid motion is evolved in the rest frame of the mesh.
    boost: Vec3,
    /// Size of ∇χ added to the initial potential. Zero outside the gauge check.
    gradient: f64,
    methods: CoupledMethods3,
    /// Start each projection from earlier ones.
    reuse: bool,
    /// Macro intervals per wave period. Each one has its own certified plan.
    macros: usize,
    /// At most 8: values 3 through 7 use the coarse clock and 8 the registered one.
    level: u8,
    stop: usize,
}

impl Case {
    /// End of one macro interval.
    fn end(&self, index: usize, period: f64) -> f64 {
        if index + 1 == self.macros {
            period
        } else {
            period * (index + 1) as f64 / self.macros as f64
        }
    }
}

fn usage() -> Box<dyn std::error::Error + Send + Sync> {
    "expected standing|travelling|strong|strong-standing N regular|jitter \
     fixed|rigid|deforming|sampled|flow|flow-certified limited|averages|lattice|reuse \
     MACROS LEVEL STOP THREADS CHECKPOINT [PARENT]"
        .into()
}

fn parse(args: &[String]) -> Result<Case> {
    let [
        wave,
        n,
        mesh,
        motion,
        profile,
        macros,
        level,
        stop,
        _threads,
        _output,
    ] = args
    else {
        return Err(usage());
    };
    let case = Case {
        wave: match wave.as_str() {
            "standing" => ObliqueWave3::Standing,
            "travelling" => ObliqueWave3::Travelling,
            "strong" => ObliqueWave3::Strong,
            "strong-standing" => ObliqueWave3::StrongStanding,
            _ => return Err(usage()),
        },
        n: n.parse()?,
        jitter: match mesh.as_str() {
            "regular" => false,
            "jitter" => true,
            _ => return Err(usage()),
        },
        deforming: match motion.as_str() {
            "fixed" | "rigid" => false,
            "deforming" | "sampled" | "flow" | "flow-certified" => true,
            _ => return Err(usage()),
        },
        sampled: matches!(motion.as_str(), "sampled" | "flow"),
        flow: motion.starts_with("flow"),
        boost: if motion == "rigid" {
            RIGID_VELOCITY.map(|w| -w)
        } else {
            [0.; 3]
        },
        gradient: 0.,
        reuse: profile == "reuse",
        methods: CoupledMethods3 {
            magnetic: MagneticReconstruction3::PeriodicMetricCompact,
            face: match profile.as_str() {
                "limited" => FaceReconstruction3::LimitedLinearResolvedLimiters,
                "averages" | "lattice" | "reuse" => FaceReconstruction3::CompactCellAverages,
                _ => return Err(usage()),
            },
            correction: match profile.as_str() {
                "averages" => InductionCorrection3::MeshScaledResidualOnePass,
                "lattice" | "reuse" => InductionCorrection3::MeshScaledResidualLattice,
                _ => InductionCorrection3::Screened,
            },
            ..CoupledMethods3::default()
        },
        macros: macros.parse()?,
        level: level.parse()?,
        stop: stop.parse()?,
    };
    // The registered cases use at least 3. The half step of a flow-following
    // interval has to satisfy the CFL limit too, so its intervals are shorter.
    let least = if case.flow && case.sampled { 1 } else { 3 };
    if !matches!(case.n, 8 | 16 | 32 | 64 | 128)
        || case.macros == 0
        || case.stop == 0
        || case.stop > case.macros
        || (case.boost != [0.; 3] && profile == "limited")
        || !(least..=if case.sampled { 7 } else { 8 }).contains(&case.level)
    {
        return Err(usage());
    }
    Ok(case)
}

/// sin(2πx) with reflected planes evaluated at the same reduced argument, as
/// in the registered catalogues. Unequal roundings on mirror planes would
/// open faces that no rounded cloud contains.
fn cyclic_sine(x: f64) -> f64 {
    let half = if x < 0.5 { x } else { x - 0.5 };
    let value = (TAU * half.min(0.5 - half)).sin();
    if x < 0.5 { value } else { -value }
}

/// One registered displaced coordinate, `reana/m2b_periodic_geometry.py`. The
/// SHA-256 word moves a cell centre by at most 0.15 widths, and the exact
/// rational result is rounded once.
fn displaced(n: usize, index: [usize; 3], axis: usize) -> f64 {
    let [i, j, k] = index;
    let key = format!("openmhd-m2a-jitter-sha256-v1/20261122/{n}/{i}/{j}/{k}/{axis}");
    let digest = Sha256::digest(key.as_bytes());
    let word = u64::from_be_bytes(std::array::from_fn(|b| digest[b]));
    // x n 20 2^63 = 10 (2i + 1) 2^63 + 3 (word - 2^63), then divide by 5 with
    // a sticky bit so that the conversion to f64 is the only rounding.
    let scaled = ((20 * index[axis] as u128 + 7) << 63) + 3 * u128::from(word);
    let quotient = (scaled << 48) / 5;
    let sticky = u128::from((scaled << 48) % 5 != 0);
    (quotient | sticky) as f64 * 2_f64.powi(-(48 + 2 + 63)) / n as f64
}

/// The registered C02 sites in catalogue order, regular or displaced.
fn sites(n: usize, jitter: bool) -> Vec<Generator3> {
    (0..n.pow(3))
        .map(|i| {
            let index = [i / (n * n), (i / n) % n, i % n];
            Generator3 {
                id: SampleKey3::from_words(73, i as u64, Image3::ZERO).owner,
                position: std::array::from_fn(|axis| {
                    if jitter {
                        displaced(n, index, axis)
                    } else {
                        (index[axis] as f64 + 0.5) / n as f64
                    }
                }),
                winding: Image3::ZERO,
            }
        })
        .collect()
}

fn velocities(case: &Case, sites: &[Generator3]) -> BTreeMap<CellId, Vec3> {
    let speed = |g: &Generator3| {
        std::array::from_fn(|k| {
            if case.deforming && !case.flow {
                0.05 * cyclic_sine(g.position[(k + 1) % 3])
            } else {
                0.
            }
        })
    };
    sites.iter().map(|g| (g.id, speed(g))).collect()
}

/// The model in the frame of the evolution.
fn boosted_model(case: &Case) -> Result<Model3> {
    let mut model = case.wave.model()?;
    for (reference, b) in model.reference_velocity.iter_mut().zip(case.boost) {
        *reference += b;
    }
    Ok(model)
}

fn start(case: &Case) -> Result<PeriodicMhd3> {
    let domain = DOMAIN;
    let sites = sites(case.n, case.jitter);
    let velocity = velocities(case, &sites);
    let initial = |g: &ValidatedGeometry3, owner| {
        let mut sample = case.wave.sample_boosted(g, owner, 0., case.boost)?;
        if case.gradient != 0. {
            let c = g.cell(owner)?;
            let centroid = std::array::from_fn(|k| c.generator.position[k] + c.centroid_offset[k]);
            let extra = gauge::pure_gradient(centroid);
            for (a, x) in sample.state.potential.iter_mut().zip(extra) {
                *a += case.gradient * x;
            }
        }
        Ok((sample.state, sample.mean_field))
    };
    let model = boosted_model(case)?;
    if case.methods.face == FaceReconstruction3::LimitedLinearResolvedLimiters {
        // The resolved limiters are defined on the split translated path.
        return PeriodicMhd3::from_projected_integrals_with_split_methods(
            domain,
            &sites,
            velocity,
            [0.; 3],
            model,
            case.methods,
            initial,
        );
    }
    PeriodicMhd3::from_conserved_integrals_with_projected_field(
        domain,
        &sites,
        velocity,
        model,
        case.methods,
        initial,
    )
}

/// Exact cell averages of B at one time in the frame of the evolution.
fn exact_field(g: &ValidatedGeometry3, case: &Case, time: f64) -> Result<Vec<Vec3>> {
    let samples = exact_cells(g, case, time)?;
    Ok(samples.into_iter().map(|(_, field)| field).collect())
}

/// Exact conserved integrals and averages of B. Each process samples its own
/// cells, since it may have no polygons of the others.
fn exact_cells(g: &ValidatedGeometry3, case: &Case, time: f64) -> Result<Vec<([f64; 5], Vec3)>> {
    let sample = |i| {
        let cell = g.cell_ref(i).map_err(|e| e.to_string())?;
        let exact = case.wave.sample_boosted(g, cell, time, case.boost);
        let exact = exact.map_err(|e| e.to_string())?;
        Ok((exact.state.conserved, exact.mean_field))
    };
    let shared = moving_mesh::parallel::peers::try_map_shared(
        g.cells().len(),
        sample,
        |(conserved, field), out| {
            out.extend(conserved);
            out.extend(field);
        },
        |words| Some((words.floats()?, words.floats()?)),
    );
    shared.map_err(|error: String| error.into())
}

/// Volume-weighted magnetic L1 over the amplitude, transverse gain, and the
/// raw and paired RMS divergences for the three independent operators.
fn observe(sim: &PeriodicMhd3, case: &Case, index: usize) -> Result<()> {
    let _diagnostics = profile::stage("diagnostics");
    let g = sim.geometry();
    let exact = exact_field(g, case, sim.time())?;
    profile::metric("tmp.full.exact", profile::capacity(&exact));
    let mean = case.wave.model()?.mean_field;
    let (mut l1, mut cross, mut power, mut volume) = (0., 0., 0., 0.);
    for ((cell, b), t) in g.cells().iter().zip(sim.field()).zip(&exact) {
        let v = cell.volume;
        let square: f64 = (0..3).map(|k| (b[k] - t[k]).powi(2)).sum();
        l1 += v * square.sqrt();
        cross += v
            * (0..3)
                .map(|k| (b[k] - mean[k]) * (t[k] - mean[k]))
                .sum::<f64>();
        power += v * (0..3).map(|k| (t[k] - mean[k]).powi(2)).sum::<f64>();
        volume += v;
    }
    let found = independent_divergences(g, &[sim.field(), &exact])?;
    let [measured, target] = &found[..] else {
        return Err("two divergences are required".into());
    };
    let rms = |a: &[f64], b: Option<&[f64]>| {
        let sum: f64 = g
            .cells()
            .iter()
            .enumerate()
            .map(|(i, c)| c.volume * (a[i] - b.map_or(0., |b| b[i])).powi(2))
            .sum();
        (sum / volume).sqrt()
    };
    print!(
        "STATE {index} {:.17e} {} {:.10e} {:.10e}",
        sim.time(),
        g.near().map_or(g.faces().len(), |near| near.all_faces()),
        l1 / volume / case.wave.amplitude(),
        cross / power
    );
    for (a, b) in [
        (&measured.cell_ls, &target.cell_ls),
        (&measured.face_mean, &target.face_mean),
        (&measured.face_limited, &target.face_limited),
    ] {
        print!(
            " {:.6e} {:.6e} {:.6e}",
            rms(a, None),
            rms(b, None),
            rms(a, Some(b))
        );
    }
    println!();
    if case.flow || strong(case.wave) {
        gas(sim, case, index)?;
    }
    Ok(())
}

fn strong(wave: ObliqueWave3) -> bool {
    matches!(wave, ObliqueWave3::Strong | ObliqueWave3::StrongStanding)
}

/// Volume-weighted L1 of the velocity over the wave amplitude, and of the
/// density and pressure over their uniform exact values.
fn gas(sim: &PeriodicMhd3, case: &Case, index: usize) -> Result<()> {
    let g = sim.geometry();
    let exact = exact_cells(g, case, sim.time())?;
    let (mut sums, mut volume) = ([0.; 3], 0.);
    for ((cell, q), exact) in g.cells().iter().zip(sim.primitives()).zip(&exact) {
        let v = cell.volume;
        let [mass, x, y, z, _] = exact.0;
        let speed = [x, y, z].map(|p| p / mass);
        let square: f64 = (0..3).map(|k| (q.velocity[k] - speed[k]).powi(2)).sum();
        sums[0] += v * square.sqrt() / case.wave.amplitude();
        sums[1] += v * (q.density - mass / v).abs() / (mass / v);
        sums[2] += v * (q.pressure - case.wave.pressure()).abs() / case.wave.pressure();
        volume += v;
    }
    let [velocity, density, pressure] = sums.map(|s| s / volume);
    println!("GAS {index} {velocity:.10e} {density:.10e} {pressure:.10e}");
    Ok(())
}

/// Faces that appear or vanish between the stored stages of a run. A process
/// counts those with an own left cell.
struct Faces {
    now: BTreeSet<FaceKey3>,
    born: usize,
    died: usize,
}

impl Faces {
    fn keys(sim: &PeriodicMhd3) -> BTreeSet<FaceKey3> {
        let g = sim.geometry();
        let own = peers::current().map(|p| peers::range(p.rank(), p.size(), g.cells().len()));
        let counted = |left: u32| {
            own.as_ref()
                .is_none_or(|own| own.contains(&(left as usize)))
        };
        let faces = g.faces().iter().filter(|f| counted(f.left));
        faces.map(|f| f.key).collect()
    }

    /// The numbers of births and deaths in the whole mesh.
    fn totals(&self) -> Result<[f64; 2]> {
        let own = [self.born, self.died].map(|n| n as f64);
        let Some(peers) = peers::current() else {
            return Ok(own);
        };
        let found = peers::share(&*peers, own.to_vec())?;
        Ok([0, 1].map(|k| found.iter().map(|row| row[k]).sum()))
    }

    fn new(sim: &PeriodicMhd3) -> Self {
        Self {
            now: Self::keys(sim),
            born: 0,
            died: 0,
        }
    }

    fn add(&mut self, branch: &FrozenEventBranch3<'_>) {
        let next = Self::keys(branch.state());
        self.born += next.difference(&self.now).count();
        self.died += self.now.difference(&next).count();
        self.now = next;
    }
}

#[derive(Default)]
struct Checks {
    gcl: f64,
    solve: f64,
    iterations: usize,
    density: Option<f64>,
    pressure: Option<f64>,
    /// Largest component drift of the volume mean of B from its target.
    mean: f64,
}

impl Checks {
    fn add(&mut self, report: &StepReport3, model: &Model3) -> Result<()> {
        for stage in [&report.predictor, &report.corrector] {
            self.gcl = self.gcl.max(stage.max_gcl_residual);
            self.solve = self.solve.max(stage.solve.true_residual);
            for (b, target) in stage.mean_field.iter().zip(model.mean_field) {
                self.mean = self.mean.max((b - target).abs() / model.field_scale);
            }
            self.iterations += stage.solve.iterations;
            let least = |old: Option<f64>, x: f64| Some(old.map_or(x, |y| y.min(x)));
            self.density = least(self.density, stage.min_density);
            self.pressure = least(self.pressure, stage.min_pressure);
            if !(stage.max_gcl_residual <= 1e-12
                && stage.solve.true_residual <= 1e-9
                && stage.min_density > 0.
                && stage.min_pressure > 0.)
            {
                return Err("volume, solve or positivity check failed".into());
            }
        }
        Ok(())
    }
}

fn totals(sim: &PeriodicMhd3) -> [f64; 5] {
    sim.cells().iter().fold([0.; 5], |mut sum, cell| {
        for (s, q) in sum.iter_mut().zip(cell.conserved) {
            *s += q;
        }
        sum
    })
}

fn use_owned_wave(case: &Case, sim: &PeriodicMhd3, first: usize, trace: bool) -> Result<bool> {
    let requested = std::env::var_os("OPENMHD_OWNED_WAVE").is_some_and(|s| s == "1");
    let enabled = requested
        && peers::current().is_some()
        && case.sampled
        && !case.flow
        && !trace
        && case.jitter
        && matches!(case.wave, ObliqueWave3::Standing)
        && case.methods.correction == InductionCorrection3::MeshScaledResidualLattice
        && case.stop.checked_sub(first) == Some(1)
        && !sim.has_fourier_candidate();
    if !peers::alike(&[u8::from(requested) as f64, u8::from(enabled) as f64]) {
        return Err("inconsistent owned-wave request".into());
    }
    if requested {
        if enabled {
            eprintln!("WAVE state=owned geometry=certified-cut+epoch sweeps=shared output=full");
        } else {
            eprintln!("WAVE state=reference fallback=unsupported-owned-wave-profile");
        }
    }
    Ok(enabled)
}

fn execute(
    case: &Case,
    identity: &[u8],
    output: &str,
    parent: Option<&str>,
    trace: Option<&str>,
) -> Result<()> {
    let clock = Instant::now();
    let (mut sim, first) = if let Some(path) = parent {
        let (sim, metadata) = PeriodicMhd3::from_checkpoint(&std::fs::read(path)?)?;
        let split = metadata.len().checked_sub(8).ok_or("short metadata")?;
        if &metadata[..split] != identity {
            return Err("checkpoint belongs to a different ladder case".into());
        }
        let done = u64::from_le_bytes(metadata[split..].try_into()?);
        (sim, usize::try_from(done)?)
    } else {
        (start(case)?, 0)
    };
    if case.reuse {
        sim.reuse_projections()?;
    }
    let owned = use_owned_wave(case, &sim, first, trace.is_some())?;
    println!("START {first} {:.3}", clock.elapsed().as_secs_f64());
    profile::window(1);
    if first == 0 {
        observe(&sim, case, 0)?;
    }
    let period = case.wave.period();
    let model = boosted_model(case)?;
    let before = totals(&sim);
    let mut trace = trace
        .map(|path| -> Result<_> {
            let file = std::io::BufWriter::new(std::fs::File::create(path)?);
            gauge::Trace::new(file, &sim, case)
        })
        .transpose()?;
    for index in first..case.stop {
        let mut checks = Checks::default();
        let end = case.end(index, period);
        let clock = Instant::now();
        profile::window_at(2, clock);
        let mut planning = 0.;
        let mut intervals = 0;
        let mut witnesses = 0;
        let mut step_stop = None;
        if owned {
            use mhd_vector_pot::moving3::owned::OwnedWave3;
            let macro_clock = DyadicClock3::new(sim.time(), end - sim.time(), 1.)?;
            let generation = (index as u64)
                .checked_mul(256)
                .ok_or("wave generation overflow")?;
            let mut branch = OwnedWave3::start(&sim, macro_clock, case.level, generation)?;
            drop(sim);
            planning = clock.elapsed().as_secs_f64();
            for k in 0..(1usize << case.level) {
                profile::window(3 + k);
                let step = branch
                    .advance(generation + k as u64 + 1, |trial, _| {
                        checks.add(&trial.report, &model)
                    })?
                    .ok_or("short owned branch")?;
                if profile::active() {
                    profile::metric(
                        "iterations",
                        step.report.predictor.solve.iterations
                            + step.report.corrector.solve.iterations,
                    );
                    profile::metric("endpoint", branch.time().to_bits() as usize);
                }
                drop(step);
                intervals += 1;
            }
            profile::window(11);
            let stop = Instant::now();
            profile::window_at(12, stop);
            step_stop = Some(stop);
            let _output = profile::stage("full_output");
            sim = branch.reference_for_output()?;
        } else if case.deforming {
            let macro_clock = DyadicClock3::new(sim.time(), end - sim.time(), 1.)?;
            if case.flow {
                sim = follow(&sim, case, macro_clock, index)?;
            }
            let mut faces = case.flow.then(|| Faces::new(&sim));
            let plan = if case.sampled {
                None
            } else {
                Some(sim.plan_certified_event_indexed_witnesses(macro_clock, LIMITS)?)
            };
            planning = clock.elapsed().as_secs_f64();
            witnesses = plan.as_ref().map_or(0, |p| p.witnesses().len());
            let mut branch = match &plan {
                None => sim.sampled_coarse_branch(case.level, macro_clock)?,
                Some(plan) if case.level == 8 => sim.certified_event_branch(8, plan)?,
                Some(plan) => sim.certified_coarse_branch(case.level, plan)?,
            };
            // The branch holds its own copy of all it needs. One time level less in memory.
            drop(sim);
            for k in 0.. {
                let opening = match (&trace, branch.knots().get(k..k + 2)) {
                    (Some(trace), Some(&[from, to])) => {
                        let dt = macro_clock.interval(from, to)?.step_arg;
                        Some((dt, trace.open(branch.state(), dt)?))
                    }
                    _ => None,
                };
                profile::window(3 + k);
                let Some(step) = branch.advance()? else {
                    break;
                };
                if let (Some(trace), Some((dt, opening))) = (&mut trace, opening) {
                    trace.close(opening, &branch, dt, &step.predictor)?;
                }
                checks.add(&step.report, &model)?;
                if profile::active() {
                    profile::metric(
                        "iterations",
                        step.report.predictor.solve.iterations
                            + step.report.corrector.solve.iterations,
                    );
                    profile::metric("endpoint", branch.state().time().to_bits() as usize);
                }
                if let Some(faces) = &mut faces {
                    faces.add(&branch);
                }
                intervals += 1;
            }
            sim = branch.finish()?;
            if let Some(faces) = faces {
                let [born, died] = faces.totals()?;
                println!("FACES {} {born} {died}", index + 1);
            }
        } else {
            let steps = 1usize << case.level;
            let origin = sim.time();
            for k in 1..=steps {
                let target = if k == steps {
                    end
                } else {
                    origin + (end - origin) * k as f64 / steps as f64
                };
                checks.add(&sim.step(target - sim.time())?, &model)?;
                intervals += 1;
            }
        }
        let stop = step_stop.unwrap_or_else(|| {
            let stop = Instant::now();
            profile::window_at(12, stop);
            stop
        });
        let elapsed = stop.duration_since(clock).as_secs_f64();
        println!(
            "MACRO {} {:.17e} {intervals} {witnesses} {} {:.3} {:.3} {:.3e} {:.3e} {:.6e} {:.6e}",
            index + 1,
            sim.time(),
            checks.iterations,
            planning,
            elapsed,
            checks.gcl,
            checks.solve,
            checks.density.ok_or("empty macro interval")?,
            checks.pressure.ok_or("empty macro interval")?,
        );
        observe(&sim, case, index + 1)?;
        let scales = sim.conservation_scales();
        let drift = totals(&sim)
            .iter()
            .zip(before)
            .zip(scales)
            .map(|((a, b), s)| ((a - b) / s).abs())
            .fold(0., f64::max);
        println!("BUDGET {} {drift:.3e}", index + 1);
        println!("MEAN {} {:.3e}", index + 1, checks.mean);
        if drift > 1e-10 {
            return Err("gas budget check failed".into());
        }
        profile::window(13);
        let _checkpoint = profile::stage("checkpoint");
        let mut metadata = identity.to_vec();
        metadata.extend((index as u64 + 1).to_le_bytes());
        let bytes = sim.checkpoint_bytes(&metadata)?;
        profile::metric("tmp.full.checkpoint", profile::capacity(&bytes));
        if agree(&bytes)? {
            let _writer = profile::stage("rank0_write");
            let temporary = format!("{output}.partial");
            std::fs::write(&temporary, bytes)?;
            std::fs::rename(&temporary, output)?;
        }
        std::io::stdout().flush()?;
    }
    if let Some(trace) = trace {
        trace.finish()?;
    }
    println!("END {}", case.stop);
    Ok(())
}

/// Give the sites the velocities that the flow at the middle of the interval
/// prescribes. Print the longest site path of the interval in mean cell widths.
fn follow(
    sim: &PeriodicMhd3,
    case: &Case,
    clock: DyadicClock3,
    index: usize,
) -> Result<PeriodicMhd3> {
    let law = MeshMotionLaw3::CentroidRegularized;
    let (bound, middle) = sim.with_midpoint_velocity(clock, law)?;
    if middle.max_gcl_residual > 1e-12 || middle.solve.true_residual > 1e-9 {
        return Err("volume or solve check of the half step failed".into());
    }
    let fastest = middle.frozen_velocity.values().map(|w| {
        let square: f64 = w.iter().map(|x| x * x).sum();
        square.sqrt()
    });
    let path = fastest.fold(0., f64::max) * clock.stage(clock.ticks())?.elapsed_arg;
    println!("FLOW {} {:.4}", index + 1, path * case.n as f64);
    Ok(bound)
}

/// One macro interval without a record of its steps.
fn advance(
    sim: &mut PeriodicMhd3,
    case: &Case,
    index: usize,
    period: f64,
    checks: &mut Checks,
) -> Result<()> {
    let model = boosted_model(case)?;
    let (origin, end) = (sim.time(), case.end(index, period));
    if case.flow {
        return Err("the gauge check has no flow-following mesh".into());
    }
    if case.sampled {
        let clock = DyadicClock3::new(origin, end - origin, 1.)?;
        let mut branch = sim.sampled_coarse_branch(case.level, clock)?;
        while let Some(step) = branch.advance()? {
            checks.add(&step.report, &model)?;
        }
        *sim = branch.finish()?;
    } else if case.deforming {
        return Err(usage());
    } else {
        let steps = 1usize << case.level;
        for k in 1..=steps {
            let target = origin + (end - origin) * k as f64 / steps as f64;
            let target = if k == steps { end } else { target };
            checks.add(&sim.step(target - sim.time())?, &model)?;
        }
    }
    Ok(())
}

/// Largest absolute component differences between two states at one time.
/// Print density, velocity, pressure, magnetic field and potential in order.
fn compare(paths: [&str; 2]) -> Result<()> {
    let [a, b] = paths.map(|p| -> Result<PeriodicMhd3> {
        Ok(PeriodicMhd3::from_checkpoint(&std::fs::read(p)?)?.0)
    });
    let (a, b) = (a?, b?);
    let ids = |s: &PeriodicMhd3| -> Vec<_> {
        let cells = s.geometry().cells().iter();
        cells.map(|c| c.generator.id).collect()
    };
    if a.time() != b.time() || ids(&a) != ids(&b) {
        return Err("states differ in time or owners".into());
    }
    let mut most = [0_f64; 5];
    let mut raise = |k: usize, d: f64| most[k] = most[k].max(d.abs());
    for (p, q) in a.primitives().iter().zip(b.primitives()) {
        raise(0, p.density - q.density);
        raise(2, p.pressure - q.pressure);
        for k in 0..3 {
            raise(1, p.velocity[k] - q.velocity[k]);
            raise(3, p.magnetic[k] - q.magnetic[k]);
        }
    }
    for (p, q) in a.cells().iter().zip(b.cells()) {
        for k in 0..3 {
            raise(4, p.potential[k] - q.potential[k]);
        }
    }
    let [density, velocity, pressure, field, potential] = most;
    println!(
        "DIFFERENCE {:.17e} {density:.3e} {velocity:.3e} {pressure:.3e} {field:.3e} {potential:.3e}",
        a.time()
    );
    Ok(())
}

/// Count contacts on the opening mesh without a fluid step.
fn plan([n, mesh, macros, threads]: [&str; 4]) -> Result<()> {
    let args = [
        "standing",
        n,
        mesh,
        "deforming",
        "averages",
        macros,
        "3",
        "1",
        threads,
        "-",
    ];
    let case = parse(&args.map(str::to_owned))?;
    moving_mesh::parallel::with_threads(threads.parse()?, || -> Result<()> {
        let sim = start(&case)?;
        let duration = ObliqueWave3::end_time() / case.macros as f64;
        let clock = Instant::now();
        let plan = sim
            .plan_certified_event_indexed_witnesses(DyadicClock3::new(0., duration, 1.)?, LIMITS)?;
        print!(
            "PLAN {n} {mesh} {macros} {:.2} {} {}",
            clock.elapsed().as_secs_f64(),
            plan.witnesses().len(),
            plan.candidate_clouds()
        );
        for base in 3..=7 {
            print!(" {}", plan.coarse_knots(base)?.len() - 1);
        }
        println!(" {}", plan.refinement_intervals(8)?);
        Ok(())
    })?
}

fn build(sites: &[Generator3]) -> Result<ValidatedGeometry3> {
    if let Some(product) = HalfSpaceOracle3::try_supported_product(DOMAIN, sites)? {
        return Ok(product.geometry().clone());
    }
    Ok(HalfSpaceOracle3::build_indexed_periodic(DOMAIN, sites)?)
}

/// Move the deforming mesh through a period without a fluid step, so that a
/// mesh failure shows before a long run. Evaluate the sites of every stage.
/// Build the exact cells and close their swept volumes on every stage of the
/// first macro interval and at the end of each later one.
fn path([n, mesh, macros, level, threads]: [&str; 5]) -> Result<()> {
    let args = [
        "standing", n, mesh, "sampled", "averages", macros, level, macros, threads, "-",
    ];
    let case = parse(&args.map(str::to_owned))?;
    moving_mesh::parallel::with_threads(threads.parse()?, || -> Result<()> {
        let sites = sites(case.n, case.jitter);
        let speed = velocities(&case, &sites);
        let mut mesh = build(&sites)?;
        let period = ObliqueWave3::end_time();
        let (mut time, mut worst) = (0., 0_f64);
        for index in 0..case.macros {
            let end = case.end(index, period);
            let macro_clock = DyadicClock3::new(time, end - time, 1.)?;
            let knots = macro_clock.coarse_branch(case.level, &[])?;
            let (mut next, mut since) = (None::<ValidatedGeometry3>, 0.);
            for (k, &knot) in knots.iter().enumerate().skip(1) {
                let elapsed = macro_clock.stage(knot)?.elapsed_arg;
                let sites = sampled_periodic_cloud3(&mesh, &speed, elapsed)?;
                if index > 0 && k + 1 < knots.len() {
                    continue;
                }
                let stage = build(&sites)?;
                let from = next.as_ref().unwrap_or(&mesh);
                let old = prescribed_motion_rates3(from, &speed, [0.; 3])?;
                let new = prescribed_motion_rates3(&stage, &speed, [0.; 3])?;
                let sweep = SharedSweeps3::heun(from, &old, &stage, &new, elapsed - since)?;
                worst = worst.max(sweep.max_corrected_relative_defect);
                (next, since) = (Some(stage), elapsed);
            }
            mesh = next.ok_or("empty macro interval")?;
            time = end;
            let wrapped = mesh.cells().iter();
            let wrapped = wrapped.filter(|c| c.generator.winding != Image3::ZERO);
            println!(
                "PATH {} {time:.10e} {} {} {worst:.3e}",
                index + 1,
                mesh.faces().len(),
                wrapped.count()
            );
        }
        println!("END {}", case.macros);
        Ok(())
    })?
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    run(&args)
}

/// Peers of this process hold the same state. Stop if one of them does not.
/// Return whether this process writes the output.
fn agree(state: &[u8]) -> Result<bool> {
    let Some(peers) = peers::current() else {
        return Ok(true);
    };
    let digest = Sha256::digest(state);
    let words: Vec<_> = digest.iter().map(|&b| f64::from(b)).collect();
    let others = |r: usize| r != peers.rank();
    let out = |r| if others(r) { words.clone() } else { Vec::new() };
    let counts = |r| if others(r) { words.len() } else { 0 };
    let size = peers.size();
    let found = peers.exchange(
        (0..size).map(out).collect(),
        &(0..size).map(counts).collect::<Vec<_>>(),
    )?;
    if found.iter().any(|row| !row.is_empty() && *row != words) {
        return Err("processes hold different states".into());
    }
    Ok(peers.rank() == 0)
}

pub fn run(args: &[String]) -> Result<()> {
    match args.first().map(String::as_str) {
        Some("gauge") => return gauge::run(&args[1..]),
        Some("gauge-series") => return gauge::series(&args[1..]),
        Some("divergence") => return divergence::stored(&args[1..]),
        Some("static") => return divergence::exact_potential(&args[1..]),
        _ => {}
    }
    if let [mode, n, mesh, macros, level, threads] = args
        && mode == "path"
    {
        return path([n, mesh, macros, level, threads]);
    }
    if let [mode, n, mesh, macros, threads] = args
        && mode == "plan"
    {
        return plan([n, mesh, macros, threads]);
    }
    if let [mode, a, b] = args {
        if mode == "compare" {
            return compare([a, b]);
        }
        if mode == "gap" {
            return gauge::gap([a, b]);
        }
    }
    let (own, parent) = match args.len() {
        10 => (args, None),
        11 => (&args[..10], Some(args[10].as_str())),
        _ => return Err(usage()),
    };
    let case = parse(own)?;
    // The stopping point, thread count and paths may change across a restart.
    let identity = own[..7].join(" ").into_bytes();
    println!("LADDER {}", own[..9].join(" "));
    moving_mesh::parallel::with_threads(own[8].parse()?, || {
        execute(&case, &identity, &own[9], parent, None)
    })?
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn jitter_stays_inside_its_bound_and_is_reproducible() {
        for n in [8, 16] {
            let (base, moved) = (sites(n, false), sites(n, true));
            assert_eq!(base.len(), n.pow(3));
            for (a, b) in base.iter().zip(&moved) {
                assert_eq!(a.id, b.id);
                for k in 0..3 {
                    assert!((a.position[k] - b.position[k]).abs() <= 0.1501 / n as f64);
                }
            }
            assert!(
                base.iter()
                    .zip(&moved)
                    .any(|(a, b)| a.position != b.position)
            );
        }
    }

    #[test]
    fn jitter_matches_the_registered_catalogue_words() {
        // Printed by generators(n, True) in reana/m2b_periodic_geometry.py.
        for (n, i, words) in [
            (
                8,
                0,
                [
                    0x3fa9_6be9_5864_6e29,
                    0x3fa8_5632_610b_21e7,
                    0x3fa9_4db9_c59c_a00e,
                ],
            ),
            (
                8,
                301,
                [
                    0x3fe2_3583_3498_2ba9,
                    0x3fe6_7dd3_c1d1_1999,
                    0x3fe6_2b50_a522_092a,
                ],
            ),
            (
                16,
                4095,
                [
                    0x3fee_cb86_afc1_c067,
                    0x3fee_e9ad_10cd_6579,
                    0x3fee_b778_425a_1275,
                ],
            ),
            (
                64,
                123456,
                [
                    0x3fde_910b_a4fc_2ffd,
                    0x3fc3_0b90_1eef_180a,
                    0x3f76_934a_eda1_005a,
                ],
            ),
        ] {
            assert_eq!(sites(n, true)[i].position.map(f64::to_bits), words);
        }
    }

    #[test]
    fn mirror_planes_have_exactly_opposite_shear() {
        for n in [8, 16, 32, 64] {
            let x = |i: usize| (i as f64 + 0.5) / n as f64;
            for i in 0..n {
                assert_eq!(cyclic_sine(x(i)), -cyclic_sine(x(n - 1 - i)));
                assert_eq!(cyclic_sine(x(i)), -cyclic_sine(x((i + n / 2) % n)));
                assert!((cyclic_sine(x(i)) - (TAU * x(i)).sin()).abs() < 1e-15);
            }
        }
    }

    #[test]
    fn selections_outside_the_ladder_are_rejected() {
        let good = "standing 8 regular deforming limited 16 3 2 4 state.bin";
        let words = |s: &str| s.split(' ').map(str::to_owned).collect::<Vec<_>>();
        assert!(parse(&words(good)).is_ok());
        for bad in [
            "standing 12 regular deforming limited 16 3 2 4 state.bin",
            "standing 8 regular deforming limited 16 2 2 4 state.bin",
            "standing 8 regular deforming limited 16 3 17 4 state.bin",
            "standing 8 regular rigid limited 16 3 2 4 state.bin",
            "standing 8 regular shaken averages 16 3 2 4 state.bin",
            "standing 8 regular sampled averages 16 8 2 4 state.bin",
        ] {
            assert!(parse(&words(bad)).is_err());
        }
    }
}
