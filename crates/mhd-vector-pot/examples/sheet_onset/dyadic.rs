//! Two starting caps for the same finite-amplitude sheet. Keep each halving
//! for the rest of the trajectory and preserve every rejected stage.
use super::{
    Blend, COLUMNS, Case, N, USAGE, cadence, digest, numbers, sample, verified_checkpoint, work,
};
use mhd_vector_pot::shearing::{ContactRejection, ContactStep, ShearingBox, StageLimit};
use std::io::{BufWriter, Write};

const TICKS: u32 = 1 << 16;
const SAMPLE: u32 = TICKS / 16;

#[derive(Clone, Copy, PartialEq)]
pub(super) enum Series {
    Dyadic,
    Trace,
    Cadence,
    Work,
    Balanced,
    Strip(usize),
    Square(usize),
}

impl Series {
    pub fn sized(command: &str, nx: &str) -> Result<Self, String> {
        let n = match nx {
            "128" => 128,
            "192" => 192,
            "256" => 256,
            _ => return Err(USAGE.into()),
        };
        match command {
            "strip" => Ok(Self::Strip(n)),
            "square" => Ok(Self::Square(n)),
            _ => Err(USAGE.into()),
        }
    }

    fn clock(self, cap: &str) -> Result<Clock, String> {
        match (self, cap) {
            (Self::Square(_), "1024") => Ok(Clock {
                ticks: 0,
                stride: TICKS / 1024,
                steps: 0,
            }),
            (Self::Square(_), "512") => Clock::new(cap),
            (Self::Square(_), _) => Err(USAGE.into()),
            _ => Clock::new(cap),
        }
    }

    pub fn parse(command: &str, end: &str) -> Result<Self, String> {
        match (command, end) {
            ("dyadic", "6" | "12" | "18") => Ok(Self::Dyadic),
            ("trace", "6") => Ok(Self::Trace),
            ("cadence", "6" | "12" | "18") => Ok(Self::Cadence),
            ("balanced", "6" | "12" | "18") => Ok(Self::Balanced),
            ("stage-work", "18") => Ok(Self::Work),
            _ => Err(USAGE.into()),
        }
    }

    fn header(self) -> &'static str {
        match self {
            Self::Dyadic => "SHEET_DYADIC_V1",
            Self::Trace => "SHEET_TRACE_V1",
            Self::Balanced => "SHEET_BALANCED_V1",
            Self::Strip(_) => "SHEET_STRIP_V1",
            Self::Square(_) => "SHEET_SQUARE_V1",
            Self::Cadence | Self::Work => "SHEET_CADENCE_V1",
        }
    }

    fn case(self, name: &str, mode: &str, end: &str) -> Result<Case, String> {
        if matches!(self, Self::Work | Self::Strip(_)) && (mode != "axis" || end != "18") {
            return Err(USAGE.into());
        }
        if matches!(self, Self::Square(_)) && mode != "axis" {
            return Err(USAGE.into());
        }
        Case::parse(name, mode, end)
    }
}

struct Clock {
    ticks: u32,
    stride: u32,
    steps: usize,
}

impl Clock {
    fn new(cap: &str) -> Result<Self, String> {
        let factor = match cap {
            "256" => 256,
            "512" => 512,
            _ => return Err(USAGE.into()),
        };
        Ok(Self {
            ticks: 0,
            stride: TICKS / factor,
            steps: 0,
        })
    }

    fn ceiling(&self) -> f64 {
        f64::from(self.stride) / f64::from(TICKS)
    }

    fn commit(&mut self, dt: f64, end: f64, rejections: usize) -> Result<(), String> {
        if rejections > self.stride.trailing_zeros() as usize {
            return Err("dyadic sheet exceeded the minimum interval".into());
        }
        let stride = self.stride >> rejections;
        let ticks = self
            .ticks
            .checked_add(stride)
            .ok_or("sheet clock overflow")?;
        if dt * f64::from(TICKS) != f64::from(stride)
            || end * f64::from(TICKS) != f64::from(ticks)
            || !self.ticks.is_multiple_of(stride)
        {
            return Err("accepted interval disagrees with the dyadic clock".into());
        }
        self.steps += 1;
        self.ticks = ticks;
        self.stride = stride;
        Ok(())
    }
}

fn stage(out: &mut impl Write, step: usize, j: usize, r: &StageLimit) -> std::io::Result<()> {
    writeln!(
        out,
        "LIMIT {step} {j} {} {} {} {} {} {} {}",
        r.time, r.cell, r.signal, r.transport, r.low, r.high, r.conductance
    )
}

fn reject(out: &mut impl Write, k: usize, rejected: &ContactRejection) -> Result<(), String> {
    let count = rejected.limits.iter().take_while(|r| r.is_some()).count();
    if rejected.limits[count..].iter().any(Option::is_some) {
        return Err("incomplete or non-atomic rejected attempt".into());
    }
    writeln!(
        out,
        "TRY {k} {} {} {count} {} {}",
        rejected.dt,
        rejected.reason.as_str(),
        rejected.before,
        rejected.after
    )
    .map_err(|e| e.to_string())?;
    for (i, r) in rejected.limits.iter().flatten().enumerate() {
        stage(out, k, i + 1, r).map_err(|e| e.to_string())?;
    }
    out.flush().map_err(|e| e.to_string())
}

fn accepted(out: &mut impl Write, k: usize, attempt: &ContactStep) -> Result<(), String> {
    writeln!(out, "TRY {k} {} ok 3 - -", attempt.dt).map_err(|e| e.to_string())?;
    for (i, r) in attempt.limits.iter().enumerate() {
        stage(out, k, i + 1, r).map_err(|e| e.to_string())?;
    }
    Ok(())
}

fn record(
    out: &mut impl Write,
    sim: &ShearingBox,
    clock: &Clock,
    blend: &mut Blend,
) -> Result<(), String> {
    let values = sample(sim, blend)?;
    writeln!(
        out,
        "ROW {:.16e} {} {}",
        sim.snapshot().time,
        clock.steps,
        numbers(&values)
    )
    .map_err(|e| e.to_string())
}

pub(super) fn run(
    name: &str,
    mode: &str,
    cap: &str,
    end: &str,
    series: Series,
) -> Result<(), String> {
    let case = series.case(name, mode, end)?;
    let mut clock = series.clock(cap)?;
    let mut sim = match series {
        Series::Strip(nx) => case.strip(nx)?,
        Series::Square(n) => case.start(n)?,
        _ => case.start(N)?,
    };
    let mut blend = Blend::default();
    let executable = std::env::current_exe()
        .and_then(std::fs::read)
        .map_err(|e| e.to_string())?;
    let mut out = BufWriter::new(std::io::stdout().lock());
    let header = series.header();
    let balanced = matches!(
        series,
        Series::Balanced | Series::Strip(_) | Series::Square(_)
    );
    let mut fine =
        (balanced || matches!(series, Series::Cadence | Series::Work)).then(Blend::default);
    let mut ledger = (balanced || series == Series::Work).then(|| work::Ledger::new(&sim));
    let shape = match series {
        Series::Square(n) => format!(" {n} {n}"),
        Series::Strip(nx) => format!(" {nx} {}", nx / 32),
        _ => String::new(),
    };
    writeln!(
        out,
        "{header} {name} {mode} {cap} {end}{shape} {}",
        digest(&executable)
    )
    .map_err(|e| e.to_string())?;
    writeln!(out, "COLUMNS {COLUMNS}").map_err(|e| e.to_string())?;
    if let Some(fine) = &mut fine {
        cadence::record(&mut out, &sim, 0, Some(fine))?;
    }
    record(&mut out, &sim, &clock, &mut blend)?;
    let goal = TICKS * case.end as u32;
    while clock.ticks < goal {
        let report = |r: &ContactRejection| reject(&mut out, clock.steps + 1, r);
        let depth = clock.stride.trailing_zeros();
        let trial = if balanced {
            sim.step_balanced_contact_dyadic(clock.ceiling(), depth, report)
        } else if series != Series::Dyadic {
            sim.step_trace_contact_dyadic(clock.ceiling(), depth, report)
        } else {
            sim.step_contact_dyadic_traced(clock.ceiling(), depth, report)
        }
        .map_err(|e| format!("step {} at tick {}: {e}", clock.steps + 1, clock.ticks))?;
        clock.commit(trial.dt, sim.snapshot().time, trial.rejected.len())?;
        accepted(&mut out, clock.steps, &trial)?;
        blend.observe_interval(trial.work, trial.dt)?;
        if let Some(ledger) = &mut ledger {
            ledger.accept(clock.steps, trial.dt, trial.work)?;
        }
        if let Some(fine) = &mut fine {
            fine.observe_interval(trial.work, trial.dt)?;
            let boundary = clock.ticks.is_multiple_of(TICKS / 64);
            cadence::record(&mut out, &sim, clock.steps, boundary.then_some(fine))?;
        }
        if clock.ticks.is_multiple_of(SAMPLE) {
            record(&mut out, &sim, &clock, &mut blend)?;
            if let Some(ledger) = &mut ledger
                && clock.ticks.is_multiple_of(TICKS)
            {
                ledger.record(&mut out, &sim)?;
            }
            out.flush().map_err(|e| e.to_string())?;
        }
        if clock.ticks.is_multiple_of(6 * TICKS) {
            let hash = verified_checkpoint(&sim)?;
            writeln!(out, "CELLS {}", sim.snapshot().state.len()).map_err(|e| e.to_string())?;
            for cell in &sim.snapshot().state {
                writeln!(out, "CELL {}", numbers(&cell.conserved)).map_err(|e| e.to_string())?;
            }
            writeln!(out, "CHECKPOINT {hash}").map_err(|e| e.to_string())?;
            if clock.ticks == goal {
                writeln!(out, "COMPLETE {hash}").map_err(|e| e.to_string())?;
            }
        }
    }
    out.flush().map_err(|e| e.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;
    use mhd_vector_pot::shearing::StageWork;

    #[test]
    fn square_selection_and_clocks() -> Result<(), String> {
        assert!(Series::parse("square", "6").is_err());
        for raw in ["64", "0128", "192x192", "256 ", "384"] {
            assert!(Series::sized("square", raw).is_err());
        }
        for n in [128, 192, 256] {
            let series = Series::sized("square", &n.to_string())?;
            assert!(matches!(series, Series::Square(k) if k == n));
            assert_eq!(series.header(), "SHEET_SQUARE_V1");
            for mode in ["lead", "phase"] {
                assert!(series.case("g2", mode, "6").is_err());
            }
            for end in ["6", "12", "18"] {
                series.case("g53", "axis", end)?;
            }
            assert!(series.case("g2", "axis", "24").is_err());
            for cap in ["256", "0512", "2048"] {
                assert!(series.clock(cap).is_err());
            }
            assert_eq!(series.clock("512")?.ceiling(), 1. / 512.);
            assert_eq!(series.clock("1024")?.ceiling(), 1. / 1024.);
            assert!(Series::Strip(n).clock("1024").is_err());
            assert!(Series::Balanced.clock("1024").is_err());
        }
        Ok(())
    }

    fn square_step(name: &str, n: usize) -> Result<(), String> {
        let series = Series::sized("square", &n.to_string())?;
        let case = series.case(name, "axis", "6")?;
        let mut sim = case.start(n)?;
        let c = sim.snapshot().config;
        assert_eq!(c.cells, [n, n, 1]);
        assert_eq!(c.lengths, [8., 8., 1.]);
        assert_eq!(sim.snapshot().state.len(), n * n);
        let mut blend = Blend::default();
        let initial = sample(&sim, &mut blend)?;
        assert!((initial[0] - 1.).abs() < 1e-12);
        assert!(initial[24] < 1e-25);
        let mut clock = series.clock("1024")?;
        let step = sim.step_balanced_contact_dyadic(
            clock.ceiling(),
            clock.stride.trailing_zeros(),
            |_| Ok(()),
        )?;
        clock.commit(step.dt, sim.snapshot().time, step.rejected.len())?;
        assert_eq!(step.dt, 1. / 1024.);
        blend.observe_interval(step.work, step.dt)?;
        let after = sample(&sim, &mut blend)?;
        assert!((after[0] - 1.).abs() < 1e-12 && after[11] > 0.);
        verified_checkpoint(&sim)?;
        Ok(())
    }

    #[test]
    fn square_g2_192() -> Result<(), String> {
        square_step("g2", 192)
    }

    #[test]
    fn square_g53_192() -> Result<(), String> {
        square_step("g53", 192)
    }

    #[test]
    fn square_g2_256() -> Result<(), String> {
        square_step("g2", 256)
    }

    #[test]
    fn square_g53_256() -> Result<(), String> {
        square_step("g53", 256)
    }

    #[test]
    fn strip_is_radial_only() -> Result<(), String> {
        assert!(Series::parse("strip", "18").is_err());
        assert!(Series::sized("balanced", "128").is_err());
        for raw in ["64", "0128", "128x4", "256 ", "384"] {
            assert!(Series::sized("strip", raw).is_err());
        }
        for (nx, ny) in [(128, 4), (192, 6), (256, 8)] {
            let series = Series::sized("strip", &nx.to_string())?;
            assert_eq!(series.header(), "SHEET_STRIP_V1");
            for mode in ["lead", "phase"] {
                assert!(series.case("g2", mode, "18").is_err());
                assert!(Case::parse("g2", mode, "18")?.strip(nx).is_err());
            }
            assert!(series.case("g2", "axis", "12").is_err());
            let sim = series.case("g2", "axis", "18")?.strip(nx)?;
            let c = sim.snapshot().config;
            assert_eq!(c.cells, [nx, ny, 1]);
            assert_eq!(c.lengths, [8., 0.25, 1.]);
            assert_eq!(c.lengths[0] / nx as f64, c.lengths[1] / ny as f64);
            assert_eq!(sim.snapshot().state.len(), nx * ny);
        }
        Ok(())
    }

    #[test]
    fn transverse_variance_uses_row_count() {
        let variance = super::super::variances(&[3., 1., 3., 5., 3., 3.], 3., 2);
        assert_eq!(variance, [8. / 6., 8. / 6.]);
    }

    fn short_strip(name: &str) -> Result<(), String> {
        let case = Case::parse(name, "axis", "18")?;
        let mut square = case.start(N)?;
        let mut strip = case.strip(N)?;
        let mut wide = Blend::default();
        let mut narrow = Blend::default();
        let mut clock = Clock::new("256")?;
        let check = |x: f64, y: f64| {
            assert!((x - y).abs() <= 1e-10 * x.abs().max(1.), "{x} versus {y}");
        };
        for j in 0..=4 {
            if j != 0 {
                let cap = clock.ceiling();
                let depth = clock.stride.trailing_zeros();
                let a = square.step_balanced_contact_dyadic(cap, depth, |_| Ok(()))?;
                let b = strip.step_balanced_contact_dyadic(cap, depth, |_| Ok(()))?;
                assert_eq!(a.dt, b.dt);
                assert_eq!(a.rejected.len(), b.rejected.len());
                clock.commit(a.dt, square.snapshot().time, a.rejected.len())?;
                wide.observe_interval(a.work, a.dt)?;
                narrow.observe_interval(b.work, b.dt)?;
            }
            let a = sample(&square, &mut wide)?;
            let b = sample(&strip, &mut narrow)?;
            for (x, y) in a.into_iter().zip(b) {
                check(x, y);
            }
            let narrow_cells = &strip.snapshot().state;
            for (i, u) in square.snapshot().state.iter().enumerate() {
                let v = &narrow_cells[i % narrow_cells.len()];
                for (x, y) in u.conserved.into_iter().zip(v.conserved) {
                    if j == 0 {
                        assert_eq!(x, y);
                    }
                    check(x, y);
                }
            }
        }
        for sim in [&square, &strip] {
            verified_checkpoint(sim)?;
        }
        Ok(())
    }

    #[test]
    fn strip_matches_square_g2() -> Result<(), String> {
        short_strip("g2")
    }

    #[test]
    fn strip_matches_square_g53() -> Result<(), String> {
        short_strip("g53")
    }

    #[test]
    fn balanced_series_and_work_coverage() -> Result<(), String> {
        for end in ["6", "12", "18"] {
            let series = Series::parse("balanced", end)?;
            assert!(series == Series::Balanced);
            assert_eq!(series.header(), "SHEET_BALANCED_V1");
            for name in ["g2", "g53"] {
                for mode in ["axis", "lead", "phase"] {
                    series.case(name, mode, end)?;
                }
            }
        }
        for end in ["0", "06", "9", "24"] {
            assert!(Series::parse("balanced", end).is_err());
        }
        Ok(())
    }

    #[test]
    fn stage_work_requires_extended_axis() -> Result<(), String> {
        let series = Series::parse("stage-work", "18")?;
        assert!(series == Series::Work);
        assert_eq!(series.header(), Series::Cadence.header());
        for name in ["g2", "g53"] {
            assert!(series.case(name, "axis", "18")?.phase.is_none());
            for mode in ["lead", "phase"] {
                assert!(series.case(name, mode, "18").is_err());
            }
        }
        for end in ["6", "12", "018", "24"] {
            assert!(Series::parse("stage-work", end).is_err());
        }
        Ok(())
    }

    #[test]
    fn cadence_uses_registered_endpoints_and_trace_stays_short() {
        for end in ["6", "12", "18"] {
            assert!(Series::parse("cadence", end) == Ok(Series::Cadence));
        }
        assert!(Series::parse("trace", "6") == Ok(Series::Trace));
        assert!(Series::parse("dyadic", "18") == Ok(Series::Dyadic));
        for end in ["", "0", "06", "012", "9", "24"] {
            assert!(Series::parse("cadence", end).is_err());
        }
        for end in ["06", "12", "18"] {
            assert!(Series::parse("trace", end).is_err());
        }
        assert!(Series::parse("other", "6").is_err());
    }

    #[test]
    fn exact_boundaries_and_retained_halvings() -> Result<(), String> {
        for cap in ["256", "512"] {
            let mut clock = Clock::new(cap)?;
            let dt = clock.ceiling();
            clock.commit(dt, dt, 0)?;
            clock.commit(dt / 4., 1.25 * dt, 2)?;
            assert_eq!(clock.ceiling(), dt / 4.);
            assert!(clock.commit(dt, 2.25 * dt, 0).is_err());
            assert!(clock.commit(dt / 4., 1.5 * dt, 1).is_err());
            assert!(clock.commit(dt / 4., 2. * dt, 0).is_err());
            assert!(clock.commit(0., 1.25 * dt, 17).is_err());
            assert_eq!(clock.steps, 2);
            while clock.ticks < SAMPLE {
                let t = f64::from(clock.ticks) / f64::from(TICKS);
                clock.commit(dt / 4., t + dt / 4., 0)?;
            }
            assert_eq!(clock.ticks, SAMPLE);
            let remaining = clock.stride.trailing_zeros() as usize;
            let tick = f64::from(TICKS).recip();
            clock.commit(tick, 1. / 16. + tick, remaining)?;
            assert!(clock.commit(tick / 2., 1. / 16. + 1.5 * tick, 1).is_err());
        }
        for cap in ["", "0256", "128", "1024", "0"] {
            assert!(Clock::new(cap).is_err());
        }
        Ok(())
    }

    #[test]
    fn only_accepted_time_weights_blend_work() -> Result<(), String> {
        let mut blend = Blend::default();
        let s = |face| StageWork {
            face,
            ..StageWork::default()
        };
        blend.observe_interval([s(1.), s(-5.), s(4.)], 1. / 256.)?;
        blend.observe_interval([s(-2.); 3], 1. / 512.)?;
        assert_eq!(blend.sample(), [1. / 256., 5.]);
        assert!(blend.observe_interval([s(2.); 3], 0.).is_err());
        assert_eq!(blend.sample(), [1. / 256., 0.]);
        Ok(())
    }

    #[test]
    fn sheet_attempts_and_native_restart_match() -> Result<(), String> {
        let mut sim = Case::parse("g2", "lead", "6")?.start(16)?;
        let mut base = sim.clone();
        let mut clock = Clock::new("256")?;
        for k in 1..=2 {
            let cap = clock.ceiling();
            let step = sim.step_contact_dyadic(cap, clock.stride.trailing_zeros())?;
            clock.commit(step.dt, sim.snapshot().time, step.rejected.len())?;
            let mut packet = vec![];
            accepted(&mut packet, k, &step)?;
            let text = std::str::from_utf8(&packet).unwrap();
            assert_eq!(text.lines().count(), 4);
            assert!(text.starts_with(&format!("TRY {k} {cap} ok 3 - -\n")));
            let stages = base.step_contact_with_work(cap)?;
            assert_eq!(stages.map(|w| w.face), step.work.map(|w| w.face));
            assert_eq!(sim.checkpoint()?, base.checkpoint()?);
            sim = ShearingBox::restart(&sim.checkpoint()?)?;
        }
        Ok(())
    }
}
