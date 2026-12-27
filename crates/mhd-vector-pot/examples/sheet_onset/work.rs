//! Unit-time integrals of the three powers already measured for every
//! accepted trace-contact step. No face solve or solver state is added.
use super::{ShearingBox, StageWork, numbers};
use std::io::Write;

#[derive(Clone, Copy, Default)]
struct Sum {
    value: f64,
    carry: f64,
}

impl Sum {
    fn add(&mut self, x: f64) {
        let y = x - self.carry;
        let next = self.value + y;
        self.carry = (next - self.value) - y;
        self.value = next;
    }
}

// Same order and normalization as sheet-stress STAGE_COLUMNS after time.
fn powers(w: StageWork) -> [f64; 15] {
    [
        w.reynolds,
        w.trace_adv,
        w.trace_pressure,
        w.riemann,
        w.face,
        w.face_seam,
        w.viscous,
        w.viscous_cell,
        w.gravity,
        w.seam,
        w.orbit,
        w.gravity_work,
        w.background,
        w.lab,
        w.peculiar,
    ]
}

// Independent cumulative exchanges and raw lab energy, with no cooling
// adjustment. Read the stored cells only at the two ends of each unit.
fn edge(sim: &ShearingBox) -> [f64; 6] {
    let s = sim.snapshot();
    let e = s.exchange;
    let area = s.config.lengths[0] * s.config.lengths[1];
    let mut lab = Sum::default();
    for cell in &s.state {
        lab.add(cell.conserved[4]);
    }
    [
        e.shear_work,
        e.seam[4],
        e.orbit[4],
        e.gravity[4],
        e.background_work,
        lab.value,
    ]
    .map(|x| x / area)
}

pub(super) struct Ledger {
    unit: usize,
    first: usize,
    last: usize,
    time: f64,
    start: [f64; 6],
    integrals: [Sum; 15],
    max_error: [f64; 3],
}

impl Ledger {
    pub(super) fn new(sim: &ShearingBox) -> Self {
        Self {
            unit: 1,
            first: 1,
            last: 0,
            time: 0.,
            start: edge(sim),
            integrals: [Sum::default(); 15],
            max_error: [0.; 3],
        }
    }

    pub(super) fn accept(
        &mut self,
        step: usize,
        dt: f64,
        stages: [StageWork; 3],
    ) -> Result<(), String> {
        let t = self.time;
        let end = t + dt;
        if step != self.last + 1
            || !(end > t && end <= self.unit as f64)
            || stages.map(|w| w.time) != [t, end, t + 0.5 * dt]
        {
            return Err("invalid stage work interval".into());
        }
        let [a, b, c] = stages.map(powers);
        if !a.iter().chain(&b).chain(&c).all(|x| x.is_finite()) {
            return Err("nonfinite sheet stage power".into());
        }
        for w in stages {
            let errors = [
                w.lab - (w.seam + w.orbit + w.gravity_work),
                w.peculiar - (w.face + w.viscous + w.gravity_work - w.background),
                w.viscous - w.viscous_cell,
            ];
            for (peak, error) in self.max_error.iter_mut().zip(errors) {
                if !error.is_finite() {
                    return Err("nonfinite stage work discrepancy".into());
                }
                *peak = peak.max(error.abs());
            }
        }
        for (i, sum) in self.integrals.iter_mut().enumerate() {
            sum.add(dt * (a[i] + b[i] + 4. * c[i]) / 6.);
        }
        self.last = step;
        self.time = end;
        Ok(())
    }

    pub(super) fn record(&mut self, out: &mut impl Write, sim: &ShearingBox) -> Result<(), String> {
        if sim.snapshot().time != self.time {
            return Err("sheet and work clocks differ".into());
        }
        self.write(out, edge(sim))
    }

    fn write(&mut self, out: &mut impl Write, end: [f64; 6]) -> Result<(), String> {
        if self.time != self.unit as f64 || self.last < self.first {
            return Err("incomplete unit of sheet stage work".into());
        }
        let values = self.integrals.map(|q| q.value);
        let delta: [f64; 6] = std::array::from_fn(|i| end[i] - self.start[i]);
        if !values.iter().chain(&delta).all(|x| x.is_finite()) {
            return Err("nonfinite integrated sheet work".into());
        }
        writeln!(
            out,
            "WORK {} {} {} {} {} {}",
            self.unit,
            self.first,
            self.last,
            numbers(&values),
            numbers(&self.max_error),
            numbers(&delta),
        )
        .map_err(|e| e.to_string())?;
        self.unit += 1;
        self.first = self.last + 1;
        self.start = end;
        self.integrals = [Sum::default(); 15];
        self.max_error = [0.; 3];
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::Case;

    fn stages(t: f64, dt: f64, x: [f64; 3]) -> [StageWork; 3] {
        std::array::from_fn(|i| StageWork {
            time: t + [0., 1., 0.5][i] * dt,
            reynolds: x[i],
            lab: x[i],
            face: -x[i],
            viscous_cell: 2. * x[i],
            ..StageWork::default()
        })
    }

    #[test]
    fn changing_steps_weight_all_powers_and_reset() -> Result<(), String> {
        let sim = Case::parse("g2", "axis", "18")?.start(16)?;
        let mut ledger = Ledger::new(&sim);
        let mut out = vec![];
        let first = stages(0., 0.5, [1., -5., 4.]);
        assert!(ledger.accept(2, 0.5, first).is_err());
        assert!(ledger.accept(1, 0.25, first).is_err());
        let mut bad = first;
        bad[1].trace_pressure = f64::NAN;
        assert!(ledger.accept(1, 0.5, bad).is_err());
        ledger.accept(1, 0.5, first)?;
        assert!(ledger.write(&mut out, [0.; 6]).is_err());
        ledger.accept(2, 0.25, stages(0.5, 0.25, [-3.; 3]))?;
        ledger.accept(3, 0.25, stages(0.75, 0.25, [2.; 3]))?;
        assert_eq!(ledger.max_error, [5., 5., 10.]);
        assert_eq!(ledger.integrals[0].value, 0.75);
        assert_eq!(ledger.integrals[4].value, -0.75);
        assert_eq!(ledger.integrals[7].value, 1.5);
        ledger.write(&mut out, [1.; 6])?;
        assert_eq!(ledger.max_error, [0.; 3]);
        assert_eq!(ledger.integrals.map(|s| s.value), [0.; 15]);
        assert!(ledger.write(&mut out, [0.; 6]).is_err());
        for i in 0..4 {
            ledger.accept(4 + i, 0.25, stages(1. + 0.25 * i as f64, 0.25, [0.; 3]))?;
        }
        ledger.write(&mut out, [-1.; 6])?;
        let text = std::str::from_utf8(&out).unwrap();
        let rows: Vec<_> = text.lines().collect();
        assert_eq!(rows.len(), 2);
        assert!(rows[0].starts_with("WORK 1 1 3 "));
        assert!(rows[1].starts_with("WORK 2 4 7 "));
        assert_eq!(rows[0].split_whitespace().count(), 28);
        assert!(rows[1].ends_with(&numbers(&[-2.; 6])));
        Ok(())
    }

    #[test]
    fn unit_observations_leave_native_state_unchanged() -> Result<(), String> {
        let mut sim = Case::parse("g53", "axis", "18")?.start(16)?;
        let mut reference = sim.clone();
        let mut ledger = Ledger::new(&sim);
        let start = ledger.start;
        for j in 1..=256 {
            let trial = sim.step_trace_contact_dyadic(1. / 256., 0, |_| Ok(()))?;
            ledger.accept(j, trial.dt, trial.work)?;
            reference.step_trace_contact_dyadic(1. / 256., 0, |_| Ok(()))?;
            assert_eq!(sim.checkpoint()?, reference.checkpoint()?);
        }
        let end = edge(&sim);
        let change = |i: usize| end[i] - start[i];
        let area = sim.snapshot().config.lengths[0] * sim.snapshot().config.lengths[1];
        let cooling = sim.snapshot().exchange.cooled / area;
        let total = ledger.integrals.map(|q| q.value);
        for (i, k) in [8, 9, 10, 11, 12].into_iter().enumerate() {
            assert!((change(i) - total[k]).abs() < 1e-11);
        }
        assert!((change(5) + cooling - total[13]).abs() < 1e-11);
        assert!(ledger.max_error.iter().all(|e| *e < 1e-11));
        ledger.record(&mut vec![], &sim)?;
        assert_eq!(sim.checkpoint()?, reference.checkpoint()?);
        Ok(())
    }
}
