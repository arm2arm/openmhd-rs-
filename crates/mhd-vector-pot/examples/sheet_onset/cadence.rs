//! Read the lab-frame integrals at every accepted step. The extra stress
//! samples have their own blend peak and cannot reset the original one.
use super::{Blend, ShearingBox, numbers, sample};
use std::io::Write;

fn pressure(cell: [f64; 5], scale: f64) -> Result<f64, String> {
    let [mass, px, py, pz, e] = cell;
    let p = scale * (e - 0.5 * (px * px + py * py + pz * pz) / mass);
    if mass.is_finite() && mass > 0. && p.is_finite() && p > 0. {
        Ok(p)
    } else {
        Err("invalid mass or thermal energy at an accepted step".into())
    }
}

fn thermal(sim: &ShearingBox) -> Result<[f64; 4], String> {
    let s = sim.snapshot();
    let c = s.config;
    let area = c.lengths[0] * c.lengths[1];
    let count = s.state.len() as f64;
    if c.cells[2] != 1 || c.lengths[2] != 1. || c.mean != [0.; 3] || s.state.is_empty() {
        return Err("expected a nonmagnetic sheet of unit depth".into());
    }
    let scale = (c.gamma - 1.) * count / area;
    let mut sum = 0.;
    let mut carry = 0.;
    let mut low = f64::INFINITY;
    let mut high: f64 = 0.;
    for cell in &s.state {
        if cell.potential != [0.; 3] || cell.phi != 0. {
            return Err("nonzero magnetic input in pressure diagnostic".into());
        }
        let p = pressure(cell.conserved, scale)?;
        let y = p - carry;
        let t = sum + y;
        carry = (t - sum) - y;
        sum = t;
        low = low.min(p);
        high = high.max(p);
    }
    let row = [sum / count, low, high, s.exchange.cooled / area];
    if !row.iter().all(|v| v.is_finite()) || row[3] < 0. {
        return Err("nonfinite sheet pressure or invalid cooling".into());
    }
    Ok(row)
}

pub(super) fn record(
    out: &mut impl Write,
    sim: &ShearingBox,
    step: usize,
    fine: Option<&mut Blend>,
) -> Result<(), String> {
    let time = sim.snapshot().time;
    writeln!(out, "THERM {step} {time:.16e} {}", numbers(&thermal(sim)?))
        .map_err(|e| e.to_string())?;
    if let Some(fine) = fine {
        let values = sample(sim, fine)?;
        writeln!(out, "FINE {time:.16e} {step} {}", numbers(&values)).map_err(|e| e.to_string())?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{Case, StageWork};

    #[test]
    fn lab_pressure_uses_all_three_momenta() {
        assert_eq!(pressure([2., 2., -4., 4., 12.], 0.25), Ok(0.75));
        for cell in [
            [0.; 5],
            [-1., 0., 0., 0., 1.],
            [1., 0., 0., 2., 2.],
            [1., f64::NAN, 0., 0., 1.],
        ] {
            assert!(pressure(cell, 1.).is_err());
        }
    }

    #[test]
    fn fine_observations_preserve_coarse_history() -> Result<(), String> {
        for name in ["g2", "g53"] {
            let mut sim = Case::parse(name, "phase", "6")?.start(16)?;
            let mut coarse = Blend::default();
            let mut fine = Blend::default();
            for step in 0..=4 {
                if step != 0 {
                    sim.step_trace_contact_dyadic(1. / 256., 0, |_| Ok(()))?;
                    let stages = [StageWork {
                        face: (5 - step) as f64,
                        ..StageWork::default()
                    }; 3];
                    coarse.observe_interval(stages, 1. / 256.)?;
                    fine.observe_interval(stages, 1. / 256.)?;
                }
                let before = sim.checkpoint()?;
                let mut out = vec![];
                record(&mut out, &sim, step, (step % 2 == 0).then_some(&mut fine))?;
                let text = std::str::from_utf8(&out).unwrap();
                assert!(text.starts_with(&format!("THERM {step} ")));
                assert_eq!(text.lines().count(), 1 + usize::from(step % 2 == 0));
                let [p, lo, hi, cooled] = thermal(&sim)?;
                let values = sample(&sim, &mut Blend::default())?;
                for (a, b) in [(p, values[1]), (lo, values[15]), (hi, values[16])] {
                    assert!((a - b).abs() < 1e-11);
                }
                assert_eq!(cooled, values[11]);
                assert_eq!(before, sim.checkpoint()?);
            }
            assert_eq!(fine.sample(), [10. / 256., 0.]);
            assert_eq!(coarse.sample(), [10. / 256., 4.]);
        }
        Ok(())
    }
}
