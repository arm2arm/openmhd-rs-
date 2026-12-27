//! Optional shared contact-sheet clock. Only the two actual CFL branches can
//! request a retry. Each attempt starts from the same accepted time and gas.

use super::{
    AverageFlux, ShearingBox, StageLimit, StageWork,
    stage_work::{StageSample, StageTrace},
};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ContactRejectionReason {
    /// The incident waves exceed the allowance left after transport.
    Face,
    /// Transport alone exceeds the whole allowance.
    Transport,
    /// A solver error outside the two retryable branches. Always terminal.
    Other,
}

impl ContactRejectionReason {
    pub fn as_str(self) -> &'static str {
        match self {
            Self::Face => "face",
            Self::Transport => "transport",
            Self::Other => "error",
        }
    }

    // Classify at the original comparison, before returning its legacy error.
    // Repeating the test with signal divided by volume could round differently.
    pub(super) fn reject(self, sample: Option<StageSample<'_>>) -> String {
        if let Some(StageSample {
            trace: Some(trace),
            stage,
            ..
        }) = sample
        {
            trace.rejection = Some((stage, self));
        }
        match self {
            Self::Face => "step exceeds shearing face CFL bound",
            Self::Transport => "step exceeds shearing transport bound",
            Self::Other => unreachable!("only CFL rejections are tagged at the comparison"),
        }
        .into()
    }
}

/// A rejected trial, including all stages that reached a CFL check.
/// SHA-256 values refer to
/// the complete native checkpoint immediately before and after the attempt.
#[derive(Clone, Debug)]
pub struct ContactRejection {
    pub dt: f64,
    pub limits: [Option<StageLimit>; 3],
    pub reason: ContactRejectionReason,
    pub before: String,
    pub after: String,
}

/// One accepted interval. Only its three powers enter the SSPRK quadrature.
#[derive(Clone, Debug)]
pub struct ContactStep {
    pub dt: f64,
    pub work: [StageWork; 3],
    pub limits: [StageLimit; 3],
    /// In attempt order, from the supplied cap through twice the accepted dt.
    pub rejected: Vec<ContactRejection>,
}

fn digest(data: &[u8]) -> String {
    mhd_io::digest(&[data])
        .iter()
        .map(|b| format!("{b:02x}"))
        .collect()
}

fn validate_clock(time: f64, cap: f64, max_halvings: u32) -> Result<(), String> {
    // A normal power of two has a zero fraction. A subnormal power of
    // two has just one set bit in the entire positive representation.
    let power = if cap.is_subnormal() {
        cap.to_bits().is_power_of_two()
    } else {
        cap.to_bits().trailing_zeros() >= f64::MANTISSA_DIGITS - 1
    };
    if !cap.is_finite() || cap <= 0. || !power {
        return Err(format!(
            "contact cap {cap} must be a positive finite power of two"
        ));
    }
    if time % cap != 0. {
        return Err(format!("contact time {time} is not aligned to cap {cap}"));
    }
    // Even an excessive depth fails in a bounded number of iterations:
    // each halving lowers the binary exponent until the midpoint disappears.
    let mut dt = cap;
    for depth in 0..=max_halvings {
        let half = dt * 0.5;
        let mid = time + half;
        let end = time + dt;
        if half == 0. || !end.is_finite() || mid - time != half || end - mid != half {
            return Err(format!(
                "unrepresentable contact half stage at time {time}, cap {cap}, halving {depth} of {max_halvings}"
            ));
        }
        dt = half;
    }
    Ok(())
}

impl ShearingBox {
    /// Try a global interval of `cap`, halving at most `max_halvings` times
    /// on a recorded transport or face CFL rejection. The current time must
    /// lie on the cap grid and all requested dyadic midpoints must be exact.
    /// This advances one accepted interval only. The caller retains its own
    /// next ceiling and output schedule. Errors leave the entire box unchanged.
    pub fn step_contact_dyadic(
        &mut self,
        cap: f64,
        max_halvings: u32,
    ) -> Result<ContactStep, String> {
        self.step_contact_dyadic_traced(cap, max_halvings, |_| Ok(()))
    }

    /// As [Self::step_contact_dyadic], notifying the caller after each rejected
    /// trial, including a terminal error or exhaustion of the clock. A failed
    /// observer stops the step without publishing any changes to the box.
    pub fn step_contact_dyadic_traced(
        &mut self,
        cap: f64,
        max_halvings: u32,
        on_rejection: impl FnMut(&ContactRejection) -> Result<(), String>,
    ) -> Result<ContactStep, String> {
        self.contact_interval(cap, max_halvings, AverageFlux::Contact, on_rejection)
    }

    /// Opt in to sensing unresolved density and pressure jumps between
    /// clamped face traces. Retains the shared conservative contact flux,
    /// scope, clock and rejection semantics of [Self::step_contact_dyadic_traced].
    /// The caller selects the sensor again on the next step or after restart.
    pub fn step_trace_contact_dyadic(
        &mut self,
        cap: f64,
        max_halvings: u32,
        on_rejection: impl FnMut(&ContactRejection) -> Result<(), String>,
    ) -> Result<ContactStep, String> {
        self.contact_interval(cap, max_halvings, AverageFlux::TraceContact, on_rejection)
    }

    /// As [Self::step_trace_contact_dyadic], with radial pressure support
    /// from sheet gravity and Coriolis acceleration in both Riemann solves.
    /// Retains the original jump sensor. This choice applies to one interval
    /// only and is not stored in a checkpoint.
    pub fn step_balanced_contact_dyadic(
        &mut self,
        cap: f64,
        max_halvings: u32,
        on_rejection: impl FnMut(&ContactRejection) -> Result<(), String>,
    ) -> Result<ContactStep, String> {
        self.contact_interval(cap, max_halvings, AverageFlux::Balanced, on_rejection)
    }

    fn contact_interval(
        &mut self,
        cap: f64,
        max_halvings: u32,
        averages: AverageFlux,
        mut on_rejection: impl FnMut(&ContactRejection) -> Result<(), String>,
    ) -> Result<ContactStep, String> {
        let start = self.snapshot.time;
        validate_clock(start, cap, max_halvings)?;
        let mut trial = self.clone();
        let mut rejected = Vec::new();
        let mut dt = cap;
        loop {
            let mut trace = StageTrace::default();
            let result = trial.observe_step(dt, averages, Some(&mut trace));
            let times = [start, start + dt, start + 0.5 * dt];
            match result {
                Ok(work) => {
                    let [Some(a), Some(b), Some(c)] = trace.limits else {
                        return Err("missing accepted contact stage limits".into());
                    };
                    let limits = [a, b, c];
                    if trace.rejection.is_some()
                        || trial.snapshot.time != times[1]
                        || limits.map(|s| s.time) != times
                        || work.map(|s| s.time) != times
                    {
                        return Err("inconsistent accepted contact clock".into());
                    }
                    *self = trial;
                    return Ok(ContactStep {
                        dt,
                        work,
                        limits,
                        rejected,
                    });
                }
                Err(error) => {
                    // The untouched original is the pre-trial state. Encode it
                    // only on rejection, keeping the successful path free of I/O.
                    let before = self.checkpoint()?;
                    let after = trial.checkpoint()?;
                    let record = ContactRejection {
                        dt,
                        limits: trace.limits,
                        reason: trace
                            .rejection
                            .map_or(ContactRejectionReason::Other, |(_, r)| r),
                        before: digest(&before),
                        after: digest(&after),
                    };
                    on_rejection(&record)?;
                    if before != after {
                        return Err(format!(
                            "rejected contact step changed the checkpoint: {error}"
                        ));
                    }
                    let Some((stage, _)) = trace.rejection else {
                        return Err(error);
                    };
                    if record
                        .limits
                        .iter()
                        .enumerate()
                        .any(|(i, s)| s.map(|r| r.time) != (i <= stage).then_some(times[i]))
                    {
                        return Err(format!("incomplete contact rejection record: {error}"));
                    }
                    if rejected.len() == max_halvings as usize {
                        return Err(format!(
                            "contact clock exhausted {max_halvings} halvings at time {start}, dt {dt}, stage {}: {error}",
                            stage + 1
                        ));
                    }
                    rejected.push(record);
                    dt *= 0.5;
                }
            }
        }
    }
}
