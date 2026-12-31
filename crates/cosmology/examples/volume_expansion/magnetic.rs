//! Synchronized source splitting on the original volume-gravity fixture.
//! All force calls use the accepted integrating volumes. The optional
//! --volume-work source changes energy alone, using the full crossed
//! potentials. The original signed face estimate remains diagnostic.
use super::*;
use measure::row;
use mhd_vector_pot::{moving3::StageReport3, operators3::independent_divergences};

#[path = "magnetic/transport.rs"]
mod transport;

#[cfg(test)]
#[path = "magnetic/tests.rs"]
mod tests;

#[derive(Clone, Copy, Debug, PartialEq)]
pub(super) struct Case {
    setup: Setup,
    guide: bool,
    volume_work: bool,
    axes: bool,
}

impl Case {
    pub(super) fn parse(args: &[&str]) -> Result<Self> {
        let (values, volume_work) = match args {
            [values @ .., "--volume-work"] => (values, true),
            values => (values, false),
        };
        let [regime, seed, field @ ("zero" | "guide"), count] = values else {
            return Err("expected magnetic static|expanding uniform|offset|axes zero|guide 2|4 [--volume-work]".into());
        };
        let axes = *seed == "axes";
        check(
            !axes || (*regime == "expanding" && *field == "guide"),
            "transverse control needs expanding guide",
        )?;
        let mut setup = Setup::parse(&[regime, if axes { "offset" } else { seed }, "30", count])?;
        check(setup.offset || setup.steps == 2, "uniform needs two steps")?;
        setup.restart = setup.steps == 4;
        Ok(Self {
            setup,
            guide: *field == "guide",
            axes,
            volume_work,
        })
    }

    fn bc(self) -> f64 {
        if self.guide { 0.25 * MG.sqrt() } else { 0. }
    }

    fn tag(self) -> &'static str {
        match (self.axes, self.volume_work, self.guide) {
            (true, true, _) => "volume-expansion-axes-work-v1",
            (true, false, _) => "volume-expansion-axes-v1",
            (false, true, true) => "volume-expansion-guide-work-v1",
            (false, true, false) => "volume-expansion-zero-work-v1",
            (false, false, true) => "volume-expansion-guide-v2",
            (false, false, false) => "volume-expansion-zero-v2",
        }
    }
}

pub(super) struct Fields {
    pub guide: bool,
    pub cells: [[f64; 13]; N],
    pub summary: [f64; 7],
}

impl Fields {
    fn read(gas: &PeriodicMhd3, a: f64, guide: bool) -> Result<Self> {
        let div = &independent_divergences(gas.geometry(), &[gas.field()])?[0];
        let mut summary = [0_f64; 7];
        let mut cells = [[0.; 13]; N];
        check(
            [
                gas.cells().len(),
                div.cell_ls.len(),
                div.face_mean.len(),
                div.face_limited.len(),
            ] == [N; 4],
            "magnetic cell inventory",
        )?;
        for (i, c) in gas.geometry().cells().iter().enumerate() {
            let b = gas.field()[i];
            let state = gas.cells()[i];
            let w = gas.generator_velocities()[&c.generator.id];
            let d = [div.cell_ls[i], div.face_mean[i], div.face_limited[i]];
            for k in 0..3 {
                summary[k] += c.volume * b[k] / a.sqrt();
                summary[k + 4] = summary[k + 4].max(c.volume.cbrt() * d[k].abs() / a.sqrt());
            }
            summary[3] += 0.5 * c.volume * dot(b, b);
            cells[i][..3].copy_from_slice(&state.potential);
            cells[i][3] = state.phi;
            cells[i][4..7].copy_from_slice(&b);
            cells[i][7..10].copy_from_slice(&w);
            cells[i][10..].copy_from_slice(&d);
        }
        Ok(Self {
            guide,
            cells,
            summary,
        })
    }
}

struct Evolution {
    gas: PeriodicMhd3,
    points: Vec<Point>,
    case: Case,
    step: usize,
}

impl Evolution {
    fn initial(case: Case) -> Result<Self> {
        let field = [0., case.setup.a(0).sqrt() * case.bc(), 0.];
        let (gas, points) = State::seed_with_transverse_motion(case.setup, field, case.axes)?;
        Ok(Self {
            gas,
            points,
            case,
            step: 0,
        })
    }

    fn save(&self) -> Result<Vec<u8>> {
        let metadata = State::metadata(self.case.tag(), self.case.setup, self.step, &self.points);
        self.gas.checkpoint_bytes(&metadata)
    }

    fn restore(case: Case, bytes: &[u8]) -> Result<Self> {
        let (gas, metadata) = PeriodicMhd3::from_checkpoint(bytes)?;
        let (step, points) = State::read_metadata(case.tag(), case.setup, gas.time(), &metadata)?;
        let state = Self {
            gas,
            points,
            case,
            step,
        };
        check(
            state.save()? == bytes,
            "magnetic checkpoint does not round trip",
        )?;
        Ok(state)
    }

    fn sample(&self) -> Result<Sample> {
        let setup = self.case.setup;
        let fields = Fields::read(&self.gas, setup.a(self.step), self.case.guide)?;
        Sample::snapshot(
            &self.gas,
            &self.points,
            setup,
            self.step,
            &digest(&self.save()?),
            Some(&fields),
        )
    }

    fn advance(
        &mut self,
        pm: &ParticleMesh,
        old: &Sample,
        budget: &mut Budget,
    ) -> Result<(Sample, String)> {
        // The extra work solve and pressure validation are late in the step.
        // On rejection restore both species and leave the budget untouched.
        if !self.case.volume_work {
            return self.attempt(pm, old, budget);
        }
        let backup = self.save()?;
        let mut trial = *budget;
        match self.attempt(pm, old, &mut trial) {
            Ok(data) => {
                *budget = trial;
                Ok(data)
            }
            Err(error) => {
                *self = Self::restore(self.case, &backup)?;
                Err(error)
            }
        }
    }

    fn attempt(
        &mut self,
        pm: &ParticleMesh,
        old: &Sample,
        budget: &mut Budget,
    ) -> Result<(Sample, String)> {
        let setup = self.case.setup;
        let t = setup.interval(self.step)?;
        let pre = self
            .case
            .volume_work
            .then(|| transport::Opening::capture(self));
        let i = self.step + 1;
        let mid = (t.a * t.b).sqrt();
        let mut sources = String::new();
        let open = Force::base(pm, &self.gas, &self.points)?;
        let mut kick = Kick::default();
        kick.gas(&mut self.gas, &open.value.acceleration.gas, t.k0)?;
        // The point kick and its ballistic drift are independent of the gas
        // source. Publish the new positions only at the end of the drift.
        let mut drifted = self.points.clone();
        let (w0, r0) = kick_points(
            &mut drifted,
            &open.value.acceleration.particles,
            t.k0,
            t.drift,
        )?;
        let first = source(&mut self.gas, t.a, mid, i, "open", &mut sources)?;
        let report = self.gas.step_with_motion(MOTION, t.drift, 100_000)?;
        self.points = drifted;
        let second = source(&mut self.gas, mid, t.b, i, "close", &mut sources)?;
        let close = Force::base(pm, &self.gas, &self.points)?;
        let paired = if let Some(pre) = pre {
            Some(pre.close(pm, self, t, [&open, &close], &report.corrector, &mut kick)?)
        } else {
            kick.gas(&mut self.gas, &close.value.acceleration.gas, t.k1)?;
            None
        };
        let (w1, r1) = kick_points(
            &mut self.points,
            &close.value.acceleration.particles,
            t.k1,
            0.,
        )?;
        self.step = i;
        check(
            self.gas.time() == setup.time(i)?,
            "missed synchronized interval",
        )?;
        if !setup.offset {
            check(open.a_max.max(close.a_max) <= 1e-10, "uniform force")?;
        } else if i == 1 {
            check(norm(open.gas) > 1e-10, "missing initial exchange")?;
        }

        let new = self.sample()?;
        let mut text = String::new();
        open.write(&mut text, i, "open")?;
        close.write(&mut text, i, "close")?;
        text.push_str(&sources);
        let [f0, f1] = report.face_reconstruction_fallbacks;
        stage(&mut text, i, "predictor", f0, &report.predictor)?;
        stage(&mut text, i, "corrector", f1, &report.corrector)?;
        let gcl = report
            .predictor
            .max_gcl_residual
            .max(report.corrector.max_gcl_residual);
        let flow = faces(
            &mut text,
            i,
            t,
            &report.corrector,
            [&open, &close],
            [old, &new],
        )?;
        let magnetic = first + second;
        let work_error = kick.error + r0 + r1;
        let dm_work = w0 + w1;
        let (u0, u1) = (open.value.energy(), close.value.energy());
        let expansion = 0.5 * (t.b - t.a) * (u0 + u1);
        let (deg, dkd) = (new.eg - old.eg, new.kd - old.kd);
        let defect = deg + dkd + 0.5 * (t.a + t.b) * (u1 - u0) - magnetic;
        if let Some(record) = paired {
            check(
                (defect - (dkd - record.point_work)).abs() <= 1e-11,
                "remaining particle work",
            )?;
            text.push_str(&record.text);
        }
        budget.start.get_or_insert(old.eg + old.kd + t.a * u0);
        budget.end = new.eg + new.kd + t.b * u1;
        budget.magnetic += magnetic;
        budget.deformation = budget.deformation.max(new.volume_change);
        let sums = &mut budget.sums;
        sums.work_error += work_error;
        sums.mass_error += flow.error;
        sums.transported += flow.transported;
        sums.expansion += expansion;
        sums.defect += defect;
        check(
            sums.work_error <= 1e-10
                && sums.mass_error <= 1e-10
                && (deg - kick.work - magnetic).abs() <= 1e-10
                && (dkd - dm_work).abs() <= 1e-10,
            "magnetic gas, particle work or face accounting",
        )?;
        row(
            &mut text,
            &format!("STEP i={i}"),
            "k0 drift k1 gas_work dm_work work_error transported face_work mass_error gcl expansion defect magnetic",
            &[
                t.k0,
                t.drift,
                t.k1,
                kick.work,
                dm_work,
                work_error,
                flow.transported,
                flow.work,
                flow.error,
                gcl,
                expansion,
                defect,
                magnetic,
            ],
        )?;
        text.push_str(&new.text);
        Ok((new, text))
    }
}

#[derive(Default)]
struct Kick {
    cell: [f64; N],
    work: f64,
    error: f64,
}

impl Kick {
    fn gas(&mut self, gas: &mut PeriodicMhd3, field: &[Vec3], factor: f64) -> Result<()> {
        let before = gas.cells().to_vec();
        gas.kick_synchronized_mhd(field, factor)?;
        for (i, ((x, y), &g)) in before.iter().zip(gas.cells()).zip(field).enumerate() {
            let mean_momentum = from_fn(|k| 0.5 * (x.conserved[k + 1] + y.conserved[k + 1]));
            let change = y.conserved[4] - x.conserved[4];
            self.cell[i] += change;
            self.work += change;
            self.error += (change - factor * dot(g, mean_momentum)).abs();
        }
        Ok(())
    }
}

fn source(
    gas: &mut PeriodicMhd3,
    a: f64,
    b: f64,
    i: usize,
    side: &str,
    text: &mut String,
) -> Result<f64> {
    let time = gas.time();
    let epoch = gas.geometry().epoch();
    let velocities = gas.generator_velocities().clone();
    let old = gas.cells().to_vec();
    let q = gas.primitives().to_vec();
    let work = gas.expand_synchronized_mhd(a, b)?;
    check(
        gas.time() == time
            && gas.geometry().epoch() == epoch
            && gas.generator_velocities() == &velocities,
        "moving expansion changed time, geometry or velocity",
    )?;
    let (mut integral, mut pressure, mut flux) = (0., 0_f64, 0_f64);
    let mut body = String::new();
    for (id, (x, y)) in old.iter().zip(gas.cells()).enumerate() {
        check(
            x.conserved[..4] == y.conserved[..4],
            "source changed mass or momentum",
        )?;
        let (p0, p1) = (q[id].pressure, gas.primitives()[id].pressure);
        let (v0, v1) = (q[id].magnetic, gas.field()[id]);
        integral += 0.5 * gas.geometry().cells()[id].volume * dot(v0, v0) / a;
        pressure = pressure.max((p1 / p0 - 1.).abs());
        for (u, v) in v0.into_iter().zip(v1) {
            flux = flux.max((v / b.sqrt() - u / a.sqrt()).abs());
        }
        let [_, px, py, pz, e0] = x.conserved;
        let [ax, ay, az] = x.potential;
        let [dx, dy, dz] = y.potential;
        row(
            &mut body,
            &format!("SRC i={i} side={side} id={id}"),
            "px py pz e0 e1 p0 p1 ax0 ay0 az0 phi0 bx0 by0 bz0 ax1 ay1 az1 phi1 bx1 by1 bz1",
            &[
                px,
                py,
                pz,
                e0,
                y.conserved[4],
                p0,
                p1,
                ax,
                ay,
                az,
                x.phi,
                v0[0],
                v0[1],
                v0[2],
                dx,
                dy,
                dz,
                y.phi,
                v1[0],
                v1[1],
                v1[2],
            ],
        )?;
    }
    row(
        text,
        &format!("SOURCE i={i} side={side}"),
        "a b integral work pressure_error flux_error",
        &[a, b, integral, work, pressure, flux],
    )?;
    text.push_str(&body);
    Ok(work)
}

fn stage(
    text: &mut String,
    i: usize,
    side: &str,
    fallback: usize,
    report: &StageReport3,
) -> Result<()> {
    check(
        report.max_gcl_residual <= 1e-12
            && report.min_density > 0.
            && report.min_pressure > 0.
            && report.magnetic_transfers.len() == N
            && report.exchanges.len() == 3 * N,
        "invalid moving MHD stage",
    )?;
    let [geometry, raw, screened]: Vec3 =
        from_fn(|k| report.magnetic_transfers.iter().map(|x| x[k]).sum());
    let [bx, by, bz] = report.mean_field;
    let s = report.solve;
    row(
        text,
        &format!(
            "STAGE i={i} side={side} iterations={} fallback={fallback}",
            s.iterations
        ),
        "rhs residual gcl correction rho_min p_min bx by bz geometry raw screened",
        &[
            s.rhs_norm,
            s.true_residual,
            report.max_gcl_residual,
            report.max_relative_sweep_correction,
            report.min_density,
            report.min_pressure,
            bx,
            by,
            bz,
            geometry,
            raw,
            screened,
        ],
    )
}

struct Flow {
    error: f64,
    transported: f64,
    work: f64,
}

fn faces(
    text: &mut String,
    i: usize,
    t: Interval,
    report: &StageReport3,
    [open, close]: [&Force; 2],
    [old, new]: [&Sample; 2],
) -> Result<Flow> {
    let phi =
        |j: usize| 0.5 * (t.a * open.value.gas_potential[j] + t.b * close.value.gas_potential[j]);
    let mut inflow = [0.; N];
    let (mut work, mut transported) = (0., 0.);
    for (key, values) in &report.exchanges {
        let FaceKey3::Interior {
            lo,
            hi,
            hi_image: Image3([ix, iy, iz]),
        } = key
        else {
            return Err("nonperiodic moving face".into());
        };
        let lo = lo.entity().counter() as usize;
        let hi = hi.entity().counter() as usize;
        check(lo < hi && hi < N, "unexpected moving face owners")?;
        let m = values[0];
        inflow[lo] -= m;
        inflow[hi] += m;
        transported += m.abs();
        work += m * (phi(lo) - phi(hi));
        row(
            text,
            &format!("FACE i={i} lo={lo} hi={hi} ix={ix} iy={iy} iz={iz}"),
            "mass px py pz energy bx by bz",
            values,
        )?;
    }
    let error = (0..N)
        .map(|j| (new.mass[j] - old.mass[j] - inflow[j]).abs())
        .sum();
    Ok(Flow {
        error,
        transported,
        work,
    })
}

#[derive(Default, Clone, Copy)]
struct Budget {
    sums: measure::Totals,
    start: Option<f64>,
    end: f64,
    magnetic: f64,
    deformation: f64,
}

pub(super) fn run(case: Case) -> Result<()> {
    let timer = Instant::now();
    let setup = case.setup;
    let mut run = Evolution::initial(case)?;
    let pm = ParticleMesh::gaussian_split(setup.pm, 1., SOFTENING)?;
    println!(
        "CASE version={} regime={} seed={} pm={} steps={} restart={} refine=0 field={} guide={:.17e}",
        if case.volume_work { 3 } else { 2 },
        if setup.expanding {
            "expanding"
        } else {
            "static"
        },
        if case.axes {
            "axes"
        } else if setup.offset {
            "offset"
        } else {
            "uniform"
        },
        setup.pm,
        setup.steps,
        u8::from(setup.restart),
        if case.guide { "guide" } else { "zero" },
        case.bc()
    );
    let mut old = run.sample()?;
    print!("{}", old.text);
    let mut budget = Budget::default();
    let half = setup.steps / 2;
    let mut mid = Vec::new();
    let mut tail = Vec::new();
    for i in 1..=setup.steps {
        let (new, text) = run.advance(&pm, &old, &mut budget)?;
        print!("{text}");
        if setup.restart {
            if i == half {
                mid = run.save()?;
            }
            if i > half {
                tail.push(text);
            }
        }
        old = new;
    }
    let sums = &budget.sums;
    check(
        (run.gas.time() - WIDTH).abs() <= 1e-14,
        "wrong magnetic drift endpoint",
    )?;
    if setup.offset {
        check(
            budget.deformation > 1e-10 && sums.transported > 1e-10,
            "missing deformation or mass transfer",
        )?;
    }
    let closure = budget.end
        - budget.start.ok_or("empty magnetic trajectory")?
        - sums.expansion
        - sums.defect
        - budget.magnetic;
    check(closure.abs() <= 1e-11, "magnetic energy accounting")?;
    if setup.restart {
        let mut resumed = Evolution::restore(case, &mid)?;
        let mut before = resumed.sample()?;
        let mut replay = Budget::default();
        for expected in tail {
            let (after, text) = resumed.advance(&pm, &before, &mut replay)?;
            check(expected == text, "different magnetic restart records")?;
            before = after;
        }
        let bytes = run.save()?;
        check(
            resumed.save()? == bytes,
            "different final magnetic checkpoint",
        )?;
        println!(
            "RESTART start={half} rows={half} middle={} final={}",
            digest(&mid),
            digest(&bytes)
        );
    }
    let seconds = timer.elapsed().as_secs_f64();
    let rss = peak_kib()?;
    println!(
        "END steps={} work_error={:.17e} mass_error={:.17e} transported={:.17e} expansion={:.17e} defect={:.17e} closure={closure:.17e} seconds={seconds:.17e} rss_kib={rss} magnetic={:.17e}",
        setup.steps,
        sums.work_error,
        sums.mass_error,
        sums.transported,
        sums.expansion,
        sums.defect,
        budget.magnetic,
    );
    Ok(())
}
