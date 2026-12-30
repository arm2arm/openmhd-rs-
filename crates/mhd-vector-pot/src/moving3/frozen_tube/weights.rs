//! Two-pass screen weights on identical coupled trajectories.
use super::*;

fn weight(sim: &PeriodicMhd3, name: &str) -> Result<f64> {
    let scales = sim.induction_screen_scales().ok_or("missing mesh screen")?;
    let s = (1. / sim.cells().len() as f64).cbrt().powi(2);
    if scales.iter().any(|&v| v != s) {
        return Err("unexpected reference screen".into());
    }
    Ok(match name {
        "quarter" => s / 4.,
        "mesh" => s,
        "d64" => 1. / 64.,
        "d8" => 1. / 8.,
        "one" => 1.,
        "eight" => 8.,
        _ => return Err("unregistered tube weight".into()),
    })
}

fn norm(v: &[Vec3]) -> f64 {
    v.iter().map(|&x| dot(x, x)).sum::<f64>().sqrt()
}

pub(super) struct Sweep<W: Write = BufWriter<std::fs::File>> {
    screen: ScreenedCurl,
    identity: bool,
    first_only: bool,
    out: W,
}

impl Sweep {
    pub(super) fn new(sim: &PeriodicMhd3, name: &str) -> Result<Self> {
        Self::open(
            sim,
            name,
            BufWriter::new(std::fs::File::create_new("weights.txt")?),
        )
    }
}

impl<W: Write> Sweep<W> {
    fn open(sim: &PeriodicMhd3, name: &str, mut out: W) -> Result<Self> {
        let first_only = matches!(name, "first-mesh" | "first-one");
        let name = if first_only { &name[6..] } else { name };
        let lambda = weight(sim, name)?;
        let (screen, _) = ScreenedCurl::tube_screen(sim.epoch.magnetic.samples(), lambda)?;
        let tag = if first_only {
            "TUBE_FIRST_1"
        } else {
            "TUBE_WEIGHT_1"
        };
        writeln!(out, "{tag} {name} {lambda:.17e}")?;
        Ok(Self {
            screen,
            identity: !first_only && name == "mesh",
            first_only,
            out,
        })
    }

    pub(super) fn observe(
        &mut self,
        stage: AcceptedStages<'_>,
        shadow: &[Gauge],
        step: u32,
    ) -> Result<Pair> {
        let mut j = 0;
        replay_with(stage, shadow, self.identity, |defect, dt| {
            let (parts, report) = self.screen.parts(defect, dt, None)?;
            let [first, second] = parts.each_ref().map(|p| norm(p));
            let SolveReport {
                iterations,
                rhs_norm,
                true_residual,
            } = report;
            if [first, second, rhs_norm]
                .iter()
                .any(|&x| !x.is_finite() || x <= 0.)
                || !(0. ..=1e-9).contains(&true_residual)
            {
                return Err("invalid two-pass tube solve".into());
            }
            writeln!(
                self.out,
                "{step} {j} {first:.17e} {second:.17e} {rhs_norm:.17e} {true_residual:.17e} {iterations}"
            )?;
            j += 1;
            // In the pass-count control compute the remainder for diagnosis,
            // but discard it before updating the predictor or accepted state.
            Ok(Some(if self.first_only {
                let [first, _] = parts;
                first
            } else {
                projection::sum_of(&parts)
            }))
        })
    }

    pub(super) fn check(&mut self, sim: &PeriodicMhd3, pair: &Pair) -> Result<()> {
        if self.identity
            && (pair.shadow[0] != pair.reference_predictor
                || pair.shadow[1] != sim.field()
                || pair.next != potentials(sim.cells()))
        {
            return Err("mesh-weight replay differs from reference".into());
        }
        self.out.flush()?;
        Ok(())
    }
}

#[test]
fn invalid_weight() -> Result<()> {
    let sim = tube(8)?;
    for v in [0., -1., f64::NAN, f64::INFINITY] {
        assert!(ScreenedCurl::tube_screen(sim.epoch.magnetic.samples(), v).is_err());
    }
    assert!(weight(&sim, "other").is_err());
    Ok(())
}

#[test]
fn mesh_identity() -> Result<()> {
    let mut sim = tube(8)?;
    let mut sweep = Sweep::open(&sim, "mesh", Vec::new())?;
    let mut shadow = potentials(sim.cells());
    for step in 1..=3 {
        let (_, pair) = sim.step_observing::<false, _>(
            1. / 512.,
            None,
            |_| {},
            |s| sweep.observe(s, &shadow, step),
        )?;
        sweep.check(&sim, &pair)?;
        shadow = pair.next;
    }
    assert_eq!(String::from_utf8(sweep.out)?.lines().count(), 7);
    Ok(())
}

#[test]
fn first_increment() -> Result<()> {
    let mut sim = tube(8)?;
    let mut sweep = Sweep::open(&sim, "first-mesh", Vec::new())?;
    let shadow = potentials(sim.cells());
    let dt = 1. / 512.;
    let ([first, _], _) = sim.epoch.screen.parts(&sim.staged.defect, dt, None)?;
    let mut expected = advance(&shadow, &sim.staged, None, dt)?;
    for (q, v) in expected.iter_mut().zip(first) {
        q.a = add(q.a, v);
    }
    let predicted = curl(&sim, &expected)?;
    let (_, pair) =
        sim.step_observing::<false, _>(dt, None, |_| {}, |s| sweep.observe(s, &shadow, 1))?;
    assert_eq!(pair.shadow[0], predicted);
    assert_ne!(pair.reference_predictor, predicted);
    assert_ne!(sim.field(), pair.shadow[1]);
    assert!(sweep.out.starts_with(b"TUBE_FIRST_1 mesh "));
    Ok(())
}

#[test]
fn squared_remainder() -> Result<()> {
    let sim = tube(8)?;
    // A transverse Fourier mode is an eigenvector of Cᵀ V C on this grid.
    let a: Vec<_> = (0..sim.cells().len())
        .map(|i| [0., (std::f64::consts::TAU * (i % 8) as f64 / 8.).sin(), 0.])
        .collect();
    let target = sim.epoch.screen.direct(&a)?;
    let eigenvalue = 8_f64.powi(-3) * (norm(&target) / norm(&a)).powi(2);
    let mut last = 0.;
    for name in ["quarter", "mesh", "d64", "d8", "one", "eight"] {
        let (screen, d) =
            ScreenedCurl::tube_screen(sim.epoch.magnetic.samples(), weight(&sim, name)?)?;
        let (parts, report) = screen.parts(&target, 1., None)?;
        let remainder = |inc: &[Vec3]| -> Result<f64> {
            let difference: Vec<_> = target
                .iter()
                .zip(screen.direct(inc)?)
                .map(|(&x, y)| sub(x, y))
                .collect();
            Ok(norm(&difference) / norm(&target))
        };
        let predicted = d[1] / (eigenvalue + d[1]);
        let ratio = remainder(&projection::sum_of(&parts))?;
        assert!(report.true_residual <= 1e-9);
        assert!((remainder(&parts[0])? - predicted).abs() < 1e-10);
        assert!((ratio - predicted.powi(2)).abs() < 1e-10 && ratio > last);
        last = ratio;
    }
    Ok(())
}

#[test]
#[ignore = "one registered two-pass weight per REANA workflow"]
fn trajectory() -> Result<()> {
    let name = std::env::var("WEIGHT")?;
    if name.starts_with("first-") {
        return Err("use the separate first-increment control".into());
    }
    registered(Some(&name))
}

#[test]
#[ignore = "apply only the first increment on the registered short tube"]
fn first_pass() -> Result<()> {
    let name = std::env::var("WEIGHT")?;
    if !matches!(name.as_str(), "mesh" | "one")
        || std::env::var("PAIR_N")? != "16"
        || std::env::var("PAIR_STOP")? != "short"
    {
        return Err("unregistered first-increment replay".into());
    }
    registered(Some(&format!("first-{name}")))
}
