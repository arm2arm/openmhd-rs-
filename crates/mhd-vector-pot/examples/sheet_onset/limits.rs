//! Trace exactly the prefixes that ended at a rejected CFL check.
//! Never retry a step or advance beyond a recorded rejection.
use super::{Blend, Case, DT, N, RATE, ShearingBox, digest, numbers, sample};
use std::io::{BufWriter, Write};

fn last_attempt(name: &str, mode: &str) -> Result<usize, String> {
    // Frozen against benchmarks/discs/sheet-onset/failure.py.
    match (name, mode) {
        ("g2", "lead") => Ok(1083),
        ("g2", "phase") => Ok(1082),
        ("g53", "lead") => Ok(1158),
        ("g53", "phase") => Ok(1159),
        _ => Err("expected one of the four interrupted leading waves".into()),
    }
}

fn row(sim: &ShearingBox, step: usize, out: &mut impl Write) -> Result<(), String> {
    // Compare the same physical samples, excluding the two blend-work
    // columns. This observer only measures stability at stage evaluations.
    let values = sample(sim, &mut Blend::default())?;
    writeln!(
        out,
        "ROW {:.16e} {step} {}",
        sim.snapshot().time,
        numbers(&values[..25])
    )
    .map_err(|e| e.to_string())
}

pub(super) fn run(name: &str, mode: &str) -> Result<(), String> {
    let stop = last_attempt(name, mode)?;
    let mut sim = Case::parse(name, mode, "6")?.start(N)?;
    let executable = std::env::current_exe()
        .and_then(std::fs::read)
        .map_err(|e| e.to_string())?;
    let mut out = BufWriter::new(std::io::stdout().lock());
    writeln!(out, "SHEET_LIMITS_V1 {name} {mode} {}", digest(&executable))
        .map_err(|e| e.to_string())?;
    row(&sim, 0, &mut out)?;
    for step in 1..=stop {
        let before = (step == stop).then(|| sim.checkpoint()).transpose()?;
        let mut limits = [None; 3];
        let result = sim.step_contact_with_limits(DT, &mut limits);
        let evaluated = limits.iter().take_while(|r| r.is_some()).count();
        if evaluated == 0 || limits[evaluated..].iter().any(Option::is_some) {
            return Err(format!(
                "missing or discontinuous stage record at {step}: {result:?}"
            ));
        }
        for (index, r) in limits.into_iter().flatten().enumerate() {
            writeln!(
                out,
                "LIMIT {step} {} {} {} {} {} {} {} {}",
                index + 1,
                r.time,
                r.cell,
                r.signal,
                r.transport,
                r.low,
                r.high,
                r.conductance
            )
            .map_err(|e| e.to_string())?;
        }
        if let Some(before) = before {
            if !matches!(&result, Err(error) if error == "step exceeds shearing face CFL bound") {
                return Err(format!("unexpected outcome at {step}: {result:?}"));
            }
            let after = sim.checkpoint()?;
            if before != after || sim.snapshot().time != (step - 1) as f64 * DT {
                return Err("the rejected step changed the sheet".into());
            }
            writeln!(
                out,
                "REJECT {step} {evaluated} {} {} {}",
                sim.snapshot().time,
                digest(&before),
                digest(&after)
            )
            .map_err(|e| e.to_string())?;
            return out.flush().map_err(|e| e.to_string());
        }
        result.map_err(|e| format!("unexpected early stop at {step}: {e}"))?;
        if evaluated != 3 || sim.snapshot().time != step as f64 * DT {
            return Err(format!("incomplete accepted step {step}"));
        }
        if step % (RATE / 16) == 0 {
            row(&sim, step, &mut out)?;
        }
    }
    Err("missing registered rejection".into())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn limits_only_cover_the_failed_prefixes() {
        for (name, lead, phase) in [("g2", 1083, 1082), ("g53", 1158, 1159)] {
            assert_eq!(last_attempt(name, "lead"), Ok(lead));
            assert_eq!(last_attempt(name, "phase"), Ok(phase));
            assert!(last_attempt(name, "axis").is_err());
        }
        assert!(last_attempt("g1", "lead").is_err());
    }

    #[test]
    fn physical_columns_exclude_blend_work() -> Result<(), String> {
        let mut sim = Case::parse("g53", "lead", "6")?.start(16)?;
        let mut original = sim.clone();
        let mut limits = [None; 3];
        sim.step_contact_with_limits(DT, &mut limits)?;
        let mut blend = Blend::default();
        blend.observe(original.step_contact_with_work(DT)?)?;
        let mut printed = Vec::new();
        row(&sim, 1, &mut printed)?;
        let physical = sample(&original, &mut blend)?;
        assert_eq!(sim.checkpoint()?, original.checkpoint()?);
        assert_eq!(limits.map(|s| s.unwrap().time), [0., DT, DT / 2.]);
        assert_eq!(
            printed,
            format!("ROW {DT:.16e} 1 {}\n", numbers(&physical[..25])).as_bytes()
        );
        Ok(())
    }
}
