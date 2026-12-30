//! Test-only counterfactual for benchmarks/m2/inclined-tube/frozen.
//! A single coupled solve supplies both complete gas/face histories.
use super::*;
use crate::operators3::independent_divergence;
use moving_mesh::three_d::fit::FitOrder3;
use sha2::{Digest, Sha256};
use std::io::{BufWriter, Write};

mod faces;
mod weights;

const FLOW: Vec3 = [1., 1., 2.];
const SCALE: f64 = 1e-3;

fn tube(n: u32) -> Result<PeriodicMhd3> {
    tube_with(n, FaceReconstruction3::CartesianDriftHlld)
}

fn tube_with(n: u32, face: FaceReconstruction3) -> Result<PeriodicMhd3> {
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1., 1., 2.],
        boundary: Boundary3::Periodic,
    };
    let sites = (0..2 * n.pow(3))
        .map(|i| {
            let entity = format!("{:016x}{i:016x}", 609_u64).parse()?;
            Ok(Generator3 {
                id: CellId::new(entity),
                position: [i % n, (i / n) % n, i / (n * n)]
                    .map(|j| (f64::from(j) + 0.5) / f64::from(n)),
                winding: Image3::ZERO,
            })
        })
        .collect::<Result<Vec<_>>>()?;
    let velocities = sites.iter().map(|g| (g.id, [0.; 3])).collect();
    let gamma = 5. / 3.;
    let model = Model3 {
        eos: IdealGas::new(gamma)?,
        mean_field: [0.; 3],
        reference_velocity: FLOW,
        field_scale: SCALE,
    };
    let methods = CoupledMethods3 {
        face,
        correction: InductionCorrection3::RectangularResidual,
        ..CoupledMethods3::default()
    };
    let energy = 1. / (gamma - 1.) + 0.5 * dot(FLOW, FLOW);
    let sim = PeriodicMhd3::from_material_integrals_with_methods(
        domain,
        &sites,
        (velocities, None),
        model,
        methods,
        |g, owner| {
            let cell = g.cell(owner)?;
            if cell.volume != f64::from(n).powi(-3) || cell.centroid_offset != [0.; 3] {
                return Err("expected cubic cells".into());
            }
            let [x, y, z] = cell.generator.position;
            let phase = x + 0.5 * z;
            let xp = 2. * (phase - phase.round()) / 5_f64.sqrt();
            let a = SCALE * (0.3 - xp.hypot(y - y.round())).max(0.) / 5_f64.sqrt();
            Ok(CellMaterial3 {
                gas_conserved: [1., 1., 1., 2., energy].map(|q| q * cell.volume),
                potential: [-a, 0., 2. * a],
                phi: 0.,
            })
        },
    )?;
    if sim.methods != methods
        || !sim.has_fourier_candidate()
        || sim
            .geometry()
            .cells()
            .iter()
            .zip(&sites)
            .any(|(c, s)| c.generator.id != s.id)
        || sim.cells().len() != sites.len()
    {
        return Err("unmatched fixed tube".into());
    }
    Ok(sim)
}

#[derive(Clone, Copy, PartialEq, Debug)]
struct Gauge {
    a: Vec3,
    phi: f64,
}

fn potentials(cells: &[CellState3]) -> Vec<Gauge> {
    cells
        .iter()
        .map(|s| Gauge {
            a: s.potential,
            phi: s.phi,
        })
        .collect()
}

fn advance(start: &[Gauge], old: &Rates, predicted: Option<&Rates>, dt: f64) -> Result<Vec<Gauge>> {
    let mut out = Vec::with_capacity(start.len());
    for (i, s) in start.iter().enumerate() {
        let (rate, chi) = if let Some(p) = predicted {
            (
                add(old.raw[i], p.raw[i]).map(|v| 0.5 * v),
                0.5 * (old.chi[i] + p.chi[i]),
            )
        } else {
            (old.raw[i], old.chi[i])
        };
        let a = axpy(s.a, dt, rate);
        let phi = s.phi + dt * chi;
        if !phi.is_finite() || !a.into_iter().all(f64::is_finite) {
            return Err("nonfinite potential update".into());
        }
        out.push(Gauge { a, phi });
    }
    Ok(out)
}

fn curl(sim: &PeriodicMhd3, state: &[Gauge]) -> Result<Vec<Vec3>> {
    sim.epoch
        .magnetic_field(sim.model.mean_field, state.iter().map(|x| x.a))
}

// Same indexed static mesh, same oriented faces. Include all five conserved
// and three induction components, before the Heun quadrature.
fn check_shared(reference: &Rates, replay: &Rates) -> Result<String> {
    if reference.epoch != replay.epoch
        || reference.average_rows != replay.average_rows
        || reference.timestep_limit.to_bits() != replay.timestep_limit.to_bits()
        || reference.face_rows.len() != 3 * reference.average_rows.len()
        || reference.face_rows.len() != replay.face_rows.len()
    {
        return Err("changed stage geometry, averages, CFL or count".into());
    }
    let mut h = Sha256::new();
    for (&a, &b) in reference
        .face_rows
        .iter()
        .flatten()
        .zip(replay.face_rows.iter().flatten())
    {
        if !a.is_finite() || a.to_bits() != b.to_bits() {
            return Err("changed frozen face flux".into());
        }
        h.update(a.to_le_bytes());
    }
    Ok(format!("{:x}", h.finalize()))
}

fn frozen(s: AcceptedStages<'_>, shadow: &[Gauge], predicted: bool) -> Result<(Rates, String)> {
    let sim = s.old;
    let (gas, closed, side, reference) = if predicted {
        (
            s.predictor,
            s.predictor_closure,
            DepartureSide3::Past,
            s.rates,
        )
    } else {
        (
            sim.cells(),
            &sim.closure,
            DepartureSide3::Future,
            &sim.staged,
        )
    };
    if gas.len() != shadow.len() {
        return Err("shadow owner mismatch".into());
    }
    // Use the *original* Closure, including the magnetic traces, pressure
    // and smoothed velocity. Only the advected A and phi can differ.
    let cells: Vec<_> = gas
        .iter()
        .zip(shadow)
        .map(|(c, q)| CellState3 {
            conserved: c.conserved,
            potential: q.a,
            phi: q.phi,
        })
        .collect();
    let rates = sim.epoch.stage_geometry(side).rates(
        &cells,
        closed,
        &sim.model,
        &sim.velocity,
        sim.methods.induction,
        None,
    )?;
    let digest = check_shared(reference, &rates)?;
    Ok((rates, digest))
}

struct Pair {
    faces: [String; 2],
    reference_predictor: Vec<Vec3>,
    local: [Vec<Vec3>; 2],
    shadow: [Vec<Vec3>; 2],
    next: Vec<Gauge>,
}

fn replay(s: AcceptedStages<'_>, shadow: &[Gauge], corrected: bool) -> Result<Pair> {
    replay_with(s, shadow, corrected, |d, dt| {
        if corrected {
            Ok(Some(s.old.epoch.screen.correction(d, dt)?.0))
        } else {
            Ok(None)
        }
    })
}

fn replay_with(
    s: AcceptedStages<'_>,
    shadow: &[Gauge],
    identity: bool,
    mut solve: impl FnMut(&[Vec3], f64) -> Result<Option<Vec<Vec3>>>,
) -> Result<Pair> {
    let sim = s.old;
    if !std::ptr::eq(sim.geometry(), s.endpoint)
        || sim.earlier.is_some()
        || sim.dual.is_some()
        || sim.velocity.values().any(|w| *w != [0.; 3])
    {
        return Err("expected ordinary single-energy stationary Heun".into());
    }
    let dt = s.dt;
    let initial = potentials(sim.cells());
    let local_p = advance(&initial, &sim.staged, None, dt)?;
    let local_c = advance(&initial, &sim.staged, Some(s.rates), dt)?;
    let (old, first) = frozen(s, shadow, false)?;
    let mut p = advance(shadow, &old, None, dt)?;
    if sim.time() == 0. && p != local_p {
        return Err("first predictors differ before projection".into());
    }
    let opening = solve(&old.defect, dt)?;
    if let Some(z) = &opening {
        for (q, &v) in p.iter_mut().zip(z) {
            q.a = add(q.a, v);
        }
        if identity && p != potentials(s.predictor) {
            return Err("identity predictor".into());
        }
    }
    let (predicted, second) = frozen(s, &p, true)?;
    let mut next = advance(shadow, &old, Some(&predicted), dt)?;
    if let Some(z) = opening {
        let end = solve(&predicted.defect, 0.5 * dt)?.ok_or("missing closing correction")?;
        for ((q, v), w) in next.iter_mut().zip(end).zip(z) {
            q.a = add(q.a, axpy(v, 0.5, w));
        }
    }
    Ok(Pair {
        faces: [first, second],
        reference_predictor: s.predictor_closure.b.clone(),
        local: [curl(sim, &local_p)?, curl(sim, &local_c)?],
        shadow: [curl(sim, &p)?, curl(sim, &next)?],
        next,
    })
}

#[test]
fn identity() -> Result<()> {
    let mut sim = tube(8)?;
    let mut shadow = potentials(sim.cells());
    for _ in 0..3 {
        let (_, pair) =
            sim.step_observing::<false, _>(1. / 512., None, |_| {}, |s| replay(s, &shadow, true))?;
        assert_eq!(pair.reference_predictor, pair.shadow[0]);
        assert_eq!(sim.field(), pair.shadow[1]);
        assert_eq!(potentials(sim.cells()), pair.next);
        shadow = pair.next;
    }
    Ok(())
}

#[test]
fn no_increment() -> Result<()> {
    let mut sim = tube(8)?;
    let shadow = potentials(sim.cells());
    let (_, pair) =
        sim.step_observing::<false, _>(1. / 512., None, |_| {}, |s| replay(s, &shadow, false))?;
    assert_eq!(pair.local[0], pair.shadow[0]);
    assert_ne!(pair.reference_predictor, pair.shadow[0]);
    assert_ne!(sim.field(), pair.shadow[1]);
    assert_ne!(pair.next, shadow);
    Ok(())
}

#[test]
fn reject_face_change() -> Result<()> {
    let sim = tube(8)?;
    let mut changed = sim.staged.clone();
    check_shared(&sim.staged, &changed)?;
    changed.face_rows[7][6] += 1e-12;
    assert!(check_shared(&sim.staged, &changed).is_err());
    Ok(())
}

// The box volume is 2. Hence E = sum V |B|²/2 equals the spatial mean
// of |B|² here. Keep code units in the file, normalize in the reader.
fn metrics(b: &[Vec3]) -> Result<[f64; 3]> {
    let count = b.len() as f64;
    let mut mean = [0.; 3];
    let mut b2 = 0.;
    let mut axial = 0.;
    for &v in b {
        mean = add(mean, v);
        b2 += dot(v, v);
        axial += (2. * v[2] - v[0]).abs() / 5_f64.sqrt();
    }
    let row = [b2 / count, axial / count, dot(mean, mean).sqrt() / count];
    if !row.into_iter().all(f64::is_finite) || row[2] > 1e-9 * SCALE {
        return Err("invalid stage field".into());
    }
    Ok(row)
}

fn stage_row(
    out: &mut impl Write,
    step: u32,
    j: usize,
    report: &StageReport3,
    field: &[Vec3],
    pair: &Pair,
) -> Result<()> {
    write!(out, "{step} {j} {}", pair.faces[j])?;
    for b in [field, &pair.local[j], &pair.shadow[j]] {
        for x in metrics(b)? {
            write!(out, " {x:.17e}")?;
        }
    }
    let mut change = [0.; 3];
    for transfer in &report.magnetic_transfers {
        change = add(change, *transfer);
    }
    for x in change.into_iter().chain([
        report.min_density,
        report.min_pressure,
        report.max_gcl_residual,
        report.solve.true_residual,
    ]) {
        if !x.is_finite() {
            return Err("nonfinite reference report".into());
        }
        write!(out, " {x:.17e}")?;
    }
    writeln!(out, " {}", report.solve.iterations)?;
    Ok(())
}

fn frame(
    out: &mut impl Write,
    step: u32,
    sim: &PeriodicMhd3,
    shadow: &[Gauge],
    b: &[Vec3],
) -> Result<()> {
    let mesh = sim.epoch.magnetic.samples().mesh();
    let fits = (0..sim.cells().len())
        .map(|i| mesh.fit(i, FitOrder3::Linear))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let div = independent_divergence(mesh, sim.field(), &fits)?;
    let shadow_div = independent_divergence(mesh, b, &fits)?;
    out.write_all(&u64::from(step).to_le_bytes())?;
    for (i, c) in sim.cells().iter().enumerate() {
        let q = shadow[i];
        let values = c
            .conserved
            .into_iter()
            .chain([sim.primitives()[i].pressure])
            .chain(c.potential)
            .chain([c.phi])
            .chain(sim.field()[i])
            .chain([div.cell_ls[i], div.face_mean[i], div.face_limited[i]])
            .chain(q.a)
            .chain([q.phi])
            .chain(b[i])
            .chain([
                shadow_div.cell_ls[i],
                shadow_div.face_mean[i],
                shadow_div.face_limited[i],
            ]);
        for x in values {
            if !x.is_finite() {
                return Err("nonfinite snapshot".into());
            }
            out.write_all(&x.to_le_bytes())?;
        }
    }
    Ok(())
}

fn run(n: u32, full: bool, weight: Option<&str>) -> Result<()> {
    let mut sim = tube(n)?;
    let mut sweep = weight
        .map(|name| weights::Sweep::new(&sim, name))
        .transpose()?;
    let mut shadow = potentials(sim.cells());
    let mut stages = BufWriter::new(std::fs::File::create_new("stages.txt")?);
    let mut fields = BufWriter::new(std::fs::File::create_new("pairs.bin")?);
    writeln!(fields, "PAIRED_TUBE_1 {n}")?;
    frame(&mut fields, 0, &sim, &shadow, sim.field())?;
    let dt = 1. / f64::from(64 * n);
    let steps = if full { 64 * n } else { 4 * n };
    for step in 1..=steps {
        let (report, pair) = sim.step_observing::<false, _>(
            dt,
            None,
            |_| {},
            |s| match &mut sweep {
                Some(w) => w.observe(s, &shadow, step),
                None => replay(s, &shadow, false),
            },
        )?;
        if let Some(w) = &mut sweep {
            w.check(&sim, &pair)?;
        }
        stage_row(
            &mut stages,
            step,
            0,
            &report.predictor,
            &pair.reference_predictor,
            &pair,
        )?;
        stage_row(&mut stages, step, 1, &report.corrector, sim.field(), &pair)?;
        if step == 4 * n || step.is_multiple_of(16 * n) {
            if sim.time() != dt * f64::from(step) {
                return Err("time mismatch".into());
            }
            frame(&mut fields, step, &sim, &pair.next, &pair.shadow[1])?;
            fields.flush()?;
            stages.flush()?;
        }
        shadow = pair.next;
    }
    Ok(())
}

#[test]
#[ignore = "one registered paired trajectory per REANA workflow"]
fn trajectory() -> Result<()> {
    registered(None)
}

fn registered(weight: Option<&str>) -> Result<()> {
    let n = std::env::var("PAIR_N")?.parse()?;
    let full = match (n, std::env::var("PAIR_STOP")?.as_str()) {
        (16 | 32, "short") => false,
        (16, "full") => true,
        _ => return Err("unregistered replay".into()),
    };
    parallel::with_threads(4, || run(n, full, weight))?
}
