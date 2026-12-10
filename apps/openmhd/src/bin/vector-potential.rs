//! Run the paper-global-v2 2.5D operator/coupling packet (not the full M1 matrix).
use mhd_core::RiemannSolver;
use mhd_vector_pot::benchmarks::{
    alfven_initial, brio_initial, loop_amplitude, loop_initial, vortex_initial,
};
use mhd_vector_pot::diagnostics::{Diagnostics, Divergence, Norms};
use mhd_vector_pot::dual_energy::DualEnergy;
use mhd_vector_pot::general::{Config, Initial, Motion, Profile, Simulation, StepControl};
use mhd_vector_pot::operators::PotentialLimiter;
use moving_mesh::Mesh;
use std::{f64::consts::TAU, fmt::Write as _, fs, path::PathBuf};
#[path = "vector-potential/restart.rs"]
mod restart;

fn projection_metadata(summary: &str, shift: Option<f64>) -> String {
    let Some(shift) = shift else {
        return summary.to_owned();
    };
    // Preserve the historical unscreened encoding byte for byte.
    let encoded = if shift == 1e-8 {
        "1e-8".to_owned()
    } else {
        shift.to_string()
    };
    summary.replacen(
        "{\n",
        &format!("{{\n\"projection_solver\":\"cached-cholesky-pcg\",\"projection_preconditioner_shift\":{encoded},\n"),
        1,
    )
}

/// Cells whose A-advection gradient differs from the unlimited one in any component.
fn limiter_active_cells(sim: &Simulation) -> Result<usize, String> {
    let fit = sim.magnetic_fit()?;
    Ok(fit
        .raw
        .iter()
        .zip(&fit.limited)
        .filter(|(raw, limited)| raw != limited)
        .count())
}

fn shock_faces(sim: &Simulation, pressure_blend: bool) -> Result<String, String> {
    let mut csv = String::from(
        "face,left,right,x,y,nx,ny,theta,method,mass_new,mass_hlld,momx_new,momx_hlld,momy_new,momy_hlld,momz_new,momz_hlld,energy_new,energy_hlld\n",
    );
    if pressure_blend {
        csv = csv.replace(",theta,", ",omega,");
    }
    for r in sim.frozen_shock_faces()? {
        let f = &sim.state().mesh.faces[r.face];
        write!(
            csv,
            "{},{},{},{:.17e},{:.17e},{:.17e},{:.17e},{:.17e},{:?}",
            r.face,
            f.left,
            f.right,
            f.centroid[0],
            f.centroid[1],
            f.normal[0],
            f.normal[1],
            r.factor,
            r.method
        )
        .unwrap();
        for k in 0..5 {
            write!(csv, ",{:.17e},{:.17e}", r.corrected[k], r.historical[k]).unwrap();
        }
        csv.push('\n');
    }
    Ok(csv)
}

fn trace_energy(sim: &Simulation, stream: &mut impl std::io::Write) -> Result<(), String> {
    for (i, r) in sim.energy_rates()?.iter().enumerate() {
        let c = &sim.state().mesh.cells[i];
        writeln!(stream, "{i},{:.17e},{:.17e},{:.17e},{:.17e},{:.17e},{:.17e},{:.17e},{:.17e},{:.17e},{:.17e},{:.17e}",
            sim.time(), c.centroid[0], c.centroid[1], r.thermal, r.kinetic, r.magnetic,
            r.total_rate, r.kinetic_rate, r.magnetic_rate, r.magnetic_rate_fv, r.pressure_rate)
            .map_err(|e| e.to_string())?;
    }
    stream.flush().map_err(|e| e.to_string())
}

fn trace_diagnostics(sim: &Simulation, stream: &mut impl std::io::Write) -> Result<(), String> {
    let d = sim.diagnostics()?;
    writeln!(
        stream,
        "{:.17e},{:.17e},{:.17e},{:.17e},{:.17e},{:.17e},{:.17e},{:.17e}",
        sim.time(),
        d.min_density,
        d.min_pressure,
        d.normalized_budget
            .iter()
            .map(|v| v.abs())
            .fold(0., f64::max),
        d.magnetic_energy,
        d.divergence_ls.dimensional.rms,
        d.divergence_face.dimensional.rms,
        d.divergence_limited_face.dimensional.rms
    )
    .map_err(|e| e.to_string())
}

fn frozen_rates(sim: &Simulation) -> Result<String, String> {
    let mut csv = String::from("id,time");
    for group in ["fluid", "fluid_x", "fluid_y"] {
        for field in ["rho", "mx", "my", "mz", "energy"] {
            write!(&mut csv, ",{group}_{field}").map_err(|e| e.to_string())?;
        }
    }
    for group in [
        "curl",
        "fv",
        "unprojected",
        "potential",
        "potential_unprojected",
    ] {
        for field in ["x", "y", "z"] {
            write!(&mut csv, ",{group}_{field}").map_err(|e| e.to_string())?;
        }
    }
    csv.push('\n');
    for (i, r) in sim.frozen_rates()?.iter().enumerate() {
        write!(&mut csv, "{i},{:.17e}", sim.time()).map_err(|e| e.to_string())?;
        for value in r
            .fluid
            .iter()
            .chain(&r.fluid_faces_x)
            .chain(&r.fluid_faces_y)
            .chain(&r.magnetic_curl)
            .chain(&r.magnetic_fv)
            .chain(&r.magnetic_unprojected)
            .chain(&r.potential)
            .chain(&r.potential_unprojected)
        {
            write!(&mut csv, ",{value:.17e}").map_err(|e| e.to_string())?;
        }
        csv.push('\n');
    }
    Ok(csv)
}

fn norms(n: Norms) -> String {
    format!(
        "{{\"mean\":{:.17e},\"rms\":{:.17e},\"max\":{:.17e}}}",
        n.mean, n.rms, n.max
    )
}
fn array<const N: usize>(a: [f64; N]) -> String {
    format!(
        "[{}]",
        a.iter()
            .map(|x| format!("{x:.17e}"))
            .collect::<Vec<_>>()
            .join(",")
    )
}
fn divergence(d: &Divergence) -> String {
    format!(
        "{{\"dimensional\":{},\"dimensionless\":{}}}",
        norms(d.dimensional),
        norms(d.dimensionless)
    )
}
fn diagnostic(d: &Diagnostics) -> String {
    format!(
        "{{\"neighbour_condition\":{:.17e},\"face_condition\":{:.17e},\"totals\":{},\"normalized_budget\":{},\"budget_scales\":{},\"rho_min\":{:.17e},\"rho_max\":{:.17e},\"p_min\":{:.17e},\"p_max\":{:.17e},\"magnetic_energy\":{:.17e},\"mean_B\":{},\"mean_B_drift\":{},\"div_B_ls\":{},\"div_B_face\":{},\"div_B_limited\":{},\"div_A\":{},\"phi\":{}}}",
        d.neighbour_condition,
        d.face_condition,
        array(d.totals),
        array(d.normalized_budget),
        array(d.budget_scales),
        d.min_density,
        d.max_density,
        d.min_pressure,
        d.max_pressure,
        d.magnetic_energy,
        array(d.mean_magnetic),
        array(d.mean_magnetic_drift),
        divergence(&d.divergence_ls),
        divergence(&d.divergence_face),
        divergence(&d.divergence_limited_face),
        norms(d.divergence_a),
        norms(d.phi)
    )
}
fn snapshot(sim: &Simulation) -> Result<String, String> {
    let mut csv = String::from(
        "id,time,x,y,volume,rho,p,vx,vy,vz,bx,by,bz,ax,ay,az,phi,energy,div_a,div_b_ls,div_b_face,div_b_limited,reduced_ax,reduced_ay,reduced_az\n",
    );
    let state = sim.state();
    let total_potential = sim.total_potential();
    let q = sim.primitives()?;
    let fit = sim.magnetic_fit()?;
    let d = sim.diagnostics()?;
    for (i, c) in state.mesh.cells.iter().enumerate() {
        write!(&mut csv, "{i}").map_err(|e| e.to_string())?;
        let values = [
            sim.time(),
            c.centroid[0].rem_euclid(state.mesh.lengths[0]),
            c.centroid[1].rem_euclid(state.mesh.lengths[1]),
            c.volume,
            q[i].density,
            q[i].pressure,
            q[i].velocity[0],
            q[i].velocity[1],
            q[i].velocity[2],
            q[i].magnetic[0],
            q[i].magnetic[1],
            q[i].magnetic[2],
            total_potential[i][0],
            total_potential[i][1],
            total_potential[i][2],
            state.phi[i],
            state.conserved[i][4] / c.volume,
            fit.divergence_a[i],
            d.divergence_ls.values[i],
            d.divergence_face.values[i],
            d.divergence_limited_face.values[i],
            state.potential[i][0],
            state.potential[i][1],
            state.potential[i][2],
        ];
        for value in values {
            write!(&mut csv, ",{value:.17e}").map_err(|e| e.to_string())?;
        }
        csv.push('\n');
    }
    Ok(csv)
}
/// Oriented cell half-planes in each cell's local periodic image.
fn geometry(sim: &Simulation) -> Result<String, String> {
    let mesh = &sim.state().mesh;
    let mut cells = Vec::with_capacity(mesh.cells.len());
    for (i, cell) in mesh.cells.iter().enumerate() {
        let planes: Vec<_> = cell
            .faces
            .iter()
            .map(|&(f, sign)| {
                let face = &mesh.faces[f];
                let d = mesh.displacement(face, i);
                array([
                    sign * face.normal[0],
                    sign * face.normal[1],
                    cell.centroid[0] + d[0],
                    cell.centroid[1] + d[1],
                ])
            })
            .collect();
        cells.push(format!(
            "{{\"id\":{i},\"centroid\":{},\"generator\":{},\"volume\":{:.17e},\"planes\":[{}]}}",
            array(cell.centroid),
            array(mesh.generators[i]),
            cell.volume,
            planes.join(",")
        ));
    }
    Ok(format!(
        "{{\"time\":{:.17e},\"lengths\":{},\"cells\":[{}]}}\n",
        sim.time(),
        array(mesh.lengths),
        cells.join(",")
    ))
}
/// Periodic Voronoi polygons of the final mesh (arm2arm/M0 output).
fn polygons(mesh: &Mesh) -> Result<String, String> {
    let mut csv = String::from("id,vertex,x,y\n");
    for i in 0..mesh.cells.len() {
        for (j, point) in mesh.polygon(i)?.iter().enumerate() {
            writeln!(&mut csv, "{i},{j},{:.17e},{:.17e}", point[0], point[1])
                .map_err(|e| e.to_string())?;
        }
    }
    Ok(csv)
}
const DUAL_STAGE_HEADER: &str = "step,time,stage,entropy_cells,shocked_cells,pre_shock_cells,entropy_shocked_cells,entropy_pre_shock_cells,cold_cells,invalid_entropy,shock_faces,injected,injected_total";
const DUAL_CELL_HEADER: &str = "step,time,stage,id,x,y,shocked,pre_shock";

/// Accepted-step counts of the dual-energy switch (both Heun closures).
#[derive(Default)]
struct DualReport {
    closures: usize,
    entropy: usize,
    shocked: usize,
    pre_shock: usize,
    entropy_shocked: usize,
    entropy_pre_shock: usize,
    cold: usize,
    invalid: usize,
    first_entropy_time: Option<f64>,
}

impl DualReport {
    fn record(
        &mut self,
        sim: &Simulation,
        stages: &mut impl std::io::Write,
        cells: &mut impl std::io::Write,
    ) -> Result<(), String> {
        let last = sim
            .dual_last_step()
            .ok_or("dual-energy observer without a recorded step")?;
        let step = sim.counters().steps;
        let time = sim.time();
        let mesh = &sim.state().mesh;
        for (k, stage) in last.iter().enumerate() {
            let count = |flags: &[bool]| flags.iter().filter(|&&x| x).count();
            let both = |flags: &[bool]| {
                stage
                    .entropy_branch
                    .iter()
                    .zip(flags)
                    .filter(|(e, f)| **e && **f)
                    .count()
            };
            let entropy = count(&stage.entropy_branch);
            let row = [
                entropy,
                count(&stage.shocked),
                count(&stage.pre_shock),
                both(&stage.shocked),
                both(&stage.pre_shock),
                count(&stage.cold),
                stage.invalid_entropy,
                stage.shock_faces,
            ];
            self.closures += 1;
            self.entropy += row[0];
            self.shocked += row[1];
            self.pre_shock += row[2];
            self.entropy_shocked += row[3];
            self.entropy_pre_shock += row[4];
            self.cold += row[5];
            self.invalid += row[6];
            if entropy > 0 && self.first_entropy_time.is_none() {
                self.first_entropy_time = Some(time);
            }
            write!(stages, "{step},{time:.17e},{k}").map_err(|e| e.to_string())?;
            for value in row {
                write!(stages, ",{value}").map_err(|e| e.to_string())?;
            }
            writeln!(
                stages,
                ",{:.17e},{:.17e}",
                stage.injected,
                sim.injected_energy()
            )
            .map_err(|e| e.to_string())?;
            for (i, _) in stage.entropy_branch.iter().enumerate().filter(|(_, e)| **e) {
                let c = &mesh.cells[i].centroid;
                writeln!(
                    cells,
                    "{step},{time:.17e},{k},{i},{:.17e},{:.17e},{},{}",
                    c[0].rem_euclid(mesh.lengths[0]),
                    c[1].rem_euclid(mesh.lengths[1]),
                    u8::from(stage.shocked[i]),
                    u8::from(stage.pre_shock[i]),
                )
                .map_err(|e| e.to_string())?;
            }
        }
        Ok(())
    }

    fn json(&self) -> String {
        format!(
            "\"closures\":{},\"entropy_cell_closures\":{},\"shocked_cell_closures\":{},\"pre_shock_cell_closures\":{},\"entropy_shocked_cell_closures\":{},\"entropy_pre_shock_cell_closures\":{},\"cold_cell_closures\":{},\"invalid_entropy_closures\":{},\"first_entropy_time\":{}",
            self.closures,
            self.entropy,
            self.shocked,
            self.pre_shock,
            self.entropy_shocked,
            self.entropy_pre_shock,
            self.cold,
            self.invalid,
            self.first_entropy_time
                .map_or("null".into(), |t| format!("{t:.17e}")),
        )
    }
}

fn run() -> Result<(), String> {
    // Restart options are separate from the physical configuration, which a
    // resumed run restores from its checkpoint (ported from arm2arm/M0).
    let options = restart::Options::parse()?;
    let loaded = options
        .resume
        .as_ref()
        .map(|path| Simulation::read_checkpoint(path))
        .transpose()?;
    let mut context = loaded
        .as_ref()
        .map(|(sim, data)| restart::Context::decode(data, sim))
        .transpose()?;
    let original_arguments = context
        .as_ref()
        .map_or_else(|| options.physical.clone(), |c| c.arguments.clone());
    let mut mesh_cache: Option<PathBuf> = None;
    let mut mesh_only = false;
    let mut case = String::from("smooth");
    let mut profile = Profile::PaperGlobalV2;
    let mut parallel_velocity: f64 = 0.;
    let mut n = 8usize;
    let mut threads = 1usize;
    let mut jitter = 0.;
    let mut ny_override: Option<usize> = None;
    let mut column_jitter = false;
    let mut time = 0.02;
    let mut max_dt = f64::INFINITY;
    let mut checkpoints: Vec<f64> = Vec::new();
    let mut boost = [0.; 3];
    let mut mean_override = [None; 3];
    let mut mesh_velocity = [0.; 2];
    let mut motion = String::from("fixed");
    let mut limited = true;
    let mut potential_limiter: Option<PotentialLimiter> = None;
    let mut energy_trace = false;
    let mut accelerated_projection = false;
    let mut projection_screening = 0.;
    let mut trial_step_fraction = 1.;
    let mut riemann_solver = RiemannSolver::Hlld;
    let mut diagnostic_trace = false;
    let mut snapshot_stride: Option<std::num::NonZeroUsize> = None;
    let mut rate_trace = false;
    let mut dual_energy = false;
    let output = options.output.clone().unwrap_or_else(|| {
        options
            .resume
            .as_ref()
            .and_then(|p| p.parent())
            .map(|p| {
                if p.as_os_str().is_empty() {
                    std::path::Path::new(".")
                } else {
                    p
                }
            })
            .map_or_else(
                || PathBuf::from("results/vector_potential_single"),
                PathBuf::from,
            )
    });
    let mut args = original_arguments.clone().into_iter();
    while let Some(arg) = args.next() {
        if arg == "--help" {
            println!(
                "--riemann hll is an opt-in two-wave diagnostic for bulk-frame-heun-quadratic-v1; default hlld is unchanged."
            );
            println!(
                "--trace-frozen-rates adds read-only fluid face-group and magnetic rate CSVs at the initial/final and stride snapshots; fixed/rigid motion only."
            );
            println!(
                "--snapshot-stride N writes accepted-state snapshots on step 1 and every N steps, without adding time landing points (N must be positive)."
            );
            println!(
                "--trial-step-fraction S in (0,1] is an opt-in measurement option: the first trial of each step is S times the bound instead of the bound, and a rejected trial is still halved. The default 1 is the historical controller; any other value changes every result."
            );
            println!(
                "--potential-limiter neighbour-extrema|smooth-extrema|none selects only the limiter of the A gradients used for face advection; without it the historical coupling to --unlimited is unchanged. smooth-extrema is an opt-in engineering variant and none a smooth-wave diagnostic (docs/M1_STANDING_WAVE_PLAN.md)."
            );
            println!(
                "vector-potential --profile paper-global-v2|paper-state-emf-v1|bulk-frame-v1|bulk-frame-signal-v1|bulk-frame-heun-v1|bulk-frame-heun-spline-v1|bulk-frame-heun-projected-v1|bulk-frame-heun-quadratic-v1 --case uniform|curl|gauge|smooth|deform|alfven|loop|brio-wu|orszag-tang --riemann hlld|hll|hlld-shock|hlld-pressure --n N --ny NY --threads 1..256 --jitter J --jitter-mode planar|columns --time T --dt DT --checkpoint T (repeatable)\n  --motion fixed|rigid|fluid|prescribed --mesh-x WX --mesh-y WY\n  --boost-x VX --boost-y VY --boost-z VZ --mean-bx BX --mean-by BY --mean-bz BZ --parallel-velocity V --unlimited --accelerated-projection --projection-screening K --trace-energy --trace-diagnostics --output DIR\nOutputs initial.csv, final.csv and summary.json; f64, periodic, mu0=1. Unit square/gamma=5/3 except Brio: [0,2]x[0,0.125], gamma=2. --ny defaults to 4 for Brio and N otherwise; --jitter-mode columns displaces whole columns along x only (y-invariant rectangles), planar is the registered 2D jitter. --projection-screening K>=0 damps the projected-rate correction (0, the default, is the exact projection). --trace-energy records accepted-state energy rates for fixed/rigid motion. --trace-diagnostics records accepted-step positivity, budget, magnetic energy and three divergence histories."
            );
            println!(
                "arm2arm/M0 (2026-11-05) explicit experiments: --profile bulk-frame-hll-v1|bulk-frame-hll-quadratic-v1|bulk-frame-hll-consistent-v1|bulk-frame-hll-matched-v1|bulk-frame-hll-compact-v1|bulk-frame-hll-projected-v1 and --case brio|vortex (the same setups as brio-wu|orszag-tang, with --ny defaulting to N). These names add polygons.csv and the quadratic_condition, nx, ny, lengths and signal-travel summary fields. --nx is --n. --mesh-cache FILE stores or reuses the exact initial lattice mesh; --mesh-only stops after writing it."
            );
            println!(
                "--dual-energy-v1 opts into the dual-energy-entropy-v1 switch (docs/DUAL_ENERGY.md): Heun profiles, fresh serial runs only; adds dual_energy.csv, dual_energy_cells.csv and the summary dual_energy block. Without it every output is unchanged."
            );
            println!(
                "Restart: --checkpoint-steps N [--restart-out FILE] writes full accepted-step state (default DIR/restart.chk).\n  --resume FILE [--output DIR] resumes the saved configuration and target schedule.\n  --stop-after-steps N saves and stops cleanly at accepted step N (requires checkpointing).\n  --checkpoint T remains an analysis CSV time; it is not a restart file.\n  Restart covers paper-global-v2, bulk-frame-v1 and the arm2arm/M0 profiles with default options; other configurations are refused."
            );
            return Ok(());
        }
        if arg == "--unlimited" {
            limited = false;
            continue;
        }
        if arg == "--mesh-only" {
            mesh_only = true;
            continue;
        }
        if arg == "--accelerated-projection" {
            accelerated_projection = true;
            continue;
        }
        if arg == "--trace-energy" {
            energy_trace = true;
            continue;
        }
        if arg == "--trace-diagnostics" {
            diagnostic_trace = true;
            continue;
        }
        if arg == "--trace-frozen-rates" {
            rate_trace = true;
            continue;
        }
        if arg == "--dual-energy-v1" {
            dual_energy = true;
            continue;
        }
        let value = args
            .next()
            .ok_or_else(|| format!("missing value for {arg}"))?;
        let number = || {
            value
                .parse::<f64>()
                .map_err(|_| format!("invalid number for {arg}"))
        };
        match arg.as_str() {
            "--mesh-cache" => mesh_cache = Some(PathBuf::from(value)),
            "--case" => case = value,
            "--profile" => {
                profile = match value.as_str() {
                    "paper-global-v2" => Profile::PaperGlobalV2,
                    "paper-state-emf-v1" => Profile::PaperStateEmfV1,
                    "bulk-frame-v1" => Profile::BulkFrameV1,
                    "bulk-frame-signal-v1" => Profile::BulkFrameSignalV1,
                    "bulk-frame-heun-v1" => Profile::BulkFrameHeunV1,
                    "bulk-frame-heun-spline-v1" => Profile::BulkFrameHeunSplineV1,
                    "bulk-frame-heun-projected-v1" => Profile::BulkFrameHeunProjectedV1,
                    "bulk-frame-heun-quadratic-v1" => Profile::BulkFrameHeunQuadraticV1,
                    "bulk-frame-hll-v1" => Profile::BulkFrameHllV1,
                    "bulk-frame-hll-quadratic-v1" => Profile::BulkFrameHllQuadraticV1,
                    "bulk-frame-hll-consistent-v1" => Profile::BulkFrameHllConsistentV1,
                    "bulk-frame-hll-matched-v1" => Profile::BulkFrameHllMatchedV1,
                    "bulk-frame-hll-compact-v1" => Profile::BulkFrameHllCompactV1,
                    "bulk-frame-hll-projected-v1" => Profile::BulkFrameHllProjectedV1,
                    _ => return Err("unknown profile".into()),
                }
            }
            "--parallel-velocity" => parallel_velocity = number()?,
            "--n" | "--nx" => n = value.parse().map_err(|_| "invalid n")?,
            "--threads" => threads = value.parse().map_err(|_| "invalid threads")?,
            "--jitter" => jitter = number()?,
            "--projection-screening" => projection_screening = number()?,
            "--trial-step-fraction" => trial_step_fraction = number()?,
            "--potential-limiter" => {
                potential_limiter = Some(match value.as_str() {
                    "neighbour-extrema" => PotentialLimiter::NeighbourExtrema,
                    "smooth-extrema" => PotentialLimiter::SmoothExtrema,
                    "none" => PotentialLimiter::Unlimited,
                    _ => return Err("unknown potential limiter".into()),
                })
            }
            "--riemann" => {
                riemann_solver = match value.as_str() {
                    "hlld" => RiemannSolver::Hlld,
                    "hll" => RiemannSolver::Hll,
                    "hlld-shock" => RiemannSolver::HlldShock,
                    "hlld-pressure" => RiemannSolver::HlldPressure,
                    _ => return Err("unknown Riemann solver".into()),
                }
            }
            "--ny" => ny_override = Some(value.parse().map_err(|_| "invalid ny")?),
            "--jitter-mode" => {
                column_jitter = match value.as_str() {
                    "planar" => false,
                    "columns" => true,
                    _ => return Err("unknown jitter mode".into()),
                }
            }
            "--time" => time = number()?,
            "--checkpoint" => checkpoints.push(number()?),
            "--snapshot-stride" => {
                snapshot_stride = Some(
                    value
                        .parse()
                        .map_err(|_| "invalid positive snapshot stride")?,
                );
            }
            "--dt" => max_dt = number()?,
            "--motion" => motion = value,
            "--mesh-x" => mesh_velocity[0] = number()?,
            "--mesh-y" => mesh_velocity[1] = number()?,
            "--boost-x" => boost[0] = number()?,
            "--boost-y" => boost[1] = number()?,
            "--boost-z" => boost[2] = number()?,
            "--mean-bx" => mean_override[0] = Some(number()?),
            "--mean-by" => mean_override[1] = Some(number()?),
            "--mean-bz" => mean_override[2] = Some(number()?),
            _ => return Err(format!("unknown argument {arg}")),
        }
    }
    if ![
        "uniform",
        "curl",
        "gauge",
        "smooth",
        "deform",
        "alfven",
        "loop",
        "brio-wu",
        "orszag-tang",
        "brio",
        "vortex",
    ]
    .contains(&case.as_str())
    {
        return Err("unknown case".into());
    }
    if !parallel_velocity.is_finite()
        || !time.is_finite()
        || time < 0.
        || checkpoints
            .iter()
            .any(|t| !t.is_finite() || *t <= 0. || *t > time)
        || !boost.iter().chain(&mesh_velocity).all(|x| x.is_finite())
    {
        return Err("nonfinite/negative run parameter".into());
    }
    let mut output_names = std::collections::BTreeSet::new();
    for &target in &checkpoints {
        if target != time && !output_names.insert(format!("checkpoint_{target:.8}.csv")) {
            return Err("analysis checkpoint times collide at the eight-decimal output filename precision; choose separated times".into());
        }
    }
    // The arm2arm/M0 names of the Brio-Wu and Orszag-Tang setups keep that
    // line's defaults and outputs; main's names keep theirs byte for byte.
    let brio = case == "brio-wu" || case == "brio";
    let vortex = case == "orszag-tang" || case == "vortex";
    let m0_outputs = profile.is_m0() || case == "brio" || case == "vortex";
    if column_jitter && (m0_outputs || mesh_cache.is_some()) {
        return Err(
            "--jitter-mode columns is not available with --mesh-cache or the arm2arm/M0 names"
                .into(),
        );
    }
    if context
        .as_ref()
        .is_some_and(|c| c.final_time.to_bits() != time.to_bits())
    {
        return Err("restart driver final target mismatch".into());
    }
    let every = options
        .every
        .unwrap_or_else(|| context.as_ref().map_or(0, |c| c.every));
    let restartable = every > 0 || options.destination.is_some() || options.resume.is_some();
    if options.stop_after.is_some() && !restartable {
        return Err("--stop-after-steps requires --checkpoint-steps or --restart-out".into());
    }
    if restartable && (energy_trace || diagnostic_trace || rate_trace || snapshot_stride.is_some())
    {
        return Err("restart options do not support --trace-energy, --trace-diagnostics, --trace-frozen-rates or --snapshot-stride".into());
    }
    if restartable && dual_energy {
        return Err(
            "--dual-energy-v1 states have no checkpoint format; run without restart options".into(),
        );
    }
    moving_mesh::parallel::with_threads(threads, || {
        let started = std::time::Instant::now();
        let default_ny = if case == "brio-wu" { 4 } else { n };
        let ny = ny_override.unwrap_or(default_ny);
        let lengths = if brio { [2., 0.125] } else { [1.; 2] };
        let (mut sim, mesh_seconds, initialization_seconds) = if let Some((sim, _)) = loaded {
            (sim, 0., 0.)
        } else {
            let mesh = if let Some(path) = &mesh_cache {
                if path.exists() {
                    Mesh::decode_lattice(
                        &fs::read_to_string(path).map_err(|e| e.to_string())?,
                        n,
                        ny,
                        lengths,
                        jitter,
                    )?
                } else {
                    let m = Mesh::lattice(n, ny, lengths, jitter)?;
                    let temporary = path.with_extension(format!("tmp-{}", std::process::id()));
                    fs::write(&temporary, m.encode()?).map_err(|e| e.to_string())?;
                    fs::rename(&temporary, path).map_err(|e| e.to_string())?;
                    m
                }
            } else if column_jitter {
                Mesh::lattice_columns(n, ny, lengths, jitter)?
            } else {
                Mesh::lattice(n, ny, lengths, jitter)?
            };
            let mesh_seconds = started.elapsed().as_secs_f64();
            println!("mesh ready: N={n}, threads={threads}, {mesh_seconds:.3} s");
            if mesh_only {
                if mesh_cache.is_none() {
                    return Err("--mesh-only requires --mesh-cache".into());
                }
                return Ok(());
            }
            let initialized = std::time::Instant::now();
            let generator_motion = match motion.as_str() {
                "fixed" => Motion::Fixed,
                "rigid" => Motion::Rigid(mesh_velocity),
                "fluid" => Motion::Fluid,
                "prescribed" => Motion::Prescribed(
                    mesh.generators
                        .iter()
                        .map(|x| [0.1 * (TAU * x[1]).sin(), 0.1 * (TAU * x[0]).cos()])
                        .collect(),
                ),
                _ => return Err("unknown motion".into()),
            };
            let mut mean = if case == "uniform" || case == "deform" {
                [0.3, 0.2, 0.1]
            } else if case == "alfven" {
                [1., 0., 0.]
            } else if brio {
                [0.75, 0., 0.]
            } else {
                [0.; 3]
            };
            for (b, override_value) in mean.iter_mut().zip(mean_override) {
                if let Some(value) = override_value {
                    *b = value;
                }
            }
            let config = Config {
                profile,
                riemann_solver,
                accelerated_projection,
                projection_screening,
                trial_step_fraction,
                gamma: if brio { 2. } else { 5. / 3. },
                motion: generator_motion,
                mean_magnetic: mean,
                max_dt,
                limited,
                potential_limiter,
                track_signal_travel: case == "brio-wu",
                magnetic_scale: match case.as_str() {
                    "alfven" => 1.,
                    "loop" => loop_amplitude(),
                    "brio-wu" | "brio" => 1.,
                    "orszag-tang" | "vortex" => 1. / (4. * std::f64::consts::PI).sqrt(),
                    _ => {
                        if mean == [0.; 3] {
                            0.001 * TAU
                        } else {
                            0.3
                        }
                    }
                },
                ..Config::default()
            };
            let sim = Simulation::new(mesh, config, |position| {
                if case == "alfven" {
                    return alfven_initial(position, parallel_velocity, boost);
                }
                if case == "loop" {
                    return loop_initial(position, boost);
                }
                if brio {
                    return brio_initial(position, boost);
                }
                if vortex {
                    return vortex_initial(position, boost);
                }
                let (x, y) = (TAU * position[0], TAU * position[1]);
                let mut q = Initial {
                    density: 1.,
                    pressure: 1.,
                    velocity: [0.; 3],
                    potential: [0.; 3],
                    phi: 0.,
                };
                match case.as_str() {
                    "uniform" => {
                        q.velocity = [0.4, -0.2, 0.3];
                        q.potential = [0.1, -0.05, 0.03];
                    }
                    "gauge" => {
                        q.pressure = 0.6;
                        q.potential = [0.001 * x.cos(), 0., 0.];
                    }
                    "deform" => q.pressure = 0.01,
                    _ => {
                        q.velocity = [
                            0.2 + 0.05 * y.sin(),
                            -0.1 + 0.03 * x.cos(),
                            0.04 * (x + y).sin(),
                        ];
                        q.potential = [0.001 * y.sin(), 0.001 * x.cos(), 0.001 * x.sin() * y.sin()];
                    }
                }
                for (v, b) in q.velocity.iter_mut().zip(boost) {
                    *v += b;
                }
                q
            })?;
            let sim = if dual_energy {
                sim.with_dual_energy(DualEnergy::V1)?
            } else {
                sim
            };
            (sim, mesh_seconds, initialized.elapsed().as_secs_f64())
        };
        let mut dual_report = DualReport::default();
        let initial_active_cells = limiter_active_cells(&sim)?;
        let mut evolution_seconds = 0.;
        fs::create_dir_all(&output).map_err(|e| e.to_string())?;
        let (failure, initial) = if restartable {
            let restart_path = options
                .destination
                .clone()
                .unwrap_or_else(|| output.join("restart.chk"));
            if options
                .stop_after
                .is_some_and(|n| n <= sim.counters().steps)
            {
                return Err(
                    "--stop-after-steps must exceed the restored accepted-step count".into(),
                );
            }
            for file in std::iter::once(&restart_path).chain(options.resume.iter()) {
                let parent = file
                    .parent()
                    .filter(|p| !p.as_os_str().is_empty())
                    .unwrap_or(std::path::Path::new("."));
                fs::create_dir_all(parent).map_err(|e| e.to_string())?;
                let name = file
                    .file_name()
                    .and_then(|s| s.to_str())
                    .ok_or("restart path needs a filename")?;
                if fs::canonicalize(parent).map_err(|e| e.to_string())?
                    == fs::canonicalize(&output).map_err(|e| e.to_string())?
                    && ([
                        "initial.csv",
                        "final.csv",
                        "summary.json",
                        "history.json",
                        "polygons.csv",
                        "failure.txt",
                        "physics.json",
                        "geometry.json",
                        "final_shock_faces.csv",
                        "timing.json",
                    ]
                    .contains(&name)
                        || (name.starts_with("checkpoint_") && name.ends_with(".csv")))
                {
                    return Err(
                        "restart destination conflicts with an analysis output filename".into(),
                    );
                }
            }
            let mut context = if let Some(c) = context.take() {
                c
            } else {
                let initial = diagnostic(&sim.diagnostics()?);
                checkpoints.push(time);
                checkpoints.sort_by(f64::total_cmp);
                checkpoints.dedup();
                restart::Context {
                    arguments: original_arguments.clone(),
                    every,
                    final_time: time,
                    pending: checkpoints,
                    history: vec![format!("{{\"time\":0,\"diagnostics\":{initial}}}")],
                    initial,
                    outputs: vec![("initial.csv".into(), snapshot(&sim)?)],
                }
            };
            context.every = every;
            context.restore_outputs(&output)?;
            sim.write_checkpoint(&restart_path, &context.encode())?;
            // Do not leave a previous completion/failure marker beside an active restart.
            for name in [
                "final.csv",
                "summary.json",
                "polygons.csv",
                "failure.txt",
                "physics.json",
                "geometry.json",
                "final_shock_faces.csv",
                "timing.json",
            ] {
                match fs::remove_file(output.join(name)) {
                    Ok(()) => {}
                    Err(e) if e.kind() == std::io::ErrorKind::NotFound => {}
                    Err(e) => return Err(e.to_string()),
                }
            }
            let mut failure = None;
            while let Some(&target) = context.pending.first() {
                let metadata = context.encode();
                let advanced = std::time::Instant::now();
                let outcome = sim.advance_with_observer(target, |accepted| {
                    let stop = options
                        .stop_after
                        .is_some_and(|n| accepted.counters().steps >= n);
                    if stop || (every > 0 && accepted.counters().steps % every == 0) {
                        accepted.write_checkpoint(&restart_path, &metadata)?;
                        println!(
                            "restart saved: step={}, t={:.17e}, {}",
                            accepted.counters().steps,
                            accepted.time(),
                            restart_path.display()
                        );
                    }
                    Ok(if stop {
                        StepControl::Stop
                    } else {
                        StepControl::Continue
                    })
                });
                evolution_seconds += advanced.elapsed().as_secs_f64();
                if matches!(outcome, Ok(false)) {
                    println!(
                        "stopped after accepted step {}; resume with --resume {}",
                        sim.counters().steps,
                        restart_path.display()
                    );
                    return Ok(());
                }
                failure = outcome.err();
                println!(
                    "{case}: checkpoint t={:.8}, accepted steps={}, status={}",
                    sim.time(),
                    sim.counters().steps,
                    if failure.is_none() { "ok" } else { "failed" }
                );
                context.history.push(format!(
                    "{{\"time\":{:.17e},\"diagnostics\":{}}}",
                    sim.time(),
                    diagnostic(&sim.diagnostics()?)
                ));
                if failure.is_some() {
                    break;
                }
                if target != time {
                    let name = format!("checkpoint_{target:.8}.csv");
                    let data = snapshot(&sim)?;
                    fs::write(output.join(&name), &data).map_err(|e| e.to_string())?;
                    context.outputs.push((name, data));
                }
                context.pending.remove(0);
                context.write_history(&output)?;
                sim.write_checkpoint(&restart_path, &context.encode())?;
            }
            context.write_history(&output)?;
            (failure, context.initial)
        } else {
            let mut trace = if energy_trace {
                use std::io::Write;
                let mut stream = std::io::BufWriter::new(
                    fs::File::create(output.join("energy_trace.csv")).map_err(|e| e.to_string())?,
                );
                writeln!(stream, "id,time,x,y,thermal,kinetic,magnetic,total_rate,kinetic_rate,magnetic_rate,magnetic_rate_fv,pressure_rate").map_err(|e| e.to_string())?;
                trace_energy(&sim, &mut stream)?;
                Some(stream)
            } else {
                None
            };
            let mut step_trace = if diagnostic_trace {
                use std::io::Write;
                let mut stream = std::io::BufWriter::new(
                    fs::File::create(output.join("accepted_diagnostics.csv"))
                        .map_err(|e| e.to_string())?,
                );
                writeln!(stream,"time,rho_min,p_min,budget_max,magnetic_energy,div_ls_rms,div_face_rms,div_limited_rms").map_err(|e|e.to_string())?;
                trace_diagnostics(&sim, &mut stream)?;
                Some(stream)
            } else {
                None
            };
            fs::write(output.join("initial.csv"), snapshot(&sim)?).map_err(|e| e.to_string())?;
            if rate_trace {
                fs::write(output.join("initial_rates.csv"), frozen_rates(&sim)?)
                    .map_err(|e| e.to_string())?;
            }
            let initial = diagnostic(&sim.diagnostics()?);
            checkpoints.push(time);
            checkpoints.sort_by(f64::total_cmp);
            checkpoints.dedup();
            let mut dual_streams = if dual_energy {
                use std::io::Write;
                let mut stages = std::io::BufWriter::new(
                    fs::File::create(output.join("dual_energy.csv")).map_err(|e| e.to_string())?,
                );
                let mut cells = std::io::BufWriter::new(
                    fs::File::create(output.join("dual_energy_cells.csv"))
                        .map_err(|e| e.to_string())?,
                );
                writeln!(stages, "{DUAL_STAGE_HEADER}").map_err(|e| e.to_string())?;
                writeln!(cells, "{DUAL_CELL_HEADER}").map_err(|e| e.to_string())?;
                Some((stages, cells))
            } else {
                None
            };
            let mut history = vec![format!("{{\"time\":0,\"diagnostics\":{initial}}}")];
            let mut failure = None;
            for target in checkpoints {
                let advanced = std::time::Instant::now();
                failure = if trace.is_some()
                    || step_trace.is_some()
                    || snapshot_stride.is_some()
                    || dual_streams.is_some()
                {
                    sim.advance_to_observed(target, |s| {
                        if let Some((stages, cells)) = &mut dual_streams {
                            dual_report.record(s, stages, cells)?;
                        }
                        if let Some(stream) = &mut trace {
                            trace_energy(s, stream)?;
                        }
                        if let Some(stream) = &mut step_trace {
                            trace_diagnostics(s, stream)?;
                        }
                        if snapshot_stride.is_some_and(|stride| {
                            s.counters().steps == 1 || s.counters().steps % stride.get() == 0
                        }) {
                            fs::write(
                                output.join(format!("accepted_{:08}.csv", s.counters().steps)),
                                snapshot(s)?,
                            )
                            .map_err(|e| e.to_string())?;
                            if rate_trace {
                                fs::write(
                                    output.join(format!(
                                        "accepted_{:08}_rates.csv",
                                        s.counters().steps
                                    )),
                                    frozen_rates(s)?,
                                )
                                .map_err(|e| e.to_string())?;
                            }
                        }
                        Ok(())
                    })
                    .err()
                } else {
                    sim.advance_to(target).err()
                };
                evolution_seconds += advanced.elapsed().as_secs_f64();
                history.push(format!(
                    "{{\"time\":{:.17e},\"diagnostics\":{}}}",
                    sim.time(),
                    diagnostic(&sim.diagnostics()?)
                ));
                if failure.is_some() {
                    break;
                }
                if target != time {
                    fs::write(
                        output.join(format!("checkpoint_{target:.8}.csv")),
                        snapshot(&sim)?,
                    )
                    .map_err(|e| e.to_string())?;
                }
            }
            if let Some(stream) = &mut step_trace {
                use std::io::Write;
                stream.flush().map_err(|e| e.to_string())?;
            }
            if let Some((stages, cells)) = &mut dual_streams {
                use std::io::Write;
                stages.flush().map_err(|e| e.to_string())?;
                cells.flush().map_err(|e| e.to_string())?;
            }
            fs::write(
                output.join("history.json"),
                format!("[{}]\n", history.join(",")),
            )
            .map_err(|e| e.to_string())?;
            (failure, initial)
        };
        if let Some(error) = &failure {
            fs::write(output.join("failure.txt"), error).map_err(|e| e.to_string())?;
        }
        let completed = failure.is_none();
        fs::write(output.join("final.csv"), snapshot(&sim)?).map_err(|e| e.to_string())?;
        if matches!(
            riemann_solver,
            RiemannSolver::HlldShock | RiemannSolver::HlldPressure
        ) {
            fs::write(
                output.join("final_shock_faces.csv"),
                shock_faces(&sim, riemann_solver == RiemannSolver::HlldPressure)?,
            )
            .map_err(|e| e.to_string())?;
        }
        if rate_trace {
            fs::write(output.join("final_rates.csv"), frozen_rates(&sim)?)
                .map_err(|e| e.to_string())?;
        }
        if m0_outputs {
            fs::write(output.join("polygons.csv"), polygons(&sim.state().mesh)?)
                .map_err(|e| e.to_string())?;
        }
        let max_dt = sim.config().max_dt;
        let limited = sim.config().limited;
        let mean = sim.config().mean_magnetic;
        let c = sim.counters();
        let summary = format!(
            "{{\n\"completed\":{completed},\"requested_time\":{time},\"profile\":\"{}\",\"gauge_reference_velocity\":{},\"gauge_offset\":{},\"case\":\"{case}\",\"n\":{n},\"jitter\":{jitter},\"parallel_velocity\":{parallel_velocity},\"time\":{:.17e},\"dt_cap\":{},\"limited\":{limited},\"motion\":\"{motion}\",\"boost\":{},\"mesh_velocity\":{},\"gamma\":{},\"mean_B\":{},\"Bscale\":{},\n\"geometric_conservation_max\":{:.17e},\"steps\":{},\"dt_min\":{},\"dt_max\":{:.17e},\"rejected_geometry\":{},\"rejected_state\":{},\"rejected_cfl\":{},\"hll_fallbacks\":{},\"hll_fallbacks_attempted\":{},\"auxiliary_coarsenings\":{},\"auxiliary_roots\":{:?},\"auxiliary_origin\":{},\"endpoint_auxiliary_roots\":{:?},\"endpoint_auxiliary_coarsenings\":{},\n\"initial\":{},\n\"final\":{}\n}}\n",
            sim.config().profile.name(),
            array(sim.reference_velocity()),
            array(sim.state().gauge_offset),
            sim.time(),
            if max_dt.is_finite() {
                format!("{max_dt:.17e}")
            } else {
                "null".into()
            },
            array(boost),
            array(mesh_velocity),
            sim.config().gamma,
            array(mean),
            sim.config().magnetic_scale,
            c.geometric_conservation_max,
            c.steps,
            c.min_dt.map_or("null".into(), |d| format!("{d:.17e}")),
            c.max_dt,
            c.rejected_geometry,
            c.rejected_state,
            c.rejected_cfl,
            c.hll_fallbacks,
            c.hll_fallbacks_attempted,
            c.auxiliary_coarsenings,
            c.auxiliary_roots,
            array(sim.state().auxiliary_origin),
            c.endpoint_auxiliary_roots,
            c.endpoint_auxiliary_coarsenings,
            initial,
            diagnostic(&sim.diagnostics()?)
        );
        let summary = projection_metadata(&summary, sim.projection_preconditioner_shift());
        let summary = match riemann_solver {
            RiemannSolver::Hll => {
                summary.replacen("{\n", "{\n\"riemann_solver\":\"hll-comparator-v1\",\n", 1)
            }
            RiemannSolver::HlldShock => summary.replacen(
                "{\n",
                "{\n\"riemann_solver\":\"hlld-shock-sensor-v1\",\n",
                1,
            ),
            RiemannSolver::HlldPressure => summary.replacen(
                "{\n",
                "{\n\"riemann_solver\":\"hlld-pressure-blend-v1\",\n",
                1,
            ),
            RiemannSolver::Hlld => summary,
        };
        let summary = if projection_screening != 0. {
            summary.replacen(
                "{\n",
                &format!("{{\n\"projection_screening\":{projection_screening},\n"),
                1,
            )
        } else {
            summary
        };
        // Recorded only for an explicit opt-in value; default bytes are unchanged.
        let summary = if trial_step_fraction != 1. {
            summary.replacen(
                "{\n",
                &format!("{{\n\"trial_step_fraction\":{trial_step_fraction},\n"),
                1,
            )
        } else {
            summary
        };
        // Recorded only for an explicit choice; historical bytes are unchanged.
        let summary = if let Some(limiter) = potential_limiter {
            summary.replacen(
                "{\n",
                &format!(
                    "{{\n\"potential_limiter\":\"{}\",\"potential_limiter_active_cells\":[{initial_active_cells},{}],\n",
                    limiter.name(),
                    limiter_active_cells(&sim)?
                ),
                1,
            )
        } else {
            summary
        };
        // Historical summaries stay byte-identical: record the opt-in mesh
        // controls only when they differ from the registered lattice. The
        // arm2arm/M0 names record their mesh and signal fields instead.
        let summary = if m0_outputs {
            summary.replacen(
                "{\n",
                &format!(
                    "{{\n\"quadratic_condition\":{},\"nx\":{n},\"ny\":{ny},\"lengths\":{lengths:?},\"integrated_signal_travel\":{:.17e},\"max_signal_x\":{:.17e},\"max_face_signal\":{:.17e},\n",
                    sim.quadratic_condition()
                        .map_or("null".into(), |x| format!("{x:.17e}")),
                    c.integrated_signal_travel,
                    c.max_signal_x,
                    c.max_face_signal,
                ),
                1,
            )
        } else if column_jitter || ny != default_ny {
            summary.replacen(
                "{\n",
                &format!(
                    "{{\n\"ny\":{ny},\"jitter_mode\":\"{}\",\n",
                    if column_jitter { "columns" } else { "planar" }
                ),
                1,
            )
        } else {
            summary
        };
        // Recorded only with the opt-in switch; default bytes are unchanged.
        let summary = if let Some(params) = sim.dual_energy() {
            let d = sim.diagnostics()?;
            // The energy budget after the recorded entropy-reset injection.
            let corrected = d.normalized_budget[4] - sim.injected_energy() / d.budget_scales[4];
            summary.replacen(
                "{\n",
                &format!(
                    "{{\n\"dual_energy\":{{\"name\":\"{}\",\"cold_fraction\":{},\"shock_mach\":{},\"injected_energy\":{:.17e},\"corrected_energy_budget\":{:.17e},{}}},\n",
                    DualEnergy::NAME,
                    params.cold_fraction,
                    params.shock_mach,
                    sim.injected_energy(),
                    corrected,
                    dual_report.json(),
                ),
                1,
            )
        } else {
            summary
        };
        fs::write(output.join("summary.json"), summary).map_err(|e| e.to_string())?;
        if case == "brio-wu" || case == "orszag-tang" {
            fs::write(output.join("physics.json"), format!(
                "{{\"nx\":{n},\"ny\":{ny},\"lengths\":{},\"signal_travel_x\":{:.17e},\"signal_tracking\":{},\"scope\":\"maximum x characteristics in the rigid mesh frame, accepted reconstructed stages and final closure; not a strict numerical domain-of-dependence proof\"}}\n",
                array(lengths), c.signal_travel_x, sim.config().track_signal_travel,
            )).map_err(|e| e.to_string())?;
            fs::write(output.join("geometry.json"), geometry(&sim)?).map_err(|e| e.to_string())?;
        }
        println!(
            "{case}: t={:.6}, {} steps; {}",
            sim.time(),
            c.steps,
            output.display()
        );
        // Inclusive wall seconds and event counts per phase; observations only.
        let phases = moving_mesh::timing::report()
            .iter()
            .map(|(name, seconds, events)| format!("\"{name}\":[{seconds:.6},{events}]"))
            .collect::<Vec<_>>()
            .join(",");
        fs::write(output.join("timing.json"), format!(
        "{{\"threads\":{threads},\"mesh_seconds\":{mesh_seconds},\"initialization_seconds\":{initialization_seconds},\"evolution_seconds\":{evolution_seconds},\"total_seconds\":{},\"phases\":{{{phases}}}}}\n", started.elapsed().as_secs_f64()
    )).map_err(|e| e.to_string())?;
        if let Some(error) = failure {
            return Err(error);
        }
        Ok(())
    })?
}
fn main() {
    if let Err(error) = run() {
        eprintln!("error: {error}");
        std::process::exit(1);
    }
}

#[cfg(test)]
mod tests {
    use super::projection_metadata;

    #[test]
    fn projection_metadata_uses_actual_factor_shift_and_preserves_unscreened_bytes() {
        let original = "{\n\"completed\":true\n}";
        let historical = "{\n\"projection_solver\":\"cached-cholesky-pcg\",\"projection_preconditioner_shift\":1e-8,\n\"completed\":true\n}";
        assert_eq!(projection_metadata(original, None), original);
        assert_eq!(projection_metadata(original, Some(1e-8)), historical);
        for shift in [0.5, 1., 3.] {
            assert_eq!(
                projection_metadata(original, Some(shift)),
                historical.replace("shift\":1e-8", &format!("shift\":{shift}"))
            );
        }
    }
}
