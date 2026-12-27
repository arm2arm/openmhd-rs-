//! Bounded clock refinement at one expansion factor in the paired layer test.
//! All ledger rows are integrated over an x plane. The positive-x interface
//! belongs to the plane on its left, including across the periodic seam.
use super::{
    BufWriter, Exchange, FB, FaceReconstruction3, File, GAMMA, MEAN, PeriodicMhd3, Result, State,
    StepReport3, Write, apply, face_audit, heat, read_planes,
};
use crate::{
    Point,
    coupled::{CommonEpoch, Field},
};
use moving_mesh::three_d::FaceKey3;
use std::{cell::RefCell, path::PathBuf};

fn initial_entropy() -> f64 {
    0.018_f64.powi(2) / (GAMMA * (FB * MEAN).powf(GAMMA - 1.))
}

/// With all interface transfers scaled by s, heat gain is s A - s² B.
/// Cauchy and sum(lambda) <= m/2 imply 2 B <= A. Thus the first root is
/// the least feasible scale, and taking the maximum preserves every bound.
fn scale(ex: &mut Exchange, before: &[State], scaled: bool) -> Result<(f64, f64, Vec<[f64; 3]>)> {
    let n = before.len();
    let mut minimum = 0_f64;
    let mut terms = Vec::with_capacity(n);
    let q = |i: usize| before[i][1] / before[i][0];
    for (i, p) in ex.planes.iter().enumerate() {
        let l = (i + n - 1) % n;
        let r = (i + 1) % n;
        let a = 0.5
            * (ex.right[l].lambda * (q(l) - q(i)).powi(2)
                + ex.right[i].lambda * (q(i) - q(r)).powi(2));
        let b = ex.increment(i).0.powi(2) / (2. * before[i][0]);
        let d = p.deficit;
        let root = if d == 0. {
            0.
        } else {
            // Rationalize the smaller root to cover tiny deficits and B=0.
            2. * d / (a + (a * a - 4. * b * d).sqrt())
        };
        if !a.is_finite() || !b.is_finite() || !(0. ..=1.).contains(&root) {
            return Err("unrepresentable common heat scale".into());
        }
        minimum = minimum.max(root);
        terms.push([a, b, root]);
    }
    let used = if scaled { minimum } else { 1. };
    for edge in &mut ex.right {
        edge.lambda *= used;
        edge.impulse *= used;
        edge.work *= used;
    }
    for p in &mut ex.planes {
        p.sum_lambda *= used;
    }
    Ok((minimum, used, terms))
}

fn row(out: &mut impl Write, tag: &str, i: usize, values: &[f64]) -> Result<()> {
    write!(out, "{tag} {i}")?;
    for v in values {
        if !v.is_finite() {
            return Err("nonfinite common ledger value".into());
        }
        write!(out, " {v:.17e}")?;
    }
    writeln!(out)?;
    Ok(())
}

fn states(out: &mut impl Write, tag: &str, planes: &[State]) -> Result<()> {
    for (i, u) in planes.iter().enumerate() {
        row(out, tag, i, u)?;
    }
    Ok(())
}

fn fields(out: &mut impl Write, tag: &str, dm: &[Point], field: &Field) -> Result<()> {
    let faces = field
        .layer_faces
        .as_ref()
        .ok_or("missing layer potentials")?;
    let n = faces.len();
    let cells = n.pow(3);
    if dm.len() != cells || field.force.len() != 2 * cells || field.potential.len() != 2 * cells {
        return Err("incomplete common gravity ledger".into());
    }
    // Slabs::catalogue already checked transverse uniformity. Keep wrapped
    // positions in label order and the actual unweighted potentials.
    for (i, &psi) in faces.iter().enumerate() {
        let mass = dm[i..].iter().step_by(n).map(Point::mass).sum();
        row(
            out,
            tag,
            i,
            &[
                field.force[i][0],
                field.potential[i],
                psi,
                mass,
                dm[i].position()[0],
                dm[i].canonical_momentum()[0],
                field.force[cells + i][0],
                field.potential[cells + i],
            ],
        )?;
    }
    Ok(())
}

fn fluxes(out: &mut impl Write, n: usize, report: &StepReport3) -> Result<()> {
    if report.corrector.exchanges.len() != 3 * n.pow(3) {
        return Err("incomplete common Heun ledger".into());
    }
    let mut sums = vec![[0.; 5]; n];
    let mut counts = vec![0; n];
    for (&key, transfer) in &report.corrector.exchanges {
        let FaceKey3::Interior { lo, hi, hi_image } = key else {
            return Err("unexpected wall in common ledger".into());
        };
        if let Some((i, sign)) = face_audit::right_edge(
            n,
            usize::try_from(lo.entity().counter())?,
            usize::try_from(hi.entity().counter())?,
            hi_image,
        )? {
            counts[i] += 1;
            for (sum, v) in sums[i].iter_mut().zip(transfer) {
                *sum += sign * v;
            }
        }
    }
    if counts.iter().any(|&count| count != n * n) {
        return Err("missing common layer face".into());
    }
    states(out, "FLUX", &sums)
}

struct Live {
    out: BufWriter<File>,
    n: usize,
    clock: usize,
    last: usize,
    step: usize,
    dt: f64,
    after: f64,
    fluid_done: bool,
}

pub(crate) struct Ledger {
    scaled: bool,
    path: PathBuf,
    live: RefCell<Option<Live>>,
}

impl Ledger {
    pub(crate) fn new(rule: &str, path: PathBuf) -> Result<Self> {
        let scaled = match rule {
            "full" => false,
            "scaled" => true,
            _ => return Err("expected full or scaled viscosity".into()),
        };
        Ok(Self {
            scaled,
            path,
            live: RefCell::new(None),
        })
    }

    pub(crate) fn hydro(&self, gas: &mut PeriodicMhd3, dt: f64) -> Result<StepReport3> {
        let mut slot = self.live.borrow_mut();
        let live = slot.as_mut().ok_or("missing start of common interval")?;
        if live.fluid_done || dt != live.dt {
            return Err("wrong common fluid interval".into());
        }
        let (n, out) = (live.n, &mut live.out);
        let open = read_planes(gas, n)?;
        states(out, "OPEN", &open)?;
        let report = gas.step(dt)?;
        fluxes(out, n, &report)?;
        let before = read_planes(gas, n)?;
        let k0 = initial_entropy();
        let mut exchange = Exchange::new(&before, k0)?;
        let (minimum, used, terms) = scale(&mut exchange, &before, self.scaled)?;
        let after = apply(gas, dt, k0, &before, &exchange)?;
        states(out, "BEFORE", &before)?;
        states(out, "AFTER", &after)?;
        writeln!(out, "SCALE {minimum:.17e} {used:.17e}")?;
        for (i, p) in exchange.planes.iter().enumerate() {
            let [a, b, root] = terms[i];
            row(
                out,
                "PLANE",
                i,
                &[
                    p.bound,
                    p.heat,
                    p.deficit,
                    p.shear,
                    p.ratio,
                    p.sum_lambda,
                    heat(after[i])? - p.heat,
                    a,
                    b,
                    root,
                ],
            )?;
        }
        for (i, f) in exchange.right.iter().enumerate() {
            row(out, "RIGHT", i, &[f.capacity, f.lambda, f.impulse, f.work])?;
        }
        live.fluid_done = true;
        Ok(report)
    }
}

impl CommonEpoch for Ledger {
    fn last_step(&self, side: usize, clock: usize) -> Option<usize> {
        let original = matches!(side, 8 | 16 | 32) && matches!(clock, 192 | 384);
        let refinement =
            self.scaled && matches!(side, 16 | 32 | 64) && matches!(clock, 192 | 384 | 768 | 1536);
        // The extra clock comparison is restricted to the failed 16³ grid.
        let tail = self.scaled && side == 16 && matches!(clock, 3072 | 6144 | 12288);
        (original || refinement || tail).then_some(clock / 192)
    }

    fn start(
        &self,
        step: usize,
        clock: usize,
        [a, b, before, dt, after]: [f64; 5],
        gas: &PeriodicMhd3,
        dm: &[Point],
        field: &Field,
    ) -> Result<()> {
        let n = field
            .layer_faces
            .as_ref()
            .ok_or("expected layer gravity")?
            .len();
        let policy = match gas.face_reconstruction() {
            FaceReconstruction3::LimitedLinear => "linear",
            FaceReconstruction3::CartesianDriftHlld => "drift",
            _ => return Err("unregistered common layer method".into()),
        };
        let last = self.last_step(n, clock).ok_or("unregistered layer clock")?;
        let start = read_planes(gas, n)?;
        let k0 = initial_entropy();
        let mut slot = self.live.borrow_mut();
        if step == 1 {
            if gas.time() != 0. || slot.is_some() {
                return Err("common trial must start fresh".into());
            }
            for &u in &start {
                let k = heat(u)? * (GAMMA - 1.) * n as f64 / (u[0] * n as f64).powf(GAMMA);
                if (k / k0 - 1.).abs() > 1e-10 {
                    return Err("wrong initial common entropy".into());
                }
            }
            let mut out = BufWriter::new(File::create_new(&self.path)?);
            let rule = if self.scaled { "scaled" } else { "full" };
            writeln!(
                out,
                "C2_COMMON_VISCOSITY_V1 {policy} {rule} {n} {clock} {k0:.17e}"
            )?;
            *slot = Some(Live {
                out,
                n,
                clock,
                last,
                step: 0,
                dt,
                after,
                fluid_done: false,
            });
        }
        let live = slot.as_mut().ok_or("missing common trajectory")?;
        if live.step + 1 != step || live.n != n || live.clock != clock || step > live.last {
            return Err("inconsistent common trajectory".into());
        }
        live.step = step;
        live.dt = dt;
        live.after = after;
        live.fluid_done = false;
        let out = &mut live.out;
        row(out, "STEP", step, &[a, b, before, dt, after])?;
        states(out, "START", &start)?;
        fields(out, "FIELD0", dm, field)
    }

    fn finish(
        &self,
        gas: &PeriodicMhd3,
        dm: &[Point],
        field: &Field,
        closing: &[[f64; 3]],
        opening_debit: &[f64],
        pending: &[f64],
    ) -> Result<()> {
        let mut slot = self.live.borrow_mut();
        let live = slot.as_mut().ok_or("missing common trajectory")?;
        let (n, out) = (live.n, &mut live.out);
        let cells = n.pow(3);
        if !live.fluid_done
            || closing.len() != 2 * cells
            || opening_debit.len() != cells
            || pending.len() != cells
        {
            return Err("incomplete common kick accounting".into());
        }
        let final_state = read_planes(gas, n)?;
        fields(out, "FIELD1", dm, field)?;
        for i in 0..n {
            let mut values = [0.; 5];
            for j in (i..cells).step_by(n) {
                let m = gas.cells()[j].conserved[0];
                values[0] -= opening_debit[j];
                values[1] += m * (live.after * field.force[j][0]);
                values[2] += m * (live.after * closing[j][0]);
                values[3] += pending[j];
                values[4] += pending[j] - opening_debit[j];
            }
            row(out, "KICK", i, &values)?;
        }
        states(out, "FINAL", &final_state)?;
        writeln!(out, "DONE {}", live.step)?;
        let last = live.step == live.last;
        if last {
            writeln!(out, "END {}", live.step)?;
        }
        out.flush()?;
        if last {
            *slot = None;
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{
        coupled,
        infall::{Slabs, Trial},
    };
    use std::{fs, path::Path};

    #[test]
    fn minimum_common_scale_and_boost() -> Result<()> {
        let run = |boost: f64, symmetric: bool| -> Result<_> {
            let last = if symmetric { -1. } else { -0.5 };
            let before = [0., 1., -0.5, last].map(|q| {
                let v = q + boost;
                let thermal = if q == 0. { 0.25 - 1. / 256. } else { 0.25 };
                [0.25, 0.25 * v, 0., 0., thermal + 0.125 * v * v]
            });
            let mut ex = Exchange::new(&before, GAMMA - 1.)?;
            let (minimum, used, terms) = scale(&mut ex, &before, true)?;
            assert_eq!(minimum, used);
            assert!(minimum > 0. && minimum < 1.);
            assert_eq!(terms[0][1] == 0., symmetric);
            assert_eq!(terms[0][2], minimum);
            let mut after = before;
            let mut total = 0.;
            for (i, p) in ex.planes.iter().enumerate() {
                let (j, e) = ex.increment(i);
                after[i][1] += j;
                after[i][4] += e;
                let [a, b, root] = terms[i];
                let gain = |s: f64| s * (a - s * b);
                assert!((heat(after[i])? - p.heat - gain(used)).abs() < 1e-14);
                assert!(gain(used) + 1e-14 >= p.deficit);
                if root > 0. {
                    assert!(gain(0.999 * used) < p.deficit);
                }
                total += gain(used);
            }
            ex.check(&before, &after)?;
            for k in 0..5 {
                let sum: f64 = after.iter().zip(before).map(|(a, b)| a[k] - b[k]).sum();
                assert!(sum.abs() < 1e-14);
            }
            let full_heat: f64 = terms.iter().map(|[a, b, _]| a - b).sum();
            assert!(total < full_heat);
            Ok((used, total))
        };
        for symmetric in [false, true] {
            assert_eq!(run(0., symmetric)?, run(4., symmetric)?);
        }
        let flat = [[0.25, 0., 0., 0., 0.25]; 4];
        let mut ex = Exchange::new(&flat, GAMMA - 1.)?;
        let (minimum, used, terms) = scale(&mut ex, &flat, true)?;
        assert_eq!((minimum, used), (0., 0.));
        assert_eq!(terms, [[0.; 3]; 4]);
        Ok(())
    }

    fn execute(
        dir: &Path,
        trial: Trial,
        face: FaceReconstruction3,
        count: usize,
        tail: &str,
    ) -> Result<String> {
        let model = Slabs {
            trial: Some(trial),
            paired: true,
            face,
            n: 8,
            eps: 1. / 16.,
        };
        let args = format!("crossing 8 64 {count} 0 --face-work {tail}")
            .split_whitespace()
            .map(str::to_owned)
            .collect::<Vec<_>>();
        let mut trace = Vec::new();
        coupled::run_in(&args, &model, dir, &mut trace)?;
        Ok(String::from_utf8(trace)?)
    }

    fn directory(name: &str) -> Result<PathBuf> {
        let dir = std::env::temp_dir().join(format!("c2-common-{name}-{}", std::process::id()));
        fs::create_dir(&dir)?;
        Ok(dir)
    }

    #[test]
    fn reject_wrong_clock_or_restart() -> Result<()> {
        for args in [
            "--common-viscosity bad ledger",
            "--common-viscosity full restart.chk",
            "--common-viscosity scaled ./restart.CHK",
        ] {
            let args = args
                .split_whitespace()
                .map(str::to_owned)
                .collect::<Vec<_>>();
            assert!(Trial::parse(&args).is_err());
        }
        let dir = directory("reject")?;
        for (clock, tail) in [
            (192, ""),
            (192, "--stop-at-step 2"),
            (384, "--stop-at-step 1"),
            (384, "--stop-at-step 3"),
            (192, "--stop-at-step 1 resume missing.chk"),
            (384, "--checkpoint-steps 1 --stop-at-step 2"),
            (768, "--stop-at-step 4"),
        ] {
            let trial = Trial::Common(Ledger::new("scaled", dir.join("bad"))?);
            let err =
                execute(&dir, trial, FaceReconstruction3::LimitedLinear, clock, tail).unwrap_err();
            assert!(
                err.to_string()
                    .contains("common epoch requires a fresh paired")
            );
        }
        assert_eq!(fs::read_dir(&dir)?.count(), 0);
        fs::remove_dir_all(dir)?;
        Ok(())
    }

    #[test]
    fn refinement_clock_matrix() -> Result<()> {
        for rule in ["full", "scaled"] {
            let ledger = Ledger::new(rule, "unused".into())?;
            for n in [0, 4, 8, 16, 32, 64, 128, usize::MAX] {
                for clock in [
                    0,
                    96,
                    192,
                    384,
                    576,
                    768,
                    1536,
                    3072,
                    6144,
                    9216,
                    12288,
                    24576,
                    usize::MAX,
                ] {
                    let allowed = match (rule, n) {
                        ("scaled", 16) => [192, 384, 768, 1536, 3072, 6144, 12288].contains(&clock),
                        ("scaled", 32 | 64) => [192, 384, 768, 1536].contains(&clock),
                        (_, 8 | 16 | 32) => [192, 384].contains(&clock),
                        _ => false,
                    };
                    let selected = ledger.last_step(n, clock);
                    assert_eq!(selected.is_some(), allowed, "{rule} {n} {clock}");
                    if let Some(last) = selected {
                        assert_eq!(192 * last, clock);
                    }
                }
            }
        }
        Ok(())
    }

    #[test]
    fn finest_clock_requires_eight_fresh_steps() -> Result<()> {
        check_fresh_clock("eight", 8)
    }

    #[test]
    fn tail_clock_rejects_partial_or_resumed_runs() -> Result<()> {
        check_fresh_clock("tail", 16)
    }

    #[test]
    fn coupled_driver_accepts_only_registered_subdivision_stops() -> Result<()> {
        check_fresh_clock("fine32", 32)?;
        check_fresh_clock("fine64", 64)
    }

    fn check_fresh_clock(label: &str, steps: usize) -> Result<()> {
        let dir = directory(label)?;
        let path = dir.join("profile");
        let run = |rule: &str, tail: &str| -> Result<_> {
            let model = Slabs {
                trial: Some(Trial::Common(Ledger::new(rule, path.clone())?)),
                paired: true,
                face: FaceReconstruction3::LimitedLinear,
                n: 16,
                eps: 1. / 16.,
            };
            let args = format!("crossing 16 64 {} 0 --face-work {tail}", 192 * steps)
                .split_whitespace()
                .map(str::to_owned)
                .collect::<Vec<_>>();
            let mut trace = Vec::new();
            coupled::run_in(&args, &model, &dir, &mut trace)?;
            Ok(String::from_utf8(trace)?)
        };
        let stop = format!("--stop-at-step {steps}");
        for tail in [
            format!("--stop-at-step {}", steps - 1),
            format!("--stop-at-step {}", steps + 1),
            format!("{stop} --checkpoint-steps 4"),
            format!("{stop} resume missing.chk"),
        ] {
            assert!(run("scaled", &tail).is_err());
        }
        assert!(run("full", &stop).is_err());
        assert_eq!(fs::read_dir(&dir)?.count(), 0);
        let trace = run("scaled", &stop)?;
        assert_eq!(trace.lines().count(), steps + 2);
        let last = trace.lines().last().unwrap().split(',').collect::<Vec<_>>();
        assert_eq!(last[0].parse::<f64>()?, steps as f64);
        assert!((last[1].parse::<f64>()? - 0.25 * 2.5_f64.powf(1. / 192.)).abs() < 1e-15);
        let data = fs::read_to_string(path)?;
        assert_eq!(
            data.lines().filter(|l| l.starts_with("DONE ")).count(),
            steps
        );
        assert!(data.ends_with(&format!("DONE {steps}\nEND {steps}\n")));
        assert_eq!(fs::read_dir(&dir)?.count(), 1);
        fs::remove_dir_all(dir)?;
        Ok(())
    }

    #[test]
    fn full_matches_first_step() -> Result<()> {
        let dir = directory("full")?;
        let path = dir.join("full");
        let run = |trial| {
            execute(
                &dir,
                trial,
                FaceReconstruction3::CartesianDriftHlld,
                192,
                "--stop-at-step 1",
            )
        };
        let old = run(Trial::Viscosity(dir.join("old")))?;
        let new = run(Trial::Common(Ledger::new("full", path.clone())?))?;
        assert_eq!(old, new);
        let ledger = fs::read_to_string(&path)?;
        assert!(ledger.starts_with("C2_COMMON_VISCOSITY_V1 drift full 8 192 "));
        assert!(ledger.ends_with("DONE 1\nEND 1\n"));
        assert_eq!(ledger.lines().count(), 11 * 8 + 5);
        let scale = ledger
            .lines()
            .find(|line| line.starts_with("SCALE "))
            .unwrap();
        assert_eq!(scale.split_whitespace().last().unwrap().parse::<f64>()?, 1.);
        assert_eq!(fs::read_dir(&dir)?.count(), 2);
        fs::remove_dir_all(dir)?;
        Ok(())
    }

    #[test]
    fn half_steps_reach_common_epoch() -> Result<()> {
        let dir = directory("scaled")?;
        let mut epochs = Vec::new();
        for (clock, stop) in [(192, 1), (384, 2)] {
            let path = dir.join(clock.to_string());
            let trial = Trial::Common(Ledger::new("scaled", path.clone())?);
            let csv = execute(
                &dir,
                trial,
                FaceReconstruction3::LimitedLinear,
                clock,
                &format!("--stop-at-step {stop}"),
            )?;
            assert_eq!(csv.lines().count(), stop + 2);
            let row = csv.lines().last().unwrap().split(',').collect::<Vec<_>>();
            assert_eq!(row[0].parse::<f64>()?, stop as f64);
            epochs.push(row[1].parse::<f64>()?);
            let data = fs::read_to_string(path)?;
            assert!(data.ends_with(&format!("DONE {stop}\nEND {stop}\n")));
            let rows = |tag: &str| {
                data.lines()
                    .filter_map(|s| s.strip_prefix(tag))
                    .collect::<Vec<_>>()
            };
            for tag in [
                "START ", "FIELD0 ", "OPEN ", "FLUX ", "BEFORE ", "AFTER ", "PLANE ", "RIGHT ",
                "FIELD1 ", "KICK ", "FINAL ",
            ] {
                assert_eq!(rows(tag).len(), 8 * stop, "{tag}");
            }
            if stop == 2 {
                assert_eq!(rows("FINAL ")[..8], rows("START ")[8..]);
                assert_eq!(rows("FIELD1 ")[..8], rows("FIELD0 ")[8..]);
            }
            let scales = rows("SCALE ");
            assert_eq!(scales.len(), stop);
            for s in scales {
                let mut pair = s.split_whitespace();
                let a = pair.next().unwrap().parse::<f64>()?;
                assert_eq!(a, pair.next().unwrap().parse::<f64>()?);
                assert!((0. ..=1.).contains(&a));
            }
        }
        assert_eq!(epochs[0], epochs[1]);
        assert!((epochs[0] - 0.25 * 2.5_f64.powf(1. / 192.)).abs() < 1e-15);
        assert_eq!(fs::read_dir(&dir)?.count(), 2);
        fs::remove_dir_all(dir)?;
        Ok(())
    }
}
